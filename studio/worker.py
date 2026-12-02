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
    "force_init": false
  }
파이프라인: [init] → [image] → clip(정지컷 I2V) → interp(RIFE) → tts → align → build → render(+cover)
클로드 브리지(--bridge, 기본 꺼짐): shorts-queue\\ 바로 아래에 새 claude_task_*.txt 가 생기면
  (1) git 스냅샷 커밋(kits/ 제외, push 안 함) (2) `claude -p` 로 내용 실행 (3) done\\ 로 이동 + 결과 로그 저장.
  워커를 켠 시점에 이미 있던 task 파일은 '이미 처리된 것'으로 보고 실행하지 않는다.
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
import time
import traceback
import urllib.request
from datetime import datetime
from pathlib import Path

from studio.core.paths import ROOT, KitPaths, check_kit_name

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # 윈도우: 자식 프로세스가 콘솔 창을 띄우지 않게 한다
COMFY_URL = "http://127.0.0.1:8188"
COMFY_BAT = ROOT / "5_start_comfyui.bat"
DEFAULT_POLL = 30
LOG_DIR = ROOT / "output" / "worker"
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


def ensure_comfy(fh, wait: int = 420) -> None:
    if comfy_up():
        return
    if not COMFY_BAT.exists():
        raise RuntimeError(f"ComfyUI 가 꺼져 있고 {COMFY_BAT.name} 도 없습니다.")
    log("ComfyUI 가 꺼져 있어 자동으로 켭니다 (5_start_comfyui.bat)", fh)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    cf = open(LOG_DIR / "comfyui.log", "ab")           # 창이 없으니 ComfyUI 출력은 파일로 남긴다
    subprocess.Popen(["cmd", "/c", str(COMFY_BAT)], cwd=str(ROOT), creationflags=NOWIN, stdin=subprocess.DEVNULL,
                     stdout=cf, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < wait:
        time.sleep(5)
        if comfy_up():
            log(f"ComfyUI 준비됨 ({time.time() - t0:.0f}s)", fh)
            return
    raise RuntimeError(f"ComfyUI 가 {wait}s 안에 켜지지 않았습니다.")


# --------------------------------------------------------------------- 주문
def validate_order(o: dict) -> dict:
    if not isinstance(o, dict):
        raise ValueError("주문 JSON 은 객체여야 합니다.")
    o = dict(o)
    o["kit"] = check_kit_name(str(o.get("kit", "")))
    o.setdefault("scenes", 7)
    o["fps"] = int(o.get("fps", 30))
    if o["fps"] not in (30, 60):
        raise ValueError("fps 는 30 또는 60 입니다.")
    o.setdefault("gpu", True)
    o.setdefault("rife", True)
    o["v4"] = bool(o.get("v4", False))
    o.setdefault("upscale", False)
    o.setdefault("chain_last_frame", False)
    o.setdefault("upscale_engine", None)
    name = str(o.get("output_name") or o["kit"])
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("output_name 은 영문·숫자·-·_ 만 쓸 수 있습니다.")
    o["output_name"] = name
    return o


class Runner:
    def __init__(self, order: dict, fh):
        self.o, self.fh = order, fh
        self.kit = order["kit"]
        self.kp = KitPaths(self.kit)
        self.env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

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
        self.cli("preset", "--kit", self.kit, "--preset-export", preset_export, *preset_args)
        if o.get("hook_text"):   # v4 훅 타이틀 문구
            from studio.core import project as proj
            pj = proj.load(self.kit)
            pj["export"].setdefault("hook", {})["text"] = str(o["hook_text"])
            proj.save(self.kit, pj)

        # 3) GPU 단계
        gpu = bool(o["gpu"])
        if gpu:
            mode = o.get("image") or ("all" if new_kit else "none")
            if mode in ("all", "auto"):
                ensure_comfy(self.fh)
                if mode == "all":
                    self.cli("image", "--kit", self.kit)
                else:
                    self.cli("image", "--kit", self.kit)  # auto: 지금은 all 과 동일(기존 이미지는 덮어쓰지 않음)
            from studio.core import project as proj
            if self.kit != "mop":
                self.demote_sample_clips()
            p = proj.load(self.kit)
            did_clip = False
            if any(c["kind"] == "still" for c in p["clips"]):
                ensure_comfy(self.fh)
                clip_args = ["clip", "--kit", self.kit, "--all-stills", "--no-rife"]
                if o.get("chain_last_frame"):
                    clip_args.append("--chain")
                if o.get("upscale"):
                    clip_args += ["--upscale", "--upscale-engine", o.get("upscale_engine") or "auto"]
                self.cli(*clip_args)
                did_clip = True
            if o["rife"]:
                ensure_comfy(self.fh)
                # strict: RIFE 가 안 되면 잔상 있는 ffmpeg 보간으로 몰래 대체하지 않고 실패 처리한다
                self.cli("interp", "--kit", self.kit, "--strict")   # 이미 RIFE 로 보간된 클립은 건너뜀
            if o.get("upscale") and not did_clip:
                # 이미 video 클립만 있는 킷: 태그 덕분에 이미 업스케일된 클립은 건너뛴다. 실패해도 주문을 실패시키지 않는다
                try:
                    self.cli("upscale", "--kit", self.kit, "--engine", o.get("upscale_engine") or "auto")
                except Exception as e:
                    log(f"[경고] 업스케일 실패(원본 클립 유지, 주문은 계속): {e}", self.fh)

        # 4) tts → align → proxy → build → render (+cover)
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
    try:
        order = validate_order(json.loads(proc.read_text(encoding="utf-8-sig")))
        res = Runner(order, fh).run()
        outdir = q / "rendered"
        for k, (src, dst) in res.items():
            copy_atomic(Path(src), outdir / dst)
            log(f"복사: rendered\\{dst}", fh)
        try:
            copy_atomic(proc, outdir / f"{order['output_name']}_order.json")
        except OSError:   # 다른 프로세스가 processing 파일을 치웠어도 결과 자체는 성공 처리
            (outdir / f"{order['output_name']}_order.json").write_text(json.dumps(order, ensure_ascii=False, indent=2), encoding="utf-8")
        proc.unlink(missing_ok=True)
        log(f"=== 완료: {name} ({time.time() - t0:.0f}s) ===", fh)
        return True
    except Exception as e:  # 한 주문이 실패해도 워커는 계속 돈다
        log(f"=== 실패: {name}: {e} ===", fh)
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


# --------------------------------------------------------------------- 클로드 브리지 (--bridge)
BRIDGE_STATE = LOG_DIR / "bridge_seen.json"
TASK_MAX_BYTES = 64 * 1024
CLAUDE_TIMEOUT = 4 * 3600
QUEUE_TOKEN_FILE = Path("claude-oauth-token.txt")  # process_task 에서 shorts-queue 루트 기준으로 갱신
# 무인 실행 권한: 필요한 도구만 허용 (바꾸려면 환경변수 CLAUDE_BRIDGE_ARGS 에 claude 인자를 통째로 지정)
CLAUDE_DEFAULT_ARGS = ["--allowedTools", "Bash,Read,Write,Edit,Glob,Grep", "--permission-mode", "acceptEdits"]


def _git(*args: str, fh=None) -> int:
    r = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
    out = (r.stdout + r.stderr).strip()
    if out and fh:
        fh.write("  " + out.replace("\n", "\n  ") + "\n"); fh.flush()
    return r.returncode


def snapshot(task_name: str, fh) -> bool:
    """작업 전 안전 백업: 변경분을 로컬 커밋으로 남긴다 (push 안 함, kits/ 제외)."""
    log("(1) git 스냅샷 커밋", fh)
    if _git("add", "-A", "--", ".", ":(exclude)kits", fh=fh) != 0:
        return False
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(ROOT), creationflags=NOWIN).returncode == 0:
        log("    변경 없음 - 스냅샷 생략", fh)
        return True
    rc = _git("commit", "-m", f"snapshot: before claude task {task_name}", "-m", "자동 스냅샷(워커 브리지)", fh=fh)
    return rc == 0


