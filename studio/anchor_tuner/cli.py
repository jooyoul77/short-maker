"""슬라이더 UI 없이 쓰는 명령줄.
예: python -m studio.anchor_tuner.cli --config studio/anchor_tuner/configs/anchor_tuning_config.json --set eye_size=1.05 --preview --eyes --gates --verify-reload"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from . import schema


def _load(a):
    cfg = schema.load_config(a.config) if a.config else schema.default_config()
    if a.set:
        for kv in a.set:
            k, v = kv.split("=", 1)
            schema.set_value(cfg, k, v)
    schema.validate(cfg)
    schema.finalize(cfg)
    return cfg


def main(argv=None):
    ap = argparse.ArgumentParser(description="앵커 튜닝 CLI (#252)")
    ap.add_argument("--config"); ap.add_argument("--set", action="append")
    ap.add_argument("--graph-sentence", type=int, default=2)
    ap.add_argument("--retime", action="store_true", help="타임라인 자동 배치를 다시 계산")
    ap.add_argument("--out", default=None)
    ap.add_argument("--init", action="store_true", help="#185 기준 실제 설정 + 예시 저장(이미 있으면 거부)")
    ap.add_argument("--save"); ap.add_argument("--file")
    ap.add_argument("--lock", action="store_true"); ap.add_argument("--unlock", metavar="NEW_NAME")
    ap.add_argument("--warnings", action="store_true")
    ap.add_argument("--preview", action="store_true"); ap.add_argument("--eyes", action="store_true")
    ap.add_argument("--gates", action="store_true"); ap.add_argument("--verify-reload", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.unlock:
            p = schema.unlock_copy(a.config, a.unlock); print("사본 저장:", p); return 0
        if a.lock:
            c = schema.lock_config(a.config); print("잠금:", c["name"]); return 0
        cfg = _load(a)
        for w in cfg["warnings"]:
            print("[경고]", w)
        if a.init:
            from . import render
            render.ensure_timeline(cfg, a.graph_sentence, force=True)
            p = schema.save_config(cfg, schema.CONFIG_DIR, "anchor_tuning_config.json"); print("저장:", p)
            ex = copy.deepcopy(schema.load_config(p)); ex["name"] = "anchor_tuning_example"
            (schema.CONFIG_DIR / "anchor_tuning_config.example.json").write_text(json.dumps(ex, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            return 0
        if a.save:
            cfg["name"] = a.save
            from . import render
            render.ensure_timeline(cfg, a.graph_sentence)
            print("저장:", schema.save_config(cfg, schema.CONFIG_DIR, a.file)); return 0
        if not (a.preview or a.eyes or a.gates):
            return 0
        from . import render
        render.ensure_timeline(cfg, a.graph_sentence, force=a.retime or bool(a.set))
        out = Path(a.out) if a.out else render.OUT; out.mkdir(parents=True, exist_ok=True)
        mp4 = out / "anchor_tuning_preview_12s.mp4"
        info = render.render_preview(cfg, mp4)
        (out / "timeline.json").write_text(json.dumps({"auto": cfg["timeline"]["auto"], "unsupported": cfg["timeline"]["unsupported"], "warnings": cfg["warnings"]}, ensure_ascii=False, indent=2), encoding="utf-8")
        render.extract_eyes(mp4, info, out)
        if a.gates:
            g = {"1_identity": render.gate_identity(), "3_face": render.gate_face(cfg, mp4, info), "4_eye": render.gate_eye(cfg, mp4, info),
                 "5_finger": "해당 없음(손 에셋 없음)", "6_ffprobe": render.gate_probe(mp4), "blink_frames": info["frames"]}
            if a.verify_reload:
                g["2_reload"] = render.verify_reload(cfg, mp4, out / "tmp_cfgs")
            (out / "gates.json").write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(g, ensure_ascii=False, indent=1))
        return 0
    except schema.ConfigError as e:
        print(f"[{type(e).__name__}] {e}", file=sys.stderr); return 3


if __name__ == "__main__":
    sys.exit(main())
