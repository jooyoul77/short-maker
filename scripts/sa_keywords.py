"""네이버 검색광고 SA API 키워드 수집기 (표준 라이브러리만 사용).

사용: python scripts/sa_keywords.py [시드 ...] [--top 20]
키: 저장소 루트 .env 의 NAVER_AD_CUSTOMER_ID / NAVER_AD_ACCESS_LICENSE / NAVER_AD_SECRET_KEY
결과: output/keywords_YYYYMMDD.md · .json (같은 날 다시 돌리면 덮어쓴다)
"""
import argparse
import base64
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = "https://api.searchad.naver.com"
URI = "/keywordstool"
DEFAULT_SEEDS = ["보온도시락", "계란찜기", "전기포트", "가습기", "온수매트", "밀폐용기", "음식물처리기"]


def load_env(path):
    env = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#"):
            env[key.strip()] = value.strip().strip("\"'")
    return env


def fetch(seed, env):
    url = HOST + URI + "?" + urllib.parse.urlencode({"hintKeywords": seed, "showDetail": 1})
    for attempt in range(1, 4):
        ts = str(int(time.time() * 1000))
        digest = hmac.new(env["NAVER_AD_SECRET_KEY"].encode(), f"{ts}.GET.{URI}".encode(), hashlib.sha256).digest()
        req = urllib.request.Request(url, headers={
            "X-Timestamp": ts,
            "X-API-KEY": env["NAVER_AD_ACCESS_LICENSE"],
            "X-Customer": env["NAVER_AD_CUSTOMER_ID"],
            "X-Signature": base64.b64encode(digest).decode(),
        })
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                return json.load(res)["keywordList"]
        except urllib.error.HTTPError as e:
            error = f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"
            if e.code == 403:
                error += f"\n  -> X-Customer({env['NAVER_AD_CUSTOMER_ID']})와 서명 형식을 확인하세요."
        except (urllib.error.URLError, TimeoutError) as e:
            error = f"연결 실패: {e}"
        print(f"[{seed}] 시도 {attempt}/3 {error}", file=sys.stderr)
        if attempt < 3:
            time.sleep(attempt)
    return None


def count(value):
    """'< 10' 같은 문자열은 0."""
    return value if isinstance(value, int) else 0


def to_row(item):
    pc, mobile = count(item.get("monthlyPcQcCnt")), count(item.get("monthlyMobileQcCnt"))
    return {"keyword": item.get("relKeyword", ""), "pc": pc, "mobile": mobile, "total": pc + mobile,
            "comp": item.get("compIdx", "-"), "depth": item.get("plAvgDepth", 0)}


def summary(row):
    if row is None:
        return "시드 자체 데이터 없음"
    return f"PC {row['pc']:,} · 모바일 {row['mobile']:,} · 경쟁도 {row['comp']}"


def main():
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="네이버 검색광고 키워드 수집")
    parser.add_argument("seeds", nargs="*")
    parser.add_argument("--top", type=int, default=20, help="시드별 연관 키워드 개수")
    args = parser.parse_args()

    env_path = ROOT / ".env"
    env = load_env(env_path) if env_path.exists() else {}
    missing = [k for k in ("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY") if not env.get(k)]
    if missing:
        sys.exit(f".env 에 값이 없습니다: {', '.join(missing)}")

    today = date.today()
    results, failed = {}, []
    md = [f"# 네이버 키워드 {today.isoformat()}", ""]
    # 연관 키워드를 시드별로 나누려고 한 번에 시드 1개씩 호출한다(API 한도 5개 이내).
    for seed in args.seeds or DEFAULT_SEEDS:
        name = seed.replace(" ", "").upper()  # API 는 공백 없는 대문자 표기를 쓴다
        items = fetch(name, env)
        if items is None:
            failed.append(seed)
            md += [f"## {seed}", "", "수집 실패", ""]
            continue
        rows = [to_row(i) for i in items]
        own = next((r for r in rows if r["keyword"].upper() == name), None)
        related = sorted((r for r in rows if r is not own), key=lambda r: r["total"], reverse=True)[:args.top]
        results[seed] = {"seed": own, "total_count": len(rows), "related": related}

        md += [f"## {seed}", "", summary(own), "",
               "| 연관 키워드 | PC | 모바일 | 합계 | 경쟁도 | 노출 광고수 |",
               "|---|---:|---:|---:|---|---:|"]
        md += [f"| {r['keyword']} | {r['pc']:,} | {r['mobile']:,} | {r['total']:,} | {r['comp']} | {r['depth']} |"
               for r in related]
        md.append("")
        print(f"{seed}: {summary(own)} | 상위5: {', '.join(r['keyword'] for r in related[:5])}")

    if not results:
        sys.exit("수집된 키워드가 없어 파일을 저장하지 않았습니다.")
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    stem = out / f"keywords_{today:%Y%m%d}"
    stem.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
    stem.with_suffix(".json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {stem}.md / .json")
    if failed:
        sys.exit(f"실패한 시드: {', '.join(failed)}")


if __name__ == "__main__":
    main()
