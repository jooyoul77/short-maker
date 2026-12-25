"""manual_recorder — 테스트 VM 매뉴얼 자동 캡처·초안 조립 (집 PC 테스트 VM 전용, 외부 전송 없음).

단계마다 스크린샷 + 빨간 박스 + 번호 배지 → steps.jsonl → 단일 HTML + Markdown 초안.
사용:
    rec = ManualRecorder("out/manual1", "계산기 사용법", vm_ok=True)
    rec.step("7 버튼을 누른다", point=(120, 340), command="", result="화면에 7 표시")
    rec.build()
"""
from __future__ import annotations
import base64, html, json, os, re, time
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as e:  # pragma: no cover
    raise SystemExit("Pillow 필요") from e

RED = (230, 30, 30)
# 마스킹 규칙: (패턴, 치환). 회사 실서버명·내부 IP·계정·비밀번호가 문서에 남지 않게 한다.
_PATTERNS = [
    (re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"), "<내부IP>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<IP>"),
    (re.compile(r"(?i)\b(password|passwd|pwd|pw|secret|token|api[_-]?key)\s*[:=]\s*\S+"), r"\1=<마스킹>"),
    (re.compile(r"(?i)(-p|--password)[ =]\S+"), r"\1 <마스킹>"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<이메일>"),
    (re.compile(r"(?i)\b[\w-]+\.(?:corp|internal|intra|local|lan)\b"), "<내부호스트>"),
    (re.compile(r"(?i)(C:\\Users\\)[^\\\s]+"), r"\1<사용자>"),
]


class UnsafeEnvironment(RuntimeError):
    pass


def mask_text(text: str, extra_terms=()) -> str:
    """민감 정보 마스킹. extra_terms: 회사 서버명·계정 등 추가 금칙어."""
    if not text:
        return text
    for pat, rep in _PATTERNS:
        text = pat.sub(rep, text)
    for t in extra_terms:
        if t:
            text = re.sub(re.escape(t), "<마스킹>", text, flags=re.I)
    return text


def find_sensitive(text: str, extra_terms=()) -> list[str]:
    """마스킹 전 원문에서 민감 패턴 적중 목록(체크용)."""
    hits = []
    for pat, rep in _PATTERNS:
        if pat.search(text or ""):
            hits.append(rep.split("\\")[0] or pat.pattern)
    hits += [t for t in extra_terms if t and t.lower() in (text or "").lower()]
    return hits


def _font(size):
    for f in ("malgunbd.ttf", "malgun.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def annotate(img: Image.Image, n: int, box=None, point=None, mask_regions=()) -> Image.Image:
    """빨간 박스(없으면 point 주변 자동 박스) + 번호 배지. mask_regions 는 검정 가림."""
    img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    for r in mask_regions:
        d.rectangle(r, fill=(0, 0, 0))
    w, h = img.size
    if box is None and point is not None:
        x, y = point
        box = (x - 40, y - 24, x + 40, y + 24)
    if box is not None:
        x0, y0, x1, y1 = [int(v) for v in box]
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(w - 1, x1), min(h - 1, y1)
        d.rectangle((x0, y0, x1, y1), outline=RED, width=4)
        bx, by = x0, max(0, y0 - 34)
    else:
        bx, by = 8, 8
    f = _font(22)
    r = 15
    d.ellipse((bx, by, bx + 2 * r, by + 2 * r), fill=RED, outline=(255, 255, 255), width=2)
    d.text((bx + r, by + r), str(n), fill=(255, 255, 255), font=f, anchor="mm")
    return img


def default_capture() -> Image.Image:
    from PIL import ImageGrab
    return ImageGrab.grab(all_screens=True)


class ManualRecorder:
    def __init__(self, out_dir, title="매뉴얼 초안", capture=None, vm_ok=None, extra_mask_terms=()):
        """vm_ok: 집 PC 테스트 VM(일반화 환경)에서만 True. None 이면 환경변수 MANUAL_RECORDER_VM=1 확인."""
        if vm_ok is None:
            vm_ok = os.environ.get("MANUAL_RECORDER_VM") == "1"
        if not vm_ok:
            raise UnsafeEnvironment("테스트 VM 전용: vm_ok=True 또는 MANUAL_RECORDER_VM=1 필요 (회사 PC·실서버 금지)")
        self.dir = Path(out_dir)
        (self.dir / "shots").mkdir(parents=True, exist_ok=True)
        self.title = mask_text(title, extra_mask_terms)
        self.capture = capture or default_capture
        self.terms = tuple(extra_mask_terms)
        self.log = self.dir / "steps.jsonl"
        self.n = sum(1 for _ in self.log.open(encoding="utf-8")) if self.log.exists() else 0

    def step(self, desc, command="", result="", point=None, box=None, mask_regions=(), img=None):
        self.n += 1
        raw = " ".join([desc, command, result])
        flagged = find_sensitive(raw, self.terms)
        shot = annotate(img if img is not None else self.capture(), self.n, box, point, mask_regions)
        name = f"shots/step{self.n:02d}.png"
        shot.save(self.dir / name)
        rec = {"n": self.n, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
               "desc": mask_text(desc, self.terms), "command": mask_text(command, self.terms),
               "result": mask_text(result, self.terms), "shot": name,
               "point": list(point) if point else None, "box": list(box) if box else None,
               "masked": flagged}
        with self.log.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def records(self):
        return [json.loads(l) for l in self.log.read_text(encoding="utf-8").splitlines() if l.strip()]

    def build(self):
        recs = self.records()
        md = [f"# {self.title}", ""]
        body = []
        for r in recs:
            md += [f"## {r['n']}. {r['desc']}", "", f"![단계 {r['n']}]({r['shot']})", ""]
            if r["command"]:
                md += ["```", r["command"], "```", ""]
            if r["result"]:
                md += [f"결과: {r['result']}", ""]
            b64 = base64.b64encode((self.dir / r["shot"]).read_bytes()).decode()
            cmd = f"<pre>{html.escape(r['command'])}</pre>" if r["command"] else ""
            res = f"<p class='res'>결과: {html.escape(r['result'])}</p>" if r["result"] else ""
            body.append(f"<section><h2>{r['n']}. {html.escape(r['desc'])}</h2>"
                        f"<img alt='단계 {r['n']}' src='data:image/png;base64,{b64}'>{cmd}{res}</section>")
        (self.dir / "manual.md").write_text("\n".join(md), encoding="utf-8", newline="\n")
        doc = ("<!doctype html><html lang='ko'><meta charset='utf-8'>"
               f"<title>{html.escape(self.title)}</title><style>"
               "body{font-family:'Malgun Gothic',sans-serif;max-width:900px;margin:2em auto;padding:0 1em;color:#222}"
               "img{max-width:100%;border:1px solid #ccc}pre{background:#f4f4f4;padding:.6em;overflow:auto}"
               "section{margin-bottom:2.5em}.res{color:#555}</style>"
               f"<h1>{html.escape(self.title)}</h1>{''.join(body)}</html>")
        (self.dir / "manual.html").write_text(doc, encoding="utf-8", newline="\n")
        return self.dir / "manual.html", self.dir / "manual.md"
