"""coords.json 기반 핀 검증 뷰어(1단계 산출물). 핀: 딥네이비 #1F3450 + 흰 숫자 + 흰 2px 테두리 + 그림자."""
import json, html
from pathlib import Path
OUT = Path(r"D:\shorts_preview\astryx_bareos_rear_v3"); d = json.loads((OUT / "coords.json").read_text(encoding="utf-8"))
sec = []
for s in d["shots"]:
    pins = "".join(f'<i class="pin" style="left:{p["x_pct"]}%;top:{p["y_pct"]}%">{p["n"]}</i>' for p in s["pins"])
    leg = "".join(f'<li><b>{p["n"]}</b> {html.escape(p["label"])}</li>' for p in s["pins"])
    sec.append(f'<section id="{s["key"]}"><h2>{html.escape(s["title"])} <small>{s["key"]} · {s["w"]}x{s["h"]}</small></h2><div class="shot"><img src="{s["file"]}">{pins}</div><ol>{leg}</ol></section>')
nav = "".join(f'<a href="#{s["key"]}">{html.escape(s["title"])}</a>' for s in d["shots"])
(OUT / "index.html").write_text(f'''<!doctype html><meta charset="utf-8"><title>Bareos Astryx v3 · 1단계 검증</title>
<style>body{{margin:0;font:14px/1.5 'Malgun Gothic',sans-serif;background:#eef1f5;color:#1F3450}}nav{{position:sticky;top:0;background:#fff;padding:8px 12px;border-bottom:1px solid #ccd;display:flex;flex-wrap:wrap;gap:4px 12px;z-index:5;font-size:12px}}nav a{{color:#1F3450}}
section{{max-width:1920px;margin:20px auto;padding:0 16px}}h2 small{{color:#789;font-weight:400}}.shot{{position:relative;border:1px solid #ccd;background:#fff}}.shot img{{display:block;width:100%}}
.pin{{position:absolute;transform:translate(-50%,-50%);width:26px;height:26px;border-radius:50%;background:#1F3450;color:#fff;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.55);font:700 14px/22px sans-serif;text-align:center;font-style:normal}}
ol{{columns:3;list-style:none;padding:0}}li b{{display:inline-block;min-width:24px;height:24px;border-radius:50%;background:#1F3450;color:#fff;text-align:center;line-height:24px;margin-right:6px}}</style>
<nav>{nav}</nav>{"".join(sec)}''', encoding="utf-8")
(OUT / "preview_open.bat").write_text('@echo off\r\nstart "" "%~dp0index.html"\r\n', encoding="ascii")
print("ok", len(d["shots"]))
