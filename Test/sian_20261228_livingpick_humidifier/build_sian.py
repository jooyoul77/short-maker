import json, base64
from pathlib import Path
R = Path(r"D:/shorts-maker"); A = R / "docs/blog_drafts/assets/coupang_9738488080"
T = json.load(open(R / "Test/sian_20261228_livingpick_humidifier/times.json"))["times"]
L = [l.strip() for l in open(R / "docs/scripts/livingpick_humidifier_20261228.txt", encoding="utf-8") if l.strip()]
# (이미지, 라인 인덱스들, 컷 라벨)
CUTS = [("05", [0], "훅"), ("02", [1], "4L 대용량"), ("08", [2], "밤새 보충 없음"), ("04", [3], "저소음"),
        ("07", [4], "뜨겁지 않은 복합식"), ("03", [5], "상부 급수"), ("09", [6], "통세척+솔"), ("06", [7, 8, 9], "무드등·마무리")]
cards = ""
for n, (img, idx, lab) in enumerate(CUTS, 1):
    b = base64.b64encode((A / f"{img}.jpg").read_bytes()).decode()
    s, e = T[idx[0]][0], T[idx[-1]][1]
    txt = "<br>".join(L[i] for i in idx)
    cards += f'<section><div class="ph"><img src="data:image/jpeg;base64,{b}"><span class="no">컷 {n}</span></div><div class="tx"><div class="tm">{s:.1f}s – {e:.1f}s · 공식 {img}.jpg</div><div class="lb">{lab}</div><p>{txt}</p></div></section>'
html = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>리빙픽 가습기 시안</title>
<style>body{{margin:0;background:#f6efe3;font-family:"Pretendard","Malgun Gothic",sans-serif;color:#3b2f24}}
header{{padding:28px 20px 8px;text-align:center}}h1{{font-family:Georgia,"Noto Serif KR",serif;font-size:24px;margin:0}}
.sub{{font-size:13px;color:#8a7561;margin-top:6px}}audio{{width:92%;max-width:520px;margin:14px 0}}
main{{max-width:980px;margin:0 auto;padding:12px;display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}}
section{{background:#fffaf0;border-radius:14px;overflow:hidden;box-shadow:0 2px 10px #0001}}
.ph{{position:relative;aspect-ratio:9/16;background:#eee}}.ph img{{width:100%;height:100%;object-fit:cover;display:block}}
.no{{position:absolute;left:10px;top:10px;background:#3b2f24;color:#fff;font-size:12px;padding:3px 9px;border-radius:99px}}
.tx{{padding:12px 14px 16px}}.tm{{font-size:12px;color:#9b8873}}.lb{{font-weight:700;margin:4px 0;color:#b5733a}}p{{margin:0;font-size:17px;line-height:1.5;font-family:Georgia,"Noto Serif KR",serif}}
footer{{text-align:center;font-size:12px;color:#9b8873;padding:16px}}</style>
<header><h1>오늘의 리빙픽 · 4L 가습기</h1><div class="sub">쇼츠 시안 · 음성 {T[-1][1]:.1f}초 · 공식 이미지 8컷 · AI 이미지 0장</div>
<audio controls src="livingpick_humidifier_20261228_voice.mp3"></audio></header><main>{cards}</main>
<footer>시안 전용(본 영상 아님) · 9:16 중앙 크롭 기준 · 제품 이미지의 로고는 공식컷 원본 그대로</footer></html>'''
out = Path(r"D:/shorts_preview/livingpick_humidifier_20261228_sian.html"); out.write_text(html, encoding="utf-8"); print(out, out.stat().st_size)
