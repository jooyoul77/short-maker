"""Cozy Block Lofi — 녹화용 마인크래프트 클라이언트에 Fabric + Sodium + Iris + Complementary 셰이더 설치.

  python client/install_shaders.py            # 설치 (이미 있으면 건너뜀) → 결과 JSON 출력
  python client/install_shaders.py --check    # 설치 상태만 확인
  python client/install_shaders.py --pack unbound   # ComplementaryUnbound 사용

Java 가 없어도 되도록 Fabric 설치기 대신 meta.fabricmc.net 의 프로필 JSON 을 versions\\ 에 직접 넣는다
(라이브러리는 첫 실행 때 런처가 내려받음). 모드·셰이더는 Modrinth API 에서 1.21.11 호환 버전을 고르고
sha512 를 검증한다. launcher_profiles.json 은 고치기 전에 .bak_cozy 로 백업한다.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

MC_VERSION = "1.21.11"
UA = {"User-Agent": "cozy-lofi-installer/1.0"}
MC = Path(os.environ["APPDATA"]) / ".minecraft"
PROFILE_KEY = "cozy-lofi-iris-1.21.11"
PROFILE_NAME = f"Iris {MC_VERSION} (Cozy Lofi)"
PACKS = {"reimagined": "complementary-reimagined", "unbound": "complementary-unbound"}


def get(url: str) -> bytes:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            return r.read()
    except urllib.error.URLError as e:
        # 일부 파이썬 배포판은 CDN 인증서 체인을 못 찾는다 → Windows 인증서 저장소를 쓰는 curl.exe 로 재시도
        # (검증은 끄지 않음, 파일은 이후 sha512 로 다시 확인)
        if "CERTIFICATE_VERIFY_FAILED" not in str(e) or not shutil.which("curl"):
            raise
        r = subprocess.run(["curl", "-sfL", "--max-time", "120", "-A", UA["User-Agent"], url], capture_output=True)
        if r.returncode:
            raise RuntimeError(f"curl {url} 실패 (exit {r.returncode})") from e
        return r.stdout


def get_json(url: str):
    return json.loads(get(url))


def modrinth_version(project: str, loader: str | None = None, version_id: str | None = None) -> dict:
    if version_id:
        return get_json(f"https://api.modrinth.com/v2/version/{version_id}")
    q = {"game_versions": json.dumps([MC_VERSION])}
    if loader:
        q["loaders"] = json.dumps([loader])
    vs = get_json(f"https://api.modrinth.com/v2/project/{project}/version?{urllib.parse.urlencode(q)}")
    rel = [v for v in vs if v["version_type"] == "release"] or vs
    if not rel:
        raise RuntimeError(f"{project}: {MC_VERSION} 용 버전 없음")
    return rel[0]


def fetch_file(v: dict, dest_dir: Path, tmp: Path) -> Path:
    f = next(x for x in v["files"] if x["primary"]) if any(x["primary"] for x in v["files"]) else v["files"][0]
    dest = dest_dir / f["filename"]
    if dest.exists() and hashlib.sha512(dest.read_bytes()).hexdigest() == f["hashes"]["sha512"]:
        return dest
    data = get(f["url"])
    if hashlib.sha512(data).hexdigest() != f["hashes"]["sha512"]:
        raise RuntimeError(f"{f['filename']}: sha512 불일치")
    (tmp / f["filename"]).write_bytes(data)
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(tmp / f["filename"]), dest)
    return dest


def install_fabric() -> str:
    loaders = get_json(f"https://meta.fabricmc.net/v2/versions/loader/{MC_VERSION}")
    loader = next(x["loader"]["version"] for x in loaders if x["loader"]["stable"])
    prof = get_json(f"https://meta.fabricmc.net/v2/versions/loader/{MC_VERSION}/{loader}/profile/json")
    vid = prof["id"]
    vdir = MC / "versions" / vid
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / f"{vid}.json").write_text(json.dumps(prof, indent=2), encoding="utf-8")
    jar = vdir / f"{vid}.jar"
    if not jar.exists():  # 공식 설치기처럼 빈 jar (inheritsFrom 1.21.11 의 jar 를 씀)
        buf = io.BytesIO()
        zipfile.ZipFile(buf, "w").close()
        jar.write_bytes(buf.getvalue())
    return vid


def register_profile(version_id: str) -> None:
    p = MC / "launcher_profiles.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    bak = p.with_name("launcher_profiles.json.bak_cozy")
    if not bak.exists():
        shutil.copy2(p, bak)
    now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
    old = d["profiles"].get(PROFILE_KEY, {})
    d["profiles"][PROFILE_KEY] = {
        **old,
        "name": PROFILE_NAME, "type": "custom", "lastVersionId": version_id, "icon": "Lantern",
        "javaArgs": "-Xmx6G -XX:+UnlockExperimentalVMOptions -XX:+UseG1GC -XX:G1NewSizePercent=20 "
                    "-XX:G1ReservePercent=20 -XX:MaxGCPauseMillis=50 -XX:G1HeapRegionSize=32M",
        "created": old.get("created", now), "lastUsed": now,
    }
    p.write_text(json.dumps(d, indent=2), encoding="utf-8")


def write_iris_config(pack_file: str) -> Path:
    cfg = MC / "config" / "iris.properties"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    props: dict[str, str] = {}
    if cfg.exists():
        for line in cfg.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                props[k.strip()] = v.strip()
    props.update({"enableShaders": "true", "shaderPack": pack_file, "disableUpdateMessage": "true"})
    cfg.write_text("#This file stores configuration options for Iris\n" + "".join(f"{k}={v}\n" for k, v in props.items()),
                   encoding="utf-8")
    return cfg


def status() -> dict:
    mods = sorted(x.name for x in (MC / "mods").glob("*.jar")) if (MC / "mods").exists() else []
    packs = sorted(x.name for x in (MC / "shaderpacks").glob("*.zip")) if (MC / "shaderpacks").exists() else []
    cfg = MC / "config" / "iris.properties"
    props = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
    prof = json.loads((MC / "launcher_profiles.json").read_text(encoding="utf-8"))["profiles"].get(PROFILE_KEY)
    vid = prof and prof.get("lastVersionId")
    return {
        "mods": mods, "shaderpacks": packs,
        "iris_properties": {k: v for k, v in (l.split("=", 1) for l in props.splitlines() if "=" in l and not l.startswith("#"))},
        "profile": {"key": PROFILE_KEY, **{k: prof.get(k) for k in ("name", "lastVersionId")}} if prof else None,
        "fabric_version_json": bool(vid) and (MC / "versions" / vid / f"{vid}.json").exists(),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--pack", choices=list(PACKS), default="reimagined")
    a = ap.parse_args()
    if not (MC / "launcher_profiles.json").exists():
        sys.exit(f"{MC} 에 마인크래프트 런처 설치가 없습니다")
    if a.check:
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return
    res: dict = {}
    with tempfile.TemporaryDirectory(prefix="cozy_shaders_") as t:
        tmp = Path(t)
        res["fabric_profile"] = install_fabric()
        iris = modrinth_version("iris", "fabric")
        sodium_dep = next((d["version_id"] for d in iris["dependencies"]
                           if d["dependency_type"] == "required" and d.get("version_id")), None)
        sodium = modrinth_version("sodium", "fabric", sodium_dep)  # Iris 가 지정한 Sodium 버전을 그대로
        res["iris"] = iris["version_number"]
        res["sodium"] = sodium["version_number"]
        res["iris_jar"] = str(fetch_file(iris, MC / "mods", tmp))
        res["sodium_jar"] = str(fetch_file(sodium, MC / "mods", tmp))
        pack = modrinth_version(PACKS[a.pack])
        pack_path = fetch_file(pack, MC / "shaderpacks", tmp)
        res["shaderpack"] = str(pack_path)
        res["iris_properties"] = str(write_iris_config(pack_path.name))
    register_profile(res["fabric_profile"])
    res["profile"] = PROFILE_NAME
    res["status"] = status()
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
