"""Cozy Block Lofi — 로컬 PaperMC 서버 원클릭 준비 (표준 라이브러리만 사용).

하는 일
  1) Paper 1.21.11 최신 STABLE 빌드 server.jar 다운로드 (sha256 검증)
  2) 휴대용 Temurin JRE 21 을 server/runtime/ 에 풀기 (시스템 Java 없어도 동작)
  3) eula.txt · server.properties · ops.json(빌더 봇 OP) 자동 작성

실행: python cozy_lofi/server/setup_server.py   (이미 받은 파일은 건너뜀)
      python cozy_lofi/server/setup_server.py --world planet --config-only   어린왕자 공허(Void) 행성 월드로 전환
      python cozy_lofi/server/setup_server.py --world flat --config-only     기존 평지 월드로 되돌림
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import urllib.request
import uuid
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MC_VERSION = "1.21.11"          # mineflayer 4.39 testedVersions 에 포함된 버전
JAVA_MAJOR = 21
UA = {"User-Agent": "cozy-lofi-setup/1.0"}

# 봇/카메라 계정 이름 (오프라인 모드 UUID 로 OP 부여)
OP_NAMES = ["CozyBuilder", "CozyBuilder2", "CozyBuilder3", "CozyBuilder4"]

PROPERTIES = {
    "online-mode": "false",          # 봇 접속용. 127.0.0.1 로컬 전용이라 외부 노출 없음
    "server-ip": "127.0.0.1",
    "server-port": "25565",
    "gamemode": "creative",
    "force-gamemode": "true",
    "difficulty": "peaceful",
    "level-name": "cozy_world",
    "level-type": "minecraft\\:flat",  # 평평한 잔디 → 봇 길찾기/건축 안정
    # 빈 값이면 Paper 가 'No key layers' 오류 → 레이어 명시. meadow 바이옴 = 따뜻한 잔디색
    "generator-settings": json.dumps({
        "layers": [
            {"block": "minecraft:bedrock", "height": 1},
            {"block": "minecraft:dirt", "height": 3},
            {"block": "minecraft:grass_block", "height": 1},
        ],
        "biome": "minecraft:meadow",
    }, separators=(",", ":")).replace(":", "\\:"),
    "generate-structures": "false",
    "spawn-protection": "0",
    "spawn-monsters": "false",
    "allow-flight": "true",
    "pvp": "false",
    "view-distance": "12",
    "simulation-distance": "8",
    "max-players": "8",
    "motd": "Cozy Block Lofi",
    "enable-command-block": "true",
    "broadcast-console-to-ops": "false",  # 녹화 화면 채팅에 콘솔 명령이 뜨지 않게

}


# 월드 종류 (--world). planet = 어린왕자 작은 행성: 공기만 있는 공허(Void) 초평탄 → build_bot.js 가
# server.properties 를 읽고 자동으로 행성 모드 (0,120,0 에 B-612 생성). 월드 폴더가 달라 기존 평지 월드는 그대로 남는다.
WORLDS = {
    "flat": {"level-name": "cozy_world", "generator-settings": PROPERTIES["generator-settings"]},
    "planet": {
        "level-name": "cozy_planet",
        "generator-settings": json.dumps({
            "layers": [{"block": "minecraft:air", "height": 1}],
            "biome": "minecraft:meadow",
        }, separators=(",", ":")).replace(":", "\\:"),
    },
}


def http_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def download(url: str, dest: Path, sha256: str | None = None) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  ↓ {url}")
    h = hashlib.sha256()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            h.update(chunk)
    if sha256 and h.hexdigest().lower() != sha256.lower():
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"sha256 불일치: {dest.name}")
    tmp.replace(dest)


def ensure_paper() -> None:
    jar = HERE / "server.jar"
    meta_file = HERE / "server.jar.json"
    info = http_json(f"https://fill.papermc.io/v3/projects/paper/versions/{MC_VERSION}/builds/latest")
    dl = info["downloads"]["server:default"]
    if jar.exists() and meta_file.exists() and json.loads(meta_file.read_text())["sha256"] == dl["checksums"]["sha256"]:
        print(f"[paper] 최신 상태 (build {info['id']})")
        return
    print(f"[paper] {MC_VERSION} build {info['id']} ({info['channel']}) 다운로드")
    download(dl["url"], jar, dl["checksums"]["sha256"])
    meta_file.write_text(json.dumps({"version": MC_VERSION, "build": info["id"], "sha256": dl["checksums"]["sha256"]}))


def java_exe() -> Path | None:
    for p in (HERE / "runtime").glob("*/bin/java.exe"):
        return p
    return None


def ensure_java() -> None:
    if java_exe():
        print(f"[java] 휴대용 JRE 있음: {java_exe()}")
        return
    print(f"[java] Temurin JRE {JAVA_MAJOR} 휴대용 설치")
    assets = http_json(
        f"https://api.adoptium.net/v3/assets/latest/{JAVA_MAJOR}/hotspot"
        "?os=windows&architecture=x64&image_type=jre&vendor=eclipse"
    )
    pkg = next(a["binary"]["package"] for a in assets if a["binary"]["package"]["name"].endswith(".zip"))
    rt = HERE / "runtime"
    rt.mkdir(exist_ok=True)
    z = rt / pkg["name"]
    download(pkg["link"], z, pkg["checksum"])
    with zipfile.ZipFile(z) as zf:
        zf.extractall(rt)
    z.unlink()
    print(f"[java] 설치 완료: {java_exe()}")


def offline_uuid(name: str) -> str:
    # 오프라인 모드 UUID = MD5("OfflinePlayer:"+name) 기반 v3
    md5 = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    md5[6] = (md5[6] & 0x0F) | 0x30
    md5[8] = (md5[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(md5)))


def write_configs(extra_ops: list[str], world: str | None = None) -> None:
    (HERE / "eula.txt").write_text("# Accepted via cozy_lofi setup_server.py\neula=true\n", encoding="utf-8")

    props_path = HERE / "server.properties"
    props: dict[str, str] = {}
    if props_path.exists():
        for line in props_path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                props[k] = v
    keep = {k: props[k] for k in ("level-name", "generator-settings") if k in props}
    props.update(PROPERTIES)
    if world:
        props.update(WORLDS[world])
    else:
        props.update(keep)  # --world 를 안 주면 지금 쓰는 월드를 유지
    props_path.write_text("\n".join(f"{k}={v}" for k, v in props.items()) + "\n", encoding="utf-8")

    ops_path = HERE / "ops.json"
    ops = json.loads(ops_path.read_text(encoding="utf-8")) if ops_path.exists() else []
    have = {o["name"].lower() for o in ops}
    for n in OP_NAMES + extra_ops:
        if n.lower() not in have:
            ops.append({"uuid": offline_uuid(n), "name": n, "level": 4, "bypassesPlayerLimit": True})
    ops_path.write_text(json.dumps(ops, indent=2), encoding="utf-8")
    print(f"[config] eula·server.properties·ops.json 작성 (OP: {', '.join(o['name'] for o in ops)})")


def main() -> None:
    args = sys.argv[1:]
    world = None
    if "--world" in args:
        i = args.index("--world")
        world = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
        if world not in WORLDS:
            raise SystemExit(f"--world 는 {' | '.join(WORLDS)} 중 하나")
    config_only = "--config-only" in args  # 다운로드 없이 설정만 (월드 전환용)
    extra = [a for a in args if not a.startswith("-")]  # 예: setup_server.py MyMcName → 내 계정도 OP
    if not config_only:
        ensure_paper()
        ensure_java()
    write_configs(extra, world)
    if world:
        print(f"[world] {world}: level-name={WORLDS[world]['level-name']} (서버를 재시작하면 적용)")
    if shutil.which("java") is None and java_exe() is None:
        raise SystemExit("Java 를 찾지 못함")
    print("[done] start_server.bat 로 서버를 켜세요 (127.0.0.1:25565)")


if __name__ == "__main__":
    main()
