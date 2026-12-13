"""#288 통계청(국가데이터처) 보도자료 수집 → "왜 지금 위기인지" 쇼츠 주제 후보 추출기.

수집(RSS + 게시판 목록 + 본문)과 후보 생성까지만 한다. 렌더·TTS·업로드·큐 투입은 하지 않는다.
표준 라이브러리만 쓴다(urllib·xml.etree·re·json). 규칙·산출물은 docs/kostat-topics.md.

종료 코드: 0 정상 / 2 인자 오류 / 3 수집 실패(데이터·캐시 없음) / 4 저장 실패
"""
from __future__ import annotations

import argparse
import html as _html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date as _date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BASE = "https://mods.go.kr"
LEGACY = "https://kostat.go.kr"  # 301 → mods.go.kr, 안내용
RSS_PATH = "/board.es?mid=a10301010000&bid=a103010100&act=rss"
BOARDS = [
    {"key": "cpi", "label": "소비자물가동향", "mid": "a10301040100", "bid": "213"},
    {"key": "household", "label": "가계동향조사", "mid": "a10301040100", "bid": "214"},
    {"key": "finance", "label": "가계금융복지조사", "mid": "a10301040100", "bid": "215"},
    {"key": "employment", "label": "고용동향", "mid": "a10301030100", "bid": "210"},
    {"key": "industry", "label": "산업활동동향", "mid": "a10301050100", "bid": "216"},
    {"key": "population", "label": "인구동향", "mid": "a10301020100", "bid": "204"},
    {"key": "migration", "label": "국내인구이동통계", "mid": "a10301020100", "bid": "205"},
]
PRIORITY_BOARDS = ("cpi", "industry", "finance", "employment")
SEEN = ROOT / "data" / "kostat_seen.json"
CACHE = ROOT / "data" / "kostat_cache" / "last_good.json"
BRIEF_MD = ROOT / "data" / "brief" / "kostat_candidates.md"
BRIEF_JSON = ROOT / "data" / "brief" / "kostat_candidates.json"
ARCHIVE = ROOT / "data" / "brief" / "kostat"
FACTS_DIR = ROOT / "data" / "brief" / "kostat_facts"
ORDER_DIR = ROOT / "work" / "kostat" / "orders"
LOG_DIR = ROOT / "output" / "kostat"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) shorts-maker/kostat-topics"

SEEN_SCHEMA = "kostat_seen_v1"
CAND_SCHEMA = "kostat_candidates_v1"
SEEN_MAX = 500
CACHE_MAX = 30
OLLAMA = "http://127.0.0.1:11434"
OLLAMA_CHAIN = ["qwen3:14b", "gemma4:12b"]
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
KEYWORDS = ("물가", "소비자물가", "생활물가", "신선식품", "가계", "소득", "소비", "소매판매", "생산", "투자", "건설",
            "고용", "실업", "취업", "출생", "출산", "고령", "인구", "이동", "가계부채", "부채", "저축", "금융", "복지")
NEG_RE = re.compile(r"감소|하락|악화|최저|최대|줄어|둔화|위축|부진|저조|감퇴")
POS_EXC_RE = re.compile(r"실업|사망")  # 줄어드는 게 좋은 지표
CRISIS_WORD = "위기"
BULLET_RE = re.compile(r"^[□○ㅇ▣■◇◆●▶※\-\s]+")
KOREAN_TOP = ("[", "<")


class FetchError(Exception):
    pass


# ───────────────────────── 로그 ─────────────────────────
_LOG_LINES: list[str] = []


def log(msg: str) -> None:
    _LOG_LINES.append(msg)
    print(msg, file=sys.stderr)


def flush_log(day: str) -> None:
    if not _LOG_LINES:
        return
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_DIR / f"run_{day}.log", "a", encoding="utf-8") as f:
            ts = datetime.now().strftime("%H:%M:%S")
            for ln in _LOG_LINES:
                f.write(f"[{ts}] {ln}\n")
    except OSError:
        pass
    _LOG_LINES.clear()


# ───────────────────────── 파서(순수 함수) ─────────────────────────
def decode(raw: bytes, content_type: str = "") -> str:
    m = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    encs = ["utf-8-sig"]
    if m:
        encs.append(m.group(1))
    encs.append("cp949")
    for e in encs:
        try:
            return raw.decode(e)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def _clean(s: str) -> str:
    s = s.replace("\r", " ").replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r"-->", " ", s)).strip()


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def norm_title(t: str) -> str:
    return re.sub(r"[\s\W_]+", "", t or "").lower()


def _fmt_pub(s: str | None) -> str | None:
    """RSS pubDate → 'YYYY-MM-DD HH:MM'. 14자리(YYYYMMDDHHMM) 또는 RFC822. 실패는 None."""
    s = (s or "").strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?", s)
    if m:
        y, mo, d, hh, mm = m.group(1), m.group(2), m.group(3), m.group(4) or "00", m.group(5) or "00"
        try:
            datetime(int(y), int(mo), int(d))
        except ValueError:
            return None
        return f"{y}-{mo}-{d} {hh}:{mm}"
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(s).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None


def board_by_bid(bid: str | None):
    return next((b for b in BOARDS if b["bid"] == str(bid)), None)


