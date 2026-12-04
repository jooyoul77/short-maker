"""음성·작곡·애니 모델 받기 헬퍼 (Phase 56) — download_audio_anima.ps1 이 호출한다.

Phase 55 는 curl 로 URL 을 직접 만들어 받았는데, PowerShell 5.1 의 Invoke-RestMethod 가
JSON 배열을 한 덩어리로 넘겨 `type -eq "file"` 필터가 먹지 않았다 → `speech_tokenizer` 같은
폴더 항목까지 URL 로 만들어 404. 이제 HuggingFace 공식 `huggingface_hub` 로 받는다.

  - 저장소(TTS·YuE): `snapshot_download(repo, revision 고정)` → models_audio/<owner>__<name>/
  - Anima 단일 체크포인트: `HfApi().list_repo_files` 로 파일 존재 확인 → `hf_hub_download` →
    ComfyUI models/<folder>/<name> 로 옮기고 sha256 검사
  - Phase 59: Illustrious-XL 단일 체크포인트도 같은 방식 → ComfyUI models/checkpoints/
      (v2 = v2.0 OpenRAIL-M 상업 OK 기본, v01 = early-release v0.1 FAIPL 수익화 비권장)
  - huggingface_hub 가 없으면 `pip install -U huggingface_hub` 자동 실행
  - 토큰 불필요(전부 공개 저장소). 대용량 자동 다운로드 금지 → 사용자가 .bat 으로 직접 고를 때만 받는다.

사용:
  python scripts/hf_audio_anima_fetch.py --keys qwen3_tts cosyvoice2 --anima --comfy-models D:/ComfyUI/models
  python scripts/hf_audio_anima_fetch.py --keys qwen3_tts --dry-run        # 받지 않고 계획만
  python scripts/hf_audio_anima_fetch.py --verify --report docs/audio_anima_dl_fix_report.json
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 저장소 단위 (revision 고정, 2026-12-04 확인)
REPOS = {
    "qwen3_tts": {"repo": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", "rev": "0c0e3051f131929182e2c023b9537f8b1c68adfe", "lic": "Apache-2.0"},
    "cosyvoice2": {"repo": "FunAudioLLM/CosyVoice2-0.5B", "rev": "eec1ae6c79877dbd9379285cf8789c9e0879293d", "lic": "Apache-2.0"},
    "yue_s1_kr": {"repo": "m-a-p/YuE-s1-7B-anneal-jp-kr-cot", "rev": "9dd546b94b2316c0b994176c98c831d74f66a425", "lic": "Apache-2.0"},
    "yue_s2": {"repo": "m-a-p/YuE-s2-1B-general", "rev": "9dfa90b7013f6b5e7eb5eb2991620dca33058a0e", "lic": "Apache-2.0"},
    "yue_codec": {"repo": "m-a-p/xcodec_mini_infer", "rev": "fe781a67815ab47b4a3a5fce1e8d0a692da7e4e5", "lic": "Apache-2.0"},
    "yue2_3b": {"repo": "m-a-p/YuE2-3B", "rev": "8f24312f187763b9854adeec87e437e2b03bbff1", "lic": "CC-BY-NC-4.0"},
    "yue2_vae": {"repo": "m-a-p/YuE2-Vae", "rev": "152733a19ad43aa67e367f9b5503ef8075bb5126", "lic": "CC-BY-NC-4.0"},
}
IGNORE = ["*__pycache__*", "*.pyc"]

# Anima 는 47GB 저장소 전체가 아니라 ComfyUI 용 파일 3개만
ANIMA_REPO = "circlestone-labs/Anima"
ANIMA_REV = "1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101"
ANIMA_FILES = [
    # (ComfyUI 폴더, 저장 이름, 저장소 경로, 바이트, sha256)
    ("diffusion_models", "anima-turbo-v1.2.safetensors", "split_files/diffusion_models/anima-turbo-v1.2.safetensors",
     4182230656, "61399914175858db09b03f329a93193277a8e682077695b5ee006c12fb22be21"),
    ("text_encoders", "qwen_3_06b_base.safetensors", "split_files/text_encoders/qwen_3_06b_base.safetensors",
     1192135096, "cd2a512003e2f9f3cd3c32a9c3573f820bb28c940f73c57b1ddaa983d9223eba"),
    ("vae", "qwen_image_vae.safetensors", "split_files/vae/qwen_image_vae.safetensors",
     253806246, "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f"),
]

# Illustrious-XL (Phase 59, 2026-12-05 HfApi 확인) — SDXL 단일 체크포인트(VAE 포함) 1개만
ILLUSTRIOUS = {
    "v2": {"repo": "OnomaAIResearch/Illustrious-XL-v2.0", "rev": "69459c1fe6f46db41ab31e6114f05acc0e06bcaa",
           "lic": "CreativeML-OpenRAIL-M (그림 상업 OK)",
           "files": [("checkpoints", "Illustrious-XL-v2.0.safetensors", "Illustrious-XL-v2.0.safetensors",
                      6938040674, "c2a1a3eaa13d4c107dc7e00c3fe830cab427aa026362740ea094745b3422a331")]},
    "v01": {"repo": "OnomaAIResearch/Illustrious-xl-early-release-v0", "rev": "dca0dac303e6dc4b0c31d8001bc685b89b5d0204",
            "lic": "FAIPL-1.0-SD (수익화 비권장)",
            "files": [("checkpoints", "Illustrious-XL-v0.1.safetensors", "Illustrious-XL-v0.1.safetensors",
                       6938040760, "3e15ba00387db678ab4a099f75771c4f5ac67fda9e7100a01d263eaf30145aa9")]},
}


def say(msg: str) -> None:
    print(msg, flush=True)


def ensure_hf():
    """huggingface_hub 가 없으면 자동 설치 후 import."""
    try:
        return importlib.import_module("huggingface_hub")
    except ImportError:
        say("  [설치] huggingface_hub 가 없어 설치합니다 (pip install -U huggingface_hub)")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-U", "huggingface_hub"])
        importlib.invalidate_caches()
        return importlib.import_module("huggingface_hub")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def repo_dir(model_dir: Path, repo: str) -> Path:
    return model_dir / repo.replace("/", "__")


def list_repo(api, r: dict) -> list[dict]:
    """고정 revision 의 파일(폴더 제외) 목록 + 크기 + LFS sha256."""
    out = []
    for it in api.list_repo_tree(r["repo"], revision=r["rev"], recursive=True, expand=False):
        if type(it).__name__ != "RepoFile":  # RepoFolder(speech_tokenizer 등)는 받을 대상이 아님
            continue
        if "__pycache__" in it.path or it.path.endswith(".pyc"):
            continue
        lfs = getattr(it, "lfs", None)
        out.append({"path": it.path, "size": int(it.size or 0),
                     "sha256": getattr(lfs, "sha256", "") if lfs else ""})
    return out


def fetch_repo(hf, key: str, model_dir: Path, dry_run: bool) -> tuple[bool, int]:
    r = REPOS[key]
    dst = repo_dir(model_dir, r["repo"])
    say(f"\n-- {r['repo']}  ({r['lic']}, rev {r['rev'][:8]})")
    api = hf.HfApi()
    try:
        files = list_repo(api, r)
    except Exception as e:  # noqa: BLE001
        say(f"  [실패] 파일 목록을 못 받았습니다: {e}")
        return False, 0
    todo = [f for f in files if not ((dst / f["path"]).is_file() and (dst / f["path"]).stat().st_size == f["size"])]
    need = sum(f["size"] for f in todo)
    for f in files:
        if f["size"] > 5e7:
            have = f not in todo
            say(f"  [{'있음' if have else '받을것'}] {f['path']}  {f['size'] / 1e9:.2f} GB")
    if dry_run:
        say(f"  [시험] 파일 {len(files)}개 중 {len(todo)}개, {need / 1e9:.2f} GB 받을 예정")
        return True, need
    if not todo:
        say("  [있음] 전부 받아져 있습니다.")
        return True, 0
    try:
        hf.snapshot_download(repo_id=r["repo"], revision=r["rev"], local_dir=str(dst),
                             ignore_patterns=IGNORE, max_workers=4)
    except Exception as e:  # noqa: BLE001
        say(f"  [실패] {e}\n         네트워크 확인 후 다시 실행하면 이어받습니다.")
        return False, need
    # 크기 + LFS sha256 검사 (새로 받은 큰 파일만)
    for f in todo:
        p = dst / f["path"]
        if not p.is_file() or p.stat().st_size != f["size"]:
            say(f"  [실패] 크기 불일치: {f['path']} - 지우고 다시 실행하세요.")
            return False, need
        if f["sha256"] and f["size"] > 5e7:
            if f["size"] > 1e9:
                say(f"  [검사] sha256 확인 중... {f['path']}")
            if sha256_of(p) != f["sha256"]:
                say(f"  [실패] sha256 불일치: {f['path']} - 지우고 다시 받으세요.")
                return False, need
    say(f"  [완료] {r['repo']}")
    return True, need


def fetch_anima(hf, comfy_models: Path, dry_run: bool) -> tuple[bool, int]:
    return fetch_files(hf, ANIMA_REPO, ANIMA_REV, ANIMA_FILES, "Turbo v1.2", comfy_models, dry_run)


def fetch_illustrious(hf, ver: str, comfy_models: Path, dry_run: bool) -> tuple[bool, int]:
    r = ILLUSTRIOUS[ver]
    return fetch_files(hf, r["repo"], r["rev"], r["files"], r["lic"], comfy_models, dry_run)


def fetch_files(hf, repo: str, rev: str, file_list: list, label: str, comfy_models: Path,
                dry_run: bool) -> tuple[bool, int]:
    """공개 저장소의 단일 파일들 → ComfyUI models/<folder>/<name> (크기·sha256 검사, Anima·Illustrious 공용)."""
    say(f"\n-- {repo} ({label}) -> {comfy_models}")
    api = hf.HfApi()
    stage_dir = comfy_models / ".hf_dl"
    try:
        exists = set(api.list_repo_files(repo, revision=rev))
    except Exception as e:  # noqa: BLE001
        say(f"  [실패] 파일 목록을 못 받았습니다: {e}")
        return False, 0
    need = 0
    for folder, name, path, size, sha in file_list:
        if path not in exists:
            say(f"  [실패] 저장소에 파일이 없습니다: {path}")
            return False, need
        dst = comfy_models / folder / name
        if dst.is_file() and dst.stat().st_size == size:
            say(f"  [있음]   {folder}/{name}")
            continue
        need += size
        if dry_run:
            say(f"  [받을것] {folder}/{name}  {size / 1e9:.2f} GB")
            continue
        say(f"  [받는 중] {folder}/{name}  {size / 1e9:.2f} GB")
        try:
            got = Path(hf.hf_hub_download(repo, path, revision=rev, local_dir=str(stage_dir)))
        except Exception as e:  # noqa: BLE001
            say(f"  [실패] {e}\n         네트워크 확인 후 다시 실행하면 이어받습니다.")
            return False, need
        if got.stat().st_size != size:
            say(f"  [실패] 크기 불일치 - {got} 지우고 다시 실행하세요.")
            return False, need
        if size > 1e9:
            say("  [검사] sha256 확인 중...")
        if sha256_of(got) != sha:
            say(f"  [실패] sha256 불일치 - {got} 지우고 다시 받으세요.")
            return False, need
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(got), str(dst))
        say(f"  [완료]   {folder}/{name}")
    if not dry_run:
        shutil.rmtree(stage_dir, ignore_errors=True)
    return True, need


def verify(hf) -> dict:
    """받지 않고 모든 저장소·revision·Anima 파일 경로가 실제로 존재하는지 1회 확인."""
    api = hf.HfApi()
    rows = []
    for key, r in REPOS.items():
        row = {"key": key, "repo": r["repo"], "revision": r["rev"], "license": r["lic"]}
        try:
            info = api.repo_info(r["repo"], revision=r["rev"])
            files = list_repo(api, r)
            folders = sorted({f["path"].rsplit("/", 1)[0] for f in files if "/" in f["path"]})
            row.update(ok=True, sha=info.sha, files=len(files),
                       total_gb=round(sum(f["size"] for f in files) / 1e9, 2), subfolders=folders)
        except Exception as e:  # noqa: BLE001
            row.update(ok=False, error=f"{type(e).__name__}: {e}")
        rows.append(row)
        say(f"  {'OK ' if row['ok'] else 'NG '} {r['repo']}  {row.get('files', '-')} files  {row.get('total_gb', '-')} GB")
    anima = {"repo": ANIMA_REPO, "revision": ANIMA_REV, "files": []}
    try:
        api.repo_info(ANIMA_REPO, revision=ANIMA_REV)
        exists = set(api.list_repo_files(ANIMA_REPO, revision=ANIMA_REV))
        anima["ok"] = True
    except Exception as e:  # noqa: BLE001
        exists, anima["ok"], anima["error"] = set(), False, f"{type(e).__name__}: {e}"
    for folder, name, path, size, sha in ANIMA_FILES:
        found = path in exists
        anima["files"].append({"path": path, "comfy_dst": f"{folder}/{name}", "exists": found, "bytes": size, "sha256": sha})
        anima["ok"] = anima["ok"] and found
        say(f"  {'OK ' if found else 'NG '} {ANIMA_REPO}/{path}")
    illu = []
    for ver, r in ILLUSTRIOUS.items():
        row = {"key": ver, "repo": r["repo"], "revision": r["rev"], "license": r["lic"], "files": []}
        try:
            api.repo_info(r["repo"], revision=r["rev"])
            exists = set(api.list_repo_files(r["repo"], revision=r["rev"]))
            row["ok"] = True
        except Exception as e:  # noqa: BLE001
            exists, row["ok"], row["error"] = set(), False, f"{type(e).__name__}: {e}"
        for folder, name, path, size, sha in r["files"]:
            found = path in exists
            row["files"].append({"path": path, "comfy_dst": f"{folder}/{name}", "exists": found, "bytes": size, "sha256": sha})
            row["ok"] = row["ok"] and found
            say(f"  {'OK ' if found else 'NG '} {r['repo']}/{path}")
        illu.append(row)
    return {
        "phase": 56,
        "order": "작업 지시서 #49",
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "huggingface_hub": hf.__version__,
        "cause": ("Phase 55 PS 스크립트: PowerShell 5.1 Invoke-RestMethod 가 JSON 배열을 한 객체로 파이프에 넘겨 "
                  "Where-Object type -eq 'file' 필터가 무력화 → 폴더 항목(speech_tokenizer 등)까지 curl 로 요청해 404"),
        "fix": "저장소는 huggingface_hub.snapshot_download(revision 고정), Anima 는 list_repo_files 확인 후 hf_hub_download + sha256",
        "repos": rows,
        "anima": anima,
        "illustrious": illu,
        "all_ok": all(r["ok"] for r in rows) and anima["ok"] and all(r["ok"] for r in illu),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keys", nargs="*", default=[], choices=list(REPOS))
    ap.add_argument("--anima", action="store_true")
    ap.add_argument("--illustrious", nargs="*", default=[], choices=list(ILLUSTRIOUS),
                    help="Illustrious-XL 체크포인트 (v2=상업 OK 기본, v01=수익화 비권장)")
    ap.add_argument("--model-dir", default=str(ROOT / "models_audio"))
    ap.add_argument("--comfy-models", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true", help="받지 않고 저장소·파일 존재만 확인")
    ap.add_argument("--report", default="")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    hf = ensure_hf()

    if a.verify:
        rep = verify(hf)
        if a.report:
            Path(a.report).parent.mkdir(parents=True, exist_ok=True)
            Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
            say(f"\n보고서: {a.report}")
        return 0 if rep["all_ok"] else 1

    model_dir = Path(a.model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    for key in a.keys:
        ok, need = fetch_repo(hf, key, model_dir, a.dry_run)
        total += need
        if not ok:
            return 1
    if a.anima:
        if not a.comfy_models:
            say("[건너뜀] ComfyUI 폴더를 못 찾아 Anima 는 받지 않았습니다 (-ComfyDir 지정).")
        else:
            ok, need = fetch_anima(hf, Path(a.comfy_models), a.dry_run)
            total += need
            if not ok:
                return 1
    for ver in a.illustrious:
        if not a.comfy_models:
            say("[건너뜀] ComfyUI 폴더를 못 찾아 Illustrious-XL 은 받지 않았습니다 (-ComfyDir 지정).")
            break
        ok, need = fetch_illustrious(hf, ver, Path(a.comfy_models), a.dry_run)
        total += need
        if not ok:
            return 1
    if a.dry_run:
        say(f"\n[시험] 받을 총량 {total / 1e9:.2f} GB (이미 받은 파일 제외)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
