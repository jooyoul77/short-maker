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
    "force_init": false
  }
파이프라인: [init] → [image] → clip(정지컷 I2V) → interp(RIFE) → tts → align → build → render(+cover)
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
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.Popen(["cmd", "/c", str(COMFY_BAT)], cwd=str(ROOT), creationflags=flags)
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
                             text=True, encoding="utf-8", errors="replace", env=self.env)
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
        if not o["rife"]:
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
            p = proj.load(self.kit)
            if any(c["kind"] == "still" for c in p["clips"]):
                ensure_comfy(self.fh)
                self.cli("clip", "--kit", self.kit, "--all-stills", "--no-rife")
            if o["rife"]:
                ensure_comfy(self.fh)
                # strict: RIFE 가 안 되면 잔상 있는 ffmpeg 보간으로 몰래 대체하지 않고 실패 처리한다
                self.cli("interp", "--kit", self.kit, "--strict")   # 이미 RIFE 로 보간된 클립은 건너뜀

        # 4) tts → align → proxy → build → render (+cover)
        self.cli("all", "--kit", self.kit, "--cover", o.get("title") or "")
        return self.collect()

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
                            "-c:a", "copy", str(f30)], check=True)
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
        copy_atomic(proc, outdir / f"{order['output_name']}_order.json")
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


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.worker", description="구글 드라이브 shorts-queue 감시 워커")
    ap.add_argument("--queue", default=None, help="shorts-queue 폴더 (생략하면 자동 탐색)")
    ap.add_argument("--interval", type=int, default=DEFAULT_POLL)
    ap.add_argument("--once", action="store_true", help="한 번 훑고 끝냄(테스트용). 주문은 즉시 처리(안정화 대기 없음)")
    a = ap.parse_args(argv)

    if os.name == "nt":   # 워커가 도는 동안만 PC 절전 방지 (프로세스 종료 시 자동 해제, 시스템 설정은 바꾸지 않음)
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        except Exception:
            pass
    q = find_queue(a.queue)
    if not q:
        print("[오류] shorts-queue 폴더를 찾지 못했습니다. --queue 로 지정하거나 SHORTS_QUEUE 환경변수를 설정하세요.")
        return 2
    ensure_dirs(q)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(LOG_DIR / "worker.log", "a", encoding="utf-8")
    log(f"워커 시작. 큐: {q}  (감시 {a.interval}s, Ctrl+C 로 종료)", fh)
    seen: dict = {}
    try:
        while True:
            try:
                files = sorted((q / "orders").glob("*.json")) if a.once else stable_orders(q, seen)
                for f in files:
                    process(q, f, fh)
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
