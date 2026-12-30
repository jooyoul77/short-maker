"""구글 드라이브 무인 감시 워커.   python -m studio.worker [--queue 경로] [--once] [--interval 30]

shorts-queue\\
  orders\\      <- 새 주문 JSON 을 넣는다 (이 폴더만 감시)
  processing\\  작업 중인 주문 (끝나면 비워짐)
  rendered\\    완성물: <이름>_final.mp4, <이름>_cover.png, <이름>_report.json (+ 주문 JSON 사본)
  failed\\      실패: <이름>.json (주문 원본) + <이름>_error.log
  published\\   (워커는 건드리지 않음)

주문 JSON (kit 만 필수):
  {
    "kit": "airfryer",                      # 영문 소문자·숫자·-·_
    "title": "상품명",                      # 새 킷일 때 필수 (script.json 의 product)
    "narration": "대본 전체",               # 새 킷일 때. 없고 template 만 있으면 7단계 템플릿 초안
    "template": "product_short",            # 선택: 7단계 템플릿
    "product_en": "air fryer",              # 선택: 프롬프트용 영어 상품명
    "scenes": 7,
    "image": "auto|all|none",               # FLUX 이미지 단계. 기본: 새 킷=all, 기존 킷=none
    "gpu": true,                            # false 면 image/clip/RIFE 건너뜀
    "rife": true,                           # RIFE 보간 (기본 true)
    "fps": 30,                              # 최종 출력 30 또는 60 (기본 30)
    "preset_subtitle": "big_bold", "preset_bgm": "calm", "preset_export": "smooth_30fps",
    "output_name": "mop_v3",                # 결과 파일 접두어 (기본 kit)
    "also_30fps": false,                    # fps=60 일 때 30fps 사본도 만든다
    "v4": true,                             # v4 풀옵션: RIFE + 컷 템포(3.5s) + 첫 2초 훅 타이틀 + 전환 효과음(-14dB)
    "cover_title": "9,300원 물걸레 종결템",  # 커버 문구(1~2줄). 생략하면 title
    "hook_text": "9,300원!",                # (v4) 훅 타이틀 문구. 생략하면 상품명
    "force_init": false,
    "genre": "product_fast|product_hq|story_scenic",  # (Phase 17) presets/genre_*.json 기본값 (직접 적은 키가 우선)
    "image_gate": true,                     # (Phase 18) FLUX 이미지 자동 검수(OCR 글자·어두움·블러) + 불합격 컷 seed 재생성. false 면 끔
    "force_chain": false,                   # 제품 쇼츠(product_short)에서 chain_last_frame 을 정말 켜고 싶을 때 (product_hq 는 불가)
    # (Phase 23) 아래는 전부 선택. 생략하면 프리셋(viral_30fps 등) 기본값 = 앞 2.4초 컷 + 절제 효과음 + 모션 오버레이 + Gemini TTS
    "overlay": true,                        # 모션 오버레이(훅·숫자 배지·CTA). false 면 끔, dict 면 부분 덮어쓰기
    "badges": [{"text": "5,500원", "at": 7.2}],  # 수동 숫자 배지 (생략하면 자막에서 가격/숫자 자동 추출, 최대 2개)
    "cta_text": "설명란 · 고정댓글 확인 👇",
    "clip_max_sec": 2.4,                    # I2V 클립 앞부분만 사용 (훅 컷은 hook_clip_max_sec 2.0)
    "tts_engine": "gemini",                 # gemini | edge (gemini 실패·한도 초과 시 영상 전체 edge-tts 자동 폴백)
    "sfx": true,                            # false 면 효과음 끔
    "sfx_profile": "chop",                  # (Phase 37) 실사용 효과음 spray|wipe|boil|chop|none — 훅·시연 컷에 자동 믹싱
    "title_candidates": ["제목1", "제목2", "제목3"],  # title 이 없을 때 숫자·혜택 점수로 1개 자동 선택
    # (Phase 24) 기계 작동·조리 변화·세척 결과 씬은 I2V 대신 비포->애프터 빠른 컷(0.7~0.9초 교차 + snap 효과음)
    "before_after": [{"match": "3초 만에 다져져요", "before": "(영문, 생략 가능)", "after": "(영문, 생략 가능)"},
                     {"scene": "s05", "action_type": "mechanical"}],
    # (Phase 66) 실제 쿠팡 상품 사진 모드: AI 제품 생성·I2V 대신 실제 사진 9:16 맞춤 + Ken Burns + 쿠팡 리듬 컷
    "real_photo_mode": true,
    "reference_images": ["kits/airfryer/photos/1.jpg", "https://...jpg", {"path": "2.jpg", "scenes": ["s03"]}],
    "real_photo_fit": "blur"                # blur(흐린 배경, 기본) | white
  }
  reference_images 상대 경로는 shorts-queue\\, shorts-queue\\orders\\, shorts-queue\\reference\\, 저장소, kits\\<kit>\\ 순으로 찾는다.
  가드: product_short/제품 장르 + chain_last_frame=true → 경고 후 자동 false. 대본에 '링크' → '고정댓글' 안내 경고.
파이프라인: [init] → [image] → clip(정지컷 I2V) → interp(RIFE) → tts → align → build → render(+cover)
클로드 브리지(--bridge, 기본 꺼짐): shorts-queue\\ 바로 아래에 새 claude_task_*.txt 가 생기면
  (1) git 스냅샷 커밋(kits/ 제외, push 안 함) (2) `claude -p` 로 내용 실행 (3) done\\ 로 이동 + 결과 로그 저장.
  워커를 켠 시점에 이미 있던 task 파일은 '이미 처리된 것'으로 보고 실행하지 않는다.
이중화(failover, Phase 16): 드라이브와 별개로 GitHub 저장소의 queue/orders/ 도 감시한다 (기본 켜짐, 5분마다 git fetch/pull).
  새 *.json 주문서 / *.txt 지시서(--bridge 일 때만)가 올라오면 드라이브 주문과 똑같이 실행한다. 결과는 output/worker/gitq/rendered\\ 에
  저장하고 드라이브가 살아 있으면 그쪽 rendered\\ 에도 복사한다. 드라이브를 못 찾아도 워커가 죽지 않는다. 처음 켤 때 이미 있던 파일은
  '처리됨'으로 기록(재실행 방지). 끄기: --no-git-queue, 실행 없이 확인: --git-dry-run.
단일 큐(#190, 기본 --git-store): 저장소 queue/ 상태 머신(studio/queue/, 10분 lease·3회 실패 dead_letter)이 유일한 원본이고
  드라이브 orders/·claude_task_*.txt 는 읽기 전용으로 가져오기만 한다. 위의 이중화·직접 감시 설명은 --no-git-store 일 때의 동작이다.
직행(direct_run, #149): 큐 루트 또는 orders/ 의 direct_run_*.json(스키마 direct_run_v1, studio/direct_run.py)은 --bridge 와 무관하게
  클로드 없이 파이썬만으로 실행한다(job = product_short | issue_short). 파일은 먼저 done/ 으로 옮기고(중복 실행 차단),
  결과는 rendered/{name}_* 로 복사한다. 로그: done/{시각}_{파일}_result.log(성공·실패 모두), 실패는 failed/{파일}_error.log.
  GPU 작업이 겹치지 않게 claude task 와 같은 HEAVY_LOCK 아래에서 돈다. 클로드 CLI 는 claude_task_*.txt(process_task)에만 쓴다.
GPU 단계는 한 번에 하나만(워커가 순차 실행). ComfyUI 가 꺼져 있으면 자동으로 켠다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

from studio import direct_lane, gitlock, orch_bridge
from studio.core.paths import ROOT, KitPaths, check_kit_name
from studio.progress import NULL as NULL_PROGRESS, Progress

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # 윈도우: 자식 프로세스가 콘솔 창을 띄우지 않게 한다
COMFY_URL = "http://127.0.0.1:8188"
COMFY_BAT = ROOT / "5_start_comfyui.bat"
DEFAULT_POLL = 30
LOG_DIR = ROOT / "output" / "worker"
# ---- 작업 #334: 클로드 한도 소진 시 백업 코딩 워커 (경로는 호출 시점에 LOG_DIR 기준으로 만든다)
CLAUDE_LIMIT_STATE_NAME = "claude_limit.json"
CLAUDE_FALLBACK_USAGE_NAME = "fallback_usage.jsonl"
CLAUDE_LIMIT_COOLDOWN_MIN = int(os.environ.get("CLAUDE_LIMIT_COOLDOWN_MIN") or 30)   # 리셋 시각을 못 읽었을 때
CLAUDE_LIMIT_MAX_MIN = int(os.environ.get("CLAUDE_LIMIT_MAX_MIN") or 180)            # 리셋이 멀어도 클로드를 이만큼만 건너뛴다
LIMIT_PATTERNS = tuple(re.compile(p, re.I) for p in (
    r"you'?ve hit your .{0,30}limit", r"\b(5-hour|session|weekly|opus|sonnet) limit reached",
    r"usage limit reached", r"claude ai usage limit", r"rate_limit_error",
    r"quota exceeded", r"out of extra usage", r"\b429\b"))
# GPU 렌더·코드 수정은 모든 실행 경로에서 한 번에 하나만. 재진입 불가이므로 process*() 안에서는 잡지 않는다.
HEAVY_LOCK = threading.Lock()
CAND_NAMES = ("shorts-queue",)
CAND_PARENTS = ("내 드라이브", "My Drive", "MyDrive")


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str, fh=None) -> None:
    line = f"[{now()}] {msg}"
    print(line, flush=True)
    if fh:
        fh.write(line + "\n"); fh.flush()


# --------------------------------------------------------------------- 큐 폴더 탐색
def find_queue(explicit: str | None = None) -> Path | None:
    cands: list[Path] = []
    if explicit:
        cands.append(Path(explicit))
    if os.environ.get("SHORTS_QUEUE"):
        cands.append(Path(os.environ["SHORTS_QUEUE"]))
    drives = [Path(f"{c}:/") for c in string.ascii_uppercase if Path(f"{c}:/").exists()] if os.name == "nt" else [Path("/")]
    for d in sorted(drives, key=lambda x: (str(x)[0] != "G", str(x))):   # G: 우선
        for par in CAND_PARENTS:
            for n in CAND_NAMES:
                cands.append(d / par / n)
    home = Path.home()
    for par in ("Google Drive", "Google Drive/My Drive", "내 드라이브"):
        for n in CAND_NAMES:
            cands.append(home / par / n)
    for c in cands:
        try:
            if (c / "orders").is_dir():
                return c
        except OSError:
            continue
    for c in cands:   # orders 가 아직 없어도 shorts-queue 폴더면 채택해서 만든다
        try:
            if c.is_dir():
                return c
        except OSError:
            continue
    return None


def ensure_dirs(q: Path) -> None:
    for n in ("orders", "processing", "rendered", "failed"):
        (q / n).mkdir(exist_ok=True)


# --------------------------------------------------------------------- ComfyUI
def comfy_up() -> bool:
    try:
        urllib.request.urlopen(COMFY_URL + "/system_stats", timeout=4).read()
        return True
    except Exception:
        return False


ATTN_FLAGS = ("--use-split-cross-attention", "--use-quad-cross-attention", "--use-pytorch-cross-attention",
              "--use-sage-attention", "--use-flash-attention", "--use-ck-attention")
CK_FLAG = "--use-ck-attention"
COMFY_FLAGS_CACHE = LOG_DIR / "comfy_flags.json"


def comfy_portable_dir(bat: Path | None = None) -> Path | None:
    """5_start_comfyui.bat 의 `cd /d <폴더>` 에서 ComfyUI portable 폴더를 찾는다."""
    bat = bat or COMFY_BAT
    try:
        for line in bat.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*cd\s+/d\s+\"?([^\"]+?)\"?\s*$", line, re.I)
            if m and m.group(1).strip() not in ("%~dp0",):
                d = Path(m.group(1).strip())
                return d if d.is_dir() else None
    except OSError:
        pass
    return None


def comfy_main_line(portable: Path) -> str | None:
    """run_nvidia_gpu.bat 의 main.py 실행 줄 (예: .\\python_embeded\\python.exe -s ComfyUI\\main.py --windows-standalone-build)."""
    try:
        for line in (portable / "run_nvidia_gpu.bat").read_text(encoding="utf-8", errors="replace").splitlines():
            if "main.py" in line and not line.strip().lower().startswith(("rem", "::")):
                return line.strip()
    except OSError:
        pass
    return None


def comfy_supports_flag(flag: str, portable: Path | None = None, python: str | None = None, timeout: int = 120) -> bool:
    """ComfyUI main.py --help 에 flag 가 있는지 확인 (결과는 main.py 수정시각 기준으로 캐시). --help 가 실패하면 cli_args.py 를 직접 훑는다."""
    portable = portable or comfy_portable_dir()
    if not portable:
        return False
    main = portable / "ComfyUI" / "main.py"
    if not main.exists():
        return False
    stamp = f"{main.stat().st_mtime_ns}"
    cache: dict = {}
    try:
        cache = json.loads(COMFY_FLAGS_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    if cache.get("stamp") == stamp and flag in cache.get("flags", {}):
        return bool(cache["flags"][flag])
    py = python or str(portable / "python_embeded" / "python.exe")
    ok = None
    try:
        r = subprocess.run([py, "-s", str(main), "--help"], cwd=str(portable), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, creationflags=NOWIN)
        out = r.stdout + r.stderr
        if r.returncode == 0 and "usage" in out.lower():
            ok = flag in out
    except (OSError, subprocess.TimeoutExpired):
        pass
    if ok is None:   # --help 를 못 돌렸으면 소스에서 확인
        try:
            ok = flag in (portable / "ComfyUI" / "comfy" / "cli_args.py").read_text(encoding="utf-8", errors="replace")
        except OSError:
            ok = False
    if cache.get("stamp") != stamp:
        cache = {"stamp": stamp, "flags": {}}
    cache.setdefault("flags", {})[flag] = bool(ok)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        COMFY_FLAGS_CACHE.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass
    return bool(ok)


def ck_attention_bad() -> bool:
    try:
        return bool(json.loads(COMFY_FLAGS_CACHE.read_text(encoding="utf-8")).get("ck_bad"))
    except (OSError, json.JSONDecodeError):
        return False


def mark_ck_bad() -> None:
    try:
        c = json.loads(COMFY_FLAGS_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        c = {}
    c["ck_bad"] = True
    try:
        COMFY_FLAGS_CACHE.write_text(json.dumps(c), encoding="utf-8")
    except OSError:
        pass


def build_comfy_cmd(portable: Path | None, supports_ck: bool, enabled: bool = True) -> tuple[str | None, bool]:
    """(cmd 한 줄 | None, ck 적용 여부). None 이면 기존 5_start_comfyui.bat 을 그대로 쓴다.
    run_nvidia_gpu.bat 에 이미 다른 attention 플래그가 있으면(서로 배타적) 건드리지 않는다."""
    if not (portable and supports_ck and enabled):
        return None, False
    line = comfy_main_line(portable)
    if not line or any(f in line for f in ATTN_FLAGS) or "--cpu" in line:
        return None, False
    return f'cd /d "{portable}" && {line} {CK_FLAG}', True


def _comfy_idle_check(fh=None) -> None:
    """COMFY_ONDEMAND=1 일 때만: 유휴 시간이 지났으면 ComfyUI 종료(RAM/VRAM 회수). 절대 raise 안 함."""
    try:
        from studio import comfy_ondemand
        if comfy_ondemand.idle_shutdown() == "stopped":
            log(f"ComfyUI 유휴 {comfy_ondemand.idle_limit_min():g}분 초과 -> 종료(다음 요청 때 자동 기동)", fh)
    except Exception as e:
        log(f"[comfy-idle] 무시: {e}", fh)


RESTART_FLAG = LOG_DIR / "restart.flag"
RESTART_EXIT = 2     # worker_loop.bat 은 종료코드 3 이상이면 루프를 끝내므로, 재시작용은 2 (루프가 15초 뒤 새 코드로 다시 켬)


def kill_comfy(fh=None) -> bool:
    """8188 포트에서 듣고 있는 ComfyUI 프로세스 트리를 종료한다 (다음 주문 때 ensure_comfy 가 새 옵션으로 다시 켠다)."""
    ps = ("$c = Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1; "
          "if ($c) { taskkill /PID $c.OwningProcess /T /F | Out-Null; 'killed ' + $c.OwningProcess } else { 'none' }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30, creationflags=NOWIN)
        log(f"ComfyUI 종료: {(r.stdout or '').strip() or r.stderr.strip()[:100]}", fh)
        return "killed" in (r.stdout or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"ComfyUI 종료 실패: {e}", fh)
        return False


def check_restart(fh=None, flag: Path | None = None) -> bool:
    """output/worker/restart.flag 가 있으면 지우고 True (워커가 종료코드 2 로 끝나면 worker_loop 가 새 코드로 다시 띄운다).
    파일 내용에 'comfy' 가 있으면 ComfyUI 도 같이 끈다. 주문 처리 사이(유휴)에서만 호출한다 = 처리 중인 주문은 끊지 않는다."""
    flag = flag or RESTART_FLAG
    if not flag.exists():
        return False
    try:
        txt = flag.read_text(encoding="utf-8", errors="replace")
        flag.unlink()
    except OSError:
        return False
    log("재시작 요청(restart.flag) 감지 - 새 코드로 다시 시작합니다.", fh)
    if "comfy" in txt.lower():
        kill_comfy(fh)
    return True


def comfy_free(timeout: float = 10.0) -> bool:
    """ComfyUI /free: 모델 언로드 + VRAM 정리 (모델 전환 단계 사이에 호출). 꺼져 있으면 조용히 False."""
    try:
        req = urllib.request.Request(COMFY_URL + "/free", method="POST",
                                     data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=timeout).read()
        _comfy_touch()
        return True
    except Exception:
        return False


def _spawn_comfy(cmdline: str | None, cf):
    args = ["cmd", "/c", cmdline] if cmdline else ["cmd", "/c", str(COMFY_BAT)]
    return subprocess.Popen(args, cwd=str(ROOT), creationflags=NOWIN, stdin=subprocess.DEVNULL, stdout=cf, stderr=subprocess.STDOUT)


def _wait_comfy(proc, wait: int) -> bool:
    t0 = time.time()
    while time.time() - t0 < wait:
        time.sleep(5)
        if comfy_up():
            return True
        if proc.poll() is not None:     # 켜지기 전에 프로세스가 끝났다 = 실행 실패
            return False
    return False


def _comfy_touch() -> None:
    try:
        from studio import comfy_ondemand
        comfy_ondemand.touch()
    except Exception:
        pass


def ensure_comfy(fh, wait: int = 420) -> None:
    _comfy_touch()
    if comfy_up():
        return
    if not COMFY_BAT.exists():
        raise RuntimeError(f"ComfyUI 가 꺼져 있고 {COMFY_BAT.name} 도 없습니다.")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    cf = open(LOG_DIR / "comfyui.log", "ab")           # 창이 없으니 ComfyUI 출력은 파일로 남긴다
    cmdline, ck = None, False
    if os.environ.get("SHORTS_CK_ATTENTION", "1").strip().lower() not in ("0", "false", "off", "no") and not ck_attention_bad():
        try:
            portable = comfy_portable_dir()
            sup = comfy_supports_flag(CK_FLAG, portable)
            cmdline, ck = build_comfy_cmd(portable, sup)
            log(f"ComfyUI {CK_FLAG} 지원: {'예' if sup else '아니오'}" + (" -> 자동 적용" if ck else " (적용 안 함)"), fh)
        except Exception as e:
            log(f"ComfyUI 플래그 확인 실패(기본 실행): {e}", fh)
    log("ComfyUI 가 꺼져 있어 자동으로 켭니다" + (f" ({CK_FLAG})" if ck else " (5_start_comfyui.bat)"), fh)
    proc = _spawn_comfy(cmdline, cf)
    if _wait_comfy(proc, wait if not ck else min(wait, 240)):
        log("ComfyUI 준비됨", fh)
        _comfy_touch()
        return
    if ck:   # ck-attention 으로 안 떴으면 플래그 없이 다시 (이후엔 계속 플래그 없이)
        log(f"[경고] {CK_FLAG} 로 ComfyUI 가 켜지지 않아 플래그 없이 다시 켭니다 (이후 자동 적용 안 함)", fh)
        mark_ck_bad()
        try:
            proc.kill()
        except OSError:
            pass
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=NOWIN)
        proc = _spawn_comfy(None, cf)
        if _wait_comfy(proc, wait):
            log("ComfyUI 준비됨(플래그 없이)", fh)
            return
    raise RuntimeError(f"ComfyUI 가 {wait}s 안에 켜지지 않았습니다.")


# --------------------------------------------------------------------- 주문
def validate_order(o: dict) -> dict:
    if not isinstance(o, dict):
        raise ValueError("주문 JSON 은 객체여야 합니다.")
    o = dict(o)
    o["kit"] = check_kit_name(str(o.get("kit", "")))
    from studio import guards
    try:   # Phase 17: 장르 프리셋 기본값(직접 적은 키 우선) + 제품 chain 가드 + '링크' 경고 — 아래 기본값 채우기보다 먼저
        o = guards.apply_order_guards(o)
    except guards.GenreError as e:
        raise ValueError(str(e))
    o.setdefault("scenes", 7)
    o["fps"] = int(o.get("fps", 30))
    if o["fps"] not in (30, 60):
        raise ValueError("fps 는 30 또는 60 입니다.")
    o.setdefault("gpu", True)
    o.setdefault("rife", True)
    o["rife"] = bool(o["rife"])
    o["v4"] = bool(o.get("v4", False))
    o.setdefault("upscale", False)
    o.setdefault("chain_last_frame", False)
    o.setdefault("upscale_engine", None)
    name = str(o.get("output_name") or o["kit"])
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("output_name 은 영문·숫자·-·_ 만 쓸 수 있습니다.")
    o["output_name"] = name
    return o


def apply_order_export(pj: dict, o: dict) -> list[str]:
    """주문서 키 -> project.export (Phase 23). 바뀐 항목 이름 목록을 돌려준다.

    hook_text      : 훅 타이틀 문구 (ASS 훅 + 모션 오버레이 훅 공용)
    overlay        : true/false 또는 {"badges": [...], "cta_text": "...", "engine": "ass"} 처럼 부분 덮어쓰기
    badges         : [{"text": "5,500원", "at": 7.2}] 수동 숫자 배지 (생략하면 자막에서 자동)
    cta_text       : CTA 배지 문구 (기본 "설명란 · 고정댓글 확인 👇")
    clip_max_sec   : I2V 클립 앞부분만 쓰는 길이 (기본 2.4, 훅은 hook_clip_max_sec 2.0). 0/false 면 끔
    tts_engine     : "gemini" | "edge"
    sfx            : false 면 효과음 끔, dict 면 부분 덮어쓰기
    """
    ex = pj.setdefault("export", {})
    ch: list[str] = []
    if o.get("hook_text"):
        ex.setdefault("hook", {})["text"] = str(o["hook_text"])
        ch.append("hook_text")
    ov = o.get("overlay")
    if isinstance(ov, bool):
        ex.setdefault("overlay", {})["enabled"] = ov
        ch.append("overlay")
    elif isinstance(ov, dict):
        ex["overlay"] = {**(ex.get("overlay") or {}), **ov}
        ch.append("overlay")
    if isinstance(o.get("badges"), list):
        ex.setdefault("overlay", {})["badges"] = o["badges"]
        ch.append("badges")
    if o.get("cta_text"):
        ex.setdefault("overlay", {})["cta_text"] = str(o["cta_text"])
        ch.append("cta_text")
    if "clip_max_sec" in o:
        v = o["clip_max_sec"]
        ex.setdefault("tempo", {})["clip_max_sec"] = float(v) if v else None
        if v:
            ex["tempo"]["enabled"] = True
        ch.append("clip_max_sec")
    if "hook_clip_max_sec" in o:
        ex.setdefault("tempo", {})["hook_clip_max_sec"] = float(o["hook_clip_max_sec"]) if o["hook_clip_max_sec"] else None
        ch.append("hook_clip_max_sec")
    if o.get("tts_engine") in ("gemini", "edge"):
        ex.setdefault("narration", {})["engine"] = o["tts_engine"]
        ch.append("tts_engine")
    if o.get("sfx") is True:
        ex.setdefault("sfx", {})["enabled"] = True
        ch.append("sfx")
    elif o.get("sfx") is False:
        ex.setdefault("sfx", {})["enabled"] = False
        ch.append("sfx")
    elif isinstance(o.get("sfx"), dict):
        ex["sfx"] = {**(ex.get("sfx") or {}), **o["sfx"]}
        ch.append("sfx")
    if "sfx_profile" in o:      # (Phase 37) 실사용 효과음: spray|wipe|boil|chop|none
        p = str(o["sfx_profile"] or "none").strip().lower()
        sx = ex.setdefault("sfx", {})
        sx["profile"] = p if p in ("spray", "wipe", "boil", "chop") else "none"
        if sx["profile"] != "none" and o.get("sfx") is not False:
            sx["enabled"] = True
        ch.append("sfx_profile")
    return ch


class Runner:
    def __init__(self, order: dict, fh, progress=None):
        self.o, self.fh = order, fh
        self.pg = progress or NULL_PROGRESS
        self.kit = order["kit"]
        self.kp = KitPaths(self.kit)
        self.env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        if order.get("tone"):
            self.env["SHORTS_TONE"] = str(order["tone"])    # 장르 톤: scenes.draft_prompts 가 이미지/I2V 프롬프트에 덧붙인다

    def cli(self, *args: str, timeout: int | None = None) -> None:
        cmd = [sys.executable, "-m", "studio.cli", *args]
        log("$ " + " ".join(cmd[2:]), self.fh)
        p = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace", env=self.env, creationflags=NOWIN)
        tail = []
        t0 = time.time()
        for line in p.stdout:
            line = line.rstrip()
            if line.startswith("@@PROGRESS"):
                continue
            self.fh.write("  " + line + "\n"); self.fh.flush()
            tail.append(line); tail = tail[-30:]
            if timeout and time.time() - t0 > timeout:
                p.kill(); raise RuntimeError(f"{args[0]} 시간 초과")
        rc = p.wait()
        if rc != 0:
            raise RuntimeError(f"{args[0]} 실패 (코드 {rc})\n" + "\n".join(tail))

    def run(self) -> dict:
        o, kp = self.o, self.kp
        existing = kp.project.exists() and not o.get("force_init")
        new_kit = not existing
        preset_args: list[str] = []
        for k, flag in (("preset_subtitle", "--preset-subtitle"), ("preset_bgm", "--preset-bgm")):
            if o.get(k):
                preset_args += [flag, str(o[k])]
        preset_export = o.get("preset_export") or ("smooth_60fps" if o["fps"] == 60 else "smooth_30fps")
        if o.get("v4") and not o.get("preset_export"):
            preset_export = f"v4_smooth_{o['fps']}fps"
        if not o["rife"] and not o.get("v4"):
            preset_export = o.get("preset_export") or ("1080x1920" if o["fps"] == 30 else "smooth_60fps")

        # 1) init
        self.pg.update(5, "킷 준비(init)")
        if new_kit:
            kp.ensure_dirs()
            script = ROOT / "kits" / self.kit / "script.json"
            script.parent.mkdir(parents=True, exist_ok=True)
            if o.get("narration"):
                script.write_text(json.dumps({"product": o.get("title") or self.kit, "narration": o["narration"],
                                              **({"product_en": o["product_en"]} if o.get("product_en") else {}),
                                              **({"voice": o["voice"]} if o.get("voice") else {})},
                                             ensure_ascii=False, indent=2), encoding="utf-8")
            elif not o.get("template"):
                raise ValueError("새 킷에는 narration(대본) 또는 template 이 필요합니다.")
            if not o.get("title") and not o.get("narration"):
                raise ValueError("새 킷에는 title 이 필요합니다.")
            args = ["init", "--kit", self.kit, "--from", str(script.relative_to(ROOT)), "--scenes", str(o["scenes"])]
            if o.get("template"):
                args += ["--template", o["template"], "--title", o.get("title") or self.kit]
            if o.get("product_en"):
                args += ["--product-en", o["product_en"]]
            if o.get("force_init"):
                args.append("--force")
            self.cli(*args)
        elif o.get("narration"):
            log("기존 킷이 있어 주문의 narration 은 무시합니다 (바꾸려면 force_init).", self.fh)

        # 2) 프리셋 (자막/BGM/내보내기 = fps·RIFE 설정)
        self.pg.update(10, "프리셋 적용")
        self.cli("preset", "--kit", self.kit, "--preset-export", preset_export, *preset_args)
        from studio.core import project as proj
        pj = proj.load(self.kit)
        changed = apply_order_export(pj, o)
        if o.get("before_after"):   # Phase 24: 물리 작동 씬 -> 비포/애프터 컷 (이미지 단계 전에 씬에 표시)
            from studio.pipeline import before_after as ba
            ids, bw = ba.apply_order(pj, o["before_after"], o.get("product_en"))
            for w in bw:
                log("[경고] " + w, self.fh)
            if ids:
                changed.append("before_after(" + ",".join(ids) + ")")
                if not new_kit and (o.get("image") or "none") == "none":
                    log("[주의] 기존 킷이라 이미지를 새로 만들지 않습니다. after 이미지가 없으면 비포->애프터 컷이 적용되지 않습니다 "
                        "(주문에 \"image\": \"all\" 을 넣으세요).", self.fh)
        rp_all = False
        if o.get("real_photo_mode"):   # Phase 66: 실제 상품 사진 + 줌/패닝 + 쿠팡 리듬 컷 (AI 제품 생성·I2V 건너뜀)
            from studio.pipeline import real_photo as rp
            if not o.get("reference_images"):
                log("[경고] real_photo_mode 인데 reference_images 가 없어 기존(AI 생성) 방식으로 진행합니다.", self.fh)
            else:
                bases = [q, q / "orders", q / "reference"] if (q := find_queue(None)) else []
                ids, rw = rp.apply_order(pj, o, base_dirs=bases)
                for w in rw:
                    log("[경고] " + w, self.fh)
                if ids:
                    changed.append("real_photo(" + ",".join(ids) + ")")
                    rp_all = len(ids) == len(pj["scenes"])
        if changed:
            proj.save(self.kit, pj)
            log("주문 내보내기 옵션 적용: " + ", ".join(changed), self.fh)

        # 3) GPU 단계 (실사진 모드로 모든 씬이 실제 사진이면 FLUX/z_image·I2V·RIFE 전부 건너뜀)
        gpu = bool(o["gpu"]) and not rp_all
        if rp_all:
            log("[real_photo] 모든 씬이 실제 상품 사진 → 이미지 생성·I2V·RIFE 건너뜀", self.fh)
        if gpu:
            mode = o.get("image") or ("all" if new_kit else "none")
            if mode in ("all", "auto"):
                self.pg.update(15, "장면 이미지 생성")
                ensure_comfy(self.fh)
                comfy_free()
                img_args = ["image", "--kit", self.kit]
                if o.get("image_gate") is False:
                    img_args.append("--no-gate")
                self.cli(*img_args)   # auto 는 지금 all 과 동일(기존 이미지는 덮어쓰지 않음). 기본으로 0원 검수 게이트 포함
                comfy_free()          # FLUX -> I2V 모델 전환: VRAM 정리
            from studio.core import project as proj
            if self.kit != "mop":
                self.demote_sample_clips()
            p = proj.load(self.kit)
            did_clip = False
            if any(c["kind"] == "still" for c in p["clips"]):
                self.pg.update(35, "영상 클립 생성(I2V)")
                ensure_comfy(self.fh)
                clip_args = ["clip", "--kit", self.kit, "--all-stills", "--no-rife"]
                if o.get("chain_last_frame"):
                    clip_args.append("--chain")
                if o.get("upscale"):
                    clip_args += ["--upscale", "--upscale-engine", o.get("upscale_engine") or "auto"]
                self.cli(*clip_args)
                did_clip = True
                comfy_free()          # LTX-V -> RIFE/업스케일 전환: VRAM 정리
            if o["rife"]:
                self.pg.update(60, "프레임 보간(RIFE)")
                ensure_comfy(self.fh)
                # strict: RIFE 가 안 되면 잔상 있는 ffmpeg 보간으로 몰래 대체하지 않고 실패 처리한다
                self.cli("interp", "--kit", self.kit, "--strict")   # 이미 RIFE 로 보간된 클립은 건너뜀
                comfy_free()
            if o.get("upscale") and not did_clip:
                self.pg.update(68, "업스케일")
                # 이미 video 클립만 있는 킷: 태그 덕분에 이미 업스케일된 클립은 건너뛴다. 실패해도 주문을 실패시키지 않는다
                try:
                    self.cli("upscale", "--kit", self.kit, "--engine", o.get("upscale_engine") or "auto")
                except Exception as e:
                    log(f"[경고] 업스케일 실패(원본 클립 유지, 주문은 계속): {e}", self.fh)

        # 4) tts → align → proxy → build → render (+cover)
        self.pg.update(75, "음성·자막·최종 렌더")
        self.cli("all", "--kit", self.kit, "--cover", o.get("cover_title") or o.get("title") or "")
        return self.collect()

    def demote_sample_clips(self) -> None:
        """이미 만들어진 새 킷의 s01 이 input/ 샘플 영상(mop)을 쓰고 있으면 still(FLUX 이미지)로 되돌려 I2V 가 새로 만들게 한다."""
        from studio.core import project as proj
        from studio.core.paths import KitPaths
        pj = proj.load(self.kit)
        changed = []
        for c in pj["clips"]:
            if c["kind"] != "video" or not str(c.get("src", "")).replace("\\", "/").startswith("input/"):
                continue
            sc = next((x for x in pj["scenes"] if x["id"] == c["scene_id"]), None)
            img = (sc or {}).get("image")
            if not img or not (ROOT / img).exists():
                alt = KitPaths(self.kit).scene_image(c["scene_id"])
                img = KitPaths.rel(alt) if alt.exists() else None
            if not img:
                continue   # 이미지가 아직 없으면 건드리지 않는다 (image 단계가 먼저 돌아야 함)
            c.update({"kind": "still", "src": img, "in": 0.0, "freeze_tail": 0.0})
            if sc is not None:
                sc["image"] = img
            changed.append(c["scene_id"])
        if changed:
            proj.save(self.kit, pj)
            log(f"샘플 영상 재사용 컷을 still 로 되돌림(I2V 로 새로 생성): {', '.join(changed)}", self.fh)

    def collect(self) -> dict:
        kp, name = self.kp, self.o["output_name"]
        if not kp.final.exists():
            raise RuntimeError("final.mp4 가 없습니다.")
        cover = kp.out / "cover.png"
        files = {"final": (kp.final, f"{name}_final.mp4"), "cover": (cover, f"{name}_cover.png"),
                 "report": (kp.report, f"{name}_report.json")}
        extra = {}
        if self.o["fps"] == 60 and self.o.get("also_30fps"):
            f30 = kp.out / "final_30fps.mp4"
            subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(kp.final), "-vf", "fps=30",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-c:a", "copy", str(f30)], check=True, creationflags=NOWIN)
            files["final30"] = (f30, f"{name}_final_30fps.mp4")
        return {k: (str(src), dst) for k, (src, dst) in files.items() if src.exists()} | extra


def copy_atomic(src: Path, dst: Path) -> None:
    """드라이브 동기화가 반쪽 파일을 올리지 않도록 임시 이름으로 복사 후 이름 변경."""
    tmp = dst.with_name(dst.name + ".part")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def quality_gate_ok(q: Path, name: str, order: dict, fh, pg=None, proc: Path | None = None) -> bool:
    """(Phase 70) STANDARDS.md 1차 필터. 통과면 True. 실패면 rendered/gate_rejected_<id>.json 을 남기고
    주문서를 failed/ 로 옮긴 뒤 False (렌더링·GPU 를 쓰지 않는다)."""
    from ai_gateway.quality_gate import check_shorts_order
    r = check_shorts_order(order)
    if r["passes"]:
        log("[gate] 1차 필터 통과", fh)
        return True
    oid = str(order.get("output_name") or name)
    rep = {"schema": "quality_gate_rejected_v1", "id": oid, "order_file": f"{name}.json",
           "checked_at": now(), "passes": False, "reasons": r["reasons"], "metrics": r["metrics"],
           "standards": "STANDARDS.md"}
    out = q / "rendered" / f"gate_rejected_{oid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"=== 1차 필터 차단: {name} → rendered\\{out.name} ===", fh)
    try:
        from studio import alerts
        alerts.record("qc_failed", oid, str(r["reasons"][0])[:160], f"rendered/{out.name}", source="worker")
    except Exception:
        pass
    for x in r["reasons"]:
        log(f"  - {x}", fh)
    if pg is not None:
        pg.fail(f"1차 필터 차단: {r['reasons'][0]}")
    if proc is not None:
        try:
            shutil.move(str(proc), str(q / "failed" / proc.name))
        except OSError:
            pass
    return False


def use_focus_short(order: dict) -> bool:
    """(Phase 72) 제품 쇼츠 + real_photo_mode(가드 기본 true) → focus_short. "pipeline": "classic" 이면 예전 Runner."""
    from studio import guards
    return (bool(order.get("real_photo_mode")) and guards.is_product(order)
            and str(order.get("pipeline") or "focus_short") == "focus_short")


def run_focus_short(q: Path, order: dict, fh, pg) -> dict:
    """실사진(없으면 FLUX.2 klein 무인물 정지컷) 포커스 이동 + Qwen3-TTS 소희 + kinetic_subs + kitchen_snap.
    AI 동영상(I2V)·RIFE 를 쓰지 않는다. 결과는 output/focus_short/<이름>/out → process() 가 rendered\\ 로 복사."""
    from studio.pipeline import focus_short
    o = dict(order)
    if not o.get("narration"):
        sj = ROOT / "kits" / o["kit"] / "script.json"
        if sj.exists():
            o["narration"] = json.loads(sj.read_text(encoding="utf-8")).get("narration")
    if not o.get("narration"):
        raise ValueError("focus_short 제품 쇼츠에는 narration(대본)이 필요합니다.")
    name = o["output_name"]
    out = focus_short.OUT_ROOT / name / "out"
    log("[focus_short] 실사진·정지컷 포커스 이동 + 소희 음성 + 동적 자막 (AI 동영상 생성 안 함)", fh)
    pg.update(20, "정지컷·음성·자막·렌더(focus_short)")
    # Phase 73: 주문서 external_clips 는 shorts-queue/clips/ (파일 이름만 써도 됨) 에서 찾아 워터마크 크롭 후 쓴다
    rep = focus_short.build(o, out, upload=False, bases=[q, q / "orders", q / "reference", q / "clips"],
                            video_name=f"{name}_final.mp4")
    files = {"final": (out / rep["outputs"]["video"], f"{name}_final.mp4"),
             "cover": (out / rep["outputs"]["cover"], f"{name}_cover.png"),
             "report": (out / rep["outputs"]["report"], f"{name}_report.json")}
    if rep["outputs"].get("meta"):                       # 작업 지시서 #193
        files["meta"] = (out / rep["outputs"]["meta"], f"{name}_meta.txt")
    return {k: (str(src), dst) for k, (src, dst) in files.items() if src.exists()}


def _queue_pin_retry(name: str, report: dict) -> None:
    """고정댓글 실패 건을 output/worker/pin_retry_queue.jsonl 에 1줄 남긴다(같은 name+url 은 건너뜀). 예외는 삼킨다."""
    try:
        url = str(report.get("url") or "")
        reason = str((report.get("pin_fail") or {}).get("reason") or "")[:200]
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        f = LOG_DIR / "pin_retry_queue.jsonl"
        if f.exists():
            for ln in f.read_text(encoding="utf-8").splitlines():
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                if d.get("name") == name and d.get("url") == url:
                    return
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": now(), "name": name, "status": str(report.get("status") or ""),
                                 "url": url, "reason": reason}, ensure_ascii=False) + "\n")
    except Exception:
        pass


def auto_upload_after_render(q: Path, order: dict, res: dict, fh) -> dict:
    """#264 §4: 주문서 auto_upload:true + 리틀리 번호 + 메타·최종본 존재일 때만 업로더를 서브프로세스로 1회 호출.
    예외를 밖으로 던지지 않는다(렌더 성공은 그대로)."""
    out = {"status": "skipped", "rc": None}
    try:
        if order.get("auto_upload") is not True:
            return out
        from studio.pipeline.product_meta import littly_number
        final = (res.get("final") or (None,))[0]
        meta = (res.get("meta") or (None,))[0]
        if not littly_number(order) or not final or not meta or not Path(final).is_file() or not Path(meta).is_file():
            return out
        name = order["output_name"]
        t0 = time.time()
        cmd = [sys.executable, "youtube_uploader.py", "--video", str(final), "--meta", str(meta),
               "--channel", "오늘의 리빙픽", "--order", str(q / "rendered" / f"{name}_order.json")]
        tail = ""
        try:
            r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, creationflags=NOWIN)
            rc = r.returncode
            tail = ((r.stdout or "") + (r.stderr or ""))[-600:]
        except Exception as e:   # timeout 포함
            rc, tail = None, f"{type(e).__name__}: {e}"[:300]
        status = {0: "uploaded", 2: "needs_login", 3: "already_uploaded"}.get(rc, "upload_failed")
        report_status, report = "", {}
        try:   # #290: 업로더가 남긴 리포트가 rc 보다 정확하다(공개됐는데 고정댓글만 실패한 경우를 upload_failed 로 묻지 않는다)
            for base in (ROOT / "rendered", q / "rendered"):
                rf = base / f"{name}_upload_report.json"
                if rf.is_file():
                    report = json.loads(rf.read_text(encoding="utf-8"))
                    report_status = str(report.get("status") or "")
                    break
        except Exception:
            pass
        if report_status.startswith("published_pin_"):
            status = "published_pin_failed"
        out = {"at": now(), "status": status, "rc": rc, "seconds": round(time.time() - t0), "log_tail": tail,
               "report_status": report_status}
        if status == "published_pin_failed":
            _queue_pin_retry(name, report)
        try:
            from studio import alerts
            if status == "published_pin_failed":
                pf = report.get("pin_fail") or {}
                alerts.record("pin_fail", name, str(pf.get("reason") if isinstance(pf, dict) else pf or report_status)[:160],
                              f"rendered/{name}_upload_report.json", source="worker")
            elif status == "upload_failed" and report_status != "qc_failed":
                alerts.record("upload_failed", name, (report_status or tail)[:160], f"rendered/{name}_auto_upload.json", source="worker")
        except Exception:
            pass
        (q / "rendered" / f"{name}_auto_upload.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        log(("[고정댓글 실패] " if status == "published_pin_failed" else "") + f"[auto_upload] {name}: {status} (rc={rc})", fh)
    except Exception as e:
        out = {"status": "upload_failed", "rc": None, "log_tail": str(e)[:300]}
        try:
            from studio import alerts
            alerts.record("upload_failed", order.get("output_name", "?"), str(e)[:160], "", source="worker")
        except Exception:
            pass
        try:
            log(f"[auto_upload] 오류(무시): {e}", fh)
        except Exception:
            pass
    return out


def auto_clip_after_render(q: Path, order: dict, res: dict, fh) -> dict:
    """#286 C-3: 주문서 auto_upload_clip:true 일 때만 클립 스펙을 만들고 업로더를 `--spec` 만으로(검토 화면에서 멈춤) 1회 호출.
    clip_publish 키가 있으면 실행하지 않고 clip_publish_locked 기록(주열님 승인 전). 예외를 밖으로 던지지 않는다."""
    out = {"status": "skipped", "rc": None}
    try:
        name = order["output_name"]
        dst = q / "rendered" / f"{name}_auto_clip.json"
        if "clip_publish" in order:
            out = {"at": now(), "status": "locked", "reason": "clip_publish_locked", "rc": None}
        elif order.get("auto_upload_clip") is not True:
            return out
        else:
            final = (res.get("final") or (None,))[0]
            meta = (res.get("meta") or (None,))[0]
            if not final or not Path(final).is_file():
                return out
            from studio.pipeline.focus_short import make_clip_spec
            spec = make_clip_spec(order, Path(final), Path(meta) if meta else None, q / "rendered")
            cmd = [sys.executable, "-m", "studio.uploaders.naver_clip_uploader", "--spec", str(spec)]   # --publish 없음 = review
            try:
                r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, creationflags=NOWIN)
                rc, tail = r.returncode, ((r.stdout or "") + (r.stderr or ""))[-600:]
            except Exception as e:   # timeout 포함
                rc, tail = None, f"{type(e).__name__}: {e}"[:300]
            out = {"at": now(), "status": "review_ready" if rc == 0 else "failed", "rc": rc, "spec": str(spec), "log_tail": tail}
        dst.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"[auto_clip] {name}: {out['status']}", fh)
    except Exception as e:
        out = {"status": "failed", "rc": None, "log_tail": str(e)[:300]}
    return out


def process(q: Path, order_file: Path, fh) -> bool:
    name = order_file.stem
    proc = q / "processing" / order_file.name
    try:
        shutil.move(str(order_file), str(proc))
    except OSError as e:
        log(f"주문 이동 실패(동기화 중일 수 있음), 다음 주기에 재시도: {e}", fh)
        return False
    t0 = time.time()
    log(f"=== 주문 시작: {name} ===", fh)
    pg = Progress(name, q)
    pg.update(0, "주문 접수")
    try:
        order = validate_order(json.loads(proc.read_text(encoding="utf-8-sig")))
        for w in order.get("_warnings", []):
            log(f"[경고] {w}", fh)
        if not quality_gate_ok(q, name, order, fh, pg, proc):   # Phase 70: 렌더링 전 1차 필터
            return False
        if use_focus_short(order):   # Phase 72: 제품 쇼츠 기본 = 실사진 포커스 이동 + 소희 음성 + 동적 자막
            res = run_focus_short(q, order, fh, pg)
        else:
            res = Runner(order, fh, pg).run()
        pg.update(95, "결과 업로드")
        outdir = q / "rendered"
        for k, (src, dst) in res.items():
            copy_atomic(Path(src), outdir / dst)
            log(f"복사: rendered\\{dst}", fh)
        try:
            copy_atomic(proc, outdir / f"{order['output_name']}_order.json")
        except OSError:   # 다른 프로세스가 processing 파일을 치웠어도 결과 자체는 성공 처리
            (outdir / f"{order['output_name']}_order.json").write_text(json.dumps(order, ensure_ascii=False, indent=2), encoding="utf-8")
        if order.get("auto_upload") is True:   # #264 C: 기본 꺼짐 — 키가 없으면 호출 0회
            auto_upload_after_render(q, order, res, fh)
        if order.get("auto_upload_clip") is True or "clip_publish" in order:   # #286: 기본 꺼짐, 게시는 잠금
            auto_clip_after_render(q, order, res, fh)
        proc.unlink(missing_ok=True)
        log(f"=== 완료: {name} ({time.time() - t0:.0f}s) ===", fh)
        pg.done(f"완료 ({time.time() - t0:.0f}초)")
        return True
    except Exception as e:  # 한 주문이 실패해도 워커는 계속 돈다
        try:   # 한도 소진이면 failed 대신 paused_quota 보존(리셋 후 자동 재투입)
            from studio import quota_park, alerts
            if quota_park.is_quota_error(str(e)) and quota_park.park(q, proc, str(e)).parent.name == "paused_quota":
                log(f"=== 한도 소진 보류: {name} → paused_quota ===", fh)
                alerts.record("quota_park", name, str(e)[:160], "paused_quota")
                return False
        except Exception:
            pass
        log(f"=== 실패: {name}: {e} ===", fh)
        pg.fail(f"실패: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
        err = q / "failed" / f"{name}_error.log"
        err.write_text(f"[{now()}] 주문 {name} 실패\n\n{e}\n\n{traceback.format_exc()}\n"
                       f"---- 워커 로그 ----\n{read_tail(LOG_DIR / 'worker.log', 120)}", encoding="utf-8")
        try:
            shutil.move(str(proc), str(q / "failed" / order_file.name))
        except OSError:
            pass
        return False


def read_tail(p: Path, n: int) -> str:
    try:
        return "\n".join(p.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError:
        return ""


def stable_orders(q: Path, seen: dict) -> list[Path]:
    """크기·수정시각이 두 번 연속 같고 JSON 으로 읽히는 파일만 (동기화 중인 반쪽 파일 방지)."""
    ready = []
    for f in sorted((q / "orders").glob("*.json")):
        if DIRECT_RE.match(f.name):      # 직행 파일은 validate_order 로 보내지 않는다(process_direct 전용)
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        sig = (st.st_size, st.st_mtime_ns)
        if seen.get(f.name) == sig:
            try:
                json.loads(f.read_text(encoding="utf-8-sig"))
                ready.append(f)
            except (json.JSONDecodeError, OSError):
                pass
        seen[f.name] = sig
    return ready


# --------------------------------------------------------------------- 직행 (direct_run, #149)
DIRECT_RE = re.compile(r"^direct_run_.*\.json$")
DIRECT_SEEN = LOG_DIR / "direct_seen.json"
DIRECT_MAX_BYTES = 64 * 1024


def direct_files(q: Path) -> list[Path]:
    """큐 루트와 orders/ 의 direct_run_*.json."""
    out = []
    for d in (q, q / "orders"):
        try:
            out += [f for f in sorted(d.glob("direct_run_*.json")) if DIRECT_RE.match(f.name)]
        except OSError:
            pass
    return out


def stable_direct(q: Path, seen: dict, skip: set | None = None) -> list[Path]:
    """stable_orders 와 같은 규칙: 두 번 연속 크기·mtime 이 같고 JSON 으로 읽히는 파일만."""
    ready = []
    for f in direct_files(q):
        if skip and f.name in skip:
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        sig = (st.st_size, st.st_mtime_ns)
        if seen.get(str(f)) == sig and st.st_size <= DIRECT_MAX_BYTES:
            try:
                json.loads(f.read_text(encoding="utf-8-sig"))
                ready.append(f)
            except (json.JSONDecodeError, OSError):
                pass
        elif seen.get(str(f)) == sig:       # 너무 큰 파일도 실행기로 보내 이유가 로그에 남게 한다
            ready.append(f)
        seen[str(f)] = sig
    return ready


def startup_direct_skip(q: Path) -> tuple[set, list]:
    """시작 시 (무시할 direct 파일 이름, 바로 실행할 미처리 목록). done/*_{stem}_result.log 가 없으면 미처리."""
    finished = {m.group(1) for f in (q / "done").glob("*_result.log")
                if (m := re.match(r"^\d{8}-\d{6}_(.+)_result\.log$", f.name))}
    skip, pending = set(), []
    for f in direct_files(q):
        if f.stem in finished:
            skip.add(f.name)
        else:
            pending.append(f.name)
    return skip, pending


def process_direct(q: Path, f: Path, fh) -> bool:
    """direct_run_*.json 한 개를 클로드 없이 실행한다. 성공 True."""
    from studio import direct_run
    stem = f.stem
    done = q / "done"
    done.mkdir(exist_ok=True)
    (q / "failed").mkdir(exist_ok=True)
    (q / "rendered").mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = done / f"{stamp}_{f.name}"
    try:
        shutil.move(str(f), str(dst))          # 먼저 옮겨서 중복 실행을 막는다
    except OSError as e:
        log(f"직행 파일 이동 실패(동기화 중일 수 있음), 다음 주기에 재시도: {e}", fh)
        return False
    t0 = time.time()
    log(f"=== 직행 시작: {stem} ===", fh)
    pg = Progress(stem, q)
    pg.update(0, "직행 작업 접수")
    head = [f"[{now()}] direct_run {stem}"]
    out_files: list[str] = []
    tail: list[str] = []
    rc, ok = 1, False
    try:
        d = direct_run.parse_direct(dst, q)
        head[0] += f" job={d['job']} dry_run={d['options']['dry_run']}"
        head.append(f"검증: 통과 (name={d['name']}, no_upload={d['options']['no_upload']}, reuse={d['options']['reuse']})")
        res = direct_run.run_direct(d["job"], d["payload"], q, fh, pg, dry_run=d["options"]["dry_run"],
                                    name=d["name"], options=d["options"])
        tail = list(res["result"].get("stdout_tail") or [])
        outdir = q / "rendered"
        if not d["options"]["dry_run"]:
            pg.update(95, "결과 업로드")
            for src, name_out in res["files"]:
                copy_atomic(Path(src), outdir / name_out)
                out_files.append(name_out)
                log(f"복사: rendered/{name_out}", fh)
            (outdir / f"{d['name']}_order.json").write_text(
                json.dumps(d["payload"], ensure_ascii=False, indent=2), encoding="utf-8")
        rc, ok = 0, True
        log(f"=== 직행 완료: {stem} ({time.time() - t0:.0f}s) ===", fh)
        pg.done(f"완료 ({time.time() - t0:.0f}초)")
    except Exception as e:  # 한 작업이 실패해도 워커는 계속 돈다
        head.append(f"검증/실행 실패: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
        log(f"=== 직행 실패: {stem}: {e} ===", fh)
        pg.fail(f"실패: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
        (q / "failed" / f"{stem}_error.log").write_text(
            f"[{now()}] 직행 {stem} 실패\n\n{e}\n\n{traceback.format_exc()}\n"
            f"---- 워커 로그 ----\n{read_tail(LOG_DIR / 'worker.log', 120)}", encoding="utf-8")
    finally:
        (done / f"{stamp}_{stem}_result.log").write_text(
            "\n".join(head) + "\n\n---- stdout tail ----\n" + "\n".join(tail[-60:])
            + "\n\n---- 출력 파일 ----\n" + ("\n".join(out_files) or "(없음)")
            + f"\n\n코드 {rc} · {time.time() - t0:.0f}s\n", encoding="utf-8")
    return ok


def process_direct_lane(q: Path, f: Path, fh, result: dict | None = None) -> bool:
    """직행 스크립트 레인(#386): 허용 목록 스크립트를 venv 파이썬으로 직접 실행.

    이 레인은 외부 LLM 을 부르지 않는다 / 비용 0
    """
    result = {} if result is None else result
    result.update(executed=False, rc=None, reason="", claude_cost=0.0)
    done = q / "done"
    failed = q / "failed"
    done.mkdir(parents=True, exist_ok=True)
    failed.mkdir(parents=True, exist_ok=True)
    name = f.stem
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        text = f.read_text(encoding="utf-8-sig")
    except OSError as e:
        result["reason"] = f"주문서 읽기 실패: {e}"
        return False
    try:
        shutil.move(str(f), str(done / f"{stamp}_{f.name}"))
    except OSError as e:
        result["reason"] = f"done 이동 실패: {e}"
        return False
    result["executed"] = True
    log(f"=== 직행 스크립트 시작: {name} ===", fh)
    log_path = done / f"{stamp}_{name}_result.log"
    try:
        order = direct_lane.parse_order(text)
    except ValueError as e:
        res = {"ok": False, "rc": None, "seconds": 0.0, "claude_cost": 0.0, "script": "", "args": [], "error": f"검증 실패: {e}", "result": {"ok": False, "rc": None, "seconds": 0.0, "claude_cost": 0.0, "error": str(e)}, "stdout_tail": [], "stderr_tail": []}
        log_path.write_text(direct_lane.format_report(name, None, res, []), encoding="utf-8")
        result.update(ok=False, result=res["result"])
        return _direct_fail(name, e, result, log_path, failed, fh)
    order["name"] = order["name"] or name
    res = direct_lane.run_order(order)
    result.update(rc=res["rc"], claude_cost=0.0, result=res["result"], ok=bool(res["ok"]), script=order["script"])
    log_path.write_text(direct_lane.format_report(name, order, res, []), encoding="utf-8")
    if not res["ok"]:
        err = RuntimeError(res.get("error") or f"스크립트 실패 rc={res['rc']}")
        return _direct_fail(name, err, result, log_path, failed, fh)
    log(f"=== 직행 스크립트 완료: {name} ({res['seconds']:.1f}s, claude_cost=$0.00) ===", fh)
    return True


def _direct_fail(name: str, e: Exception, result: dict, log_path: Path, failed: Path, fh) -> bool:
    """직행 레인 실패 공통 처리: reason·로그·failed/_error.log 를 남기고 False."""
    result["reason"] = (str(e).splitlines() or [type(e).__name__])[0]
    result.setdefault("ok", False)
    log(f"=== 직행 스크립트 실패: {name}: {e} ===", fh)
    if not log_path.exists():
        res = {"ok": False, "rc": result.get("rc"), "seconds": 0.0, "claude_cost": 0.0, "script": result.get("script", ""), "args": [], "error": str(e), "result": {"ok": False, "rc": result.get("rc"), "claude_cost": 0.0, "error": str(e)}, "stdout_tail": [], "stderr_tail": []}
        log_path.write_text(direct_lane.format_report(name, None, res, []), encoding="utf-8")
    tb = "".join(traceback.format_exception(type(e), e, e.__traceback__))
    (failed / f"{name}_error.log").write_text(f"{now()}\n{tb}\n---- worker.log tail ----\n{read_tail(LOG_DIR / 'worker.log', 120)}\n", encoding="utf-8")
    return False


# --------------------------------------------------------------------- GitHub 큐 (이중화)
GITQ_REL = "queue/orders"
GITQ_DIR = LOG_DIR / "gitq"                 # 로컬 미러 큐 (orders/processing/rendered/failed) - 커밋 안 됨
GITQ_STATE = LOG_DIR / "gitq_seen.json"
GITQ_FAILED = LOG_DIR / "gitq_failed.json"   # 실행했는데 실패한 지시서 기록 (재실행 안 함)
GITQ_FAILED_KEEP = 100
GITQ_INTERVAL = 300
GITQ_SKIP = {".gitkeep", "README.md", "readme.md"}


def _git_cap(args: list[str], repo: Path, timeout: int = 90) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, timeout=timeout,
                           creationflags=NOWIN)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"{type(e).__name__}: {e}"
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def git_queue_fetch(repo: Path = ROOT, branch: str | None = None, fh=None) -> list[tuple[str, bytes]]:
    """원격 queue/orders/ 의 *.json / *.txt 를 [(이름, 내용)] 로 돌려준다. 실패하면 [] (워커는 계속 돈다).
    git pull --ff-only 를 시도하되(작업트리 갱신), 갈라졌거나 더러워서 실패해도 fetch 한 원격 ref 에서 직접 읽는다."""
    branch = branch or os.environ.get("SHORTS_GIT_BRANCH", "main")
    rc, out = _git_cap(["fetch", "origin", branch], repo)
    if rc != 0:
        log(f"[gitq] fetch 실패(네트워크/인증?): {out.strip()[:200]}", fh)
        return []
    prc, pout = _git_cap(["pull", "--ff-only", "origin", branch], repo)
    if prc != 0 and fh:
        fh.write(f"  [gitq] pull --ff-only 불가(원격 ref 에서 직접 읽음): {pout.strip()[:160]}\n"); fh.flush()
    ref = f"origin/{branch}"
    rc, out = _git_cap(["ls-tree", "-r", "--name-only", ref, "--", GITQ_REL + "/"], repo)
    if rc != 0:
        return []
    res: list[tuple[str, bytes]] = []
    for path in out.splitlines():
        name = path.rsplit("/", 1)[-1]
        if name in GITQ_SKIP or not name.lower().endswith((".json", ".txt")) or "/" in path[len(GITQ_REL) + 1:]:
            continue
        try:
            r = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=str(repo), capture_output=True,
                               timeout=60, creationflags=NOWIN)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0:
            res.append((name, r.stdout))
    return res


def _sig(name: str, data: bytes) -> str:
    import hashlib
    return f"{name}:{hashlib.sha1(data).hexdigest()[:16]}"


def gitq_seen() -> set | None:
    """None = 상태 파일 없음(첫 실행)."""
    try:
        return set(json.loads(GITQ_STATE.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return None


def gitq_save(seen: set) -> None:
    GITQ_STATE.parent.mkdir(parents=True, exist_ok=True)
    GITQ_STATE.write_text(json.dumps(sorted(seen), ensure_ascii=False), encoding="utf-8")


def gitq_record_failed(sg: str, name: str, st: dict, fh=None) -> None:
    """실패 상세를 최근 GITQ_FAILED_KEEP 건만 남긴다. 기록 실패는 워커를 멈추지 않는다."""
    try:
        data = json.loads(GITQ_FAILED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.pop(sg, None)
    data[sg] = {"name": name, "rc": st.get("rc"), "executed": bool(st.get("executed")),
                "reason": st.get("reason", ""), "at": datetime.now().isoformat(timespec="seconds")}
    try:
        GITQ_FAILED.parent.mkdir(parents=True, exist_ok=True)
        GITQ_FAILED.write_text(json.dumps(dict(list(data.items())[-GITQ_FAILED_KEEP:]), ensure_ascii=False, indent=2),
                               encoding="utf-8")
    except OSError as e:
        log(f"[gitq] 실패 기록 저장 실패: {e}", fh)


def gitq_pick(files: list[tuple[str, bytes]], seen: set, bridge: bool) -> list[tuple[str, bytes, str]]:
    """아직 처리 안 한 새 파일만 [(이름, 내용, sig)]. .txt 는 --bridge 일 때만. 깨진 JSON 은 건너뜀(상태에 안 남겨 다음에 재시도)."""
    out = []
    for name, data in files:
        sg = _sig(name, data)
        if sg in seen:
            continue
        if name.lower().endswith(".txt"):
            if not bridge:
                continue
        else:
            try:
                json.loads(data.decode("utf-8-sig"))
            except (ValueError, UnicodeDecodeError):
                continue
        out.append((name, data, sg))
    return out


def run_git_queue(files: list[tuple[str, bytes]], drive_q: Path | None, fh, bridge: bool = False,
                  dry_run: bool = False, mirror: Path | None = None, state_save=None, seen: set | None = None) -> list[str]:
    """새 파일을 로컬 미러 큐에 내려놓고 드라이브 주문과 같은 경로(process / process_task)로 실행한다.
    dry_run 이면 검증·목록만 출력하고 아무것도 실행/기록하지 않는다. 처리한 이름 목록을 돌려준다."""
    mirror = mirror or GITQ_DIR
    seen = seen if seen is not None else set()
    done_names: list[str] = []
    for name, data, sg in gitq_pick(files, seen, bridge):
        if DIRECT_RE.match(name):       # 직행 파일은 validate_order 로 보내지 않는다
            from studio import direct_run
            try:
                dd = direct_run.parse_direct_obj(json.loads(data.decode("utf-8-sig")), drive_q or mirror)
            except Exception as e:
                log(f"[gitq] 직행 검증 실패 {name}: {e}", fh)
                if not dry_run:
                    seen.add(sg)
                continue
            if dry_run:
                log(f"[gitq][dry-run] 직행 실행 예정: {name} (job={dd['job']}, name={dd['name']})", fh)
                done_names.append(name)
                continue
            ensure_dirs_at(mirror)
            f = mirror / "orders" / name
            f.write_bytes(data)
            with HEAVY_LOCK:
                ok = process_direct(mirror, f, fh)
            if drive_q is not None:
                try:
                    for rf in (mirror / "rendered").glob(f"{dd['name']}_*"):
                        copy_atomic(rf, drive_q / "rendered" / rf.name)
                except OSError as e:
                    log(f"[gitq] 드라이브 rendered 복사 실패(미러에는 있음): {e}", fh)
        elif name.lower().endswith(".json"):
            try:
                o = validate_order(json.loads(data.decode("utf-8-sig")))
            except Exception as e:
                log(f"[gitq] 주문 검증 실패 {name}: {e}", fh)
                if not dry_run:
                    seen.add(sg)      # 깨진 주문은 반복 시도하지 않는다
                continue
            if dry_run:
                log(f"[gitq][dry-run] 주문 실행 예정: {name} (kit={o['kit']}, output={o['output_name']}, upscale={o['upscale']}, chain={o['chain_last_frame']})", fh)
                for w in o.get("_warnings", []):
                    log(f"[gitq][dry-run][경고] {w}", fh)
                done_names.append(name)
                continue
            ensure_dirs_at(mirror)
            f = mirror / "orders" / name
            f.write_bytes(data)
            with HEAVY_LOCK:
                ok = process(mirror, f, fh)
            if drive_q is not None:
                try:
                    pats = [f"{o['output_name']}_*"] if ok else [f"gate_rejected_{o['output_name']}.json"]
                    for rf in (r for p in pats for r in (mirror / "rendered").glob(p)):
                        copy_atomic(rf, drive_q / "rendered" / rf.name)
                except OSError as e:
                    log(f"[gitq] 드라이브 rendered 복사 실패(미러에는 있음): {e}", fh)
        else:
            if dry_run:
                log(f"[gitq][dry-run] 지시서 실행 예정(bridge): {name} ({len(data)} bytes)", fh)
                done_names.append(name)
                continue
            mirror.mkdir(parents=True, exist_ok=True)
            tf = mirror / (name if name.startswith("claude_task_") else "claude_task_" + name)
            tf.write_bytes(data)
            st: dict = {}
            try:
                lane = lane_of(tf.name, data)
                extra = {"lane": lane} if lane == "code" else {}
                with lane_lock(lane):
                    ok = process_task(mirror, tf, fh, light=bool(LIGHT_TASK_RE.search(tf.name)) or lane == "side", result=st, **extra)
            except Exception as e:
                if not st.get("executed"):
                    raise
                ok = False            # 실행 뒤 마무리(로그 저장 등)에서 터져도 재실행하지 않는다
                st["reason"] = st.get("reason") or f"{type(e).__name__}: {e}"
            if not ok:
                if not st.get("executed"):      # 로그인 필요 등 → 상태에 안 남겨 다음 주기에 재시도(파일은 미러에 남음)
                    log(f"[gitq] task 대기(재시도): {name} ({st.get('reason', '')})", fh)
                    continue
                log(f"[gitq] task 실패 → 재실행 안 함: {name} (code={st.get('rc')}, {st.get('reason', '')})", fh)
        seen.add(sg)
        done_names.append(name)
        if state_save:
            state_save(seen)
        if name.lower().endswith(".txt") and not ok:
            gitq_record_failed(sg, name, st, fh)
    return done_names


def ensure_dirs_at(q: Path) -> None:
    q.mkdir(parents=True, exist_ok=True)
    ensure_dirs(q)



# --------------------------------------------------------------------- 클로드 브리지 (--bridge)
BRIDGE_STATE = LOG_DIR / "bridge_seen.json"
TASK_MAX_BYTES = 64 * 1024
CLAUDE_TIMEOUT = 4 * 3600
CLAUDE_WARN_SEC = 2700   # 단일 task 가 이 시간(45분)을 넘으면 경보 로그+stuck 이벤트(하드 타임아웃은 CLAUDE_TIMEOUT)


def _emit(type_: str, name: str, lines: list[str], nxt: str = "") -> None:
    """event_router(텔레그램+GitHub #1) 비차단 발송. 어떤 실패도 task 에 영향 없음."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return                                   # 테스트 중 실발송 금지
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import event_router
        m = re.search(r"(\d{6,})", name)
        event_router.emit_event(type_, m.group(1) if m else name, lines, "worker", suggested_next=nxt)
    except Exception:
        pass


def _emit_start(name: str) -> None:
    """작업 시작 알림(OPS 토픽) + 과거 실측 중앙값 기반 ETA 1줄. 실패해도 task 에 영향 없음."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import task_eta
        _emit("ops", name, [f"{name} 시작", task_eta.eta_line(name)])
    except Exception:
        pass


def run_bounded(cmd, *, input_text: str = "", timeout: float = CLAUDE_TIMEOUT, warn_after: float | None = None,
                on_warn=None, **popen_kw) -> subprocess.CompletedProcess:
    """클로드 자식 프로세스 실행 — 파이프 정체 방지(주열님 #93769).
    stdout/stderr 를 파이프가 아닌 임시 파일로 받는다: 손자 프로세스(streamlit 등)가 핸들을 쥐고 있어도
    EOF 를 기다리며 멈추지 않는다. 하드 타임아웃이면 프로세스 트리를 통째로 종료하고 TimeoutExpired.
    """
    with tempfile.TemporaryFile("w+b") as fo, tempfile.TemporaryFile("w+b") as fe:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=fo, stderr=fe, **popen_kw)
        try:
            if p.stdin:
                try:
                    p.stdin.write(input_text.encode("utf-8"))
                    p.stdin.close()
                except OSError:
                    pass
            t0 = time.time()
            warned = False
            while True:
                try:
                    p.wait(timeout=min(min(5.0, warn_after or 5.0), max(0.05, timeout - (time.time() - t0))))
                    break
                except subprocess.TimeoutExpired:
                    el = time.time() - t0
                    if warn_after and not warned and el >= warn_after:
                        warned = True
                        if on_warn:
                            on_warn(el)
                    if el >= timeout:
                        raise
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=NOWIN)
            p.kill()
            p.wait()
            raise
        fo.seek(0)
        fe.seek(0)
        return subprocess.CompletedProcess(cmd, p.returncode, fo.read().decode("utf-8", "replace"),
                                           fe.read().decode("utf-8", "replace"))
QUEUE_TOKEN_FILE = Path("claude-oauth-token.txt")  # process_task 에서 shorts-queue 루트 기준으로 갱신
# 무인 실행 권한: 필요한 도구만 허용 (바꾸려면 환경변수 CLAUDE_BRIDGE_ARGS 에 claude 인자를 통째로 지정)
# 무인 워커 실행 인자: 일반 task=sonnet, light task=haiku (#169). CLAUDE_BRIDGE_MODEL·CLAUDE_BRIDGE_LIGHT_MODEL 로 바꾼다.
# 턴 상한(--max-turns)은 CLAUDE_MAX_TURNS·CLAUDE_LIGHT_MAX_TURNS.
CLAUDE_DEFAULT_MODEL = os.environ.get("CLAUDE_BRIDGE_MODEL", "sonnet")
CLAUDE_LIGHT_MODEL_DEFAULT = "haiku"
CLAUDE_MAX_TURNS_DEFAULT = 50
CLAUDE_LIGHT_MAX_TURNS_DEFAULT = 15
CLAUDE_ALLOWED_ARGS = ["--allowedTools", "Bash,Read,Write,Edit,Glob,Grep,WebSearch,WebFetch",
                       "--permission-mode", "acceptEdits"]
CLAUDE_PROBE_TIMEOUT = 60
_CLAUDE_PROBE: dict = {"max_turns": None, "light_model": None, "output_format": None}   # 워커 프로세스당 1회만 확인


GIT_SLOW_S = 10   # 이 초수를 넘긴 git 호출은 로그에 남긴다(폴·스냅샷 지연 원인 추적)


def _git(*args: str, fh=None, root: Path | None = None) -> int:
    t0 = time.monotonic()
    r = gitlock.run_git(args, root or ROOT, timeout=120, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
    if (dt := time.monotonic() - t0) >= GIT_SLOW_S:
        log(f"[git] 느림 {args[0] if args else ''} {dt:.1f}s rc={r.returncode}", fh)
    out = ((r.stdout or "") + (r.stderr or "")).strip()
    if out and fh:
        fh.write("  " + out.replace("\n", "\n  ") + "\n"); fh.flush()
    return r.returncode


def snapshot(task_name: str, fh, root: Path | None = None) -> bool:
    """작업 전 안전 백업: 변경분을 로컬 커밋으로 남긴다 (push 안 함, kits/ 제외)."""
    log("(1) git 스냅샷 커밋", fh)
    with gitlock.snapshot_lock(ROOT):   # add~commit 구간만 직렬화(index.lock 충돌 방지). claude 본 실행은 락 밖
        return _snapshot_locked(task_name, fh, root)


def _snapshot_locked(task_name: str, fh, root: Path | None) -> bool:
    if _git("add", "-A", "--", ".", ":(exclude)kits", fh=fh, root=root) != 0:
        return False
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(root or ROOT), creationflags=NOWIN).returncode == 0:
        log("    변경 없음 - 스냅샷 생략", fh)
        return True
    rc = _git("commit", "-m", f"snapshot: before claude task {task_name}", "-m", "자동 스냅샷(워커 브리지)", fh=fh, root=root)
    return rc == 0


def known_tasks() -> set:
    try:
        return set(json.loads(BRIDGE_STATE.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return set()


def remember_tasks(names: set) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    BRIDGE_STATE.write_text(json.dumps(sorted(names), ensure_ascii=False), encoding="utf-8")


def startup_task_skip(q: Path) -> tuple[set, list]:
    """시작 시 무시할 task 이름 집합과 바로 실행할 미처리 번호 task 목록을 돌려준다."""
    import re
    done = q / "done"
    finished = {m.group(1) for f in done.glob("*_result.log")
                if (m := re.match(r"^\d{8}-\d{6}_(.+)_result\.log$", f.name))}
    skip = set(known_tasks())
    pending: list[str] = []
    for f in sorted(q.glob("claude_task_*.txt")):
        if re.match(r"^claude_task_\d+", f.name) and f.stem not in finished:
            pending.append(f.name)        # skip 에 넣지 않으면 stable_tasks 가 곧 실행한다
            skip.discard(f.name)
        else:
            skip.add(f.name)
    return skip, pending


def _env_str(name: str, default: str) -> str:
    return (os.environ.get(name) or default).strip() or default


def _env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _claude_probe(exe: str, args: list[str]) -> tuple[bool, str]:
    """claude 를 짧게 1회 실행해 (성공 여부, 출력)을 돌려준다. 빈 임시 폴더에서 돌려 저장소를 건드리지 않는다."""
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=CLAUDE_PROBE_TIMEOUT, env=claude_env(), creationflags=NOWIN, cwd=tempfile.gettempdir())
    except Exception as e:
        return False, type(e).__name__
    return r.returncode == 0, ((r.stdout or "") + (r.stderr or "")).strip()


def _supports_max_turns(exe: str) -> bool:
    if _CLAUDE_PROBE["max_turns"] is None:
        ok, out = _claude_probe(exe, ["--help"])
        ok = ok and "--max-turns" in out
        if not ok:      # --help 에 안 보여도 받는 버전이 있어 실제 실행으로 한 번 더 확인
            ok, out = _claude_probe(exe, ["-p", "ok", "--max-turns", "1"])
        _CLAUDE_PROBE["max_turns"] = ok
        log("[claude] --max-turns 지원 확인" if ok else
            f"[claude] --max-turns 미지원 - 턴 상한 없이 실행 ({out[-200:]})")
    return _CLAUDE_PROBE["max_turns"]


def parse_claude_output(s: str) -> tuple[str, dict]:
    """-p --output-format json 출력 → (사람이 읽을 결과 텍스트, 메타). 못 읽으면 (원문, {})."""
    try:
        d = json.loads(s)
    except Exception:
        return s or "", {}
    if not isinstance(d, dict):
        return s or "", {}
    text = d.get("result")
    if not isinstance(text, str):
        text = d.get("error") if isinstance(d.get("error"), str) else ""
    keys = ("usage", "total_cost_usd", "num_turns", "session_id", "is_error", "subtype", "duration_ms",
            "api_error_status")
    return text, {k: d[k] for k in keys if k in d}


def _supports_output_format(exe: str) -> bool:
    if _CLAUDE_PROBE.get("output_format") is None:
        turns = ["--max-turns", "1"] if _supports_max_turns(exe) else []
        ok, out = _claude_probe(exe, ["-p", "ok", "--output-format", "json", *turns])
        ok = ok and parse_claude_output(out)[1].get("usage") is not None
        _CLAUDE_PROBE["output_format"] = ok
        log("[claude] --output-format json 지원 확인" if ok else f"[claude] --output-format 미지원 - text 로 실행 ({out[-160:]})")
    return _CLAUDE_PROBE["output_format"]


def _arg_after(args: list, flag: str):
    try:
        return args[args.index(flag) + 1]
    except (ValueError, IndexError):
        return ""


def _model_of(args: list) -> str:
    return str(_arg_after(args, "--model"))


def _max_turns_of(args: list) -> int:
    try:
        return int(_arg_after(args, "--max-turns"))
    except (TypeError, ValueError):
        return 0


def usage_line(meta: dict, model: str, max_turns: int) -> str:
    u = meta.get("usage") or {}
    cost = meta.get("total_cost_usd")
    return (f"usage: turns={meta.get('num_turns', '?')}/{max_turns or '?'} out={u.get('output_tokens', 0):,} "
            f"cache_read={u.get('cache_read_input_tokens', 0):,} cache_new={u.get('cache_creation_input_tokens', 0):,} "
            f"in={u.get('input_tokens', 0):,} cost=" + (f"${cost:.2f}" if isinstance(cost, (int, float)) else "?") + f" model={model}")


def record_claude_usage(task: str, rc, seconds: float, model: str, max_turns: int, meta: dict) -> None:
    """클로드 호출 1건의 usage 를 claude_usage.jsonl 에 쌓고 claude_usage.json(last·today)을 갱신한다. 예외는 삼킨다."""
    try:
        u = meta.get("usage") if isinstance(meta.get("usage"), dict) else {}
        nt = meta.get("num_turns")
        cap = bool(isinstance(nt, int) and max_turns > 0 and nt >= max_turns)
        rec = {"at": now(), "task": task, "rc": rc, "seconds": round(seconds), "model": model, "max_turns": max_turns,
               "num_turns": nt, "turn_cap_hit": cap, "usage": u, "total_cost_usd": meta.get("total_cost_usd"),
               "session_id": meta.get("session_id"), "json": bool(meta)}
        if cap:
            log(f"[claude] 턴 상한 도달({nt}/{max_turns}) — 지시서가 큽니다")
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        jl = LOG_DIR / "claude_usage.jsonl"
        with open(jl, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        lines = jl.read_text(encoding="utf-8").splitlines()
        if len(lines) > 2000:
            lines = lines[-1500:]
            jl.write_text("\n".join(lines) + "\n", encoding="utf-8")
        today = rec["at"][:10]
        agg = {"date": today, "tasks": 0, "output_tokens": 0, "cache_read_tokens": 0, "cost_usd": 0.0}
        for ln in lines:
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            if str(d.get("at", ""))[:10] != today:
                continue
            du = d.get("usage") or {}
            agg["tasks"] += 1
            agg["output_tokens"] += int(du.get("output_tokens") or 0)
            agg["cache_read_tokens"] += int(du.get("cache_read_input_tokens") or 0)
            agg["cost_usd"] += float(d.get("total_cost_usd") or 0)
        agg["cost_usd"] = round(agg["cost_usd"], 4)
        out = {"schema": "claude_usage_v1", "updated_at": rec["at"], "last": rec, "today": agg}
        tmp = LOG_DIR / "claude_usage.json.tmp"
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, LOG_DIR / "claude_usage.json")
    except Exception:
        pass


def _light_model_ok(exe: str, model: str) -> bool:
    cached = _CLAUDE_PROBE["light_model"]
    if cached is None or cached[0] != model:
        turns = ["--max-turns", "1"] if _supports_max_turns(exe) else []
        ok, out = _claude_probe(exe, ["-p", "ok", "--model", model, *turns])
        cached = _CLAUDE_PROBE["light_model"] = (model, ok)
        log(f"[claude] light 모델 프로브 {model}: " + ("성공" if ok else f"실패 ({out[-200:]})"))
    return cached[1]


def _max_turns_args(exe: str, light: bool) -> list[str]:
    default = CLAUDE_LIGHT_MAX_TURNS_DEFAULT if light else CLAUDE_MAX_TURNS_DEFAULT
    n = _env_int("CLAUDE_LIGHT_MAX_TURNS" if light else "CLAUDE_MAX_TURNS", default)
    if n <= 0:
        n = default
    return ["--max-turns", str(n)] if _supports_max_turns(exe) else []


MODEL_OVERRIDE_FILE = Path(__file__).with_name("model_override.json")


def model_override(task_name: str = "", text: str = "") -> str | None:
    """한시적 모델 오버라이드. model_override.json {"model","expires"(ISO),"tasks":[이름/본문 키워드]}.
    만료되면 자동으로 무시(=기본 sonnet 원복). 파일 삭제로도 즉시 원복."""
    try:
        d = json.loads(MODEL_OVERRIDE_FILE.read_text(encoding="utf-8-sig"))
        from datetime import datetime
        if datetime.now() > datetime.fromisoformat(d["expires"]):
            return None
        hay = f"{task_name}\n{text}"
        return d["model"] if any(k in hay for k in d.get("tasks", [])) else None
    except Exception:
        return None


def claude_cmd(prompt: str | None = None, light: bool = False, task_name: str = "", text: str = "") -> list[str]:
    exe = shutil.which("claude") or shutil.which("claude.cmd")
    if not exe:
        raise RuntimeError("claude CLI 를 찾지 못했습니다 (PATH 에 claude 가 있어야 합니다: npm i -g @anthropic-ai/claude-code).")
    extra = os.environ.get("CLAUDE_BRIDGE_ARGS")
    import shlex
    if extra:   # CLAUDE_BRIDGE_ARGS 는 인자를 통째로 대체한다 (모델·턴 상한 인자를 붙이지 않음)
        args = [exe, "-p", *shlex.split(extra)]
    else:
        args = [exe, "-p", "--model", CLAUDE_DEFAULT_MODEL]
        if light:
            cand = _env_str("CLAUDE_BRIDGE_LIGHT_MODEL", CLAUDE_LIGHT_MODEL_DEFAULT)
            if _light_model_ok(exe, cand):
                args[-1] = cand
            else:
                log(f"[claude] light 모델 '{cand}' 사용 불가 - '{CLAUDE_DEFAULT_MODEL}' 로 폴백 "
                    f"(CLAUDE_BRIDGE_LIGHT_MODEL 로 변경)")
        ov = None if light else model_override(task_name, text)
        if ov:
            args[args.index("--model") + 1] = ov
            log(f"[claude] 한시적 모델 오버라이드: {ov} ({task_name})")
        args += (_max_turns_args(exe, light) + (["--output-format", "json"] if _supports_output_format(exe) else [])
                 + CLAUDE_ALLOWED_ARGS)
    return args if prompt is None else args + [prompt]


def claude_env() -> dict:
    """claude 서브프로세스용 환경. 스케줄러/숨김 실행에서 비어 있을 수 있는 사용자 프로필 변수를 채운다.
    진단 결과(2026-12-03): 스케줄러 환경도 대화형과 USERPROFILE/APPDATA 가 동일했다 -> 'Not logged in' 의 원인은
    환경변수가 아니라 ~/.claude/.credentials.json 의 OAuth 토큰 만료·무효화(로그인 필요)였다.
    장기 토큰(claude setup-token)을 CLAUDE_CODE_OAUTH_TOKEN 환경변수 또는 shorts-queue\\claude-oauth-token.txt 로 주면
    갱신 경합 없이 무인 실행이 가능하다 (토큰 값은 로그에 절대 출력하지 않는다)."""
    env = dict(os.environ, PYTHONUTF8="1")
    prof = env.get("USERPROFILE") or str(Path.home())
    env.setdefault("USERPROFILE", prof)
    env.setdefault("HOME", prof)
    if os.name == "nt":
        drv, rest = os.path.splitdrive(prof)
        env.setdefault("HOMEDRIVE", drv)
        env.setdefault("HOMEPATH", rest)
        env.setdefault("APPDATA", str(Path(prof) / "AppData" / "Roaming"))
        env.setdefault("LOCALAPPDATA", str(Path(prof) / "AppData" / "Local"))
    cfg = env.get("CLAUDE_CONFIG_DIR") or str(Path(prof) / ".claude")
    if Path(cfg).is_dir():
        env["CLAUDE_CONFIG_DIR"] = cfg     # 로그인 정보(.credentials.json) 위치를 명시적으로 유지
    local_bin = str(Path(prof) / ".local" / "bin")
    if local_bin.lower() not in env.get("PATH", "").lower():
        env["PATH"] = env.get("PATH", "") + os.pathsep + local_bin
    if not env.get("CLAUDE_CODE_OAUTH_TOKEN") and QUEUE_TOKEN_FILE.exists():
        tok = QUEUE_TOKEN_FILE.read_text(encoding="utf-8-sig").strip()
        if tok:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = tok
    return env


def claude_logged_in(fh) -> bool:
    """실행 전 `claude auth status` 로 로그인 여부 확인. 아니면 task 를 소비하지 않고 대기한다."""
    try:
        r = subprocess.run([claude_cmd("x")[0], "auth", "status"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60, env=claude_env(), creationflags=NOWIN, cwd=str(ROOT))
        out = (r.stdout or "") + (r.stderr or "")
        ok = '"loggedIn": true' in out.replace("  ", " ") or '"loggedIn":true' in out.replace(" ", "")
        if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or claude_env().get("CLAUDE_CODE_OAUTH_TOKEN"):
            ok = ok or r.returncode == 0
        return ok
    except Exception as e:
        log(f"[claude] auth status 확인 실패: {e}", fh)
        return False


_AUTH_WARN_AT = 0.0


LIGHT_TASK_RE = __import__("re").compile(r"extract_sub|light|parallel|병렬", __import__("re").I)


CODE_TASK_RE = re.compile(r"_code_|code_only", re.I)          # 파일명
LANE_HEADER_RE = re.compile(r"\A﻿?(?:[ \t]*\r?\n)*(?:# 작업 \(GitHub[^\r\n]*\r?\n(?:[ \t]*\r?\n)*)?(?:#[ \t]*route:[^\r\n]*\r?\n)?[^\r\n]*?#[ \t]*lane:[ \t]*(code|side|gpu)[ \t]*(?:\r?\n|\Z)", re.I)

CODE_LOCK = threading.Lock()                 # 코드 레인 전용. HEAVY_LOCK 과 별개다
class _BoundedSide:
    """lane_side 동시 N개 제한(기본 2, WORKER_SIDE_MAX 또는 runtime_config 로 조정). locked()=가득 참 아님, 1개라도 실행 중이면 True."""
    def __init__(self, n: int, limit=None):
        self.n = max(1, n)
        self._limit = limit            # 매 진입마다 재읽기(1..10). None 이면 고정 n
        self._cv = threading.Condition()
        self._active = 0

    def _cap(self) -> int:
        if self._limit is None:
            return self.n
        try:
            return max(1, min(10, int(self._limit(self.n))))
        except Exception:
            return self.n

    def __enter__(self):
        with self._cv:
            while self._active >= self._cap():
                self._cv.wait(1.0)     # 하향/상향 변경을 1초 안에 반영
            self._active += 1
        return self

    def __exit__(self, *exc):
        with self._cv:
            self._active -= 1
            self._cv.notify_all()
        return False

    def locked(self) -> bool:
        return self._active > 0


def _side_max() -> int:
    try:
        return min(4, max(1, int(os.environ.get("WORKER_SIDE_MAX", "2"))))
    except ValueError:
        return 2


SIDE_LOCK = _BoundedSide(_side_max(), limit=lambda d: orch_bridge.side_limit(d))   # lane_side(기본 2, runtime_config 로 1..10). HEAVY_LOCK(lane_gpu)과 별개다
if orch_bridge.init(LOG_DIR):   # W3: 프로세스 간 파일 락을 얹는다(실패 시 위 기존 락 그대로). 롤백 WORKER_ORCH=0
    HEAVY_LOCK = orch_bridge.wrap(HEAVY_LOCK, "gpu")
    CODE_LOCK = orch_bridge.wrap(CODE_LOCK, "cpu_io")
    SIDE_LOCK = orch_bridge.wrap(SIDE_LOCK, "cpu_io")
SIDE_LANE_ENABLED = os.environ.get("WORKER_LANE_ROUTER", "1").strip().lower() not in ("0", "off", "false")
_LANE_ENV = str(os.environ.get("SHORTS_CODE_LANE", "")).strip()
CODE_LANE_ENABLED = _LANE_ENV.lower() not in ("0", "off", "false")
CODE_LANE_DIR = Path(_LANE_ENV if (_LANE_ENV and CODE_LANE_ENABLED) else (ROOT.parent / "shorts-maker-code-lane"))
CODE_LANE_STATE = LOG_DIR / "code_lane.json"     # 마지막 준비·푸시 결과 (실제 쓰기는 그때의 LOG_DIR 기준)
LANE_VENV_PY = ROOT / "studio" / ".venv" / "Scripts" / "python.exe"


def lane_of(name: str, data: bytes | None = None) -> str:
    """direct_script > light > code > heavy. light 는 지금 동작 100% 유지가 우선이다."""
    if data and direct_lane.is_direct_order(data):
        return "direct_script"
    if LIGHT_TASK_RE.search(name):
        return "light"
    if CODE_TASK_RE.search(name):
        return "code"
    if data:
        m = LANE_HEADER_RE.search(data[:4096].decode("utf-8-sig", "replace"))
        if m:
            kind = m.group(1).lower()
            if kind == "code":
                return "code"
            if kind == "gpu":
                return "heavy"
            if SIDE_LANE_ENABLED:      # 명시 side: 라우터보다 우선. WORKER_LANE_ROUTER=0 이면 기존 동작(heavy)
                return "side"
            return "heavy"
    if SIDE_LANE_ENABLED:
        try:
            from studio import lane_router
            body = data[:4096].decode("utf-8-sig", "replace") if data else ""
            if lane_router.route(body, name) == lane_router.LANE_SIDE:
                return "side"        # 가벼운 작업: SIDE_LOCK 으로 lane_gpu(heavy)와 병렬 1개
        except Exception:
            pass
    return "heavy"


def lane_lock(lane: str):
    """light=락 없음, code=CODE_LOCK, heavy=HEAVY_LOCK (모듈 속성을 그때그때 읽는다)."""
    if lane == "light":
        return nullcontext()
    if lane == "side":
        return SIDE_LOCK
    return CODE_LOCK if lane == "code" else HEAVY_LOCK


def task_lock(name: str):
    """기존 호출부·테스트 호환용. 이름만으로 lane 을 정한다."""
    return lane_lock(lane_of(name))


def _lane_state_update(**kw) -> None:
    p = LOG_DIR / "code_lane.json"
    try:
        cur = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    cur.update(kw, at=now())
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def lane_status_update(lane: str, state: str, task: str = "") -> None:
    """LOG_DIR/status.json 에 lane_gpu / lane_side 상태를 각각 기록 (실패 무시)."""
    p = LOG_DIR / "status.json"
    try:
        cur = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(cur, dict):
            cur = {}
    except (OSError, ValueError):
        cur = {}
    ent = cur.get(lane) if isinstance(cur.get(lane), dict) else {}
    ent.update(state=state, at=now())
    if task:
        ent["task"] = task if state == "running" else ent.get("task", "")
        if state != "running":
            ent["last"] = task
    cur[lane] = ent
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def _lane_git(args: list[str], repo: Path, timeout: int = 300) -> tuple[int, str]:
    return _git_cap(args, repo, timeout)


def code_lane_prepare(fh=None) -> Path:
    """코드 레인 worktree 를 만들거나 origin/main 으로 되돌려 재사용한다. 실패는 RuntimeError."""
    if not CODE_LANE_ENABLED:
        raise RuntimeError("SHORTS_CODE_LANE=off")
    wt = Path(CODE_LANE_DIR)
    _lane_git(["worktree", "prune"], ROOT)
    rc, out = _lane_git(["worktree", "list", "--porcelain"], ROOT)
    norm = lambda s: os.path.normcase(os.path.normpath(s))  # noqa: E731
    registered = rc == 0 and any(norm(ln[9:].strip()) == norm(str(wt))
                                 for ln in out.splitlines() if ln.startswith("worktree "))
    created = False
    if registered and wt.is_dir() and _lane_git(["rev-parse", "--git-dir"], wt)[0] == 0:
        _lane_git(["fetch", "origin", "main"], wt)          # 실패해도 치명적이지 않다
        rc, unpushed = _lane_git(["log", "--oneline", "origin/main..HEAD"], wt)
        n = len([x for x in unpushed.splitlines() if x.strip()]) if rc == 0 else 0
        if n:
            log(f"[lane] 미푸시 커밋 {n}개가 worktree 에 남아 있음(되돌리기 전 기록): {wt}", fh)
            _lane_state_update(unpushed=n)
        has_origin = _lane_git(["rev-parse", "--verify", "-q", "origin/main"], wt)[0] == 0
        if has_origin:
            _lane_git(["reset", "--hard", "origin/main"], wt)
        _lane_git(["clean", "-fd"], wt)                      # -x 금지: 무시된 캐시 보존
    else:
        _lane_git(["worktree", "remove", "--force", str(wt)], ROOT)
        if wt.is_dir() and not any(wt.iterdir()):
            wt.rmdir()
        base = "origin/main" if _lane_git(["rev-parse", "--verify", "-q", "origin/main"], ROOT)[0] == 0 else "HEAD"
        rc, out = _lane_git(["worktree", "add", "--detach", str(wt), base], ROOT)
        if rc != 0:
            raise RuntimeError(f"worktree add 실패: {out.strip()[-200:]}")
        created = True
    rc, head = _lane_git(["rev-parse", "HEAD"], wt)
    _lane_state_update(path=str(wt), head=head.strip(), created=created)
    return wt


def code_lane_finalize(wt: Path, task_name: str, fh=None) -> dict:
    """코드 레인 변경을 커밋하고 git_push.lock 안에서 rebase·push 한다. push 실패는 task 실패가 아니다."""
    res: dict = {"push_ok": False, "commits": 0, "head": "", "error": ""}

    def g(*a):
        return _git_cap(list(a), wt, 300)

    try:
        g("add", "-A", "--", ".", ":(exclude)queue")
        if g("diff", "--cached", "--quiet")[0] != 0:
            rc, out = g("commit", "-m", f"lane(code): {task_name}")
            if rc != 0:
                raise RuntimeError(f"commit 실패: {out.strip()[-200:]}")
        rc, cnt = g("rev-list", "--count", "origin/main..HEAD")
        res["commits"] = int(cnt.strip() or 0) if rc == 0 and cnt.strip().isdigit() else 0
        with gitlock.push_lock(ROOT):
            for attempt in range(2):
                g("fetch", "origin", "main")
                rc, out = g("rebase", "origin/main")
                if rc != 0:
                    g("rebase", "--abort")
                    raise RuntimeError(f"rebase 실패: {out.strip()[-200:]}")
                rc, out = g("push", "origin", "HEAD:main")
                if rc == 0:
                    res["push_ok"] = True
                    break
                res["error"] = f"push 거부: {out.strip()[-200:]}"
        if not res["push_ok"]:
            raise RuntimeError(res["error"] or "push 실패")
        res["error"] = ""
    except Exception as e:
        res["error"] = res["error"] or str(e)
    res["head"] = g("rev-parse", "HEAD")[1].strip()
    _lane_state_update(**res)
    if res["push_ok"]:
        log(f"[lane] 코드 push 완료 {res['head'][:10]}", fh)
    else:
        log(f"[lane] 코드 push 실패 — worktree 에 커밋 남음: {res['error']} ({wt})", fh)
    return res


class _NoProgress:
    """가벼운(병렬) task 는 progress.json 을 건드리지 않는다."""
    def update(self, *a, **k): pass
    def done(self, *a, **k): pass
    def fail(self, *a, **k): pass


def is_claude_limit(rc, text, stderr, meta) -> bool:
    """claude 가 '실패'했고 그 이유가 한도일 때만 True. 성공(rc 0, is_error 거짓)은 본문에 어떤 단어가 있어도 False."""
    meta = meta or {}
    if rc == 0 and not meta.get("is_error"):
        return False
    if meta.get("api_error_status") == 429:
        return True
    blob = f"{text}\n{stderr}\n{meta.get('subtype')}\n{meta.get('result')}"
    return any(p.search(blob) for p in LIMIT_PATTERNS)


_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_RESET_RE = re.compile(r"resets?\s+(?:(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.I)


def parse_reset_minutes(text, now=None) -> int | None:
    """'resets 3:45pm' / 'resets Mon 12:00am' → 지금부터 남은 분(1..CLAUDE_LIMIT_MAX_MIN). 못 읽으면 None."""
    from datetime import timedelta
    for m in _RESET_RE.finditer(text or ""):
        wd, hh, mm, ap = m.group(1), int(m.group(2)), m.group(3), (m.group(4) or "").lower()
        if not mm and not ap:
            continue                                  # 'resets 5' 같은 모호한 숫자는 시각으로 보지 않는다
        if ap:
            if not 1 <= hh <= 12:
                continue
            hh = hh % 12 + (12 if ap == "pm" else 0)
        if hh > 23 or int(mm or 0) > 59:
            continue
        now = now or datetime.now()
        t = now.replace(hour=hh, minute=int(mm or 0), second=0, microsecond=0)
        if wd:
            t += timedelta(days=(_WEEKDAYS.index(wd.lower()) - now.weekday()) % 7)
            if t <= now:
                t += timedelta(days=7)
        elif t <= now:
            t += timedelta(days=1)
        return max(1, min(CLAUDE_LIMIT_MAX_MIN, int((t - now).total_seconds() // 60) + 1))
    return None


def note_limit(text, meta=None) -> dict:
    """한도 상태 파일을 원자적으로 기록한다. 예외는 삼킨다."""
    from datetime import timedelta
    hint = _RESET_RE.search(text or "")
    minutes = parse_reset_minutes(text) or CLAUDE_LIMIT_COOLDOWN_MIN
    t = datetime.now()
    st = {"schema": "claude_limit_v1", "active": True, "detected_at": t.strftime("%Y-%m-%d %H:%M:%S"),
          "reset_hint": hint.group(0).strip() if hint else "", "kind": "usage_limit",
          "until": (t + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")}
    try:
        p = LOG_DIR / CLAUDE_LIMIT_STATE_NAME
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass
    return st


def limit_active() -> dict | None:
    p = LOG_DIR / CLAUDE_LIMIT_STATE_NAME
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
        if st.get("active") and datetime.strptime(st["until"], "%Y-%m-%d %H:%M:%S") > datetime.now():
            return st
    except Exception:
        pass
    clear_limit()
    return None


def clear_limit() -> None:
    try:
        (LOG_DIR / CLAUDE_LIMIT_STATE_NAME).unlink(missing_ok=True)
    except Exception:
        pass


def _run_fallback(text: str, fh, pg, root: Path | None = None, name: str = "") -> dict:
    from studio import fallback_coder           # 지연 import — 워커 시작 비용 0
    ok, detail = fallback_coder.available()
    if not ok:
        return {"ok": False, "available": False, "error": f"백업 제공자 없음({detail})", "label": "", "turns": 0}
    pg.update(20, "백업 코더 실행 중")
    r = fallback_coder.run(text, root=root or ROOT, log=lambda m: log(m, fh))
    try:
        with (LOG_DIR / CLAUDE_FALLBACK_USAGE_NAME).open("a", encoding="utf-8") as uf:
            uf.write(json.dumps({"at": now(), "task": name, "provider": r.get("provider"), "model": r.get("model"),
                                 "turns": r.get("turns"), "seconds": round(r.get("seconds") or 0, 1),
                                 "ok": r.get("ok")}, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return {**r, "available": True}


def _fallback_enabled() -> bool:
    return (os.environ.get("CLAUDE_FALLBACK") or "1").strip() != "0"


def process_task(q: Path, f: Path, fh, light: bool = False, result: dict | None = None, lane: str = "heavy") -> bool:
    """태스크 종료 직후 process_events.jsonl 에 1줄 기록(실패해도 무영향). 본 로직은 _process_task_impl."""
    result = {} if result is None else result
    t0 = time.time()
    _board_start(q, f)
    ok = False
    try:
        ok = bool(_process_task_logged(q, f, fh, light, result, lane, t0))
        return ok
    finally:
        _board_end(q, f, ok, result.get("rc"), time.time() - t0)


def _template_of(head: str) -> str:
    """작업 지시서 머리말(맨 앞 '#' 줄들)의 `# template: 이름` 을 읽는다(없으면 ""). 실행 기록의 템플릿별 성공률용."""
    if not head:
        return ""
    try:
        pattern = re.compile(r"^\s*#\s*template\s*:\s*(\S*)", re.IGNORECASE)
        for line in head.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if not stripped.startswith("#"):
                return ""
            match = pattern.match(line)
            if match:
                return match.group(1)[:40]
        return ""
    except Exception:  # noqa: BLE001
        return ""


def _process_task_logged(q, f, fh, light, result, lane, t0) -> bool:
    try:  # 처리 중 파일이 이동될 수 있어 헤더는 먼저 읽는다
        _head = f.read_text(encoding="utf-8", errors="replace")[:2000]
    except Exception:
        _head = ""
    ok = _process_task_impl(q, f, fh, light=light, result=result, lane=lane)
    try:
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location("_log_event", ROOT / "tools" / "log_event.py")
        log_event = _ilu.module_from_spec(_sp)
        _sp.loader.exec_module(log_event)
        n = f.name.lower()
        track = next((t for t, k in (("econ", "econ"), ("livingpick", "living"), ("blog", "blog"),
                                      ("deskdive", "desk"), ("3d", "3d")) if k in n), "infra")
        stage = next((s for s in ("fetch", "script", "fact_gate", "tts", "render", "qa", "publish") if s in n), "unknown")
        if ok:
            res, why = "pass", ""
        else:
            res, why = ("fail" if result.get("executed") else "blocked"), str(result.get("reason") or "")[:80]
        log_event.append_event(task_id=f.stem, track=track, stage=stage, result=res, reason_code=why,
                               template=_template_of(_head), elapsed_s=time.time() - t0, model=os.environ.get(
                                   "CLAUDE_BRIDGE_LIGHT_MODEL" if light or lane == "light" else "CLAUDE_BRIDGE_MODEL", "sonnet"))
    except Exception:
        pass
    if result.get("executed"):
        _relay_pickle_room(f, result, time.time() - t0)  # 🤝 피클↔클로 방(텔레그램 전용, [DONE] 무음 규칙과 무관)
        _reply_to_topic(_head, ok, result)  #`# reply_topic: <ID>` 주문은 결과 요약을 그 방으로 회신
        if _smart_pickle_ok(result.get("rc"), _head, result):
            _notify_pickle(f.stem, result.get("rc"), time.time() - t0)
            if result.get("rc") in (0, "0") and _wants_pickle_header(_head):
                _notify_ops_done(f.stem, result.get("rc"), time.time() - t0, _board_label(f))  # 최종 완료는 피클+운영 로그 동시
        else:
            _pickle_log(f"skip {f.stem[-12:]} smart-notify routine-done (ops log only)")
            _notify_ops_done(f.stem, result.get("rc"), time.time() - t0, _board_label(f))
    else:  # 실행 전 종료 task 도 흔적을 남긴다(로그 누락처럼 보이던 원인)
        _pickle_log(f"skip {f.stem[-12:]} not-executed reason={str(result.get('reason') or '')[:60]}")
    return ok


def _relay_pickle_room(f: Path, result: dict, elapsed: float) -> None:
    """TG_TOPIC_PICKLE_CLAUDE 방에 완료 요약 중계(비차단 스레드). 예외 없음."""
    try:
        label = _board_label(f)
        out_text = str(result.get("out_text") or result.get("reason") or "")

        def _go():
            try:
                sys.path.insert(0, str(ROOT / "tools"))
                try:
                    import tg_pickle_claude_relay as _relay
                finally:
                    if str(ROOT / "tools") in sys.path:
                        sys.path.remove(str(ROOT / "tools"))
                _relay.relay_done(label, result.get("rc"), elapsed, out_text)
            except Exception:
                pass
        threading.Thread(target=_go, daemon=True, name="pickle_room").start()
    except Exception:
        pass


def _tg_session_mod(head: str):
    """헤더에 `# resume_session: pickle_claude` 가 있으면 tools/tg_claude_session 모듈, 아니면 None. 예외 없음."""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import tg_claude_session as _m
        finally:
            if str(ROOT / "tools") in sys.path:
                sys.path.remove(str(ROOT / "tools"))
        return _m if _m.wants_session(head) else None
    except Exception:
        return None


def _split_reply(text: str, limit: int = 3500, max_parts: int = 6) -> list[str]:
    """긴 회신을 줄바꿈 경계에서 limit 자 이하로 나눈다. 2개 이상이면 `(1/3)` 표시. max_parts 초과분은 마지막 조각에 안내만 붙인다."""
    text = (text or "").strip() or "(빈 회신)"
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for ln in text.splitlines(keepends=True):
        while len(ln) > limit:                       # 한 줄이 한도보다 길면 강제 분할
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(ln[:limit])
            ln = ln[limit:]
        if len(cur) + len(ln) > limit:
            parts.append(cur)
            cur = ""
        cur += ln
    if cur:
        parts.append(cur)
    if len(parts) > max_parts:
        parts = parts[:max_parts]
        parts[-1] = parts[-1][: limit - 40].rstrip() + "\n…(이하 생략, 전문은 로그 참고)"
    n = len(parts)
    return [f"({i + 1}/{n})\n{p.strip()}" for i, p in enumerate(parts)]


def _reply_to_topic(head: str, ok: bool, result: dict) -> bool:
    """헤더 `# reply_topic: <숫자>` 가 있으면 결과 요약(한글, 최대 1000자)을 그 텔레그램 토픽에 회신. 예외 없음."""
    try:
        m = next((re.match(r"^\s*#\s*reply_topic\s*:\s*(\d+)\s*$", ln, re.I) for ln in (head or "").splitlines()[:30]
                  if re.match(r"^\s*#\s*reply_topic\s*:\s*\d+\s*$", ln, re.I)), None)
        if not m:
            return False
        body = (result.get("out_text") or "").strip() or str(result.get("reason") or "").strip() or "(결과 본문 없음)"
        text = (f"✅ 완료\n{body}" if ok else f"❌ 실패(rc={result.get('rc')})\n{body}")
        _sm = _tg_session_mod(head)
        if _sm:   # 1174 연속 세션 회신은 [피클↔클로] 태그를 붙인다
            text = f"{_sm.TAG} {text}"
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import telegram_notify as _tn
        finally:
            if str(ROOT / "tools") in sys.path:
                sys.path.remove(str(ROOT / "tools"))
        parts = _split_reply(text)   # 예전엔 1000자에서 잘렸다 → 텔레그램 한도(4096) 안에서 여러 개로 나눠 보낸다
        sent = all([bool(_tn.send_text(p, thread_id=int(m.group(1)))) for p in parts])
        if not sent:
            _pickle_log("reply_topic 전송 실패(send_text False)")
        _record_direct_history(head, ok, body)
        return sent
    except Exception as exc:
        try:
            _pickle_log(f"reply_topic 예외 {type(exc).__name__}")
        except Exception:
            pass
        return False


def _record_direct_history(head: str, ok: bool, body: str) -> None:
    """`# direct_q:` 헤더가 있는 클로 직통 주문만 최근 3쌍 히스토리에 기록. 예외 없음."""
    try:
        q = next((re.sub(r"^\s*#\s*direct_q\s*:\s*", "", ln) for ln in (head or "").splitlines()[:30]
                  if re.match(r"^\s*#\s*direct_q\s*:", ln, re.I)), None)
        if not q or not ok:
            return
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import claude_direct_history as _h
        finally:
            if str(ROOT / "tools") in sys.path:
                sys.path.remove(str(ROOT / "tools"))
        _h.append(q, body)
    except Exception:
        pass


_HUMAN_KEYS = ("needs_login", "need_human", "2fa", "2단계", "인증 필요", "trust", "권한 거부", "permission denied")


def _needs_human(result) -> bool:
    """result 의 reason/out_text 에 사람 개입 필요 신호(로그인·2FA·Trust·권한)가 있는가."""
    if not isinstance(result, dict):
        return False
    text = f"{result.get('reason') or ''} {(result.get('out_text') or '')[-600:]}".lower()
    return any(k in text for k in _HUMAN_KEYS)


def _smart_pickle_ok(rc, head: str, result: dict | None = None) -> bool:
    """WORKER_SMART_NOTIFY(기본 1): 사람 개입 예외·최종 실패(rc!=0)·`# notify: pickle` 만 피클 알림, 나머지는 운영 로그만.
    1차 auto_diag 로 넘어간 실패(result['auto_diag_pending'])는 무음. 0이면 기존 동작(전부 알림)."""
    if (os.environ.get("WORKER_SMART_NOTIFY") or "1").strip() == "0":
        return True
    if _needs_human(result):
        return True
    if rc not in (0, "0"):
        return not (isinstance(result, dict) and result.get("auto_diag_pending"))
    for ln in (head or "").splitlines()[:30]:
        if re.match(r"^\s*#\s*notify\s*:\s*pickle\s*$", ln, re.I):
            return True
    return False


def _wants_pickle_header(head: str) -> bool:
    return any(re.match(r"^\s*#\s*notify\s*:\s*pickle\s*$", ln, re.I) for ln in (head or "").splitlines()[:30])


# ---- 운영 로그 방 실시간 누적 로그(시작·완료·실패마다 1줄 새 메시지, edit 안 함) ----
_BOARD_LOCK = threading.Lock()
_BOARD_ACTIVE: dict = {}


def _board_label(f: Path) -> str:
    """순수 한글 작업명: `# title:`(없으면 본문 첫 한글 줄, 그래도 없으면 '작업'). 파일명·해시는 쓰지 않는다. 예외 없음."""
    try:
        body = None
        for ln in Path(f).read_text(encoding="utf-8", errors="replace")[:3000].splitlines():
            if ln.lower().startswith("# title:"):
                t = re.sub(r"^[^0-9A-Za-z가-힣]+", "", ln.split(":", 1)[1].strip())
                if t:
                    return t[:24]
            elif body is None and not ln.lstrip().startswith("#") and re.search(r"[가-힣]", ln):
                body = re.sub(r"^[^0-9A-Za-z가-힣]+", "", ln.strip())
        if body:
            return body[:24]
    except Exception:
        pass
    return "작업"


def _board_text(state: str, name: str, active: int, pending: int, running=None) -> str:
    return f"{state}: {name[:24]} | 실행 {active} · 대기 {pending}"


def _board_send(text: str) -> bool:
    """TG_TOPIC_OPS 에 새 메시지 1줄 전송. 예외 없음."""
    try:
        import importlib.util as _u
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import event_router
        finally:
            if str(ROOT / "tools") in sys.path:
                sys.path.remove(str(ROOT / "tools"))
        sp = _u.spec_from_file_location("telegram_notify", ROOT / "tools" / "telegram_notify.py")
        tn = _u.module_from_spec(sp)
        sp.loader.exec_module(tn)
        auth, cid = tn._creds()
        if not auth or not cid:
            return False
        tid = event_router.topic_thread_id({"topic": "ops"}, tn)
        body = {"chat_id": cid, "text": text}
        if tid:
            body["message_thread_id"] = tid
        req = urllib.request.Request(tn.API.format(token=auth, method="sendMessage"),
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return bool(json.loads(r.read()).get("ok"))
    except Exception:
        return False


def _board_log(q: Path, f: Path, state: str, label: str = "") -> None:
    """상태 변동 1줄을 비차단 스레드로 전송(순서는 락으로 보장). 예외 없음."""
    try:
        active = len(_BOARD_ACTIVE)
        try:
            pending = max(0, len(list(Path(q).glob("claude_task_*.txt"))) - active)
        except Exception:
            pending = 0
        text = _board_text(state, label or _board_label(f), active, pending)

        def _go():
            try:
                with _BOARD_LOCK:
                    _board_send(text)
            except Exception:
                pass
        threading.Thread(target=_go, daemon=True, name="ops_log").start()
    except Exception:
        pass


def _board_start(q: Path, f: Path) -> None:
    try:
        _BOARD_ACTIVE[f.name] = _board_label(f)
    except Exception:
        pass
    _board_log(q, f, "▶ 시작", _BOARD_ACTIVE.get(f.name, ""))


def _board_end(q: Path, f: Path, ok: bool = True, rc=None, elapsed: float = 0.0) -> None:
    label = ""
    try:
        label = _BOARD_ACTIVE.pop(f.name, "")
    except Exception:
        pass
    state = f"✅ 완료({int(elapsed)}s)" if ok else f"❌ 실패(rc={rc if rc is not None else '?'})"
    _board_log(q, f, state, label)


def _notify_ops_done(task_id: str, rc, elapsed: float, label: str = "") -> bool:
    """smart-notify 가 건너뛴 일반 [DONE] 을 텔레그램 ⚙️ 운영 로그(TG_TOPIC_OPS)에 1줄만 보낸다.
    텔레그램 어댑터만 사용(GitHub #1 스팸 방지). 비차단 스레드, 절대 예외를 내지 않는다."""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import event_router
        finally:
            if str(ROOT / "tools") in sys.path:
                sys.path.remove(str(ROOT / "tools"))
        name = label or "작업"
        line = (f"✅ 완료({int(elapsed)}s): {name}" if rc in (0, "0")
                else f"❌ 실패(rc={rc}): {name}")
        event_router.emit_event("ops", task_id, [line], "worker", topic="ops",
                                event_id=f"{task_id}_routine_done", adapters=("telegram",))
        return True
    except Exception:
        return False


def _pickle_log(msg: str) -> None:
    """worker.log 에 [pickle-notify] 1줄. 실패해도 조용히 넘어간다."""
    try:
        with open(LOG_DIR / "worker.log", "a", encoding="utf-8") as fh:
            fh.write(f"[{now()}] [pickle-notify] {msg}\n")
    except Exception:
        pass


def _notify_pickle(task_id: str, rc, elapsed: float, runner=subprocess.Popen) -> bool:
    """WORKER_NOTIFY_PICKLE=1(os.environ 또는 studio/.env)일 때 피클 창에 1줄 알림. 절대 예외를 내지 않는다.
    분리 자식 프로세스로 보내고(워커 비차단, 15초 후 자체 종료), WORKER_PICKLE_CHILD 로 재귀를 막는다.
    성공·실패 사유는 worker.log 에 `[pickle-notify] ok|fail ...` 1줄로 남긴다(자식도 결과를 직접 기록)."""
    try:
        if os.environ.get("WORKER_PICKLE_CHILD"):
            _pickle_log(f"skip {task_id[-12:]} pickle-child-recursion-guard")
            return False
        flag = os.environ.get("WORKER_NOTIFY_PICKLE")
        if flag is None:
            sys.path.insert(0, str(ROOT / "tools"))
            try:
                import tg_pickle_direct as _tpd
                flag = _tpd._env().get("WORKER_NOTIFY_PICKLE", "")
            finally:
                if str(ROOT / "tools") in sys.path:
                    sys.path.remove(str(ROOT / "tools"))
        if str(flag).strip() != "1":
            _pickle_log(f"fail {task_id[-12:]} disabled (WORKER_NOTIFY_PICKLE!=1)")
            return False
        line = f"[DONE] {task_id[-12:]} rc={rc} {elapsed:.0f}s"
        code = ("import sys,threading,os,time,traceback;sys.path.insert(0,sys.argv[1]);"
                "lp,tid=sys.argv[3],sys.argv[4]\n"
                "def w(m):\n"
                "    open(lp,'a',encoding='utf-8').write(time.strftime('[%Y-%m-%d %H:%M:%S] ')+'[pickle-notify] '+m+'\\n')\n"
                "threading.Timer(15,lambda:(w('fail '+tid+' timeout15s'),os._exit(0))).start()\n"
                "try:\n"
                "    import tg_pickle_direct as t\n"
                "    r=t._cua_type(sys.argv[2])\n"
                "    w(('ok ' if r else 'fail enter-not-pressed ')+tid)\n"
                "except BaseException as e:\n"
                "    w('fail '+tid+' '+type(e).__name__+': '+str(e)[:150].replace(chr(10),' '))\n"
                "os._exit(0)\n")
        runner([sys.executable, "-c", code, str(ROOT / "tools"), line, str(LOG_DIR / "worker.log"), task_id[-12:]],
               env={**os.environ, "WORKER_PICKLE_CHILD": "1"}, cwd=str(ROOT),
               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
               creationflags=NOWIN)
        _pickle_log(f"spawned {task_id[-12:]}")
        return True
    except Exception as e:
        _pickle_log(f"fail {task_id[-12:]} spawn {type(e).__name__}: {str(e)[:150]}")
        return False


def _process_task_impl(q: Path, f: Path, fh, light: bool = False, result: dict | None = None, lane: str = "heavy") -> bool:
    """result 를 주면 {"executed", "rc", "reason"} 를 채운다. executed = 파일을 done/ 으로 옮기고 실행 단계에 들어갔는가."""
    light = light or lane == "light"
    result = {} if result is None else result
    result.update(executed=False, rc=None, reason="")
    try:
        _head = f.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        _head = ""
    if direct_lane.is_direct_order(_head):
        return process_direct_lane(q, f, fh, result=result)      # #386: claude 대신 직행 스크립트 레인
    global _AUTH_WARN_AT, QUEUE_TOKEN_FILE
    QUEUE_TOKEN_FILE = q / "claude-oauth-token.txt"
    name = f.stem
    if not claude_logged_in(fh):
        if time.time() - _AUTH_WARN_AT > 600:  # 10분에 한 번만 로그
            _AUTH_WARN_AT = time.time()
            log(f"[claude] 로그인 필요 - task 대기: {name}. 터미널에서 `claude` 실행 후 /login 하세요 "
                f"(또는 `claude setup-token` 토큰을 shorts-queue\\claude-oauth-token.txt 에 저장). 로그인되면 자동 실행됩니다.", fh)
        result["reason"] = "클로드 로그인 필요"
        return False
    wt = None
    if lane == "code":
        try:
            wt = code_lane_prepare(fh)
        except Exception as e:
            log(f"[lane] 2차선 준비 실패 - 실행 보류(재시도): {e}", fh)
            result["reason"] = f"2차선 준비 실패: {e}"
            return False                      # executed 는 False 그대로
    work = wt or ROOT
    done = q / "done"
    done.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = done / f"{stamp}_{f.name}"
    try:
        if f.stat().st_size > TASK_MAX_BYTES:
            raise RuntimeError(f"task 파일이 너무 큽니다 (>{TASK_MAX_BYTES} bytes)")
        text = f.read_text(encoding="utf-8-sig").strip()
        if len(text.encode("utf-8")) > 60000:
            raise RuntimeError(f"지시서가 너무 큽니다 ({len(text.encode('utf-8'))} bytes) — 25,000자 이하로 나눠 올리세요.")
        shutil.move(str(f), str(dst))          # 먼저 옮겨서 중복 실행을 막는다
    except Exception as e:
        log(f"task 이동/읽기 실패, 다음 주기에 재시도: {e}", fh)
        result["reason"] = f"task 이동/읽기 실패: {e}"
        return False
    result["executed"] = True
    log(f"=== 클로드 task 시작: {name} ===", fh)
    t0 = time.time()
    _emit_start(name)
    res_log = done / f"{stamp}_{name}_result.log"
    pg = _NoProgress() if light else Progress(name, q)
    pg.update(0, "작업 지시서 접수")
    try:
        if not text:
            raise RuntimeError("task 파일이 비어 있습니다.")
        pg.update(5, "git 스냅샷")
        if not light and not snapshot(name, fh, root=work):   # 가벼운 병렬 task 는 코드를 안 고치므로 스냅샷 생략(git 락 충돌 방지)
            raise RuntimeError("git 스냅샷 실패 - 안전을 위해 실행하지 않습니다.")
        if orch_bridge.wants_free(text, lane):   # route: free → 무료 체인 먼저, 실패 시 아래 claude 경로로 폴백
            fr = orch_bridge.run_free(text)
            if fr:
                res_log.write_text(f"[{now()}] task {name} (free:{fr[0]}, {time.time() - t0:.0f}s)\n\n---- stdout ----\n{fr[1]}\n", encoding="utf-8")
                result["rc"] = 0
                log(f"=== free task 완료: {name} [{fr[0]}] ({time.time() - t0:.0f}s) ===", fh)
                pg.done(f"무료 완료 ({fr[0]})")
                _emit("done", name, [f"{name} 무료({fr[0]}) 완료"])
                return True
            log(f"[free] 무료 체인 실패 — claude 폴백: {name}", fh)
        log("(2) claude -p 실행", fh)
        pg.update(10, "클로드 작업 중 (끝나면 100%)")
        fb_on = _fallback_enabled()
        lim = limit_active() if fb_on else None
        limited, r = bool(lim), None
        if lim:
            log(f"[claude] 한도 대기 중({lim.get('reset_hint') or '리셋 미상'}, ~{lim.get('until')}) — 백업으로 시작: {name}", fh)
        else:
            cmd = claude_cmd(light=light, task_name=name, text=text)
            env = claude_env()
            if wt is not None:
                env.update(SHORTS_LANE="code", SHORTS_MAIN_ROOT=str(ROOT), SHORTS_WORKTREE=str(wt),
                           GIT_PUSH_LOCK_FILE=str(gitlock.lock_path(ROOT)))
                if LANE_VENV_PY.exists():
                    env["PATH"] = str(LANE_VENV_PY.parent) + os.pathsep + env.get("PATH", "")
            _sess = _tg_session_mod(text)   # 🤝 1174 전용 연속 세션(`# resume_session: pickle_claude`), 그 외 task 는 None
            _sid = _sess.load() if _sess else None

            def _run(c):
                return run_bounded(c, input_text=text, timeout=CLAUDE_TIMEOUT, warn_after=CLAUDE_WARN_SEC,
                                   on_warn=lambda el: (log(f"[경보] task {name} 가 {el/60:.0f}분째 실행 중 — 정체 의심(하드 타임아웃 {CLAUDE_TIMEOUT//3600}h)", fh),
                                       _emit("stuck", name, [f"{name} {el/60:.0f}분째 실행 중", "정체 의심"], "로그 확인")),
                                   cwd=str(work), env=env, creationflags=NOWIN)
            r = _run(cmd + ["--resume", _sid] if _sid else cmd)
            if _sid and r.returncode != 0:   # 세션이 사라졌거나 깨졌으면 비우고 새 세션으로 1회 재시도
                log(f"[claude] 1174 세션 resume 실패(rc={r.returncode}) — 새 세션으로 재시도", fh)
                _sess.clear()
                r = _run(cmd)
            result["rc"] = r.returncode
            out_text, meta = parse_claude_output(r.stdout)
            if _sess and r.returncode == 0:
                _sess.save(meta.get("session_id"))
            result["out_text"] = (out_text or "")[-3000:]
            if fb_on and is_claude_limit(r.returncode, out_text, r.stderr, meta):
                limited, lim = True, note_limit(out_text or r.stderr or "", meta)
                log(f"[claude] 한도 감지({lim.get('reset_hint') or '리셋 미상'}) — 백업 전환: {name}", fh)
            elif fb_on and r.returncode == 0:
                clear_limit()
        if limited:
            fb = _run_fallback(text, fh, pg, root=work, name=name)
            if not fb.get("available"):
                result.update(executed=False, reason=f"클로드 한도 대기 + {fb['error']}")
                try:
                    shutil.move(str(dst), str(f))          # 큐에 남겨 다음 주기에 재시도
                except Exception:
                    pass
                log(f"[claude] {result['reason']} — 시도 횟수 없이 다음 주기에 재시도", fh)
                return False
            result["fallback"] = fb["label"]
            steps = " / ".join(f"{s['turn']} {s['tool']}" + (f"({s['args'].get('path') or s['args'].get('cmd') or ''})"
                               if s["tool"] in ("read", "write", "edit", "run", "list", "grep") else "")
                               for s in fb.get("steps", []))
            res_log.write_text(
                f"[{now()}] task {name} (백업 {fb['label'].strip('[]')}, {fb['turns']}턴 {fb['seconds']:.0f}s)\n"
                f"---- fallback ----\n{fb['label']}\nok: {fb['ok']} · 오류: {fb.get('error') or '-'}\n단계: {steps}\n"
                f"diff:\n{fb.get('diff') or '(없음)'}\n---- 지시서 ----\n{text}\n", encoding="utf-8")
            if fb["ok"]:
                pg.done(f"백업 완료 ({fb['seconds']:.0f}초)")
                log(f"=== 백업 task 완료: {name} {fb['label']} ({fb['seconds']:.0f}s) ===", fh)
                return True
            raise RuntimeError(f"백업 코더 실패: {fb['error']}")
        model, mt = _model_of(cmd), _max_turns_of(cmd)
        uline = usage_line(meta, model, mt) if meta else "usage: (json 출력 아님 - 기록 없음)"
        res_log.write_text(f"[{now()}] task {name} (코드 {r.returncode}, {time.time() - t0:.0f}s)\n\n"
                           f"---- usage ----\n{uline}\n"
                           f"---- stdout ----\n{out_text}\n---- stderr ----\n{r.stderr}\n", encoding="utf-8")
        record_claude_usage(name, r.returncode, time.time() - t0, model, mt, meta)
        if r.returncode != 0:
            raise RuntimeError(f"claude 종료 코드 {r.returncode}\n{(r.stderr or out_text)[-1500:]}")
        if wt is not None:
            fin = code_lane_finalize(wt, name, fh)      # push 실패는 task 실패가 아니다(결과 로그에만 남긴다)
            with res_log.open("a", encoding="utf-8") as lf:
                lf.write(f"---- lane(code) ----\n{json.dumps(fin, ensure_ascii=False)}\n")
        log(f"=== 클로드 task 완료: {name} ({time.time() - t0:.0f}s) -> done\\{res_log.name} ===", fh)
        pg.done(f"완료 ({time.time() - t0:.0f}초)")
        _emit("done", name, [f"{name} 완료 ({time.time() - t0:.0f}초)"])
        return True
    except Exception as e:
        result["reason"] = str(e).splitlines()[0] if str(e) else type(e).__name__
        log(f"=== 클로드 task 실패: {name}: {e} ===", fh)
        pg.fail(f"실패: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
        _emit("error", name, [f"{name} 실패", result["reason"][:200]], "failed 로그 확인")
        (q / "failed").mkdir(exist_ok=True)
        (q / "failed" / f"{name}_error.log").write_text(
            f"[{now()}] task {name} 실패\n\n{e}\n\n{traceback.format_exc()}", encoding="utf-8")
        return False


def stable_tasks(q: Path, seen: dict, skip: set) -> list[Path]:
    ready = []
    for f in sorted(q.glob("claude_task_*.txt")):
        if f.name in skip:
            continue
        try:
            st = f.stat()
        except OSError:
            continue
        sig = (st.st_size, st.st_mtime_ns)
        if seen.get(f.name) == sig and st.st_size > 0:
            ready.append(f)
        seen[f.name] = sig
    return ready


_LOCK_FH = None


def acquire_lock() -> bool:
    """워커 중복 실행 방지 (스케줄러·수동 실행이 겹쳐도 하나만). 프로세스가 끝나면 OS 가 자동 해제."""
    global _LOCK_FH
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(LOG_DIR / "worker.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return False
    _LOCK_FH = fh
    return True


def imported_by_store(f: Path) -> bool:
    """단일 큐가 이미 가져간 드라이브 파일(그대로 남아 있음)은 --no-git-store 로 되돌려도 다시 돌리지 않는다."""
    try:
        rec = json.loads((LOG_DIR / "legacy_import.json").read_text(encoding="utf-8")).get(str(f))
        s = f.stat()
        return bool(rec and rec.get("imported") and rec.get("sig") == f"{s.st_size}:{s.st_mtime_ns}")
    except (OSError, ValueError):
        return False


def git_sync_enabled() -> bool:
    """WORKER_GIT_SYNC=1 일 때만 poll 이 원격 git 을 건드린다(기본 0)."""
    return os.environ.get("WORKER_GIT_SYNC", "0").strip() == "1"


def run_store(a, q: Path | None, fh) -> int:
    """#190: GitHub 단일 큐 루프."""
    from studio.queue.heartbeat import Heartbeat
    from studio.queue.runner import StoreRunner
    from studio.queue.store import GitQueueStore
    hb = Heartbeat(LOG_DIR / "heartbeat.json", mirror=(q / "rendered") if q else None)
    # poll 은 로컬 큐 스캔·등록만(목표 <2초). 원격 git pull/push 는 WORKER_GIT_SYNC=1 일 때만 켜진다(백업은 tools/git_backup_push.py 05:00).
    store = GitQueueStore(git=None if git_sync_enabled() else False, log=lambda m: log(m, fh), local_dir=LOG_DIR)
    if not git_sync_enabled():
        log("[queue] WORKER_GIT_SYNC=0 -> poll 에서 원격 git 호출 안 함(로컬 전용)", fh)
    run = StoreRunner(sys.modules[__name__], store, hb, q, fh, a.bridge, local_dir=LOG_DIR)
    log("단일 큐(git-store) 켜짐: 저장소 queue/ (60s 마다 확인)", fh)
    if not a.once:
        run.beater.tick()
        run.beater.start()
    try:
        while True:
            try:
                if q is None:
                    q = run.drive_q = find_queue(a.queue)
                run.step(a.once)
            except Exception as e:      # 큐 오류가 워커를 죽이지 않게
                log(f"[queue] 오류(무시하고 계속): {type(e).__name__}: {e}", fh)
                run.beater.tick()
            if a.once:
                break
            if not run.keys and check_restart(fh):
                return RESTART_EXIT
            if not run.keys:
                _comfy_idle_check(fh)
            time.sleep(max(5, int(os.environ.get("WORKER_STORE_POLL", "15"))))   # 60s 고정이던 폴링 단축(#8087776419)
    except KeyboardInterrupt:
        log("종료", fh)
    return 0


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.worker", description="구글 드라이브 shorts-queue 감시 워커")
    ap.add_argument("--queue", default=None, help="shorts-queue 폴더 (생략하면 자동 탐색)")
    ap.add_argument("--interval", type=int, default=DEFAULT_POLL)
    ap.add_argument("--bridge", action="store_true",
                    help="claude_task_*.txt 를 감지하면 git 스냅샷 후 `claude -p` 로 실행 (주의: 드라이브 폴더에 쓸 수 있는 사람이 이 PC 에서 코드를 실행시킬 수 있음)")
    ap.add_argument("--no-git-queue", action="store_true", help="GitHub queue/orders/ 이중화 감시 끄기")
    ap.add_argument("--git-dry-run", action="store_true", help="GitHub 큐를 한 번 확인해 실행 예정 목록만 출력하고 끝냄(실행 안 함)")
    ap.add_argument("--git-interval", type=int, default=GITQ_INTERVAL)
    ap.add_argument("--git-store", dest="git_store", action="store_true", default=True, help="GitHub 단일 큐 상태머신 (기본 켜짐)")
    ap.add_argument("--no-git-store", dest="git_store", action="store_false", help="예전 드라이브+GitHub 이중 감시")
    ap.add_argument("--store-dry-run", action="store_true", help="단일 큐의 claim 예정·archived 목록만 출력(실행·기록 없음)")
    ap.add_argument("--once", action="store_true", help="한 번 훑고 끝냄(테스트용). 주문은 즉시 처리(안정화 대기 없음)")
    a = ap.parse_args(argv)

    if os.name == "nt":   # 워커가 도는 동안만 PC 절전 방지 (프로세스 종료 시 자동 해제, 시스템 설정은 바꾸지 않음)
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        except Exception:
            pass
    peek = a.git_dry_run or a.store_dry_run
    if not a.once and not peek and not acquire_lock():
        print("이미 워커가 실행 중입니다 (output/worker/worker.lock). 종료합니다.")
        return 3
    if not a.once and not peek:   # stop_worker.ps1 이 CommandLine 을 못 읽는 프로세스도 PID 로 정지할 수 있게 기록
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            (LOG_DIR / "worker.pid").write_text(str(os.getpid()), encoding="ascii")
        except OSError:
            pass
    q = find_queue(a.queue)
    use_git = not a.no_git_queue
    use_store = use_git and a.git_store      # --no-git-queue 는 GitHub 큐 전체를 끈다
    if a.store_dry_run:
        from studio.queue.runner import StoreRunner
        from studio.queue.store import GitQueueStore
        StoreRunner(sys.modules[__name__], GitQueueStore(git=False), None, q, None, a.bridge).dry_run()
        return 0
    if a.git_dry_run:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        fh = open(LOG_DIR / "worker.log", "a", encoding="utf-8")
        files = git_queue_fetch(fh=fh)
        picked = run_git_queue(files, q, fh, bridge=a.bridge, dry_run=True, seen=gitq_seen() or set())
        log(f"[gitq][dry-run] 원격 파일 {len(files)}개 중 새 실행 대상 {len(picked)}개 (아무것도 실행하지 않음)", fh)
        return 0
    if not q and not use_git:
        print("[오류] shorts-queue 폴더를 찾지 못했습니다. --queue 로 지정하거나 SHORTS_QUEUE 환경변수를 설정하세요.")
        return 2
    if q:
        ensure_dirs(q)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(LOG_DIR / "worker.log", "a", encoding="utf-8")
    if q:
        log(f"워커 시작. 큐: {q}  (감시 {a.interval}s, Ctrl+C 로 종료)", fh)
    else:
        log(f"워커 시작. 드라이브 큐를 찾지 못함 -> GitHub {GITQ_REL}/ 만 감시 (감시 {a.interval}s)", fh)
    if use_store:
        return run_store(a, q, fh)
    gseen = gitq_seen()
    gnext = 0.0
    if use_git:
        log(f"GitHub 이중화 켜짐: {GITQ_REL}/ ({a.git_interval}s 마다 git fetch/pull)", fh)
    seen: dict = {}
    tseen: dict = {}
    skip: set = set()
    # 멀티 워커: 일반 task 는 서로 직렬(HEAVY_LOCK), 이름에 extract_sub/light/parallel/병렬 이 든 가벼운 task 는 동시에 실행
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=12)
    inflight: set = set()

    def _lane_of_file(tf) -> str:
        try:
            with open(tf, "rb") as _f:
                return lane_of(tf.name, _f.read(4096))
        except OSError:
            return lane_of(tf.name)

    def run_one(qq, tf, lane):
        try:
            if lane == "light":
                process_task(qq, tf, fh, light=True)
            elif lane == "code":
                with CODE_LOCK:
                    process_task(qq, tf, fh, lane="code")
            elif lane == "side":
                with SIDE_LOCK:
                    lane_status_update("lane_side", "running", tf.name)
                    try:
                        process_task(qq, tf, fh, light=True)
                    finally:
                        lane_status_update("lane_side", "idle", tf.name)
            else:
                with HEAVY_LOCK:
                    lane_status_update("lane_gpu", "running", tf.name)
                    try:
                        process_task(qq, tf, fh)
                    finally:
                        lane_status_update("lane_gpu", "idle", tf.name)
        except Exception as e:
            log(f"[멀티] task 스레드 오류 {tf.name}: {e}", fh)
        finally:
            inflight.discard(tf.name)
    dseen: dict = {}
    inflight_d: set = set()
    dskip: set = set()

    def run_direct_one(qq, df):
        try:
            with HEAVY_LOCK:                       # 동시 렌더 금지: claude task 와 같은 락
                process_direct(qq, df, fh)
        except Exception as e:
            log(f"[직행] 스레드 오류 {df.name}: {e}", fh)
        finally:
            inflight_d.discard(df.name)
    if q and not a.once:
        # direct_run: 처리 결과 로그(done/*_result.log)가 없는 파일은 바로 실행하고, 나머지는 기준선으로 기록한다.
        (q / "done").mkdir(exist_ok=True)
        dskip, dpending = startup_direct_skip(q)
        try:
            DIRECT_SEEN.write_text(json.dumps(sorted(dskip), ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        log(f"직행(direct_run) 감시 켜짐 (기존 {len(dskip)}개는 무시"
            + (f", 미처리 {len(dpending)}개는 바로 실행: {', '.join(dpending)}" if dpending else "") + ")", fh)
    if a.bridge and q:
        # Phase 25: 켜는 시점에 이미 있던 번호 task(claude_task_<숫자>_*.txt)도 done/ 에 결과 로그가 없으면 바로 실행한다.
        # (처리된 task 는 시작 때 done/ 으로 옮겨지므로 루트에 남은 번호 task 는 미처리다.) 번호 없는 옛 파일은 계속 무시.
        (q / "done").mkdir(exist_ok=True)
        skip, pending = startup_task_skip(q)
        remember_tasks(skip)
        log(f"클로드 브리지 켜짐: claude_task_*.txt 감시 (기존 {len(skip)}개는 무시"
            + (f", 미처리 {len(pending)}개는 바로 실행: {', '.join(pending)}" if pending else "") + ")", fh)
    hb_beater = None
    if not a.once:        # 예전 방식에서도 워치독이 볼 heartbeat 는 찍는다
        from studio.queue.heartbeat import Heartbeat
        from studio.queue.runner import Beater
        hb_beater = Beater(Heartbeat(LOG_DIR / "heartbeat.json"), lambda: HEAVY_LOCK.locked() or CODE_LOCK.locked() or SIDE_LOCK.locked() or bool(inflight or inflight_d))
        hb_beater.tick()
        hb_beater.start()
    try:
        while True:
            if hb_beater:
                hb_beater.tick()
            if q:
                try:
                    from studio import quota_park
                    quota_park.resume_due(q)
                except Exception:
                    pass
                try:
                    files = [f for f in sorted((q / "orders").glob("*.json")) if not DIRECT_RE.match(f.name)] if a.once else stable_orders(q, seen)
                    for f in [f for f in files if not imported_by_store(f)]:
                        with HEAVY_LOCK:
                            process(q, f, fh)
                    for df in (direct_files(q) if a.once else stable_direct(q, dseen, dskip)):
                        if df.name in dskip or df.name in inflight_d:
                            continue
                        if a.once:
                            with HEAVY_LOCK:
                                process_direct(q, df, fh)
                        else:
                            inflight_d.add(df.name)
                            pool.submit(run_direct_one, q, df)
                    if a.bridge:
                        for tf in (sorted(q.glob("claude_task_*.txt")) if a.once else stable_tasks(q, tseen, skip)):
                            if tf.name in skip or tf.name in inflight:
                                continue
                            lane = _lane_of_file(tf)
                            if a.once:
                                with lane_lock(lane):
                                    if lane == "code":
                                        process_task(q, tf, fh, lane="code")
                                    else:
                                        process_task(q, tf, fh)
                            else:
                                inflight.add(tf.name)
                                pool.submit(run_one, q, tf, lane)
                except OSError as e:
                    log(f"큐 폴더 접근 오류(드라이브 동기화 끊김?) -> GitHub 큐로 계속: {e}", fh)
                    gnext = 0.0       # 드라이브가 막히면 바로 git 쪽을 확인
            if use_git and time.time() >= gnext:
                gnext = time.time() + a.git_interval
                try:
                    gfiles = git_queue_fetch(fh=fh)
                    if gseen is None:   # 첫 실행: 이미 저장소에 있던 파일은 처리된 것으로 기록(재실행 방지)
                        gseen = {_sig(n, d) for n, d in gfiles}
                        gitq_save(gseen)
                        log(f"[gitq] 기준선 기록: 기존 {len(gseen)}개는 실행하지 않음", fh)
                    else:
                        run_git_queue(gfiles, q, fh, bridge=a.bridge, seen=gseen, state_save=gitq_save)
                except Exception as e:     # git 쪽 오류가 워커 전체를 죽이지 않게
                    log(f"[gitq] 오류(무시하고 계속): {e}", fh)
            if a.once:
                break
            if not inflight and not inflight_d and check_restart(fh):   # 실행 중인 task 가 있으면 재시작 보류(끊김 방지)
                return RESTART_EXIT
            if not inflight and not inflight_d:
                _comfy_idle_check(fh)
            time.sleep(a.interval)
    except KeyboardInterrupt:
        log("종료", fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
