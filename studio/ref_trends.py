"""Ref trends module."""
from __future__ import annotations
import argparse, json, re, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from studio.core.paths import ROOT

TRENDS_RSS = 'https://trends.google.com/trending/rss?geo={geo}'
SUGGEST_URL = 'https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q={q}&hl={hl}&gl={gl}'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) shorts-maker/ref-trends'
TIMEOUT = 5.0
GEOS = ('KR', 'US', 'JP')
LOCALE = {'KR': ('ko', 'KR'), 'US': ('en', 'US'), 'JP': ('ja', 'JP')}
CACHE_PATH = ROOT / 'data' / 'ref_batch' / 'ref_trends_cache.json'
CACHE_HOURS = 6
TOP_N = 5


def http_get(url: str, *, timeout: float = TIMEOUT) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return raw.decode('utf-8', errors='replace')

def parse_suggest(text) -> list[str]:
    import json
    try:
        data = json.loads(text)
    except Exception:
        return []
    if not isinstance(data, list) or len(data) < 2 or not isinstance(data[1], list):
        return []
    result = []
    for item in data[1]:
        if isinstance(item, str):
            cleaned = item.strip()
            if cleaned:
                result.append(cleaned)
    return result

def parse_trends(text) -> list[dict]:
    import re, html
    items = re.findall(r'<item>(.*?)</item>', text or '', re.S)
    result = []
    for itm in items:
        title_match = re.search(r'<title>(.*?)</title>', itm, re.S)
        traffic_match = re.search(r'<ht:approx_traffic>(.*?)</ht:approx_traffic>', itm, re.S)
        if not title_match:
            continue
        keyword = html.unescape(title_match.group(1)).strip()
        if not keyword:
            continue
        traffic = traffic_match.group(1) if traffic_match else ''
        result.append({'keyword': keyword, 'traffic': traffic})
    return result

def suggest(seed, *, region: str = 'KR', fetch=None) -> list[str]:
    if isinstance(seed, dict):
        seed = seed.get('keyword')
    hl, gl = LOCALE.get(region, LOCALE['KR'])
    url = SUGGEST_URL.format(q=urllib.parse.quote(str(seed)), hl=hl, gl=gl)
    try:
        return parse_suggest(fetch(url))
    except Exception:
        return []

def trends(geo: str = 'KR', *, fetch=None) -> list[dict]:
    url = TRENDS_RSS.format(geo=geo)
    try:
        return parse_trends(fetch(url))
    except Exception:
        return []

def classify(keyword, categories) -> str | None:
    try:
        if not isinstance(keyword, str) or not isinstance(categories, dict):
            return None
        order = categories.get('order')
        cat_dict = categories.get('categories')
        if not isinstance(order, list) or not isinstance(cat_dict, dict):
            return None
        keyword_l = keyword.lower()
        best_cid = None
        best_cnt = 0
        for cid in order:
            cat = cat_dict.get(cid)
            if not isinstance(cat, dict):
                continue
            lexicon = cat.get('lexicon')
            if not isinstance(lexicon, list):
                continue
            cnt = sum(1 for word in lexicon if isinstance(word, str) and word.lower() in keyword_l)
            if cnt > best_cnt:
                best_cnt = cnt
                best_cid = cid
        return best_cid if best_cnt > 0 else None
    except Exception:
        return None

def _cache_read(cache_path, now_ts: float, max_age_h: float):
    try:
        import json, pathlib
        p = pathlib.Path(cache_path)
        if not p.is_file():
            return None
        with p.open('r', encoding='utf-8') as f:
            data = json.load(f)
        saved_ts = data.get('saved_ts')
        payload = data.get('payload')
        if not isinstance(saved_ts, (int, float)):
            return None
        if now_ts - saved_ts < max_age_h * 3600:
            return payload
        return None
    except Exception:
        return None

