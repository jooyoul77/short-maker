"""작성 가능 리뷰 읽기 전용 스캔(쿠팡·네이버). 제출/등록 클릭 없음. 로그인·캡차면 즉시 정지."""
import json, sys
from pathlib import Path
OUT = Path(__file__).resolve().parents[1] / "output" / "review_scan"
TARGETS = {
    "coupang": "https://mc.coupang.com/ssr/desktop/review/list/writable",
    "naver": sys.argv[1] if len(sys.argv) > 1 else "https://shopping.naver.com/my/reviews",
}
BLOCK = ("login", "nid.naver.com", "captcha", "인증", "로그인")
def main():
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    res = {}
    with sync_playwright() as pw:
        b = pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
        ctx = b.contexts[0]
        for k, u in TARGETS.items():
            if k == "naver" and "--skip-naver" in sys.argv: continue
            p = ctx.new_page()
            try:
                p.goto(u, wait_until="domcontentloaded", timeout=30000)
                p.wait_for_timeout(4000)
                url = p.url
                txt = p.inner_text("body")[:6000]
                blocked = any(x in url.lower() for x in ("login", "nid.naver", "captcha")) 
                res[k] = {"url": url, "blocked": blocked, "text": txt}
                p.screenshot(path=str(OUT / f"{k}.png"))
            except Exception as e:
                res[k] = {"error": str(e)[:300]}
            finally:
                p.close()
    (OUT / "scan.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in res.items():
        print("==", k, v.get("url"), "blocked=", v.get("blocked"), v.get("error", ""))
        print((v.get("text") or "")[:2500])
main()
