"""화질 업스케일(4x-UltraSharp / Real-ESRGAN) + 컷 연속성(마지막 프레임 추출).

엔진
  esrgan  ComfyUI 프레임 단위 업스케일 (UpscaleModelLoader + ImageUpscaleWithModel). GPU 사용.
  ffmpeg  lanczos 확대 + 중앙 크롭. GPU 없이 항상 동작.
  auto    esrgan 이 가능하면(모델·폴더·ComfyUI 연결 모두 OK) esrgan, 아니면 ffmpeg.
esrgan 이 실패(OOM·노드 없음·타임아웃·/prompt 오류)하면 예외로 죽이지 않고 ffmpeg 로 폴백한다(태그에 사유 기록).

설정: project.json export.upscale = {"enabled": false, "engine": "auto", "model": "4x-UltraSharp.pth", "target": null, "when": "before_rife"}
      export.chain   = {"enabled": false, "scenes": []}
클립 처리 결과: sXX.mp4 교체, 원본은 sXX.pre_upscale.mp4 로 한 번만 백업, 태그 sXX.upscaled.json.
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from fractions import Fraction
from pathlib import Path

from studio.core import project as proj
from studio.core.paths import ROOT, KitPaths
from studio.pipeline import ffmpeg as ff
from studio.pipeline.image import COMFY, free_models, http_json

DEFAULT_MODEL = "4x-UltraSharp.pth"
DEFAULT_TARGET = (1080, 1920)
UP_DEFAULTS = {"enabled": False, "engine": "auto", "model": DEFAULT_MODEL, "target": None, "when": "before_rife"}
CHAIN_DEFAULTS = {"enabled": False, "scenes": []}
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

MODEL_SOURCES = {
    "4x-UltraSharp.pth": {"url": "https://huggingface.co/Kim2091/UltraSharp/resolve/main/4x-UltraSharp.pth",
                          "size": 66961958, "sha256": "a5812231fc936b42af08a5edba784195495d303d5b3248c24489ef0c4021fe01"},
    "RealESRGAN_x4plus.pth": {"url": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
                              "size": 67040989, "sha256": None},
    "RealESRGAN_x2plus.pth": {"url": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth",
                              "size": 67061725, "sha256": None},
}


class UpscaleError(RuntimeError):
    pass


# ------------------------------------------------------------------ 설정
def settings(project: dict, engine=None, model=None, enabled=None, target=None) -> dict:
    s = dict(UP_DEFAULTS)
    s.update((project.get("export") or {}).get("upscale") or {})
    if enabled is not None:
        s["enabled"] = bool(enabled)
    if engine:
        s["engine"] = engine
    if model:
        s["model"] = model
    if target:
        s["target"] = target
    return s


def chain_settings(project: dict, enabled=None, scenes: list[str] | None = None) -> dict:
    s = dict(CHAIN_DEFAULTS)
    s.update((project.get("export") or {}).get("chain") or {})
    if enabled is not None:
        s["enabled"] = bool(enabled)
    if scenes:
        s["scenes"] = list(scenes)
    s["scenes"] = list(s.get("scenes") or [])
    return s


def parse_target(t) -> tuple[int, int]:
    if not t:
        return DEFAULT_TARGET
    try:
        w, h = str(t).lower().replace("*", "x").split("x")
        w, h = int(w), int(h)
    except ValueError as e:
        raise UpscaleError(f"--target 형식 오류: {t!r} (예: 1080x1920)") from e
    if w < 16 or h < 16 or w % 2 or h % 2:
        raise UpscaleError(f"--target 은 16 이상의 짝수여야 합니다: {t!r}")
    return w, h


def over_max_frames(frames: int, max_frames: int) -> bool:
    return frames > max_frames


def fps_of(r: str) -> float:
    try:
        return float(Fraction(r))
    except (ValueError, ZeroDivisionError):
        return 0.0


# ------------------------------------------------------------------ ComfyUI 폴더·모델
def _candidate_dirs(comfy_dir=None) -> list[Path]:
    out: list[Path] = []
    if comfy_dir:
        out.append(Path(comfy_dir))
    try:
        from studio import env
        for k in ("COMFYUI_DIR", "COMFY_DIR"):
            v = env.get(k)
            if v:
                out.append(Path(v))
    except Exception:
        pass
    home = Path(os.path.expanduser("~"))
    for s in (r"D:\ComfyUI\ComfyUI_windows_portable\ComfyUI", r"C:\ComfyUI_windows_portable\ComfyUI", r"C:\ComfyUI",
              str(home / "ComfyUI"), str(home / "Documents" / "ComfyUI")):
        out.append(Path(s))
    return out


def _port_dir() -> Path | None:
    """8188 포트를 잡은 프로세스의 실행 경로에서 ComfyUI 폴더를 유추한다(Windows PowerShell)."""
    if os.name != "nt":
        return None
    ps = ("$c=Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1;"
          "if($c){$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$c.OwningProcess); $p.CommandLine}")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=15, creationflags=NOWIN)
    except Exception:
        return None
    cmd = (r.stdout or "").strip()
    import re
    m = re.search(r'([A-Za-z]:[^"\n]*?)[\\/]main\.py', cmd)
    if m:
        return Path(m.group(1))
    return None


def find_comfy_dir(comfy_dir=None, use_port: bool = True) -> Path | None:
    """models\\upscale_models 가 실제 디렉터리인 ComfyUI 폴더만 인정한다."""
    cands = _candidate_dirs(comfy_dir)
    if use_port:
        pd = _port_dir()
        if pd:
            cands.append(pd)
    for c in cands:
        for d in (c, c / "ComfyUI"):
            try:
                if (d / "models" / "upscale_models").is_dir():
                    return d
            except OSError:
                continue
    return None


def parse_options(info: dict, node: str = "UpscaleModelLoader", field: str = "model_name") -> list[str]:
    """object_info 응답에서 선택지 목록을 꺼낸다 (구형: [[...]] / 신형: ["COMBO", {"options": [...]}])."""
    spec = info[node]["input"]["required"][field]
    opts = spec[0] if isinstance(spec[0], list) else (spec[1] or {}).get("options", [])
    return list(opts)


def comfy_models() -> tuple[bool, list[str], str]:
    """(ComfyUI 연결 여부, 업스케일 모델 목록, 오류 문자열)"""
    try:
        http_json("/system_stats", timeout=5)
    except Exception as e:
        return False, [], f"ComfyUI({COMFY})에 연결할 수 없습니다: {e}"
    try:
        return True, parse_options(http_json("/object_info/UpscaleModelLoader", timeout=10)), ""
    except KeyError:
        return True, [], "이 ComfyUI 에는 UpscaleModelLoader 노드가 없습니다 (업데이트 필요)"
    except Exception as e:
        return True, [], f"노드 확인 실패: {e}"


def model_status(name: str = DEFAULT_MODEL, comfy_dir=None) -> dict:
    d = find_comfy_dir(comfy_dir)
    ok, opts, err = comfy_models()
    where, path = None, None
    if d and (d / "models" / "upscale_models" / name).is_file():
        where, path = "file", str(d / "models" / "upscale_models" / name)
    elif name in opts:
        where = "object_info"
    return {"found": where is not None, "where": where, "path": path, "comfy_ok": ok, "dir": str(d) if d else None,
            "options": opts, "error": err}


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ensure_model(name: str = DEFAULT_MODEL, comfy_dir=None, download: bool = True, log=print) -> str | None:
    """모델 경로를 돌려준다. 없고 폴더를 찾았으면 받는다. 못 찾으면 None + 사유 로그(임의 경로에 쓰지 않는다)."""
    d = find_comfy_dir(comfy_dir)
    if d is None:
        log("[upscale] ComfyUI 폴더(models\\upscale_models)를 찾지 못했습니다 - 모델 다운로드 안 함 (--comfy-dir 또는 studio\\.env COMFYUI_DIR)")
        return None
    dst = d / "models" / "upscale_models" / name
    if dst.is_file():
        return str(dst)
    src = MODEL_SOURCES.get(name)
    if not src:
        log(f"[upscale] 알 수 없는 모델 {name} (표에 없음) - 다운로드 안 함")
        return None
    if not download:
        log(f"[upscale] 모델 {name} 이 없고 --no-download 입니다")
        return None
    part = dst.with_name(dst.name + ".part")
    log(f"[upscale] 모델 다운로드: {name} ({src['size'] / 1e6:.0f}MB) -> {dst}")
    try:
        req = urllib.request.Request(src["url"], headers={"User-Agent": "shorts-maker"})
        got, last = 0, 0
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
            for chunk in iter(lambda: r.read(1 << 20), b""):
                f.write(chunk); got += len(chunk)
                if got - last >= 10 << 20:
                    last = got; log(f"[upscale]   {got / 1e6:.0f}/{src['size'] / 1e6:.0f}MB")
        if part.stat().st_size != src["size"]:
            raise UpscaleError(f"크기 불일치: {part.stat().st_size} != {src['size']}")
        if src.get("sha256") and _sha256(part) != src["sha256"]:
            raise UpscaleError("sha256 불일치")
        os.replace(part, dst)
    except Exception as e:
        part.unlink(missing_ok=True)
        log(f"[upscale] 모델 다운로드 실패: {type(e).__name__}: {e}")
        return None
    return str(dst)


# ------------------------------------------------------------------ 엔진 결정·태그
def decide_engine(requested: str, model_ok: bool, comfy_ok: bool, frames: int | None = None, max_frames: int = 400) -> tuple[str, str]:
    """(실제 엔진, 사유). esrgan 이 불가능하면 ffmpeg 로 폴백."""
    requested = requested or "auto"
    if requested == "ffmpeg":
        return "ffmpeg", "요청: ffmpeg"
    if not comfy_ok:
        return "ffmpeg", "ComfyUI 연결 안 됨 -> ffmpeg 폴백"
    if not model_ok:
        return "ffmpeg", "업스케일 모델 없음 -> ffmpeg 폴백"
    if frames is not None and over_max_frames(frames, max_frames):
        return "ffmpeg", f"프레임 {frames} > max-frames {max_frames} -> ffmpeg 폴백"
    return "esrgan", "요청: " + requested + " (모델·ComfyUI 모두 OK)"


def read_tag(p: Path) -> dict | None:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def write_tag(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def tag_path(clip: Path) -> Path:
    return clip.with_name(clip.stem + ".upscaled.json")


def invalidate(kit: str, scene_id: str) -> None:
    """I2V 로 클립이 새로 만들어졌을 때 이전 업스케일 태그·백업을 지운다(옛 결과가 새 클립을 건너뛰게 하지 않기 위해)."""
    clip = KitPaths(kit).scene_clip(scene_id)
    tag_path(clip).unlink(missing_ok=True)
    clip.with_name(clip.stem + ".pre_upscale.mp4").unlink(missing_ok=True)


# ------------------------------------------------------------------ ffmpeg / ComfyUI 처리
def _vf(w: int, h: int) -> str:
    return f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},setsar=1"


def _enc(extra_in: list[str], src: str, dst: str, w: int, h: int) -> None:
    ff.run_ffmpeg([*extra_in, "-i", src, "-vf", _vf(w, h), "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "14",
                   "-pix_fmt", "yuv420p", dst], ROOT)


def _rel(p: Path | str) -> str:
    return KitPaths.rel(p)


def _upload(name: str, path: Path) -> str:
    boundary = "----up" + uuid.uuid4().hex
    ctype = mimetypes.guess_type(name)[0] or "image/png"
    body = b"".join([f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'.encode(),
                     f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: {ctype}\r\n\r\n'.encode(),
                     path.read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
    req = urllib.request.Request(COMFY + "/upload/image", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        resp = json.loads(r.read() or b"{}")
    sub = resp.get("subfolder") or ""
    nm = resp.get("name") or name
    return f"{sub}/{nm}" if sub else nm


def build_workflow(model_name: str, image_name: str, prefix: str = "sr") -> dict:
    return {"1": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model_name}},
            "2": {"class_type": "LoadImage", "inputs": {"image": image_name}},
            "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["1", 0], "image": ["2", 0]}},
            "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": prefix}}}


def _comfy_frame(model: str, frame: Path, out: Path, tag: str, comfy_dir: Path | None, timeout: float = 240.0) -> None:
    up = _upload(f"{tag}_{frame.name}", frame)
    res = http_json("/prompt", {"prompt": build_workflow(model, up, "sr_" + tag), "client_id": uuid.uuid4().hex}, timeout=30)
    pid = res.get("prompt_id")
    if not pid:
        raise UpscaleError(f"/prompt 오류: {str(res)[:300]}")
    t0, img = time.time(), None
    while time.time() - t0 < timeout:
        h = http_json(f"/history/{pid}", timeout=15)
        if pid in h:
            ent = h[pid]
            st = ent.get("status") or {}
            if st.get("status_str") == "error":
                raise UpscaleError("ComfyUI 실행 오류: " + json.dumps(st.get("messages", [])[-1:], ensure_ascii=False)[:400])
            imgs = (ent.get("outputs", {}).get("4") or {}).get("images") or []
            if imgs:
                img = imgs[0]; break
        time.sleep(0.4)
    if img is None:
        raise UpscaleError(f"업스케일 시간 초과({timeout:.0f}s)")
    q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img.get("subfolder", ""), "type": img.get("type", "output")})
    with urllib.request.urlopen(f"{COMFY}/view?{q}", timeout=120) as r:
        out.write_bytes(r.read())
    if comfy_dir:     # ComfyUI input/output 폴더에 프레임이 쌓이지 않게 정리(best effort)
        for p in (comfy_dir / "output" / img.get("subfolder", "") / img["filename"], comfy_dir / "input" / up):
            try:
                p.unlink()
            except OSError:
                pass


def _esrgan_clip(src: Path, dst: Path, w: int, h: int, fps_r: str, model: str, tmpdir: Path, comfy_dir, log, keep: bool) -> int:
    fin, fout = tmpdir / "in", tmpdir / "out"
    for d in (fin, fout):
        shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True, exist_ok=True)
    try:
        try:
            ff.run_ffmpeg(["-i", _rel(src), "-fps_mode", "passthrough", _rel(fin / "%05d.png")], ROOT)
        except ff.FFmpegError:
            ff.run_ffmpeg(["-i", _rel(src), "-vsync", "0", _rel(fin / "%05d.png")], ROOT)
        frames = sorted(fin.glob("*.png"))
        if not frames:
            raise UpscaleError("프레임 추출 결과가 없습니다")
        t0 = time.time()
        tag = uuid.uuid4().hex[:8]
        for i, f in enumerate(frames, 1):
            _comfy_frame(model, f, fout / f.name, tag, comfy_dir)
            if i % 10 == 0 or i == len(frames):
                log(f"[upscale] {i}/{len(frames)} {(time.time() - t0) / i:.1f}s/frame")
        _enc(["-framerate", fps_r], _rel(fout / "%05d.png"), _rel(dst), w, h)
        return len(frames)
    finally:
        if not keep:
            shutil.rmtree(tmpdir, ignore_errors=True)


def _process_clip(src: Path, dst: Path, w: int, h: int, decision: str, model: str, max_frames: int, comfy_dir, tmpdir: Path,
                  log, keep: bool) -> dict:
    """src -> dst(정확히 w x h). 실제 사용한 엔진·폴백 사유를 돌려준다."""
    vi = ff.probe_video(src)
    fps_r = vi["r_frame_rate"]
    frames = int(round(vi["duration"] * fps_of(fps_r)))
    info = {"model": model if decision == "esrgan" else None, "src": f"{vi['width']}x{vi['height']}", "dst": f"{w}x{h}", "frames": frames}
    engine = decision
    if engine == "esrgan" and over_max_frames(frames, max_frames):
        log(f"[upscale] 프레임 {frames} > max-frames {max_frames} -> ffmpeg 로 폴백")
        info["fallback_from"], info["why"] = "esrgan", f"frames {frames} > {max_frames}"
        info["model"] = None
        engine = "ffmpeg"
    if engine == "esrgan":
        try:
            info["frames"] = _esrgan_clip(src, dst, w, h, fps_r, model, tmpdir, comfy_dir, log, keep)
        except Exception as e:
            log(f"[경고] esrgan 실패 -> ffmpeg 폴백: {type(e).__name__}: {e}")
            info["fallback_from"], info["why"] = "esrgan", f"{type(e).__name__}: {e}"[:300]
            info["model"] = None
            engine = "ffmpeg"
            dst.unlink(missing_ok=True)
        finally:
            free_models()
    if engine == "ffmpeg":
        _enc([], _rel(src), _rel(dst), w, h)
    info["engine"] = engine
    return info


# ------------------------------------------------------------------ 메인 진입점
def _targets(kit: str, scenes) -> list[tuple[str, Path]]:
    kp = KitPaths(kit)
    p = proj.load(kit)
    out = []
    for c in p["clips"]:
        if c["kind"] != "video" or (scenes and c["scene_id"] not in scenes):
            continue
        src = ROOT / c["src"]
        if src.exists() and kp.i2v.resolve() in src.resolve().parents and ".pre_upscale" not in src.name:
            out.append((c["scene_id"], src))
    return out


def run(kit: str | None, scenes: list[str] | None = None, engine: str = "auto", model: str = DEFAULT_MODEL,
        target: str | None = None, max_frames: int = 400, force: bool = False, download: bool = True,
        keep_frames: bool = False, file_in: str | None = None, file_out: str | None = None, log=print,
        comfy_dir=None) -> dict:
    t0 = time.time()
    done, skipped, failed = {}, [], []
    p = proj.load(kit) if kit else None
    tw, th = parse_target(target or (f"{p['meta']['width']}x{p['meta']['height']}" if p else None))
    # 엔진 결정(한 번)
    st = {"found": False, "comfy_ok": False, "dir": None}
    if engine != "ffmpeg":
        if ensure_model(model, comfy_dir, download, log):
            pass
        st = model_status(model, comfy_dir)
    decision, why = decide_engine(engine, st["found"], st["comfy_ok"])
    log(f"[upscale] 엔진 {engine} -> {decision}: {why} (목표 {tw}x{th})")
    cdir = Path(st["dir"]) if st.get("dir") else None
    if file_in:
        src, dst = Path(file_in), Path(file_out or (Path(file_in).with_suffix("").as_posix() + "_up.mp4"))
        if not src.exists():
            raise UpscaleError(f"입력 파일이 없습니다: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            info = _process_clip(src, dst, tw, th, decision, model, max_frames, cdir, ROOT / "output" / "_test" / "upscale_tmp", log, keep_frames)
            done["file"] = {**info, "seconds": round(time.time() - t0, 1)}
        except Exception as e:
            failed.append(("file", f"{type(e).__name__}: {e}"))
        return {"done": done, "skipped": skipped, "failed": failed, "engine": decision, "seconds": time.time() - t0, "target": f"{tw}x{th}"}
    if not kit:
        raise UpscaleError("--kit 또는 --file 이 필요합니다")
    for sid, src in _targets(kit, scenes):
        tag = tag_path(src)
        tg = read_tag(tag)
        if tg and not force and tg.get("out_bytes") == src.stat().st_size:
            skipped.append((sid, "이미 업스케일됨(태그)")); continue
        try:
            vi = ff.probe_video(src)
            if vi["width"] >= tw and vi["height"] >= th and not force:
                skipped.append((sid, f"이미 {vi['width']}x{vi['height']} (목표 이상)")); continue
            bak = src.with_name(src.stem + ".pre_upscale.mp4")
            if not bak.exists():
                shutil.copy2(src, bak)
            tmp_out = src.with_name(src.stem + ".upscaling.mp4")
            tmpdir = KitPaths(kit).out / "upscale_tmp" / sid
            info = _process_clip(bak if bak.exists() else src, tmp_out, tw, th, decision, model, max_frames, cdir, tmpdir, log, keep_frames)
            os.replace(tmp_out, src)
            rec = {**info, "seconds": round(time.time() - t0, 1), "at": time.strftime("%Y-%m-%d %H:%M:%S"), "out_bytes": src.stat().st_size}
            write_tag(tag, rec)
            done[sid] = rec
            log(f"[upscale] {sid}: {rec['src']} -> {rec['dst']} ({rec['engine']}, {rec['frames']}프레임)")
        except Exception as e:
            log(f"[오류] {sid}: {type(e).__name__}: {e}")
            failed.append((sid, f"{type(e).__name__}: {e}"))
            try:
                (src.with_name(src.stem + ".upscaling.mp4")).unlink(missing_ok=True)
            except OSError:
                pass
    secs = time.time() - t0
    proj.record_report(kit, "upscale", secs, done=list(done), engine=decision, target=f"{tw}x{th}", failed=[f[0] for f in failed])
    if failed:
        log(f"[upscale] 실패 {len(failed)}개: " + ", ".join(f"{s}({w})" for s, w in failed))
    return {"done": done, "skipped": skipped, "failed": failed, "engine": decision, "seconds": secs, "target": f"{tw}x{th}"}


# ------------------------------------------------------------------ 컷 연속성
def last_frame(src_rel: str, out_rel: str) -> str:
    """클립의 마지막 프레임을 PNG 로 저장한다. 같은 파일을 덮어쓰므로 두 번 실행해도 파일은 1개."""
    out = ROOT / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    ff.run_ffmpeg(["-sseof", "-0.5", "-i", src_rel, "-update", "1", "-q:v", "2", out_rel], ROOT)
    if not out.exists() or out.stat().st_size == 0:
        raise UpscaleError(f"마지막 프레임 추출 실패: {src_rel}")
    d = ff._probe(out, ["stream=width,height"], select="v:0")["streams"][0]
    v = ff.probe_video(ROOT / src_rel)
    if (d["width"], d["height"]) != (v["width"], v["height"]):
        raise UpscaleError(f"마지막 프레임 크기 불일치: PNG {d['width']}x{d['height']} != 클립 {v['width']}x{v['height']}")
    return out_rel


# ------------------------------------------------------------------ 자체 테스트
def selftest() -> int:
    res: list[bool] = []

    def check(name: str, ok: bool, info: str = "") -> None:
        res.append(bool(ok))
        print(("PASS " if ok else "FAIL ") + name + (f" — {info}" if info else ""))

    # (a) object_info 신·구 형식
    old = {"UpscaleModelLoader": {"input": {"required": {"model_name": [["a.pth", "b.pth"]]}}}}
    new = {"UpscaleModelLoader": {"input": {"required": {"model_name": ["COMBO", {"options": ["a.pth", "b.pth"]}]}}}}
    check("(a) object_info 구형 파싱", parse_options(old) == ["a.pth", "b.pth"])
    check("(a) object_info 신형 파싱", parse_options(new) == ["a.pth", "b.pth"])
    # (b) 모델 표
    ok = all(v["url"].startswith("https://") and isinstance(v["size"], int) and v["size"] > 1_000_000 for v in MODEL_SOURCES.values())
    s = MODEL_SOURCES["4x-UltraSharp.pth"]["sha256"]
    check("(b) 모델 표 URL·size 형식", ok)
    check("(b) UltraSharp sha256 형식", len(s) == 64 and all(c in "0123456789abcdef" for c in s))
    check("(b) UltraSharp size", MODEL_SOURCES["4x-UltraSharp.pth"]["size"] == 66961958)
    # (c) target
    check("(c) --target 파싱", parse_target("1080x1920") == (1080, 1920) and parse_target(None) == DEFAULT_TARGET and parse_target("720X1280") == (720, 1280))
    bad = 0
    for t in ("abc", "1080", "1081x1920", "0x0"):
        try:
            parse_target(t)
        except UpscaleError:
            bad += 1
    check("(c) 잘못된 --target 거부", bad == 4)
    # (d) max_frames
    check("(d) max_frames 초과 판정", over_max_frames(401, 400) and not over_max_frames(400, 400))
    # (e) 폴백 결정
    check("(e) 모델·ComfyUI OK → esrgan", decide_engine("auto", True, True)[0] == "esrgan")
    check("(e) ComfyUI 없음 → ffmpeg", decide_engine("auto", True, False)[0] == "ffmpeg")
    check("(e) 모델 없음 → ffmpeg", decide_engine("esrgan", False, True)[0] == "ffmpeg")
    check("(e) 프레임 초과 → ffmpeg", decide_engine("auto", True, True, 500, 400)[0] == "ffmpeg")
    check("(e) 요청 ffmpeg 고정", decide_engine("ffmpeg", True, True)[0] == "ffmpeg")
    # (f) 태그
    td = Path(tempfile.mkdtemp(prefix="upscale_selftest_"))
    try:
        tp = tag_path(td / "s01.mp4")
        write_tag(tp, {"engine": "ffmpeg", "out_bytes": 123})
        check("(f) 태그 읽기/쓰기", tp.name == "s01.upscaled.json" and (read_tag(tp) or {}).get("out_bytes") == 123)
        tp.write_text("{깨짐", encoding="utf-8")
        check("(f) 깨진 태그 → None", read_tag(tp) is None)
    finally:
        shutil.rmtree(td, ignore_errors=True)
    # 워크플로 모양
    wf = build_workflow("m.pth", "x.png")
    check("워크플로 4노드 구성", [wf[k]["class_type"] for k in "1234"] == ["UpscaleModelLoader", "LoadImage", "ImageUpscaleWithModel", "SaveImage"])
    # 설정 병합
    pr = {"export": {"upscale": {"enabled": True, "engine": "ffmpeg"}, "chain": {"scenes": ["s02"]}}}
    check("설정 병합(프로젝트 → CLI 우선)", settings(pr)["enabled"] and settings(pr, engine="esrgan")["engine"] == "esrgan"
          and settings({})["enabled"] is False and chain_settings(pr)["scenes"] == ["s02"] and chain_settings({})["enabled"] is False)
    ok_all = all(res)
    print("ALL PASS" if ok_all else "FAIL")
    return 0 if ok_all else 1