def parse_rss(xml_bytes) -> list[dict]:
    if isinstance(xml_bytes, str):
        xml_bytes = xml_bytes.encode("utf-8")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    out = []
    for it in root.iter("item"):
        def tx(tag):
            e = it.find(tag)
            return (e.text or "").strip() if e is not None and e.text else ""
        seq, cd = tx("seq"), tx("cd")
        link = tx("link")
        if not (seq and cd):
            m = re.search(r"bid=([\w]+)", link)
            n = re.search(r"list_no=(\d+)", link)
            cd, seq = cd or (m.group(1) if m else ""), seq or (n.group(1) if n else "")
        title = _squash(_html.unescape(tx("title")))
        if not (seq and title):
            continue
        summ = _html.unescape(tx("description")).replace("\r", "")
        summ = "\n".join(_squash(l) for l in summ.split("\n") if _squash(l))
        bd = board_by_bid(cd)
        out.append({"key": f"{cd}:{seq}", "board_key": bd["key"] if bd else None, "bid": cd, "list_no": seq,
                    "title": title, "url": link, "published": _fmt_pub(tx("pubDate")), "summary": summ})
    return out


_ROW_RE = re.compile(r'<a\s+class="board_link"\s+href="[^"]*?[?&]list_no=(\d+)[^"]*"[^>]*>(.*?)</a>', re.S)


def parse_board_list(html: str, mid: str, bid: str) -> list[dict]:
    out, seen = [], set()
    ms = list(_ROW_RE.finditer(html))
    for i, m in enumerate(ms):
        list_no, inner = m.group(1), m.group(2)
        if list_no in seen:
            continue
        seen.add(list_no)
        t = re.sub(r"<!--.*?-->", " ", inner, flags=re.S)
        t = re.sub(r"<[^>]+>", " ", t)
        title = _squash(_clean(_html.unescape(t)))
        end = ms[i + 1].start() if i + 1 < len(ms) else len(html)
        tail = html[m.end(): min(end, m.end() + 400)]
        d = re.search(r"20\d\d-\d\d-\d\d", tail)
        if not title:
            continue
        out.append({"key": f"{bid}:{list_no}", "bid": bid, "mid": mid, "list_no": list_no, "title": title,
                    "url": f"{BASE}/board.es?mid={mid}&bid={bid}&act=view&list_no={list_no}",
                    "published": d.group(0) if d else None})
    return out


_ATTACH_RE = re.compile(r"\.(hwpx?|xlsx?|pdf|zip|docx?|pptx?|csv)\s*$", re.I)
_SKIP_LINE_RE = re.compile(r"공공누리|저작물은|조건에 따라|인공지능 학습|목록보기|다운로드|미리보기|첨부파일")


def _text_lines(frag: str) -> list[str]:
    frag = re.sub(r"<!--.*?-->", "", frag, flags=re.S)
    frag = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", frag, flags=re.S | re.I)
    frag = re.sub(r"<(br|/p|/li|/div|/tr|/h\d|/td|/th)[^>]*>", "\n", frag, flags=re.I)
    t = _html.unescape(re.sub(r"<[^>]+>", "", frag))
    lines = [_squash(l.replace("\xa0", " ")) for l in t.replace("\r", "").split("\n")]
    return [l for l in lines if l]


def parse_detail(html: str) -> dict:
    m = re.search(r'<h4[^>]*class="bv_title"[^>]*>(.*?)</h4>', html, re.S)
    title = _squash(_html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))) if m else ""
    d = re.search(r"<strong>담당부서</strong>\s*<span>(.*?)</span>", html, re.S)
    dept = _squash(_html.unescape(re.sub(r"<[^>]+>", "", d.group(1)))) if d else ""
    head_end = html.find('class="bv_c"')
    head = html[: head_end if head_end > 0 else len(html)]
    pm = re.search(r"게시일</strong>.*?(20\d\d-\d\d-\d\d)", head, re.S)
    published = pm.group(1) if pm else None
    body = html[head_end:] if head_end > 0 else html
    lines_all = _text_lines(body)
    attachments = [l for l in lines_all if _ATTACH_RE.search(l)]
    lines = [l for l in lines_all
             if not _ATTACH_RE.search(l) and not _SKIP_LINE_RE.search(l)
             and not re.fullmatch(r"\(?[\d.]+\s*[KMG]?B\)?", l) and l != 'class="bv_c">']
    lines = [l for l in lines if not l.startswith('class="') and not re.search(r"\d{2,3}-\d{3,4}-\d{4}", l)]
    bullets = [l for l in lines if len(l) >= 30 and re.search(r"\d", l) and not l.startswith("*")]
    return {"title": title, "dept": dept, "bullets": bullets, "lines": lines, "attachments": attachments,
            "published": published}