def _cache_write(cache_path, now_ts: float, payload: dict) -> None:
    try:
        import json, pathlib
        p = pathlib.Path(cache_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = {'saved_ts': now_ts, 'payload': payload}
        with p.open('w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass

def _gather_trends(categories, fetch, out, errors) -> None:
    for geo in GEOS:
        try:
            items = parse_trends(fetch(TRENDS_RSS.format(geo=geo)))
        except Exception as e:
            errors.append('트렌드 ' + geo + ': ' + type(e).__name__)
            continue
        for it in items:
            cid = classify(it['keyword'], categories)
            if cid in out:
                out[cid].append({'keyword': it['keyword'], 'source': '트렌드 ' + geo})

def _gather_trends(categories, fetch, out, errors) -> None:\n    for geo in GEOS:\n        try:\n            items = parse_trends(fetch(TRENDS_RSS.format(geo=geo)))\n        except Exception as e:\n            errors.append('트렌드 ' + geo + ': ' + type(e).__name__)\n            continue\n        for it in items:\n            cid = classify(it['keyword'], categories)\n            if cid in out:\n                out[cid].append({'keyword': it['keyword'], 'source': '트렌드 ' + geo})\n\ndef _gather_trends(categories, fetch, out, errors) -> None:
    for geo in GEOS:
        try:
            items = parse_trends(fetch(TRENDS_RSS.format(geo=geo)))
        except Exception as e:
            errors.append('트렌드 ' + geo + ': ' + type(e).__name__)
            continue
        for it in items:
            cid = classify(it['keyword'], categories)
            if cid in out:
                out[cid].append({'keyword': it['keyword'], 'source': '트렌드 ' + geo})

def _gather_trends(categories, fetch, out, errors) -> None:\n    for geo in GEOS:\n        try:\n            items = parse_trends(fetch(TRENDS_RSS.format(geo=geo)))\n        except Exception as e:\n            errors.append('트렌드 ' + geo + ': ' + type(e).__name__)\n            continue\n        for it in items:\n            cid = classify(it['keyword'], categories)\n            if cid in out:\n                out[cid].append({'keyword': it['keyword'], 'source': '트렌드 ' + geo})\n\ndef _gather_suggest(categories, fetch, out, errors) -> None:\n    for cid in out:\n        seeds = (categories.get('categories', {}).get(cid, {}).get('seeds') or [])[:2]\n        for sd in seeds:\n            region = sd.get('region', 'KR')\n            hl, gl = LOCALE.get(region, LOCALE['KR'])\n            url = SUGGEST_URL.format(q=urllib.parse.quote(str(sd.get('keyword', ''))), hl=hl, gl=gl)\n            try:\n                words = parse_suggest(fetch(url))\n            except Exception as e:\n                errors.append('자동완성 ' + str(sd.get('keyword', '')) + ': ' + type(e).__name__)\n                continue\n            for w in words[:3]:\n                out[cid].append({'keyword': w, 'source': '자동완성'})\n\ndef _gather_suggest(categories, fetch, out, errors) -> None:\n    for cid in out:\n        seeds = (categories.get('categories', {}).get(cid, {}).get('seeds') or [])[:2]\n        for sd in seeds:\n            region = sd.get('region', 'KR')\n            hl, gl = LOCALE.get(region, LOCALE['KR'])\n            url = SUGGEST_URL.format(q=urllib.parse.quote(str(sd.get('keyword', ''))), hl=hl, gl=gl)\n            try:\n                words = parse_suggest(fetch(url))\n            except Exception as e:\n                errors.append('자동완성 ' + str(sd.get('keyword', '')) + ': ' + type(e).__name__)\n                continue\n            for w in words[:3]:\n                out[cid].append({'keyword': w, 'source': '자동완성'})\n\ndef _gather_suggest(categories, fetch, out, errors) -> None:\n    for cid in out:\n        seeds = (categories.get('categories', {}).get(cid, {}).get('seeds') or [])[:2]\n        for sd in seeds:\n            region = sd.get('region', 'KR')\n            hl, gl = LOCALE.get(region, LOCALE['KR'])\n            url = SUGGEST_URL.format(q=urllib.parse.quote(str(sd.get('keyword', ''))), hl=hl, gl=gl)\n            try:\n                words = parse_suggest(fetch(url))\n            except Exception as e:\n                errors.append('자동완성 ' + str(sd.get('keyword', '')) + ': ' + type(e).__name__)\n                continue\n            for w in words[:3]:\n                out[cid].append({'keyword': w, 'source': '자동완성'})\n\ndef collect(categories, *, fetch=None, cache_path=None, now=None, max_age_h: float = CACHE_HOURS) -> dict:
    errors: list[str] = []
    order = list((categories or {}).get('order') or [])
    result = {'at': '', 'categories': {c: {'keywords': [], 'sources': []} for c in order}, 'errors': errors}
    try:
        fetch = fetch or http_get
        cache_path = cache_path or CACHE_PATH
        now = now or datetime.now(timezone(timedelta(hours=9)))
        result['at'] = now.strftime('%Y-%m-%dT%H:%M:%S') + '+09:00'
        hit = _cache_read(cache_path, now.timestamp(), max_age_h)
        if hit:
            return hit
        raw = {c: [] for c in order}
        _gather_trends(categories, fetch, raw, errors)
        _gather_suggest(categories, fetch, raw, errors)
        for c in order:
            seen, kws = set(), []
            for k in raw[c]:
                key = k['keyword'].lower()
                if key not in seen:
                    seen.add(key)
                    kws.append(k)
            kws = kws[:TOP_N]
            result['categories'][c] = {'keywords': kws, 'sources': list(dict.fromkeys(k['source'] for k in kws))}
        if any(v['keywords'] for v in result['categories'].values()):
            _cache_write(cache_path, now.timestamp(), result)
    except Exception as e:
        errors.append(type(e).__name__)
    return result

def _load(path=None) -> dict:
    try:
        p = (path or (ROOT / 'config' / 'ref_categories.json'))
        with p.open('r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {'order': [], 'categories': {}}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='ref_trends')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--no-cache', action='store_true')
    args = parser.parse_args(argv)
    cats = _load()
    payload = collect(cats, max_age_h=(0 if args.no_cache else CACHE_HOURS))
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if any(v.get('keywords') for v in (payload.get('categories') or {}).values()) else 1

if __name__ == '__main__':
    sys.exit(main())
