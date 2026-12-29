"""뮤즈 대본 컷별 실측 CNN 스타일 장표 4장(base64 내장) 시안 HTML 생성. 시안 전용(렌더·업로드 아님)."""
import base64, io
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
fm.fontManager.addfont("C:/Windows/Fonts/malgunbd.ttf"); fm.fontManager.addfont("C:/Windows/Fonts/malgun.ttf")
plt.rcParams.update({"font.family": "Malgun Gothic", "axes.unicode_minus": False})
BG, RED, GRN, TX, GR = "#0b0f19", "#e5242b", "#22c55e", "#f5f7fa", "#8a94a6"
W, H = 10.8, 6.075  # 16:9

def fig_new(title, sub):
    f = plt.figure(figsize=(W, H), dpi=120, facecolor=BG)
    f.patches.append(plt.Rectangle((0, 0.93), 0.012, 0.07, transform=f.transFigure, color=RED))
    f.text(0.03, 0.935, title, color=TX, fontsize=22, weight="bold", va="bottom")
    f.text(0.03, 0.885, sub, color=GR, fontsize=11, va="top")
    f.text(0.97, 0.03, "숫자로 읽는 세상 · 2026-12-29 장마감 보도 기준", color=GR, fontsize=8, ha="right")
    return f

def b64(f):
    b = io.BytesIO(); f.savefig(b, format="png", facecolor=BG); plt.close(f)
    return base64.b64encode(b.getvalue()).decode()

def style(ax):
    ax.set_facecolor(BG)
    for s in ax.spines.values(): s.set_visible(False)
    ax.tick_params(colors=TX, labelsize=12); ax.grid(axis="x", color="#1f2937")

# ① 코스피 + 수급
f = fig_new("코스피 5,139.09  ▼2.05%", "개인 순매도 vs 외국인·기관 순매수 (조 원)")
f.text(0.03, 0.80, "5,139.09", color=RED, fontsize=44, weight="bold", va="top")
f.text(0.34, 0.76, "-2.05%", color=RED, fontsize=26, weight="bold", va="top")
ax = f.add_axes([0.12, 0.12, 0.8, 0.5]); style(ax)
names = ["개인", "외국인+기관"]; vals = [-2.1698, 2.2694]
bars = ax.barh(names, vals, color=[RED, GRN], height=0.55)
for y, v in enumerate(vals):
    ax.text(v + (0.06 if v > 0 else -0.06), y, f"{v:+.2f}조", color=TX, fontsize=16, weight="bold", va="center", ha="left" if v > 0 else "right")
ax.set_xlim(-3.4, 3.4); ax.axvline(0, color=GR, lw=1)
img1 = b64(f)

# ② 삼성/하이닉스 vs 필반
f = fig_new("반도체 엇갈림", "일간 등락률 (%) — 국내 대형주 하락 vs 필라델피아반도체 상승")
ax = f.add_axes([0.1, 0.14, 0.84, 0.64]); style(ax); ax.grid(axis="y", color="#1f2937"); ax.grid(axis="x", visible=False)
n = ["삼성전자", "SK하이닉스", "필라델피아반도체"]; v = [-2.72, -3.74, 0.84]
ax.bar(n, v, color=[RED, RED, GRN], width=0.5); ax.axhline(0, color=GR, lw=1)
for i, x in enumerate(v):
    ax.text(i, x + (0.18 if x > 0 else -0.18), f"{x:+.2f}%", color=TX, fontsize=18, weight="bold", ha="center", va="bottom" if x > 0 else "top")
ax.set_ylim(-4.8, 1.8)
img2 = b64(f)

# ③ 지표 보드
f = fig_new("돈값 지표 보드", "환율 · 미국 10년물 · WTI")
items = [("원/달러 환율", "1,339.4원", "#f5f7fa"), ("美 10년물 금리", "약 5.03%", RED), ("WTI 유가", "$79.89", "#f5f7fa")]
for i, (k, val, c) in enumerate(items):
    x = 0.03 + i * 0.32
    f.patches.append(plt.Rectangle((x, 0.14), 0.30, 0.62, transform=f.transFigure, facecolor="#141b2d", edgecolor=RED if i == 1 else "#243049", lw=2))
    f.text(x + 0.15, 0.66, k, color=GR, fontsize=15, ha="center")
    f.text(x + 0.15, 0.42, val, color=c, fontsize=30, weight="bold", ha="center")
img3 = b64(f)

# ④ 타임라인
f = fig_new("반도체 수출통제 일정", "보도 기준 · 시행 여부 미확인 항목 구분")
ax = f.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off"); ax.patch.set_alpha(0)
ax.plot([0.1, 0.9], [0.45, 0.45], color=GR, lw=3)
for x, c, t1, t2 in [(0.2, GRN, "오늘 (12/29)", "법안 발효 예고 보도"), (0.8, RED, "내년 1/1", "대중 반도체 수출통제법 자동 발효 예정")]:
    ax.scatter([x], [0.45], s=380, color=c, zorder=3)
    ax.text(x, 0.58, t1, color=TX, fontsize=17, weight="bold", ha="center")
    ax.text(x, 0.33, t2, color=TX, fontsize=12, ha="center", wrap=True)