# ───────────────────────── 숫자 검증 ─────────────────────────
_NUM_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def _to_half(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        if 0xFF10 <= o <= 0xFF19:
            out.append(chr(o - 0xFF10 + 48))
        elif ch == "．":
            out.append(".")
        elif ch == "，":
            out.append(",")
        else:
            out.append(ch)
    return "".join(out)


def number_tokens(text: str) -> set[str]:
    """숫자 토큰 → 정규화 값 문자열(쉼표·부호·%·p 무시, 소수 끝 0 정리)."""
    toks = set()
    for t in _NUM_RE.findall(_to_half(text or "")):
        try:
            v = Decimal(t.replace(",", "")).normalize()
        except InvalidOperation:
            continue
        toks.add(format(v, "f"))
    return toks


def verify_numbers(candidate_texts: list[str], source_text: str) -> list[str]:
    src = number_tokens(source_text)
    missing = []
    for tx in candidate_texts:
        for t in sorted(number_tokens(tx)):
            if t not in src and t not in missing:
                missing.append(t)
    return missing


def direction_of(lines: list[str]) -> str:
    """원문 줄에서 코드가 보는 방향. 좋은 지표(실업·사망)의 감소는 위기로 세지 않는다."""
    neg = pos = 0
    for l in lines:
        if NEG_RE.search(l):
            if POS_EXC_RE.search(l):
                pos += 1
            else:
                neg += 1
        elif re.search(r"증가|상승|개선|확대|회복", l):
            pos += 1
    if neg and not pos:
        return "negative"
    if neg:
        return "mixed"
    return "positive"


# ───────────────────────── 네트워크 ─────────────────────────
def fetch(url: str, timeout: int = 20, retries: int = 2, _sleep=time.sleep) -> str:
    last = "unknown"
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                ct = r.headers.get("Content-Type", "")
            if not raw:
                raise FetchError("empty")
            return decode(raw, ct)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, FetchError) as e:
            last = type(e).__name__ + (f" {e.code}" if isinstance(e, urllib.error.HTTPError) else "")
            if i < retries:
                _sleep(2)
    raise FetchError(last)


class Fetcher:
    """온라인 수집기. 테스트는 이 클래스를 상속하거나 바꿔 끼운다."""
    sleep_between = 1.0

    def __init__(self):
        self._last = 0.0

    def _get(self, url: str) -> str:
        wait = self.sleep_between - (time.time() - self._last)
        if wait > 0 and self._last:
            time.sleep(wait)
        try:
            return fetch(url)
        finally:
            self._last = time.time()

    def rss(self) -> bytes:
        return self._get(BASE + RSS_PATH).encode("utf-8")

    def board(self, b: dict) -> str:
        return self._get(f"{BASE}/board.es?mid={b['mid']}&bid={b['bid']}")

    def detail(self, item: dict) -> str:
        return self._get(item["url"])


class OfflineFetcher(Fetcher):
    """픽스처 디렉터리로 수집 흉내(네트워크 없음). 본문은 제목이 같은 view_*.html 을 찾아 준다."""
    sleep_between = 0.0

    def __init__(self, d: Path):
        super().__init__()
        self.d = Path(d)

    def rss(self) -> bytes:
        p = self.d / "rss.xml"
        if not p.exists():
            raise FetchError("no fixture rss")
        return p.read_bytes()

    def board(self, b: dict) -> str:
        p = self.d / f"list_{b['key']}.html"
        if not p.exists():
            raise FetchError(f"no fixture list_{b['key']}")
        return decode(p.read_bytes())

    def detail(self, item: dict) -> str:
        for p in sorted(self.d.glob("view_*.html")):
            h = decode(p.read_bytes())
            if norm_title(parse_detail(h)["title"]) == norm_title(item["title"]):
                return h
        raise FetchError("no fixture view")


# ───────────────────────── 상태 파일 ─────────────────────────
def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_seen() -> dict:
    try:
        d = json.loads(SEEN.read_text(encoding="utf-8-sig"))
        if d.get("schema") != SEEN_SCHEMA or not isinstance(d.get("items"), dict):
            raise ValueError("schema")
        return d
    except FileNotFoundError:
        return {"schema": SEEN_SCHEMA, "updated_at": "", "items": {}}
    except (OSError, ValueError, AttributeError):
        log("seen_corrupt: kostat_seen.json 을 못 읽어 빈 상태로 시작(이번 실행은 전부 신규로 처리)")
        return {"schema": SEEN_SCHEMA, "updated_at": "", "items": {}}


def trim_seen(seen: dict, cap: int = SEEN_MAX) -> dict:
    items = seen["items"]
    if len(items) > cap:
        order = sorted(items, key=lambda k: (items[k].get("first_seen", ""), items[k].get("published") or ""))
        for k in order[: len(items) - cap]:
            del items[k]
    return seen


def save_seen(seen: dict) -> None:
    seen["schema"] = SEEN_SCHEMA
    seen["updated_at"] = now_iso()
    _atomic_write(SEEN, json.dumps(trim_seen(seen), ensure_ascii=False, indent=1))


def now_iso() -> str:
    return datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%dT%H:%M:%S+09:00")


# ───────────────────────── LLM ─────────────────────────
SYSTEM = (
    "당신은 한국 통계 보도자료를 1분 쇼츠 주제로 정리하는 편집자입니다. 제공된 문장만 근거로 JSON 한 개만 출력합니다.\n"
    "규칙:\n"
    "- 제공된 문장에 없는 숫자·원인·전망·집단을 만들지 않습니다. 숫자는 제공된 표기 그대로 씁니다.\n"
    "- 제공된 문장에 없는 숫자(분기·순위·합계·차이 계산값 등)는 어디에도 쓰지 않습니다.\n"
    "- 숫자가 좋아지는 방향이면 direction 을 positive 로 하고 위기라고 쓰지 않습니다.\n"
    "- 투자 권유·매수·매도·수익 보장·보유·계좌 표현 금지. 이모지·영어 약어·목록기호·괄호설명 금지. ~요/~죠 체.\n"
    '출력 형식(다른 텍스트 금지): {"title":"내부용 후보 제목 40자 이내","hook":["1줄 60자 이내","2줄 60자 이내"](정확히 2개),'
    '"numbers":[{"label":"소매판매(전월비)","value":"-4.2","unit":"%"}],'
    '"why_crisis":"왜 지금 위기인지 1줄 80자 이내","direction":"negative|mixed|positive"}\n'
    "numbers 는 2~3개, value 는 숫자만(부호 가능)."
)


