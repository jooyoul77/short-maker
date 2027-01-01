# tools/droidpod_coupang_check.py
import sys
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse, parse_qs
from tools import droidpod_connect

def parse_product_url(url: str) -> dict | None:
    try:
        parsed = urlparse(url)
        if "coupang.com" not in parsed.netloc:
            return None
        path = parsed.path
        if not path.startswith("/vp/products/"):
            return None
        parts = path.split("/")
        if len(parts) < 4 or not parts[3].isdigit():
            return None
        product_id = parts[3]
        
        query = parse_qs(parsed.query)
        item_id = query.get("itemId", [None])[0]
        
        return {
            "product_id": product_id,
            "item_id": item_id
        }
    except Exception:
        return None

def is_safe_short_url(url: str) -> bool:
    if not isinstance(url, str):
        return False
    # 허용 패턴: https://link.coupang.com/a/<alphanumeric> (쿼리 스트링 허용)
    # 쿼리도 안전 문자만(따옴표·세미콜론·개행은 TypeScript 주입 통로라 거부)
    pattern = r"https://link\.coupang\.com/a/[A-Za-z0-9]+(\?[A-Za-z0-9=&_%.\-]*)?"
    return bool(re.fullmatch(pattern, url))

def check_link(short_url: str, expected_product_id: str | None = None, *, call=None) -> dict:
    checked_at = datetime.now(timezone.utc).isoformat()
    
    if not is_safe_short_url(short_url):
        return {
            "ok": False,
            "short": short_url,
            "product_id": None,
            "item_id": None,
            "final_url": None,
            "matched": None,
            "checked_at": checked_at,
            "error": "unsafe_url"
        }
    
    ts_code = f'const s = browser.open("{short_url}", {{mode:"desktop"}}).snapshot(); return {{url: s.url, title: s.title}};'
    
    try:
        if call is None:
            st, sid = droidpod_connect.session()
            http_code, res, _ = droidpod_connect.rpc("tools/call", {"name": "run", "arguments": {"target": "browser", "code": ts_code}}, sid=sid, st=st)
            if http_code != 200:
                return {
                    "ok": False,
                    "short": short_url,
                    "product_id": None,
                    "item_id": None,
                    "final_url": None,
                    "matched": None,
                    "checked_at": checked_at,
                    "error": f"http_error_{http_code}"
                }
            # 결과 파싱
            content = res.get("result", {}).get("content", [])
            if not content:
                return {
                    "ok": False, "short": short_url, "product_id": None, "item_id": None,
                    "final_url": None, "matched": None, "checked_at": checked_at, "error": "not_sent"
                }
            text_data = content[0].get("text", "{}")
            inner_res = json.loads(text_data)
            
            outcome = inner_res.get("outcome")
            if outcome and outcome != "success":
                return {
                    "ok": False, "short": short_url, "product_id": None, "item_id": None,
                    "final_url": None, "matched": None, "checked_at": checked_at,
                    "error": inner_res.get("error_code", outcome)
                }
            call_result = inner_res.get("result", {})
        else:
            call_result = call(ts_code)
            if not call_result.get("ok", True) and "error" in call_result:
                # 가짜 call 주입 시 에러 처리
                err = call_result.get("error")
                if err in ["not_sent", "busy", "blocked_scheme"] or "error" in str(err):
                    return {
                        "ok": False, "short": short_url, "product_id": None, "item_id": None,
                        "final_url": None, "matched": None, "checked_at": checked_at, "error": err
                    }
        
        final_url_full = call_result.get("url", "")
        title = call_result.get("title", "")
        
        # 캡차 또는 접근 거부 확인
        if "Access Denied" in title or not parse_product_url(final_url_full):
            if not parse_product_url(final_url_full) and "Access Denied" not in title:
                # /vp/products/ 가 아님
                pass
            return {
                "ok": False, "short": short_url, "product_id": None, "item_id": None,
                "final_url": final_url_full, "matched": None, "checked_at": checked_at, "error": "needs_human"
            }
            
        parsed_prod = parse_product_url(final_url_full)
        if not parsed_prod:
            return {
                "ok": False, "short": short_url, "product_id": None, "item_id": None,
                "final_url": final_url_full, "matched": None, "checked_at": checked_at, "error": "invalid_final_url"
            }
            
        product_id = parsed_prod["product_id"]
        item_id = parsed_prod["item_id"]
        
        parsed_obj = urlparse(final_url_full)
        final_url_path_only = f"{parsed_obj.scheme}://{parsed_obj.netloc}{parsed_obj.path}"
        
        matched = None
        if expected_product_id is not None:
            matched = (str(product_id) == str(expected_product_id))
            
        return {
            "ok": True,
            "short": short_url,
            "product_id": product_id,
            "item_id": item_id,
            "final_url": final_url_path_only,
            "matched": matched,
            "checked_at": checked_at,
            "error": None
        }
        
    except Exception as e:
        return {
            "ok": False,
            "short": short_url,
            "product_id": None,
            "item_id": None,
            "final_url": None,
            "matched": None,
            "checked_at": checked_at,
            "error": str(e)
        }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "missing_argument"}))
        sys.exit(1)
    
    short = sys.argv[1]
    expected = sys.argv[2] if len(sys.argv) > 2 else None
    result = check_link(short, expected)
    print(json.dumps(result, ensure_ascii=False))
