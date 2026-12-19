"""제품 쇼츠 기본 합성 엔진: Remotion `ProductShots` (zoompan 울렁거림 제거).

focus_short.render_segments 의 컷 목록(shots)을 `ProductShots` props 로 바꿔 한 번에 무음 영상을 만든다.
- 정지컷: CSS transform 서브픽셀 줌/팬 (kb 의미는 구 ffmpeg.segment_args 와 같다: z0·z1·move·pan·fx·fy, smoothstep)
- 외부 클립: OffthreadVideo, 모자라면 마지막 프레임 유지
- 컷은 하드컷 (자막·효과음 싱크가 컷 경계 기준이라 전환 효과를 넣지 않는다)
롤백: `--engine ffmpeg` / 주문서 `"video_engine": "ffmpeg"` / 환경변수 `SHORTS_VIDEO_ENGINE=ffmpeg`.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

ENGINES = ("remotion", "ffmpeg")
DEFAULT_ENGINE = "remotion"


def resolve_engine(order: dict | None = None, cli: str | None = None) -> str:
    """우선순위: CLI > 주문서 video_engine > 환경변수 > 기본(remotion)."""
    for v in (cli, (order or {}).get("video_engine"), os.environ.get("SHORTS_VIDEO_ENGINE")):
        if v and str(v).lower() in ENGINES:
            return str(v).lower()
    return DEFAULT_ENGINE


def build_props(shots: list[dict], vis: dict, stage_dir: Path, public_rel: str, w: int, h: int, fps: int) -> dict:
    """shots → ProductShots props. 이미지·클립은 stage_dir(remotion public 하위)로 복사하고 상대 경로로 넣는다."""
    from studio.core import timeline
    stage_dir.mkdir(parents=True, exist_ok=True)
    out, staged = [], {}
    for s in shots:
        src = Path(vis[s["visual"]]["path"]).resolve()
        if src not in staged:
            dst = stage_dir / f"a{len(staged):03d}{src.suffix.lower()}"
            shutil.copyfile(src, dst)
            staged[src] = f"{public_rel}/{dst.name}"
        frames = timeline.n_frames(s["dur"], fps)
        if s["source"] == "external_clip":
            play = timeline.n_frames(s["clip_out"] - s["clip_in"], fps)
            out.append({"kind": "video", "src": staged[src], "frames": frames,
                        "inFrame": int(round(s["clip_in"] * fps)), "playFrames": min(play, frames)})
        else:
            out.append({"kind": "still", "src": staged[src], "frames": frames, "kb": dict(s.get("kb") or {})})
    return {"width": w, "height": h, "fps": fps, "shots": out}


def render(props: dict, out: Path, work: Path, remotion_dir: Path | None = None, timeout: int = 3600) -> Path:
    import news_bridge_to_html as nb
    remotion_dir = remotion_dir or nb.DEFAULT_REMOTION
    node_bin = nb.find_node_bin(None)
    env = os.environ.copy()
    if node_bin:
        env["PATH"] = node_bin + os.pathsep + env.get("PATH", "")
    work.mkdir(parents=True, exist_ok=True)
    pp = (work / "product_props.json").resolve()
    pp.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [nb._npx_path(node_bin), "remotion", "render", "src/index.ts", "ProductShots", str(out.resolve()),
           f"--props={pp}", "--codec=h264", "--crf=16", "--muted", "--concurrency=2", "--image-format=jpeg"]
    res = nb._run(cmd, remotion_dir, env, timeout)
    if res.returncode != 0 or not out.is_file():
        tail = "\n".join((res.stderr or res.stdout or "").strip().splitlines()[-6:])
        raise RuntimeError(f"Remotion ProductShots 렌더 실패: {tail}")
    return out


def render_shots(shots: list[dict], vis: dict, work: Path, w: int, h: int, fps: int, run_ff,
                 remotion_dir: Path | None = None) -> Path:
    """전체 컷을 Remotion 으로 렌더 → work/video_noaudio.mp4. seg/seg_NNN.mp4 는 컷 잠금(#197)용으로 프레임 정확히 잘라 둔다."""
    import news_bridge_to_html as nb
    rdir = remotion_dir or nb.DEFAULT_REMOTION
    rel = f"_product_{os.getpid()}"
    stage = rdir / "public" / rel
    try:
        props = build_props(shots, vis, stage, rel, w, h, fps)
        video = render(props, work / "video_noaudio.mp4", work, rdir)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    seg_dir = work / "seg"
    if seg_dir.exists():
        shutil.rmtree(seg_dir)
    seg_dir.mkdir(parents=True, exist_ok=True)
    a = 0
    for s, ps in zip(shots, props["shots"]):
        b = a + ps["frames"]
        run_ff(["-i", str(video.resolve()), "-vf", f"trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS",
                "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-g", "60", "-pix_fmt", "yuv420p",
                f"seg_{s['i'] + 1:03d}.mp4"], seg_dir)
        a = b
    return video
