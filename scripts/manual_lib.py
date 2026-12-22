"""매뉴얼 docx 공통 도구: 북마크·내부 링크 목차·구성도 그림·표."""
from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont

MAXW, MAXH = 6.3, 7.0
FONT = "C:/Windows/Fonts/malgun.ttf"
FONTB = "C:/Windows/Fonts/malgunbd.ttf"


class Doc:
    def __init__(self, title, sub):
        d = Document()
        st = d.styles["Normal"]
        st.font.name = "Malgun Gothic"
        st.font.size = Pt(10)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), "Malgun Gothic")
        for n in ("Heading 1", "Heading 2", "Heading 3", "Title"):
            s = d.styles[n]
            s.font.name = "Malgun Gothic"
            s.element.rPr.rFonts.set(qn("w:eastAsia"), "Malgun Gothic")
        cp = d.core_properties
        cp.author = "백업 운영 담당"
        cp.title = title
        cp.comments = ""
        cp.last_modified_by = "백업 운영 담당"
        h = d.add_heading(title, 0)
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p = d.add_paragraph(sub)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        d.add_heading("목차 (클릭하면 해당 절로 이동)", 1)
        self.d = d
        self.marker = d.add_paragraph()  # 목차는 마지막에 이 위치 앞에 삽입
        self.entries = []
        self.n = 0

    # ---- 북마크·링크
    def _bookmark(self, p, name):
        self.n += 1
        s = OxmlElement("w:bookmarkStart")
        s.set(qn("w:id"), str(self.n))
        s.set(qn("w:name"), name)
        e = OxmlElement("w:bookmarkEnd")
        e.set(qn("w:id"), str(self.n))
        p._p.insert(1 if p._p.pPr is not None else 0, s)
        p._p.append(e)

    def link(self, p, text, anchor, size=None):
        h = OxmlElement("w:hyperlink")
        h.set(qn("w:anchor"), anchor)
        h.set(qn("w:history"), "1")
        r = OxmlElement("w:r")
        rpr = OxmlElement("w:rPr")
        c = OxmlElement("w:color")
        c.set(qn("w:val"), "0563C1")
        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        rpr.append(c)
        rpr.append(u)
        if size:
            sz = OxmlElement("w:sz")
            sz.set(qn("w:val"), str(int(size * 2)))
            rpr.append(sz)
        r.append(rpr)
        t = OxmlElement("w:t")
        t.text = text
        t.set(qn("xml:space"), "preserve")
        r.append(t)
        h.append(r)
        p._p.append(h)

    def H(self, text, level, key=None):
        p = self.d.add_heading(text, level)
        name = key or f"sec_{len(self.entries) + 1}"
        self._bookmark(p, name)
        self.entries.append((level, text, name))
        return name

    def toc(self):
        for level, text, name in self.entries:
            if level > 2:
                continue
            p = self.d.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.0 if level == 1 else 0.35)
            p.paragraph_format.space_after = Pt(1)
            self.link(p, text, name, 11 if level == 1 else 9.5)
            self.marker._p.addprevious(p._p)
        self.d.add_page_break()

    # ---- 본문 요소
    def para(self, text, bold=False):
        p = self.d.add_paragraph()
        r = p.add_run(text)
        r.bold = bold
        return p

    def bullets(self, items, style="List Bullet"):
        for i in items:
            self.d.add_paragraph(i, style=style)

    def code(self, text):
        p = self.d.add_paragraph()
        r = p.add_run(text)
        r.font.name = "Consolas"
        r.font.size = Pt(8.5)

    def pic(self, path, cap):
        im = Image.open(path)
        w, h = im.size
        wi = min(MAXW, MAXH * w / h)
        self.d.add_picture(str(path), width=Inches(wi))
        self.d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        c = self.d.add_paragraph(cap)
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.runs[0].font.size = Pt(8.5)
        c.runs[0].font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    def kv(self, rows):
        t = self.d.add_table(rows=0, cols=2)
        t.style = "Light Grid Accent 1"
        for k, v in rows:
            c = t.add_row().cells
            c[0].text = k
            c[1].text = v
            c[0].width = Inches(1.2)
            c[1].width = Inches(5.3)
            c[0].paragraphs[0].runs[0].bold = True

    def grid(self, head, rows, widths=None, links=None):
        """links: {(행, 열): 앵커} 이면 해당 칸을 내부 링크로 출력."""
        t = self.d.add_table(rows=1, cols=len(head))
        t.style = "Light Grid Accent 1"
        for i, h in enumerate(head):
            t.rows[0].cells[i].text = h
            t.rows[0].cells[i].paragraphs[0].runs[0].bold = True
        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            for ci, v in enumerate(row):
                if links and (ri, ci) in links:
                    cells[ci].paragraphs[0].text = ""
                    self.link(cells[ci].paragraphs[0], v, links[(ri, ci)])
                else:
                    cells[ci].text = v
        for r in t.rows:
            for i, c in enumerate(r.cells):
                if widths:
                    c.width = Inches(widths[i])
                for p in c.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(9)
        self.d.add_paragraph()

    def menu(self, level, title, shot, cap, rows, key=None):
        self.H(title, level, key)
        if shot and Path(shot).exists():
            self.pic(shot, cap)
        self.kv([("용도", rows[0]), ("주요 항목", rows[1]), ("운영 팁", rows[2]), ("주의", rows[3])])
        self.d.add_paragraph()

    def save(self, out):
        self.toc()
        self.d.save(out)
        print(out)