def known_tasks() -> set:
    try:
        return set(json.loads(BRIDGE_STATE.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return set()


def remember_tasks(names: set) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    BRIDGE_STATE.write_text(json.dumps(sorted(names), ensure_ascii=False), encoding="utf-8")


def claude_cmd(prompt: str) -> list[str]:
    exe = shutil.which("claude") or shutil.which("claude.cmd")
    if not exe:
        raise RuntimeError("claude CLI 를 찾지 못했습니다 (PATH 에 claude 가 있어야 합니다: npm i -g @anthropic-ai/claude-code).")
    extra = os.environ.get("CLAUDE_BRIDGE_ARGS")
    import shlex
    return [exe, "-p", prompt, *(shlex.split(extra) if extra else CLAUDE_DEFAULT_ARGS)]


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


def process_task(q: Path, f: Path, fh) -> bool:
    global _AUTH_WARN_AT, QUEUE_TOKEN_FILE
    QUEUE_TOKEN_FILE = q / "claude-oauth-token.txt"
    name = f.stem
    if not claude_logged_in(fh):
        if time.time() - _AUTH_WARN_AT > 600:  # 10분에 한 번만 로그
            _AUTH_WARN_AT = time.time()
            log(f"[claude] 로그인 필요 - task 대기: {name}. 터미널에서 `claude` 실행 후 /login 하세요 "
                f"(또는 `claude setup-token` 토큰을 shorts-queue\\claude-oauth-token.txt 에 저장). 로그인되면 자동 실행됩니다.", fh)
        return False
    done = q / "done"
    done.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = done / f"{stamp}_{f.name}"
    try:
        if f.stat().st_size > TASK_MAX_BYTES:
            raise RuntimeError(f"task 파일이 너무 큽니다 (>{TASK_MAX_BYTES} bytes)")
        text = f.read_text(encoding="utf-8-sig").strip()
        shutil.move(str(f), str(dst))          # 먼저 옮겨서 중복 실행을 막는다
    except Exception as e:
        log(f"task 이동/읽기 실패, 다음 주기에 재시도: {e}", fh)
        return False
    log(f"=== 클로드 task 시작: {name} ===", fh)
    t0 = time.time()
    res_log = done / f"{stamp}_{name}_result.log"
    try:
        if not text:
            raise RuntimeError("task 파일이 비어 있습니다.")
        if not snapshot(name, fh):
            raise RuntimeError("git 스냅샷 실패 - 안전을 위해 실행하지 않습니다.")
        log("(2) claude -p 실행", fh)
        r = subprocess.run(claude_cmd(text), cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=CLAUDE_TIMEOUT, env=claude_env(), creationflags=NOWIN)
        res_log.write_text(f"[{now()}] task {name} (코드 {r.returncode}, {time.time() - t0:.0f}s)\n\n"
                           f"---- stdout ----\n{r.stdout}\n---- stderr ----\n{r.stderr}\n", encoding="utf-8")
        if r.returncode != 0:
            raise RuntimeError(f"claude 종료 코드 {r.returncode}\n{(r.stderr or r.stdout)[-1500:]}")
        log(f"=== 클로드 task 완료: {name} ({time.time() - t0:.0f}s) -> done\\{res_log.name} ===", fh)
        return True
    except Exception as e:
        log(f"=== 클로드 task 실패: {name}: {e} ===", fh)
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
    ap.add_argument("--once", action="store_true", help="한 번 훑고 끝냄(테스트용). 주문은 즉시 처리(안정화 대기 없음)")
    a = ap.parse_args(argv)

    if os.name == "nt":   # 워커가 도는 동안만 PC 절전 방지 (프로세스 종료 시 자동 해제, 시스템 설정은 바꾸지 않음)
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        except Exception:
            pass
    if not a.once and not acquire_lock():
        print("이미 워커가 실행 중입니다 (output/worker/worker.lock). 종료합니다.")
        return 3
    q = find_queue(a.queue)
    if not q:
        print("[오류] shorts-queue 폴더를 찾지 못했습니다. --queue 로 지정하거나 SHORTS_QUEUE 환경변수를 설정하세요.")
        return 2
    ensure_dirs(q)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(LOG_DIR / "worker.log", "a", encoding="utf-8")
    log(f"워커 시작. 큐: {q}  (감시 {a.interval}s, Ctrl+C 로 종료)", fh)
    seen: dict = {}
    tseen: dict = {}
    skip: set = set()
    if a.bridge:
        # 켜는 시점에 이미 있던 task 파일은 이미 처리된 것으로 본다 (중복 실행 방지)
        skip = known_tasks() | {f.name for f in q.glob("claude_task_*.txt")}
        remember_tasks(skip)
        (q / "done").mkdir(exist_ok=True)
        log(f"클로드 브리지 켜짐: claude_task_*.txt 감시 (기존 {len(skip)}개는 무시)", fh)
    try:
        while True:
            try:
                files = sorted((q / "orders").glob("*.json")) if a.once else stable_orders(q, seen)
                for f in files:
                    process(q, f, fh)
                if a.bridge:
                    for tf in (sorted(q.glob("claude_task_*.txt")) if a.once else stable_tasks(q, tseen, skip)):
                        if tf.name in skip:
                            continue
                        process_task(q, tf, fh)
            except OSError as e:
                log(f"큐 폴더 접근 오류(드라이브 동기화 끊김?): {e}", fh)
            if a.once:
                break
            time.sleep(a.interval)
    except KeyboardInterrupt:
        log("종료", fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