ax.add_patch(plt.Rectangle((0.28, 0.1), 0.44, 0.13, color="#141b2d", ec="#f59e0b", lw=2))
ax.text(0.5, 0.165, "中 희토류 반격: 검토 단계 · 시행 여부 미확인", color="#f59e0b", fontsize=14, weight="bold", ha="center", va="center")
img4 = b64(f)

imgs = [img1, img2, img3, img4]
def im(i): return f'<img src="data:image/png;base64,{imgs[i]}" alt="cut">'
def card(n, tm, visual, line, memo=""):
    m = f'<p class="memo">📝 {memo}</p>' if memo else ""
    return f'<section><h3>컷 {n} <small>{tm}</small></h3>{visual}<p class="line">대사: {line}</p>{m}</section>'
ph = lambda t, c="#e5242b": f'<div class="box" style="border-color:{c}">{t}</div>'
cuts = [
 card(1, "0~3초", im(0), "코스피가 오천백삼십구, 이 퍼센트 넘게 빠졌는데요.", "원문 '이 퍼센트 넘게' → 실제 -2.05%(이 점 영오 퍼센트)로 확인 필요. 원문 유지."),
 card(2, "", im(0), "개인은 이조 천육백구십팔억 원을 팔았고요. 그런데 외국인과 기관은 합쳐서 이조 이천육백구십사억 원을 사들인 겁니다.", "수급 막대는 컷1 장표 재사용(① 수급 막대)."),
 card(3, "", im(1), "그래서 삼성전자와 에스케이하이닉스도 함께 내렸는데요. 각각 이 점 칠이 퍼센트, 삼 점 칠사 퍼센트 하락입니다."),
 card(4, "", im(2), "환율은 천삼백삼십구 점 사원, 미국 십년물은 약 오 점 영삼 퍼센트인데요. 돈값이 비싼 구간이라는 점입니다.", "완화 후보: '돈값이 비싼 구간이라는 점입니다' → '금리 부담이 큰 구간입니다'(단정 완화). 원문 유지."),
 card(5, "", ph("🚨 속보 · 미국 쿠바 공습 소식 — 증시 영향 단정 불가"), "미국 쿠바 공습 소식도 나왔는데요. 증시 영향은 아직 단정할 수 없습니다.", "텍스트 자막만(사진·인물 없음)."),
 card(6, "", im(3), "그런데 대중 반도체 수출통제법은 보도 기준 내년 일월 일일 자동 발효 예정이고요. 중국 희토류 반격은 검토 단계로 시행 여부는 미확인입니다."),
 card(7, "", ph("👛 지갑 그래픽(본 제작 시 벡터 아이콘)", "#8a94a6"), "내 지갑으로 번역하면, 반도체 비중이 큰 계좌일수록 오늘 변동이 더 크게 느껴지는 날입니다."),
 card(8, "", ph("🔔 구독 버튼 + 설명란·고정댓글 안내", "#8a94a6"), "숫자로 읽는 세상, 구독하시고 자세한 수치는 설명란과 고정댓글에서 확인하세요."),
]
html = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>경제쇼츠 시각 시안 v3</title><style>
body{{background:#05070c;color:#f5f7fa;font-family:"Malgun Gothic",sans-serif;max-width:760px;margin:0 auto;padding:14px}}
h1{{font-size:20px;border-left:6px solid #e5242b;padding-left:10px}} section{{margin:22px 0;border-bottom:1px solid #1f2937;padding-bottom:16px}}
h3{{margin:0 0 8px;color:#e5242b}} small{{color:#8a94a6}} img{{width:100%;border-radius:8px}}
.box{{border:2px dashed;border-radius:8px;padding:40px 12px;text-align:center;background:#141b2d;font-size:18px;font-weight:bold}}
.line{{font-size:16px;line-height:1.55}} .memo{{font-size:13px;color:#f59e0b}} .t{{color:#8a94a6;font-size:14px}}
</style></head><body><h1>[시안 v3] 코스피 5,139, 개인만 팔았다? — 뮤즈 대본 + 실측 차트</h1>
<p class="t">제목 3안: ① 코스피 5,139, 개인만 팔았다? ② 삼성전자·하이닉스 동반 하락, 왜? ③ 반도체 규제 시한이 다가온다<br>대본 55~60초 · 시안 전용(본 렌더·업로드 아님) · 실측 수치 차트, AI 인물·지폐 이미지 없음</p>
{"".join(cuts)}</body></html>'''
out = "D:/shorts_preview/econ_sian_20261229_cuba_chip_v3_muse_visual.html"
open(out, "w", encoding="utf-8", newline="\n").write(html)
print(out, len(html) // 1024, "KB", html.count("data:image/png;base64"), "img tags")
