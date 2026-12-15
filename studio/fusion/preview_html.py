"""시안 갤러리: stills 를 base64 로 인라인한 단일 HTML(외부 CDN 0). 버튼으로 ack JSON 다운로드."""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import sys
from pathlib import Path

FRAMES = (60, 117, 168, 237, 327, 378, 435, 504)


def _inline(p: Path) -> str:
    """3MB 상한: 가능하면 800px JPEG 로 줄여 인라인(디코드 실패 시 원본 PNG)."""
    try:
        import cv2
        import numpy as np
        im = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if im is not None:
            im = cv2.resize(im, (800, int(im.shape[0] * 800 / im.shape[1])), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    except ImportError:
        pass
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


def build(sb_path: Path, ack_path: Path, stills: Path) -> str:
    sb_bytes = sb_path.read_bytes()
    sha = hashlib.sha256(sb_bytes).hexdigest()
    if ack_path.exists():
        a = json.loads(ack_path.read_text(encoding="utf-8"))
        if a.get("sb_sha256") != sha:
            raise ValueError("ack sb_sha256 가 스토리보드 해시와 다르다")
    sb = json.loads(sb_bytes.decode("utf-8"))
    missing = [f"f{n}.png" for n in FRAMES if not (stills / f"f{n}.png").exists()]
    if missing:
        raise FileNotFoundError(f"stills 없음: {missing}")
    fps = sb["format"]["fps"]
    cards = "".join(
        f'<div class="card"><b>{html.escape(c["id"])}</b> {c["frames"][0]}–{c["frames"][1]}f ({c.get("sec", "")}s)'
        f' · {html.escape(str(c.get("type", "")))}<br>배경 {html.escape(str(c.get("background", ""))[:60])}'
        f'<br>{html.escape(" / ".join(c.get("copy_all", [])[:4]))}</div>' for c in sb["cuts"])
    imgs = "".join(
        f'<figure><img src="{_inline(stills / f"f{n}.png")}">'
        f'<figcaption>f{n} · {n / fps:.1f}s</figcaption></figure>' for n in FRAMES)
    facts = "".join(f'<tr><td>{html.escape(str(i.get("key", i.get("id", ""))))}</td><td>{html.escape(", ".join(i.get("display", [])))}</td></tr>'
                    for i in sb["facts"]["items"])
    ack = {"schema": "ack_v1", "id": sb["id"], "sb_sha256": sha,
           "approved_at": "", "approver": "주열", "notes": "시안 갤러리 버튼 승인"}
    ack_js = json.dumps(ack, ensure_ascii=False)
    return f"""<!doctype html><meta charset="utf-8"><title>{html.escape(sb["id"])} 시안</title>
<style>body{{font-family:sans-serif;background:#111;color:#eee;margin:20px}}.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}}
.card{{background:#222;padding:8px;font-size:13px}}.g{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:16px 0}}img{{width:100%}}
table{{border-collapse:collapse}}td{{border:1px solid #555;padding:4px 8px}}button{{font-size:18px;padding:10px 20px}}</style>
<h2>{html.escape(sb["id"])} · sha256 {sha[:12]}…</h2><div class="cards">{cards}</div><div class="g">{imgs}</div>
<h3>팩트 화이트리스트</h3><table>{facts}</table><h3>게이트: 렌더 후 qa_351.json 참고</h3>
<button onclick="var a={ack_js};a.approved_at=new Date().toISOString();var b=new Blob([JSON.stringify(a,null,1)],{{type:'application/json'}});var l=document.createElement('a');l.href=URL.createObjectURL(b);l.download='ack_{html.escape(sb["id"])}.json';l.click()">이 시안으로 렌더</button>"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sb", required=True)
    ap.add_argument("--ack", required=True)
    ap.add_argument("--stills", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        h = build(Path(a.sb), Path(a.ack), Path(a.stills))
    except (ValueError, FileNotFoundError) as e:
        print(f"실패: {e}", file=sys.stderr)
        return 1
    Path(a.out).write_text(h, encoding="utf-8")
    print("ok", Path(a.out).stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
