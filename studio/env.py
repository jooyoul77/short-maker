"""간단한 .env 로더 (표준 라이브러리만). 키 원문은 절대 출력하지 않고 mask() 만 쓴다.

  python -m studio.env --import   # shorts-queue 의 최신 google-keys-*.env -> studio/.env (별칭 추가, 마스킹 보고)
  python -m studio.env --check    # 두 키 존재 여부(마스킹)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from studio.core.paths import ROOT

_LOADED = False
ALIASES = {
    "YOUTUBE_API_KEY": ("YOUTUBE_API_KEY", "YOUTUBE_DATA_API_KEY", "YT_API_KEY", "YOUTUBE_KEY", "GOOGLE_YOUTUBE_API_KEY"),
    "GEMINI_API_KEY": ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GENAI_API_KEY", "GEMINI_KEY", "GOOGLE_GENAI_API_KEY"),
}


def _default_path() -> Path:
    p = ROOT / "studio" / ".env"
    return p if p.exists() else ROOT / ".env"


def parse(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        line = line.strip().lstrip("﻿")
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        elif " #" in v:
            v = v.split(" #", 1)[0].strip()
        if k:
            out[k] = v
    return out


def load_env(path=None, override: bool = False) -> dict:
    global _LOADED
    p = Path(path) if path else _default_path()
    data = {}
    if p.exists():
        data = parse(p.read_text(encoding="utf-8-sig", errors="replace"))
        for k, v in data.items():
            if override or k not in os.environ:
                os.environ[k] = v
    if path is None:                       # 기본 읽기일 때만: 로컬 보충 파일의 Gemini 키(예: 둘째 키 GEMINI_API_KEY_2)를 빈 칸에 채운다
        lp = ROOT / ".env.local"           # shortcut: Gemini 키만 보충(다른 비밀·설정은 환경에 올리지 않음), 다른 키가 필요해지면 목록 확장
        if lp.exists():
            for k, v in parse(lp.read_text(encoding="utf-8-sig", errors="replace")).items():
                if k.startswith("GEMINI_API_KEY") and v and k not in os.environ:
                    os.environ[k] = v
    # 별칭 보강 (YOUTUBE_API_KEY / GEMINI_API_KEY)
    for canon, names in ALIASES.items():
        if not os.environ.get(canon):
            for n in names:
                if os.environ.get(n):
                    os.environ[canon] = os.environ[n]
                    break
    _LOADED = True
    return data


def get(name: str, default=None):
    if not _LOADED:
        load_env()
    return os.environ.get(name, default)


def mask(v) -> str:
    if not v:
        return "(없음)"
    v = str(v)
    return v[:4] + "****" + v[-4:] if len(v) > 8 else "****"


def import_keys(queue=None) -> int:
    """shorts-queue\\google-keys-*.env 중 최신 파일을 studio/.env 로 복사하고 별칭을 추가한다."""
    from studio.worker import find_queue
    q = Path(queue) if queue else find_queue()
    if not q:
        print("[오류] shorts-queue 폴더를 찾지 못했습니다.")
        return 2
    files = sorted(Path(q).glob("google-keys-*.env"), key=lambda f: f.stat().st_mtime, reverse=True)
    if not files:
        print(f"[오류] {q} 에 google-keys-*.env 가 없습니다.")
        return 2
    src = files[0]
    raw = src.read_text(encoding="utf-8-sig", errors="replace")
    data = parse(raw)
    add = []
    for canon, names in ALIASES.items():
        if canon not in data:
            for n in names:
                if data.get(n):
                    add.append(f"{canon}={data[n]}")
                    data[canon] = data[n]
                    break
    dst = ROOT / "studio" / ".env"
    body = raw.rstrip("\n") + "\n" + ("\n# 별칭(자동 추가)\n" + "\n".join(add) + "\n" if add else "")
    dst.write_text(body, encoding="utf-8")
    print(f"원본: {src.name}  ->  {dst}")
    print("원본 키 이름:", ", ".join(parse(raw).keys()) or "(없음)")
    for canon in ALIASES:
        print(f"  {canon}: {'있음 ' + mask(data.get(canon)) if data.get(canon) else '없음'}")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--import" in sys.argv:
        raise SystemExit(import_keys())
    load_env()
    for k in ALIASES:
        print(k, bool(get(k)), mask(get(k)))
