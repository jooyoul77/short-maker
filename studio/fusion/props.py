"""storyboard.json + assets manifest → Remotion props.json (+ public/ 복사·해시 재확인)."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
from pathlib import Path

from studio.fusion.storyboard import sha256_file

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "studio/fusion/remotion/public"
# 캐릭터 노출 ≤3초/컷 (스토리보드 max_exposure_sec_per_cut). 컷 구간 안에서 등장 프레임을 잘라 맞춘다.
CHAR_WINDOW = {"C1": [36, 123], "C3": [310, 398], "C4": [480, 569]}


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(sb_path: Path, manifest_path: Path, audio: Path) -> dict:
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    cuts = json.loads(json.dumps(sb["cuts"]))
    for c in cuts:
        if c["id"] in CHAR_WINDOW:
            c["char_window"] = CHAR_WINDOW[c["id"]]
        for e in c.get("elements", []):  # 358: C4 chart_note 가 앵커와 겹쳐 위로 이동(스토리보드 원본은 그대로)
            if c["id"] == "C4" and e.get("id") == "chart_note":
                pass  # 364: v2 스토리보드 rect 를 그대로 쓴다
    fmt = {k: sb["format"][k] for k in ("w", "h", "fps", "frames")}
    fmt["transition"] = {"frames": sb["format"]["transition"]["frames"],
                         "from_frames": sb["format"]["transition"]["from_frames"]}
    anchor = {p: f"anchor/{p}.png" for p in man["character"]["poses_seen"]}
    anchor["pose_fallback"] = {"emphasis": "explain"}
    return {
        "id": "fusion_351", "theme": sb.get("theme", "info"), "format": fmt, "facts": sb["facts"], "style": sb["style"], "cuts": cuts,
        "assets": {i["key"]: f"plates/{i['file']}" for i in man["items"]},
        "anchor": anchor,
        "audio": {"file": "voice.mp3", "sec": sb["audio"]["dur_sec"]},
        "meta": {"sb_sha256": sha256_file(sb_path), "built_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                 "poses_missing_fallback": {"emphasis": "explain", "idle_blink": "squish0.98"}},
    }


def stage_public(props: dict, manifest_path: Path, audio: Path) -> None:
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    (PUBLIC / "plates").mkdir(parents=True, exist_ok=True)
    for it in man["items"]:
        src = manifest_path.parent / it["file"]
        dst = PUBLIC / "plates" / it["file"]
        shutil.copyfile(src, dst)
        assert _sha(dst) == it["sha256"], f"해시 불일치 {it['file']}"
    shutil.copyfile(audio, PUBLIC / "voice.mp3")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sb", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--theme", choices=["info", "news_studio"], default=None)
    ap.add_argument("--audio", default="rendered/voice_compare_340/sample_341_gemini_oneshot_emph_fixed.mp3")
    a = ap.parse_args()
    props = build(Path(a.sb), Path(a.manifest), Path(a.audio))
    if a.theme:
        props["theme"] = a.theme
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")
    stage_public(props, Path(a.manifest), Path(a.audio))
    print(f"props ok cuts={len(props['cuts'])} plates={len(props['assets'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