def draw_arch(path, boxes, arrows, size=(1400, 800)):
    """boxes: {번호: (제목, 부제, x, y, w, h, 색)} / arrows: [(from, to, 라벨)]"""
    im = Image.new("RGB", size, "white")
    g = ImageDraw.Draw(im)
    f, fb, fs = ImageFont.truetype(FONT, 22), ImageFont.truetype(FONTB, 26), ImageFont.truetype(FONT, 19)
    cen = {}
    for n, (t, sub, x, y, w, h, col) in boxes.items():
        g.rounded_rectangle((x, y, x + w, y + h), 16, fill=col, outline="#334155", width=3)
        g.ellipse((x - 18, y - 18, x + 22, y + 22), fill="#dc2626")
        g.text((x + 4, y - 15), str(n), font=fb, fill="white")
        g.text((x + 20, y + 16), t, font=fb, fill="#0f172a")
        for i, line in enumerate(sub.split("\n")):
            g.text((x + 20, y + 56 + i * 28), line, font=f, fill="#1e293b")
        cen[n] = (x + w // 2, y + h // 2, x, y, w, h)

    def edge(a, b):
        ax, ay, x1, y1, w1, h1 = cen[a]
        bx, by, x2, y2, w2, h2 = cen[b]
        if abs(bx - ax) >= abs(by - ay):
            sx = x1 + w1 if bx > ax else x1
            ex = x2 if bx > ax else x2 + w2
            return (sx, ay), (ex, by)
        sy = y1 + h1 if by > ay else y1
        ey = y2 if by > ay else y2 + h2
        return (ax, sy), (bx, ey)

    for a, b, lab in arrows:
        (sx, sy), (ex, ey) = edge(a, b)
        g.line((sx, sy, ex, ey), fill="#0369a1", width=4)
        import math
        ang = math.atan2(ey - sy, ex - sx)
        for da in (2.6, -2.6):
            g.line((ex, ey, ex + 18 * math.cos(ang + da), ey + 18 * math.sin(ang + da)), fill="#0369a1", width=4)
        mx, my = (sx + ex) // 2, (sy + ey) // 2
        tw = g.textlength(lab, font=fs)
        g.rectangle((mx - tw / 2 - 5, my - 14, mx + tw / 2 + 5, my + 14), fill="white")
        g.text((mx - tw / 2, my - 13), lab, font=fs, fill="#075985")
    im.save(path)
    return path
