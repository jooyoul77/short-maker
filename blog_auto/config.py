"""경로·환경 키 조회. 값은 절대 출력하지 않는다(존재 여부만)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "blog_auto"
CONFIG_DIR = PKG / "config"
STATE_DIR = Path(os.environ["SM_BLOG_STATE"]) if os.environ.get("SM_BLOG_STATE") else PKG / "state"   # 테스트는 임시 폴더로(운영 runs.jsonl 오염 방지)
PROMPT_DIR = PKG / "prompts"
OUT = ROOT / "output" / "blog_auto"
DRAFTS = OUT / "drafts"
FACTS = OUT / "facts"
LOGS = OUT / "logs"
REPORTS = ROOT / "rendered" / "blog_auto"
DRIVE_REPORTS = ROOT / "shorts-queue" / "rendered" / "blog_auto"   # 보조(없으면 건너뜀)
SCHEDULE_FILE = CONFIG_DIR / "blog_auto_schedule.json"
KST = timezone(timedelta(hours=9))
NAVER_BLOG_ID = "ohjooyoul"
NAVER_RSS = f"https://rss.blog.naver.com/{NAVER_BLOG_ID}.xml"
BLOGGER_ID = "6289148162936921205"
BLOGGER_EDIT = f"https://www.blogger.com/blog/post/edit/{BLOGGER_ID}/new"
BLOGGER_INDEX_STATE = STATE_DIR / "blogger_indexed.json"
BLOGGER_FEED = "https://infra-tech-kr.blogspot.com/feeds/posts/default?alt=json"
RAW_ASSET_BASE = "https://raw.githubusercontent.com/jooyoul77/short-maker/main/blog_assets"
YOUTUBE_URL = "https://www.youtube.com/@%EC%88%AB%EC%9E%90%EB%A1%9C_%EC%9D%BD%EB%8A%94_%EC%84%B8%EC%83%81"
AFFILIATE_NOTICE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
ECON_DISCLAIMER = "본 글은 공개된 거시경제 지표와 시장 일정 정리를 목적으로 하며, 특정 종목의 매수·매도를 권유하지 않습니다."

ERROR_CODES = ("needs_login captcha_detected blogger_needs_login blogger_needs_setup coupang_blocked "
               "fact_check_failed review_failed publish_failed llm_unavailable image_failed inventory_stale "
               "keyword_api_off feedback_json_invalid python_env index_drop seo_gate_failed keyword_duplicate facts_failed parity_rejected").split()
HARD_BLOCKS = ("needs_login", "captcha_detected", "blogger_needs_login")


def now_kst() -> datetime:
    return datetime.now(KST).replace(tzinfo=None)


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _parse_env_file(path: Path) -> dict:
    """KEY=VALUE 줄만 읽는다. 값은 절대 출력하지 않는다. 주석·빈 줄·`export ` 접두·앞뒤 따옴표는 걷어낸다."""
    out = {}
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        k, sep, v = line.partition("=")
        if sep and k.strip():
            out[k.strip()] = v.strip().strip("\"'")
    return out


ENV_FILES = (".env.local", ".env", "studio/.env")   # 병합 순서(뒤가 덮어쓴다): 로컬 보충 파일은 빈 키만 채우도록 맨 앞


def env_file() -> dict:
    """루트 `.env` 와 `studio/.env` 를 모두 읽어 하나로 합친다(#283). 한쪽에만 있는 키도 인식한다."""
    out = {}
    for rel in ENV_FILES:
        out.update(_parse_env_file(ROOT / rel))
    return out


def get_env(name: str, default: str = "") -> str:
    return os.environ.get(name) or env_file().get(name) or default


def has_env(*names: str) -> bool:
    e = env_file()
    return all(os.environ.get(n) or e.get(n) for n in names)


def load_schedule(path: Path | None = None) -> dict:
    return read_json(path or SCHEDULE_FILE, {}) or {}


PLACE_CAPTION = "실제 규격을 반영한 배치 예시 이미지(AI 생성)"
PLACE_CAPTION_UNCONFIRMED = "배치 예시 이미지(규격 미확인)"