class LLMError(Exception):
    pass


def _post_json(url: str, body: dict, headers: dict | None = None, timeout: int = 240) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise LLMError(f"http {e.code}") from None  # URL·키가 메시지에 섞이지 않게
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise LLMError(type(e).__name__) from None


def gemini_key() -> str:
    try:
        from studio import env as _env
        _env.load_env()
        return (_env.get("GEMINI_API_KEY", "") or "").strip()
    except Exception:
        return ""


def installed_ollama() -> list[str]:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as r:
            names = {m["name"] for m in json.loads(r.read().decode("utf-8")).get("models", [])}
        return [m for m in OLLAMA_CHAIN if m in names]
    except Exception:
        return []


class LLMClient:
    """로컬 Ollama 체인 → Gemini. ask() 는 (원문 텍스트, 모델명) 을 돌려주거나 LLMError."""

    def __init__(self, use_gemini: bool = True):
        self.models = installed_ollama()
        self.key = gemini_key() if use_gemini else ""
        self.dead: set[str] = set()

    @property
    def name(self) -> str:
        return self.models[0] if self.models else (GEMINI_MODEL if self.key else "fallback:none")

    def ask(self, system: str, user: str) -> tuple[str, str]:
        for m in self.models:
            if m in self.dead:
                continue
            try:
                r = _post_json(OLLAMA + "/api/chat", {
                    "model": m, "stream": False, "think": False, "format": "json",
                    "options": {"temperature": 0.2, "num_ctx": 4096},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
                txt = (r.get("message", {}).get("content") or "").strip()
                if txt:
                    return txt, m
            except LLMError as e:
                log(f"llm_fail {m}: {e}")
                self.dead.add(m)
        if self.key and GEMINI_MODEL not in self.dead:
            try:
                r = _post_json(f"{GEMINI_BASE}/models/{GEMINI_MODEL}:generateContent", {
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048,
                                         "responseMimeType": "application/json"}},
                    headers={"x-goog-api-key": self.key}, timeout=60)
                txt = r["candidates"][0]["content"]["parts"][0]["text"].strip()
                if txt:
                    return txt, GEMINI_MODEL
            except (LLMError, KeyError, IndexError, TypeError) as e:
                log(f"llm_fail gemini: {e if isinstance(e, LLMError) else 'bad_response'}")
                self.dead.add(GEMINI_MODEL)
        raise LLMError("no_llm")


def gemini_probe() -> int:
    key = gemini_key()
    print(f"GEMINI_API_KEY: {'있음' if key else '없음'}")
    if not key:
        return 0
    try:
        req = urllib.request.Request(f"{GEMINI_BASE}/models?pageSize=100", headers={"x-goog-api-key": key})
        with urllib.request.urlopen(req, timeout=20) as r:
            names = [m.get("name", "").replace("models/", "") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
        print(f"모델 {len(names)}개, {GEMINI_MODEL} {'있음' if GEMINI_MODEL in names else '없음'}")
    except urllib.error.HTTPError as e:
        print(f"모델 목록 실패: http {e.code}")
    except Exception as e:
        print(f"모델 목록 실패: {type(e).__name__}")
    return 0


def parse_llm_json(txt: str) -> dict | None:
    txt = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip()
    a, b = txt.find("{"), txt.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        d = json.loads(txt[a: b + 1])
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


# ───────────────────────── 후보 생성 ─────────────────────────
def period_of(title: str, published: str) -> str:
    m = re.search(r"(\d{4})년\s*(\d{1,2})월", title)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.search(r"(\d{4})년\s*(?:\d/)?(\d)\s*/?\s*4?분기", title)
    if m:
        return f"{m.group(1)}-Q{m.group(2)}"
    m = re.search(r"(\d{4})년", title)
    return m.group(1) if m else (published or "")[:7]


_UNIT = r"(%p|%포인트|%|p|천명|만명|명|조원|억원|만원|원|만개|개|건|가구|세)"
_NUM_UNIT_RE = re.compile(r"(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)\s*" + _UNIT)
_SUBJ_RE = re.compile(r"^(?:\([^)]*\)\s*)?(.{2,24}?)[은는]\s")
_BASE_RE = re.compile(r"(전월|전년동월|전년동기|전분기|전년)\s*대비\s*$")


def strip_marker(line: str) -> str:
    return BULLET_RE.sub("", line).strip()


def fallback_numbers(bullets: list[str], limit: int = 3) -> list[dict]:
    """수치 줄에서 결정론으로 뽑는다. '전월대비 N%' 처럼 기준이 붙은 값을 먼저 쓴다."""
    found, seen = [], set()
    for li, line in enumerate(bullets[:4]):
        text = strip_marker(line)
        sm = _SUBJ_RE.match(text)
        for m in _NUM_UNIT_RE.finditer(text):
            raw, unit = m.group(1), m.group(2)
            val = raw.lstrip("-")
            if val in seen:
                continue
            seen.add(val)
            bm = _BASE_RE.search(text[: m.start()].rstrip())
            after = text[m.end(): m.end() + 14]
            neg = raw.startswith("-") or bool(re.match(r"\s*(?:으로|로)?\s*(?:감소|하락|줄)", after))
            base = {"전월": "전월비", "전년동월": "전년동월비", "전년동기": "전년동기비", "전분기": "전분기비", "전년": "전년비"}.get(bm.group(1), "") if bm else ""
            subj = re.sub(r"\([^)]*\)", "", sm.group(1)).strip() if sm else re.sub(r"[(),\d.%\s-]+$", "", text[: m.start()])[-8:].strip() or "수치"
            label = f"{subj}({base})" if base else subj
            found.append((0 if bm else 1, li, {"label": label, "value": ("-" if neg else "") + val,
                                               "unit": "%p" if unit == "%포인트" else unit}))
    found.sort(key=lambda x: (x[0], x[1]))
    return [f[2] for f in found[:limit]]


def fallback_llm(title: str, bullets: list[str]) -> dict:
    nums = fallback_numbers(bullets)
    first = strip_marker(bullets[0]) if bullets else title
    summ = f"{nums[0]['label']} {nums[0]['value']}{nums[0]['unit']}" if nums else title
    t = f"{title} {summ}" if nums else title
    return {"title": (t if len(t) <= 40 else summ)[:40],
            "hook": ["숫자로 보면 이렇습니다", summ[:60]],
            "numbers": nums, "why_crisis": first[:80], "direction": direction_of(bullets)}


def validate_llm(d: dict | None) -> dict | None:
    if not d:
        return None
    try:
        title = str(d["title"]).strip()[:40]
        hook = [str(h).strip() for h in d["hook"]][:2]
        why = str(d["why_crisis"]).strip()
        direction = str(d.get("direction", "")).strip()
        nums = []
        for n in d["numbers"]:
            v = str(n["value"]).strip()
            if not re.fullmatch(r"[-+−]?\d[\d,]*(\.\d+)?", v):
                return None
            nums.append({"label": str(n["label"]).strip()[:30], "value": v.replace("−", "-"),
                         "unit": str(n.get("unit", "")).strip()[:8]})
    except (KeyError, TypeError):
        return None
    if len(hook) != 2 or any(not h or len(h) > 60 for h in hook) or not title or not why:
        return None
    if direction not in ("negative", "mixed", "positive") or not 1 <= len(nums) <= 5:
        return None
    return {"title": title, "hook": hook, "numbers": nums[:3], "why_crisis": why[:80], "direction": direction}


def pick_facts(item: dict, detail: dict, cand_texts: list[str]) -> list[dict]:
    bullets = detail["bullets"] or [l for l in detail["lines"] if re.search(r"\d", l)]
    want = number_tokens(" ".join(cand_texts))
    scored = sorted(range(len(bullets)), key=lambda i: (-len(want & number_tokens(bullets[i])), i))
    picked = sorted(i for i in scored[:2] if want & number_tokens(bullets[i])) or ([0] if bullets else [])
    src = f"국가데이터처 {item['title']}"
    facts = []
    for i in picked:
        txt = strip_marker(bullets[i])[:300]
        if txt:
            facts.append({"text": txt, "source": src[:300], "as_of": item["published"][:10]})
    return facts


def build_candidate(item: dict, detail: dict, llm, idx: str, day: str) -> tuple[dict | None, dict | None]:
    """(candidate, dropped). llm: LLMClient 유사 객체(.ask) 또는 None(결정론 폴백)."""
    title = item["title"]
    bullets = detail["bullets"] or [l for l in detail["lines"] if re.search(r"\d", l)][:12]
    if not bullets:
        return None, {"source_title": title, "reason": "no_numbers", "detail": "수치 줄 없음"}
    source_text = title + "\n" + "\n".join(bullets)
    code_dir = direction_of(bullets)
    res, model = None, "fallback:none"
    if llm is not None:
        try:
            txt, model = llm.ask(SYSTEM, "제목: " + title + "\n수치 문장:\n" + "\n".join(f"- {b}" for b in bullets[:12]))
            res = validate_llm(parse_llm_json(txt))
            if res is None:
                log(f"llm_bad_output {title[:20]}")
        except LLMError:
            res = None
    if res is None:
        res, model = fallback_llm(title, bullets), "fallback:none"
        if not res["numbers"]:
            return None, {"source_title": title, "reason": "no_numbers", "detail": "숫자+단위 추출 실패"}
    # 코드가 보는 방향이 positive 인데 LLM 이 위기로 몰면 코드 쪽을 따른다(방향 뒤집기 방지)
    if code_dir == "positive" and res["direction"] != "positive":
        res["direction"] = "positive"
    texts = [res["title"], *res["hook"], res["why_crisis"], *[n["value"] for n in res["numbers"]]]
    miss = verify_numbers(texts, source_text)
    if miss:
        return None, {"source_title": title, "reason": "number_not_in_source", "detail": ", ".join(miss)}
    try:
        from scripts.generate_issue_script import BANNED_RE
        if BANNED_RE.search(" ".join(texts)):
            return None, {"source_title": title, "reason": "banned_expr", "detail": BANNED_RE.search(" ".join(texts)).group(0)}
    except ImportError:
        pass
    if res["direction"] == "positive" and any(CRISIS_WORD in t for t in [res["why_crisis"], res["title"], *res["hook"]]):
        return None, {"source_title": title, "reason": "crisis_word_on_positive", "detail": res["why_crisis"][:40]}
    tier = "low" if model == "fallback:none" else {"negative": "crisis", "mixed": "mixed", "positive": "calm"}[res["direction"]]
    per = period_of(title, item["published"])
    facts = pick_facts(item, detail, texts)
    if not facts:
        return None, {"source_title": title, "reason": "no_facts", "detail": ""}
    bd = board_by_bid(item.get("bid")) if item.get("board_key") is None else next(b for b in BOARDS if b["key"] == item["board_key"])
    cand = {
        "id": f"kostat-{day}-{idx}",
        "source": {"key": item["key"], "board": bd["key"] if bd else "rss", "label": bd["label"] if bd else "보도자료",
                   "bid": item["bid"], "list_no": item["list_no"], "title": title, "url": item["url"],
                   "published": item["published"][:10], "dept": detail.get("dept", "")},
        "title": res["title"], "hook": res["hook"],
        "numbers": [{**n, "as_of": per} for n in res["numbers"]],
        "why_crisis": res["why_crisis"], "facts": facts, "direction": res["direction"],
        "quality": {"tier": tier, "numbers_verified": True, "unverified": []}, "llm": model,
    }
    return cand, None


# ───────────────────────── 수집·실행 ─────────────────────────
def collect(fetcher: Fetcher) -> tuple[list[dict], dict]:
    ok = {"rss": False, "boards": {}}
    items: dict[str, dict] = {}
    try:
        for it in parse_rss(fetcher.rss()):
            items[it["key"]] = it
        ok["rss"] = bool(items)
    except FetchError as e:
        log(f"rss_fail: {e}")
    for b in BOARDS:
        try:
            rows = parse_board_list(fetcher.board(b), b["mid"], b["bid"])
            ok["boards"][b["key"]] = bool(rows)
            for r in rows:
                if r["key"] in items:  # RSS 가 요약을 가진다 — 날짜가 비면 보충
                    items[r["key"]]["board_key"] = b["key"]
                    if not items[r["key"]]["published"]:
                        items[r["key"]]["published"] = r["published"]
                else:
                    items[r["key"]] = {**r, "board_key": b["key"], "summary": ""}
        except FetchError as e:
            ok["boards"][b["key"]] = False
            log(f"board_fail {b['key']}: {e}")
    # 제목이 같은 행은 1건(RSS 우선)
    byt: dict[str, dict] = {}
    for it in sorted(items.values(), key=lambda x: (x["summary"] == "", x["key"])):
        byt.setdefault(norm_title(it["title"]), it)
    return list(byt.values()), ok


def load_cache() -> dict | None:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def save_cache(items: list[dict]) -> None:
    keep = sorted(items, key=lambda x: x.get("published") or "", reverse=True)[:CACHE_MAX]
    _atomic_write(CACHE, json.dumps({"saved_at": now_iso(), "items": keep}, ensure_ascii=False, indent=1))


def passes_filter(it: dict) -> bool:
    if it.get("board_key"):
        return True
    blob = it["title"] + " " + it.get("summary", "")
    return any(k in blob for k in KEYWORDS)


def rank_key(it: dict, crisis: bool):
    pr = 0 if it.get("board_key") in PRIORITY_BOARDS else 1
    return (0 if crisis else 1, -int((it["published"] or "0")[:10].replace("-", "") or 0), pr)


def run(args, fetcher: Fetcher | None = None, llm=None) -> int:
    day = args.date
    today = _date.fromisoformat(day)
    fetcher = fetcher or (OfflineFetcher(args.offline) if args.offline else Fetcher())
    items, ok = collect(fetcher)
    stale, age_h = False, None
    if not items:
        cache = load_cache()
        if not cache or not cache.get("items"):
            log("exit3: 수집 실패이고 캐시도 없음")
            flush_log(day)
            return 3
        items, stale = cache["items"], True
        try:
            age_h = round((datetime.now() - datetime.fromisoformat(cache["saved_at"][:19])).total_seconds() / 3600, 1)
        except (KeyError, ValueError):
            age_h = None
        log(f"stale_cache: age_hours={age_h}")
    else:
        prev = {x["key"]: x for x in (load_cache() or {}).get("items", []) if x.get("detail")}
        for it in items:  # 이전 실행에서 받아 둔 본문 재사용(재요청 줄이기)
            if it["key"] in prev and "detail" not in it:
                it["detail"] = prev[it["key"]]["detail"]
    seen = load_seen()
    new = [it for it in items if it["key"] not in seen["items"]]
    cutoff = (today - timedelta(days=args.days)).isoformat()
    dropped, pool = [], []
    for it in items:
        st = seen["items"].get(it["key"], {})
        if st.get("candidate") and not args.rescan:
            continue
        if not it.get("published"):
            if it in new:
                dropped.append({"source_title": it["title"], "reason": "no_date", "detail": it["key"]})
            continue
        if not (cutoff <= it["published"][:10] <= day) or not passes_filter(it):
            continue
        pool.append(it)
    pool.sort(key=lambda x: rank_key(x, False))
    pool = pool[: args.fetch_detail]
    details: dict[str, dict] = {}
    for it in pool:
        if it.get("detail"):
            details[it["key"]] = it["detail"]
            continue
        if stale:
            if it.get("summary"):  # 캐시에 본문이 없으면 RSS 요약 줄로 대신한다
                lines = [l for l in it["summary"].split(chr(10)) if l]
                details[it["key"]] = {"title": it["title"], "dept": "", "lines": lines, "attachments": [],
                                      "bullets": [l for l in lines if len(l) >= 30 and re.search(r"\d", l)]}
            else:
                dropped.append({"source_title": it["title"], "reason": "detail_fetch_failed", "detail": "stale"})
            continue
        try:
            d = parse_detail(fetcher.detail(it))
            if d["title"] and norm_title(d["title"]) != norm_title(it["title"]):
                log(f"detail_title_mismatch {it['key']}")
            details[it["key"]] = d
            it["detail"] = d
        except FetchError as e:
            dropped.append({"source_title": it["title"], "reason": "detail_fetch_failed", "detail": str(e)})
    ranked = sorted((it for it in pool if it["key"] in details),
                    key=lambda x: rank_key(x, direction_of(details[x["key"]]["bullets"]) != "positive"))
    cands = []
    for it in ranked:
        if len(cands) >= args.limit:
            break
        c, dr = build_candidate(it, details[it["key"]], llm, f"{len(cands) + 1:02d}", day)
        if c:
            cands.append(c)
        else:
            dropped.append(dr)
            if dr["reason"] == "number_not_in_source":
                log(f"drop number_not_in_source {it['title'][:24]} {dr['detail']}")
    llm_name = (llm.name if llm is not None and hasattr(llm, "name") else "fallback:none") if llm is not None else "fallback:none"
    if cands:
        llm_name = next((c["llm"] for c in cands if c["llm"] != "fallback:none"), "fallback:none")
    out = {"schema": CAND_SCHEMA, "generated_at": now_iso(),
           "run": {"date": day, "days": args.days, "limit": args.limit, "llm": llm_name, "stale": stale,
                   "source_ok": ok},
           "collected": {"items": len(items), "new": len(new), "details": len(details)},
           "candidates": cands, "dropped": dropped}
    if stale:
        out["run"]["age_hours"] = age_h
    log(f"collected={len(items)} new={len(new)} details={len(details)} cands={len(cands)} dropped={len(dropped)} "
        f"llm={llm_name} rss_ok={ok['rss']} boards_ok={sum(ok['boards'].values())}/{len(ok['boards'])} stale={stale}")
    if args.dry_run:
        print(json.dumps({"run": out["run"], "collected": out["collected"],
                          "candidates": [{"id": c["id"], "title": c["title"], "tier": c["quality"]["tier"]} for c in cands],
                          "dropped": dropped}, ensure_ascii=False, indent=1))
        flush_log(day)
        return 0
    if stale:  # 실패 실행은 기존 후보 파일을 덮어쓰지 않는다
        flush_log(day)
        return 0
    try:
        write_outputs(out, args.emit_facts)
        save_cache(items)
        for it in new:
            seen["items"][it["key"]] = {"title": it["title"], "published": (it["published"] or "")[:10],
                                        "first_seen": day, "candidate": False}
        for c in cands:
            seen["items"].setdefault(c["source"]["key"], {"title": c["source"]["title"], "published": c["source"]["published"], "first_seen": day})
            seen["items"][c["source"]["key"]]["candidate"] = True
        save_seen(seen)
    except OSError as e:
        log(f"save_fail: {type(e).__name__}")
        flush_log(day)
        return 4
    flush_log(day)
    return 0


def render_md(out: dict) -> str:
    r, c = out["run"], out["collected"]
    cands = out["candidates"]
    L = [f"# 통계청 보도자료 주제 후보 — {r['date']}",
         f"수집 {c['items']}건 · 신규 {c['new']}건 · 후보 {len(cands)}건 · LLM {r['llm']} · stale={str(r['stale']).lower()}",
         '다음: 후보 하나 고르면 `python scripts/generate_issue_script.py --topic "<제목>" --facts data/brief/kostat_facts/<id>.json --dry-run`',
         "(위기 아님 표시 = ⚪, 숫자 검증 실패분은 목록에 넣지 않고 아래 '버린 후보'에만 적는다)", "",
         "| # | 후보 제목 | 핵심 숫자 | 왜 위기 | 출처(발표일) | 링크 | 검증 |", "|---|---|---|---|---|---|---|"]
    esc = lambda s: str(s).replace("|", "/")
    for i, x in enumerate(cands, 1):
        mark = "⚪ " if x["quality"]["tier"] == "calm" else ""
        nums = ", ".join(f"{n['label']} {n['value']}{n['unit']}" for n in x["numbers"])
        s = x["source"]
        L.append(f"| {i} | {mark}{esc(x['title'])} | {esc(nums)} | {esc(x['why_crisis'])} | {esc(s['label'])} ({s['published']}) "
                 f"| [원문]({s['url']}) | {'통과' if x['quality']['numbers_verified'] else '실패'}·{x['quality']['tier']} |")
    L += ["", "## 후보 id", ""] + [f"- {x['id']} — {esc(x['title'])}" for x in cands]
    L += ["", "## 버린 후보", ""]
    L += [f"- {d['reason']} — {d['source_title']}" + (f" ({d['detail']})" if d.get("detail") else "") for d in out["dropped"]] or ["- 없음"]
    ok = r["source_ok"]
    L += ["", "## 수집 상태", "", f"- RSS: {'ok' if ok['rss'] else '실패'}"]
    L += [f"- {k}: {'ok' if v else '실패'}" for k, v in ok["boards"].items()]
    L += [f"- stale: {str(r['stale']).lower()}" + (f" (age_hours={r.get('age_hours')})" if r["stale"] else "")]
    return "\n".join(L) + "\n"


def write_outputs(out: dict, emit_facts: bool = True) -> None:
    text = json.dumps(out, ensure_ascii=False, indent=1)
    _atomic_write(BRIEF_JSON, text)
    _atomic_write(BRIEF_MD, render_md(out))
    _atomic_write(ARCHIVE / f"{out['run']['date']}.json", text)
    if emit_facts:
        for c in out["candidates"]:
            _atomic_write(FACTS_DIR / f"{c['id']}.json", json.dumps({"facts": c["facts"]}, ensure_ascii=False, indent=1))


# ───────────────────────── 주문서 뼈대 / 셀프테스트 ─────────────────────────
def emit_order(cid: str) -> int:
    try:
        data = json.loads(BRIEF_JSON.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        print("kostat_candidates.json 이 없습니다", file=sys.stderr)
        return 2
    c = next((x for x in data.get("candidates", []) if x["id"] == cid), None)
    if not c:
        print(f"후보 id 없음: {cid}", file=sys.stderr)
        return 2
    beats = [[n_text(c, n), [n["label"][:12] or "수치", f"{n['value']}{n['unit']}"[:12], c["source"]["label"][:20]]] for n in c["numbers"]]
    if len(beats) < 2:
        beats.append([c["why_crisis"], ["핵심", c["title"][:12], c["source"]["label"][:20]]])
    order = {"schema": "direct_run_v1", "name": cid.replace("-", "_"), "job": "issue_short",
             "payload": {"title": c["title"], "hook": c["hook"], "beats": beats, "facts": c["facts"]},
             "options": {"dry_run": True, "no_upload": True}}
    from studio import direct_run
    try:
        direct_run.parse_direct_obj(order, ROOT / "queue")
    except ValueError as e:
        print(f"direct_run 검증 실패: {e}", file=sys.stderr)
        return 2
    p = ORDER_DIR / f"kostat_{cid}_direct_run.json"
    _atomic_write(p, json.dumps(order, ensure_ascii=False, indent=1))
    print(f"주문서 뼈대 저장(검증 통과, 실행 안 함): {p}")
    return 0


def n_text(c: dict, n: dict) -> str:
    return f"{n['label']}는 {n['value']}{n['unit']}입니다"[:300]


def selftest(fixture_dir: Path) -> int:
    import tempfile
    errs = []
    d = Path(fixture_dir)
    try:
        rss = parse_rss((d / "rss.xml").read_bytes())
        if len(rss) != 10 or not rss[0]["published"]:
            errs.append("rss")
        ind = parse_board_list(decode((d / "list_industry.html").read_bytes()), "a10301050100", "216")
        if not ind or "-->" in ind[0]["title"] or not ind[0]["published"]:
            errs.append("board_list")
        det = parse_detail(decode((d / "view_industry.html").read_bytes()))
        if not any("소매판매" in b and "4.2%" in b for b in det["bullets"]) or not det["dept"]:
            errs.append("detail")
        if verify_numbers(["소매판매 -4.2%"], "소매판매 4.2% 감소") or not verify_numbers(["7.7%"], "4.2%"):
            errs.append("verify")
    except Exception as e:  # noqa: BLE001
        errs.append(f"exception {type(e).__name__}")
    if errs:
        print("selftest FAIL:", ", ".join(errs))
        return 1
    print("selftest OK")
    return 0


def main(argv=None) -> int:
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except (AttributeError, OSError):
            pass
    ap = argparse.ArgumentParser(description="통계청(국가데이터처) 보도자료 → 위기 주제 후보")
    ap.add_argument("--date", default=_date.today().isoformat())
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--fetch-detail", type=int, default=10)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rescan", action="store_true")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--no-gemini", action="store_true")
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--gemini-probe", action="store_true")
    ap.add_argument("--emit-order", metavar="ID")
    ap.add_argument("--emit-facts", action=argparse.BooleanOptionalAction, default=True)
    try:
        args = ap.parse_args(argv)
        _date.fromisoformat(args.date)
        if args.days < 1 or args.limit < 1 or args.fetch_detail < 1:
            raise ValueError
    except SystemExit:
        return 2
    except ValueError:
        print("인자 오류: --date YYYY-MM-DD, 양수 --days/--limit/--fetch-detail", file=sys.stderr)
        return 2
    if args.selftest:
        return selftest(Path(args.offline) if args.offline else ROOT / "tests" / "fixtures" / "kostat")
    if args.gemini_probe:
        return gemini_probe()
    if args.emit_order:
        return emit_order(args.emit_order)
    llm = None if (args.no_llm or args.offline) else LLMClient(use_gemini=not args.no_gemini)
    return run(args, llm=llm)


if __name__ == "__main__":
    sys.exit(main())
