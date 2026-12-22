"""
떡상 레퍼런스 배치.
종료코드 0 성공, 1 일부 실패, 2 인자 오류.
"""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime
from pathlib import Path
from studio import radar_db, ref_analyze, ref_db, ref_noise, ref_trends
from studio.core.paths import ROOT

DEFAULT_LIMIT = 3
DEFAULT_MIN_VIEWS = 10000
DEFAULT_MIN_DURATION = 15.0
DEFAULT_MAX_DURATION = 120.0
EXPAND_FETCH_LIMIT = 200
TIMELINE_MAX_ROWS = 8
SUMMARY_NAME = 'ref_summary_latest.md'
OUT_DIR = ROOT / 'out'
DRIVE_SUBDIR = 'ref_reports'

def _now() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M')

def parse_urls(spec) -> list[str]:
    if spec is None:
        return []
    raw: list[str] = []
    if isinstance(spec, (list, tuple)):
        raw = [str(item) for item in spec]
    elif isinstance(spec, str):
        is_file = False
        try:
            is_file = Path(spec).is_file()
        except OSError:
            is_file = False
        if is_file:
            text = Path(spec).read_text(encoding='utf-8')
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith('#'):
                    continue
                raw.append(stripped)
        else:
            raw = spec.replace(',', ' ').split()
    else:
        raw = [str(spec)]
    result: list[str] = []
    seen: set[str] = set()
    for item in raw:
        value = item.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result

def candidates(*, limit: int = DEFAULT_LIMIT, min_views: int = DEFAULT_MIN_VIEWS, days=None, top=None, fetch_limit=None) -> list[dict]:
    if top is None:
        top = radar_db.top_videos
    try:
        rows = top(limit=fetch_limit or max(limit * 10, 50), days=days)
    except Exception as e:
        print('[ref_batch] radar 후보 조회 실패: ' + str(e), file=sys.stderr)
        return []
    result: list[dict] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        video_id = str(row.get('video_id') or '')
        if not video_id:
            continue
        try:
            views = int(row.get('views') or 0)
        except (TypeError, ValueError):
            views = 0
        raw_score = row.get('viral_score')
        if raw_score is None:
            viral_score = None
        else:
            try:
                viral_score = float(raw_score)
            except (TypeError, ValueError):
                viral_score = None
        raw_dur = row.get('duration', row.get('duration_sec'))
        try:
            duration = float(raw_dur) if raw_dur is not None else None
        except (TypeError, ValueError):
            duration = None
        result.append({'video_id': video_id, 'views': views, 'title': str(row.get('title') or ''), 'viral_score': viral_score, 'duration': duration})
    return result

def pick(items, *, min_views: int = DEFAULT_MIN_VIEWS, limit: int = DEFAULT_LIMIT, exists=None, min_duration: float = DEFAULT_MIN_DURATION, max_duration: float = DEFAULT_MAX_DURATION) -> list[dict]:
    if limit <= 0:
        return []
    if exists is None:
        exists = ref_db.record_exists
    out: list[dict] = []
    seen: set[str] = set()
    seen_titles: set[str] = set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        raw_id = item.get('video_id')
        vid = '' if raw_id is None else str(raw_id)
        if not vid:
            continue
        if vid in seen:
            continue
        seen.add(vid)
        try:
            views = int(item.get('views') or 0)
        except (TypeError, ValueError):
            views = 0
        if views < min_views:
            continue
        raw_dur = item.get('duration')
        try:
            dur = float(raw_dur)
        except (TypeError, ValueError):
            dur = None
        if dur is not None and min_duration > 0 and dur < min_duration:
            continue
        if dur is not None and max_duration > 0 and dur > max_duration:
            continue
        if str(item.get('title') or '').strip() and ref_noise.noise_reason(item.get('title')):
            continue
        nt = ref_noise.norm_title(item.get('title'))
        if len(nt) >= 8 and nt in seen_titles:
            continue
        if exists(vid):
            continue
        if len(nt) >= 8:
            seen_titles.add(nt)
        out.append(item)
        if len(out) >= limit:
            break
    return out

def select_targets(*, limit: int = DEFAULT_LIMIT, min_views: int = DEFAULT_MIN_VIEWS, days=None, min_duration: float = DEFAULT_MIN_DURATION, max_duration: float = DEFAULT_MAX_DURATION, exists=None, top=None, category=None, cats=None) -> list[dict]:
    if exists is None:
        exists = ref_db.record_exists
    kw = dict(min_views=min_views, limit=limit, exists=exists, min_duration=min_duration, max_duration=max_duration)
    if category and category != 'all':
        pool = category_candidates(cats if cats else load_categories(), category,
                                   limit=max(int(limit) * 10, EXPAND_FETCH_LIMIT), min_views=min_views, days=days, top=top)
        got = pick(pool, **kw)
        for item in got:
            item['category'] = category
        return got
    got = pick(candidates(limit=limit, min_views=min_views, days=days, top=top), **kw)
    if len(got) < limit:
        got = pick(candidates(limit=limit, min_views=min_views, days=days, top=top, fetch_limit=EXPAND_FETCH_LIMIT), **kw)
    return got

def _clip(value, n: int = 28) -> str:
    if value is None:
        return ''
    text = str(value).replace('|', '/')
    text = ' '.join(text.split())
    if len(text) > n:
        return text[:n - 1].rstrip() + '…'
    return text

def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

def _hit(t0, t1, w0, w1, pad: float = 0.25) -> bool:
    t0 = _num(t0)
    t1 = _num(t1)
    w0 = _num(w0)
    w1 = _num(w1)
    if t0 is None or t1 is None or w0 is None or w1 is None:
        return False
    if t0 > t1:
        t0, t1 = t1, t0
    if w0 > w1:
        w0, w1 = w1, w0
    return t0 <= w1 + pad and t1 >= w0 - pad

def _brief(item, n: int = 40) -> str:
    if isinstance(item, str):
        return _clip(item, n)
    if isinstance(item, dict):
        for key in ('label', 'name', 'block', 'slot', 'id', 'kind', 'type', 'pattern', 'desc', 'note'):
            val = item.get(key)
            if val not in (None, '', [], {}):
                return _clip(str(val), n)
        vals = [v for v in item.values() if isinstance(v, (str, int, float))]
        if vals:
            return _clip(' '.join(str(v) for v in vals), n)
        return _clip(str(item), n)
    return _clip(str(item), n)


def _timeline_rows(rec, max_rows: int = TIMELINE_MAX_ROWS) -> list[dict]:
    rec = rec if isinstance(rec, dict) else {}
    ve = rec.get('video_and_effects')
    ve = ve if isinstance(ve, dict) else {}
    vd = rec.get('voice_delivery')
    vd = vd if isinstance(vd, dict) else {}
    cuts = ve.get('cuts')
    cuts = [c for c in cuts if isinstance(c, dict)] if isinstance(cuts, list) else []
    utts = vd.get('utterances')
    utts = [u for u in utts if isinstance(u, dict)] if isinstance(utts, list) else []
    srcs = rec.get('borrowed_sources')
    srcs = [s for s in srcs if isinstance(s, dict)] if isinstance(srcs, list) else []
    items = []
    if cuts:
        items = [(c.get('start'), c.get('dur')) for c in cuts]
    elif utts:
        for u in utts:
            s = _num(u.get('start'))
            e = _num(u.get('end'))
            dur = (e - s) if (s is not None and e is not None) else None
            items.append((u.get('start'), dur))
    elif srcs:
        items = [(s.get('at'), s.get('dur')) for s in srcs]
    if not items:
        return [{'time': '-', 'screen': '-', 'caption': '-', 'media': '-', 'sound': '-'}]
    rows = []
    for raw_s, raw_d in items:
        rows.append((_num(raw_s), _num(raw_d)))
    rows.sort(key=lambda t: (t[0] is None, t[0] if t[0] is not None else 0.0))
    if max_rows and max_rows > 0:
        rows = rows[:max_rows]
    out = []
    for s, d in rows:
        if s is None:
            out.append({'time': '-', 'screen': _row_screen(rec, -1.0, -1.0), 'caption': _row_caption(rec, -1.0, -1.0), 'media': _row_media(rec, -1.0, -1.0), 'sound': _row_sound(rec, -1.0, -1.0)})
            continue
        e = (s + d) if d else s
        time = ('%.1f~%.1f' % (s, e)) if d else ('%.1f' % s)
        out.append({'time': time, 'screen': _row_screen(rec, s, e), 'caption': _row_caption(rec, s, e), 'media': _row_media(rec, s, e), 'sound': _row_sound(rec, s, e)})
    return out


def _row_screen(rec, w0, w1) -> str:
    ve = rec.get('video_and_effects') if isinstance(rec.get('video_and_effects'), dict) else {}
    vd = rec.get('voice_delivery') if isinstance(rec.get('voice_delivery'), dict) else {}
    out = []
    for c in (ve.get('cuts') if isinstance(ve.get('cuts'), list) else []):
        if isinstance(c, dict):
            s = _num(c.get('start'))
            if s is not None and _hit(s, s + (_num(c.get('dur')) or 0.0), w0, w1):
                out.append('컷:' + '/'.join([str(c[k]) for k in ('role', 'type', 'shot', 'intent', 'why', 'psy', 'transition') if isinstance(c.get(k), str)]))
    for t in (vd.get('transitions') if isinstance(vd.get('transitions'), list) else []):
        if isinstance(t, dict) and _hit(_num(t.get('at')), _num(t.get('at')), w0, w1):
            out.append('전환:' + str(t.get('type')) + ('(' + str(t['intent']) + ')' if t.get('intent') else ''))
    for z in (ve.get('zooms') if isinstance(ve.get('zooms'), list) else []):
        if isinstance(z, dict) and _num(z.get('at')) is not None and _hit(_num(z.get('at')), _num(z.get('at')) + (_num(z.get('dur')) or 0.0), w0, w1):
            out.append('줌:' + (str(z['target']) if z.get('target') else str(z.get('from')) + '→' + str(z.get('to'))))
    seen = []
    for s in out:
        if s not in seen:
            seen.append(s)
    return _clip(' · '.join(seen), 90) if seen else '-'

    ve = rec.get('video_and_effects') or {}
    vd = rec.get('voice_delivery') or {}
    cuts = ve.get('cuts') if isinstance(ve.get('cuts'), list) else []
    us = vd.get('utterances') if isinstance(vd.get('utterances'), list) else []
    texts = []
    strong = []
    color = ''
    for u in us:
        if not isinstance(u, dict) or not _hit(u.get('start'), u.get('end'), w0, w1):
            continue
        texts.append(_clip(u.get('text'), 28))
        st = u.get('stress') if isinstance(u.get('stress'), list) else []
        for s in st:
            if isinstance(s, dict) and s.get('level') == 'strong':
                strong.append(s.get('word'))
    for c in cuts:
        if isinstance(c, dict) and _hit(c.get('start'), c.get('end'), w0, w1):
            cap = c.get('caption') if isinstance(c.get('caption'), dict) else {}
            color = cap.get('emphasis_color') or ''
            if not texts and cap.get('text'):
                texts.append(_clip(cap.get('text'), 28))
    s = ' / '.join([t for t in texts if t])
    if strong:
        s += ' · 강조: ' + ', '.join([str(x) for x in strong[:2]])
    if color:
        s += ' · 색: ' + str(color)
    return _clip(s, 100) or '-'

def _row_caption(rec, w0, w1) -> str:
    ve = rec.get('video_and_effects') if isinstance(rec.get('video_and_effects'), dict) else {}
    vd = rec.get('voice_delivery') if isinstance(rec.get('voice_delivery'), dict) else {}
    cuts = ve.get('cuts') if isinstance(ve.get('cuts'), list) else []
    us = vd.get('utterances') if isinstance(vd.get('utterances'), list) else []
    hit = [u for u in us if isinstance(u, dict) and _hit(u.get('start'), u.get('end'), w0, w1)]
    texts = [_clip(u.get('text'), 28) for u in hit if u.get('text')]
    strong = [x.get('word') for u in hit for x in (u.get('stress') if isinstance(u.get('stress'), list) else []) if isinstance(x, dict) and x.get('level') == 'strong' and x.get('word')]
    cut = next((c for c in cuts if isinstance(c, dict) and _hit(c.get('start'), c.get('end'), w0, w1)), {})
    cap = cut.get('caption') if isinstance(cut.get('caption'), dict) else {}
    if not texts and cap.get('text'): texts = [_clip(cap.get('text'), 28)]
    s = ' / '.join(texts)
    if strong: s += ' · 강조: ' + ', '.join(strong[:2])
    if cap.get('emphasis_color'): s += ' · 색: ' + str(cap.get('emphasis_color'))
    return _clip(s, 100) or '-'

def _row_media(rec, w0, w1) -> str:
    src = rec.get('borrowed_sources') if isinstance(rec, dict) else []
    if not isinstance(src, list):
        src = []
    out = []
    for it in src:
        if not isinstance(it, dict):
            continue
        at = it.get('at') or 0
        if _hit(at, at + (it.get('dur') or 0), w0, w1):
            k = str(it.get('kind') or '')
            n = str(it.get('note') or it.get('provenance') or '')
            out.append(k + ' — ' + n if n else k)
            if len(out) >= 2:
                break
    s = ' / '.join([x for x in out if x])
    return _clip(s, 100) if s else '-'

def _row_sound(rec, w0, w1) -> str:
    parts = []
    vd = rec.get('video_and_effects')
    vd = vd if isinstance(vd, dict) else {}
    for s in (vd.get('sfx') if isinstance(vd.get('sfx'), list) else []):
        if isinstance(s, dict) and _hit(s.get('at'), s.get('at'), w0, w1):
            parts.append('sfx:' + str(s.get('kind')))
    for b in (vd.get('bgm') if isinstance(vd.get('bgm'), list) else []):
        if isinstance(b, dict) and _hit(b.get('from'), b.get('to'), w0, w1):
            parts.append('bgm:' + str(b.get('mood')))
    vdl = rec.get('voice_delivery')
    vdl = vdl if isinstance(vdl, dict) else {}
    for u in (vdl.get('utterances') if isinstance(vdl.get('utterances'), list) else []):
        if not (isinstance(u, dict) and _hit(u.get('start'), u.get('end'), w0, w1)):
            continue
        sts = [x for x in (u.get('stress') if isinstance(u.get('stress'), list) else []) if isinstance(x, dict)]
        gap = max([_num(x.get('pause_ms_before')) or 0 for x in sts] + [_num(x.get('pause_ms_after')) or 0 for x in sts] + [0])
        if gap > 0:
            parts.append('쉼 %dms' % gap)
        if any(x.get('level') == 'strong' for x in sts):
            parts.append('강세')
        br = u.get('breath')
        if br and br != 'none':
            parts.append('호흡:' + str(br))
        em = u.get('emotion')
        if em:
            parts.append('감정:' + str(em))
    seen = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    s = ' · '.join(seen)
    return _clip(s, 90) if s else '-'

def _remotion_points(rec) -> str:
    rec = rec if isinstance(rec, dict) else {}
    hook = rec.get('hook') if isinstance(rec.get('hook'), dict) else {}
    rm = rec.get('remotion_mapping') if isinstance(rec.get('remotion_mapping'), dict) else {}
    vd = rec.get('voice_delivery') if isinstance(rec.get('voice_delivery'), dict) else {}
    hook_s = str(hook.get('type') or '-') + '("' + str(hook.get('on_screen_text') or '-') + '", ' + str(hook.get('sec') if hook.get('sec') is not None else '-') + 's)'
    slots = rm.get('slots') if isinstance(rm.get('slots'), list) else []
    slots = slots or (rm.get('media_slots') if isinstance(rm.get('media_slots'), list) else [])
    blocks = ', '.join(_brief(x, 40) for x in slots[:2]) if slots else '-'
    motion = rm.get('motion') if isinstance(rm.get('motion'), list) else []
    pattern = _brief(motion[0], 40) if motion else ''
    rules = vd.get('rules_extracted') if isinstance(vd.get('rules_extracted'), list) else []
    first = next((r for r in rules if isinstance(r, dict)), {})
    pattern = pattern or str(first.get('rule') or '') or str(hook.get('why') or '-')
    line = '- 👉 Remotion 적용 포인트: 훅=' + hook_s + ' · 권장 블록=' + blocks + ' · 핵심 패턴=' + pattern
    return _clip(line, 220)

# ------------------------------------------------------------------ #384 카테고리 정본·급상승 키워드
CATEGORIES_PATH = ROOT / 'config' / 'ref_categories.json'
CATEGORY_MAP_PATH = ROOT / 'data' / 'ref_batch' / 'ref_category_map.json'
DEFAULT_PER_CATEGORY = 1
TRENDS_TOP_N = 5


def load_categories(path=None) -> dict:
    """config/ref_categories.json 읽기. 실패하면 예외 없이 빈 정본 -> 단일 목록으로 동작."""
    empty = {'order': [], 'categories': {}}
    p = Path(path) if path else CATEGORIES_PATH
    try:
        data = json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, TypeError, ValueError):
        print('[ref_batch] 카테고리 정본 없음 - 단일 목록으로 동작', file=sys.stderr)
        return empty
    order = data.get('order') if isinstance(data, dict) else None
    categories = data.get('categories') if isinstance(data, dict) else None
    if not isinstance(order, list) or not isinstance(categories, dict) or not order:
        print('[ref_batch] 카테고리 정본 없음 - 단일 목록으로 동작', file=sys.stderr)
        return empty
    ids = [str(cid) for cid in order]
    if any(not isinstance(categories.get(cid), dict) for cid in ids):
        print('[ref_batch] 카테고리 정본 없음 - 단일 목록으로 동작', file=sys.stderr)
        return empty
    return {'order': ids, 'categories': categories}


def _norm_kw(text) -> str:
    return ' '.join(str(text or '').lower().split())


def _kw_list(category) -> list[dict]:
    """카테고리 키워드를 [{'keyword','region','lang'}] 로 정규화(문자열 항목도 허용)."""
    out = []
    items = category.get('keywords') if isinstance(category, dict) else None
    for item in items or []:
        if isinstance(item, str):
            item = {'keyword': item}
        if not isinstance(item, dict):
            continue
        kw = ' '.join(str(item.get('keyword') or '').split())
        if kw:
            out.append({'keyword': kw, 'region': item.get('region'), 'lang': item.get('lang')})
    return out


def category_candidates(cats, category, *, limit: int = DEFAULT_LIMIT, min_views: int = DEFAULT_MIN_VIEWS, days=None, top=None) -> list[dict]:
    """카테고리 키워드별 후보를 모아 video_id 중복 제거 -> viral_score 내림차순. 모르는 카테고리는 빈 목록."""
    if top is None:
        top = radar_db.top_videos
    categories = (cats or {}).get('categories') if isinstance(cats, dict) else None
    if not isinstance(categories, dict) or not isinstance(categories.get(category), dict):
        return []
    merged: list[dict] = []
    seen: set[str] = set()
    for entry in _kw_list(categories[category]):
        kw = entry['keyword']

        def fetch(limit=limit, days=days, k=kw):
            return top(keyword=k, limit=limit, days=days)
        try:
            rows = candidates(limit=limit, min_views=min_views, days=days, top=fetch)
        except Exception as e:
            print('[ref_batch] 카테고리 후보 조회 실패(' + kw + '): ' + str(e), file=sys.stderr)
            rows = []
        for row in rows or []:
            vid = str(row.get('video_id') or '')
            if not vid or vid in seen:
                continue
            seen.add(vid)
            item = dict(row)
            item['keyword'] = kw
            item['region'] = entry.get('region')
            if entry.get('lang'):
                item['lang'] = entry['lang']
            merged.append(item)
    merged.sort(key=lambda x: (x.get('viral_score') or 0.0, int(x.get('views') or 0)), reverse=True)
    return merged


def run_batch(targets, *, limit: int = DEFAULT_LIMIT, analyze=None, dry_run: bool = False, db_path=None, db_dir=None) -> dict:
    targets = list(targets)[:max(0, limit)]
    if dry_run:
        return {'ok': True, 'dry_run': True, 'planned': targets, 'done': [], 'skipped': [], 'failed': []}
    if analyze is None:
        analyze = ref_analyze.analyze
    done: list[dict] = []
    skipped: list[dict] = []
    failed: list[dict] = []
    for i, t in enumerate(targets, 1):
        print('[ref_batch] %d/%d %s' % (i, len(targets), t))
        try:
            res = analyze(t, force=False, db_path=db_path, db_dir=db_dir)
        except Exception as e:
            failed.append({'target': t, 'error': (type(e).__name__ + ': ' + str(e))[:200]})
            continue
        if isinstance(res, dict) and res.get('duplicate'):
            skipped.append({'target': t, 'video_id': res.get('video_id') or t})
        elif isinstance(res, dict):
            video_id = ((res.get('record') or {}).get('source') or {}).get('video_id') or t
            done.append({'target': t, 'video_id': video_id})
        else:
            done.append({'target': t, 'video_id': t})
    return {'ok': not failed, 'dry_run': False, 'planned': targets, 'done': done, 'skipped': skipped, 'failed': failed}

def _facts(rec) -> list[str]:
    rec = rec if isinstance(rec, dict) else {}
    h = rec.get('hook')
    h = h if isinstance(h, dict) else {}
    ve = rec.get('video_and_effects')
    ve = ve if isinstance(ve, dict) else {}
    vd = rec.get('voice_delivery')
    vd = vd if isinstance(vd, dict) else {}
    bs = rec.get('borrowed_sources')
    bs = bs if isinstance(bs, list) else []
    hook_type = h.get('type') or '-'
    on_screen = h.get('on_screen_text') or '-'
    sec = h.get('sec') or h.get('duration_sec') or '-'
    cuts_raw = ve.get('cuts')
    cuts = len([x for x in cuts_raw if isinstance(x, dict)]) if isinstance(cuts_raw, list) else 0
    trans_raw = ve.get('transitions')
    trans = len([x for x in trans_raw if isinstance(x, dict)]) if isinstance(trans_raw, list) else 0
    zoom_raw = ve.get('zooms')
    zooms = len([x for x in zoom_raw if isinstance(x, dict)]) if isinstance(zoom_raw, list) else 0
    sfx_raw = ve.get('sfx')
    sfx = len([x for x in sfx_raw if isinstance(x, dict)]) if isinstance(sfx_raw, list) else 0
    voice = vd.get('voice')
    voice = voice if isinstance(voice, dict) else {}
    gender = voice.get('gender') or '-'
    register = voice.get('register') or '-'
    wpm = voice.get('wpm') or '-'
    tone = voice.get('tone') or '-'
    rules_raw = vd.get('rules_extracted')
    rules: list[str] = []
    if isinstance(rules_raw, list):
        for item in rules_raw:
            if isinstance(item, dict):
                text = item.get('rule')
            else:
                text = item
            if text:
                rules.append(str(text))
    kinds: list[str] = []
    for item in bs:
        if isinstance(item, dict):
            kind = item.get('kind')
            if kind:
                kinds.append(str(kind))
    lines = [
        '- 훅: ' + str(hook_type) + ' - "' + str(on_screen) + '" (' + str(sec) + 's)',
        '- 컷/전환: 컷 ' + str(cuts) + ' · 전환 ' + str(trans) + ' · 줌 ' + str(zooms) + ' · SFX ' + str(sfx),
        '- 성우: ' + str(gender) + '/' + str(register) + ' · ' + str(wpm) + ' wpm · ' + str(tone),
        '- 규칙: ' + (' / '.join(rules) if rules else '-'),
        '- 차용 자료: ' + (', '.join(kinds) + ' (' + str(len(kinds)) + '건)' if kinds else '-'),
    ]
    return lines

def load_category_map(path=None) -> dict:
    """요약 카테고리 sidecar(video_id -> {category, region, keyword}) 읽기. 실패는 빈 dict."""
    p = Path(path) if path else CATEGORY_MAP_PATH
    try:
        data = json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_category_map(mapping, path=None) -> None:
    """기존 항목과 병합해 최근 500개만 남긴다. 실패는 조용히 넘긴다(best-effort)."""
    p = Path(path) if path else CATEGORY_MAP_PATH
    try:
        current = load_category_map(p)
        if isinstance(mapping, dict):
            for key, value in mapping.items():
                current[str(key)] = value
        if len(current) > 500:
            current = dict(list(current.items())[-500:])
        _atomic(Path(p), json.dumps(current, ensure_ascii=False, indent=1))
    except Exception:
        pass


def _clip_cell(value, n: int = 90) -> str:
    text = ' '.join(str(value if value is not None else '').replace('|', '/').split())
    if not text:
        return '-'
    return text if len(text) <= n else text[:n - 1].rstrip() + '…'


def trends_section(payload, cats, *, top_n: int = TRENDS_TOP_N) -> list[str]:
    """요약 md 맨 위 '오늘 뜨는 키워드' 표(3열). payload 가 None 이어도 예외 없이 헤더+'-' 행."""
    lines: list[str] = ['## 오늘 뜨는 키워드', '']
    if isinstance(payload, dict):
        lines.append('- 수집: ' + str(payload.get('at') or '-') + ' · 출처: 구글 트렌드(KR/US/JP) + 유튜브 자동완성')
    else:
        lines.append('- 수집 실패 — 아래 참고 영상 수집은 정상 진행')
    lines.append('')
    lines.append('| 카테고리 | 급상승 키워드 TOP ' + str(top_n) + ' | 출처 |')
    lines.append('|---|---|---|')
    order = [str(cid) for cid in ((cats or {}).get('order') or [])]
    categories = (cats or {}).get('categories') or {}
    if not order:
        lines.append('- 카테고리 정본 없음')
        lines.append('')
        return lines
    for cid in order:
        cat = categories.get(cid) or {}
        title = _clip_cell(cat.get('title') or cid)
        data = ((payload or {}).get('categories') or {}).get(cid) or {}
        kws = [str(k.get('keyword')) for k in (data.get('keywords') or []) if isinstance(k, dict) and k.get('keyword')][:top_n]
        sources = [str(s) for s in (data.get('sources') or []) if s]
        lines.append('| ' + title + ' | ' + (_clip_cell(' · '.join(kws)) if kws else '-') + ' | '
                     + (_clip_cell(', '.join(sources)) if sources else '-') + ' |')
    errors = (payload or {}).get('errors') if isinstance(payload, dict) else None
    if errors:
        lines.append('> 키워드 수집 일부 실패 ' + str(len(errors)) + '건(영상 수집은 정상)')
    lines.append('')
    return lines


def _cat_entry(cat_map, video_id) -> tuple:
    entry = cat_map.get(str(video_id)) if isinstance(cat_map, dict) else None
    if isinstance(entry, dict):
        cid = entry.get('category')
        return (str(cid) if cid else None), entry.get('region'), entry.get('keyword')
    if isinstance(entry, str) and entry:
        return entry, None, None
    return None, None, None


def _cat_suffix(region, keyword) -> str:
    parts = [str(x) for x in (region, keyword) if x]
    return (' · ' + '/'.join(parts)) if parts else ''


def _record_block(rec, n: int, *, head: str = '##', suffix: str = '') -> list[str]:
    rec = rec if isinstance(rec, dict) else {}
    src = rec.get('source')
    src = src if isinstance(src, dict) else {}
    title = src.get('title') or '-'
    video_id = src.get('video_id') or '-'
    try:
        views = int(src.get('views') or 0)
    except (TypeError, ValueError):
        views = 0
    duration_sec = src.get('duration_sec')
    if duration_sec is None:
        duration_sec = '-'
    channel_title = src.get('channel_title') or '-'
    lines = [head + ' ' + str(n) + '. ' + str(title),
             '- `' + str(video_id) + '` · 조회 ' + format(views, ',') + '회 · ' + str(duration_sec) + '초 · '
             + str(channel_title) + suffix]
    lines.extend(_facts(rec))
    lines.append('')
    lines.append('| 시간(초) | 화면·대비 구성 | 실제 자막·강조 | 차용 이미지/자료 + 왜 썼는지(이유) | 사운드·호흡 |')
    lines.append('|---|---|---|---|---|')
    for row in _timeline_rows(rec):
        lines.append('| ' + ' | '.join(row[k] for k in ('time', 'screen', 'caption', 'media', 'sound')) + ' |')
    lines.append(_remotion_points(rec))
    lines.append('')
    return lines


def render_summary(records, *, generated_at=None, top_n: int = 10, trends=None, cats=None, cat_map=None) -> str:
    if generated_at is None:
        generated_at = _now()
    records = list(records or [])
    total = len(records)
    shown = min(total, top_n)
    lines: list[str] = [
        '# 떡상 레퍼런스 3축 요약',
        '',
        '- 생성: ' + str(generated_at),
        '- 영상 ' + str(total) + '건 (요약 상위 ' + str(shown) + '건)',
        '- 출처: `data/ref_pipeline.db` (3축 분석은 무료 모델 체인, 클로드 0회)',
        '',
    ]
    if trends is not None:
        lines.extend(trends_section(trends, cats if isinstance(cats, dict) else {}))
    if not records:
        lines.append('> 아직 분석된 레퍼런스가 없습니다. 첫 배치가 끝나면 이 파일이 채워집니다.')
    elif not (isinstance(cat_map, dict) and cat_map):
        for i, rec in enumerate(records[:top_n], start=1):
            lines.extend(_record_block(rec, i))
    else:
        categories = (cats or {}).get('categories') or {}
        order = [str(cid) for cid in ((cats or {}).get('order') or [])]
        grouped: dict[str, list] = {}
        extra: list = []
        for rec in records[:top_n]:
            src = rec.get('source') if isinstance(rec, dict) else {}
            src = src if isinstance(src, dict) else {}
            cid, region, keyword = _cat_entry(cat_map, src.get('video_id'))
            if cid in order:
                grouped.setdefault(cid, []).append((rec, region, keyword))
            else:
                extra.append((rec, region, keyword))
        for cid in order:
            items = grouped.get(cid) or []
            if not items:
                continue
            title = str((categories.get(cid) or {}).get('title') or cid)
            lines.append('## ' + title + ' (' + str(len(items)) + '건)')
            lines.append('')
            for i, (rec, region, keyword) in enumerate(items, start=1):
                lines.extend(_record_block(rec, i, head='###', suffix=_cat_suffix(region, keyword)))
        if extra:
            lines.append('## 기타 (' + str(len(extra)) + '건)')
            lines.append('')
            for i, (rec, region, keyword) in enumerate(extra, start=1):
                lines.extend(_record_block(rec, i, head='###', suffix=_cat_suffix(region, keyword)))
    lines.append('> 이 파일은 `python -m studio.ref_batch` 가 매번 새로 씁니다.')
    return '\n'.join(lines) + '\n'

def resolve_drive_dir(explicit=None, cands=None) -> Path | None:
    try:
        if explicit:
            try:
                p = Path(explicit)
                return p if p.is_dir() else None
            except OSError:
                return None
        pool: list = []
        env = os.environ.get('SHORTS_QUEUE')
        if env:
            pool.append(Path(env))
        if cands is None:
            letters = ['G'] + [chr(c) for c in range(ord('C'), ord('Z') + 1) if chr(c) != 'G']
            for letter in letters:
                pool.append(Path(letter + ':/내 드라이브/shorts-queue'))
                pool.append(Path(letter + ':/My Drive/shorts-queue'))
                pool.append(Path(letter + ':/MyDrive/shorts-queue'))
            home = Path.home()
            pool.append(home / 'Google Drive/shorts-queue')
            pool.append(home / 'Google Drive/My Drive/shorts-queue')
            pool.append(home / '내 드라이브/shorts-queue')
        else:
            pool.extend(Path(c) for c in cands)
        for p in pool:
            try:
                if p.is_dir():
                    return p
            except OSError:
                continue
    except Exception:
        return None
    return None

def _atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, path)


def write_summary(md: str, *, out=None, drive_dir=None) -> dict:
    local = Path(out) if out else OUT_DIR / SUMMARY_NAME
    _atomic(local, md)
    if not drive_dir:
        return {'local': str(local), 'drive': None, 'error': None}
    target = Path(drive_dir) / DRIVE_SUBDIR / SUMMARY_NAME
    try:
        _atomic(target, md)
    except OSError as e:
        return {'local': str(local), 'drive': None, 'error': str(e)}
    return {'local': str(local), 'drive': str(target), 'error': None}

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog='ref_batch')
    p.add_argument('--limit', type=int, default=DEFAULT_LIMIT)
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--min-views', type=int, default=DEFAULT_MIN_VIEWS)
    p.add_argument('--urls', type=str, default=None)
    p.add_argument('--days', type=int, default=None)
    p.add_argument('--db', type=str, default=None)
    p.add_argument('--db-dir', type=str, default=None)
    p.add_argument('--radar-db', type=str, default=None)
    p.add_argument('--out', type=str, default=None)
    p.add_argument('--drive-dir', type=str, default=None)
    p.add_argument('--no-drive', action='store_true')
    p.add_argument('--summary-top', type=int, default=10)
    p.add_argument('--min-duration', type=float, default=DEFAULT_MIN_DURATION)
    p.add_argument('--max-duration', type=float, default=DEFAULT_MAX_DURATION)
    p.add_argument('--category', type=str, default='all')
    p.add_argument('--per-category', type=int, default=DEFAULT_PER_CATEGORY)
    p.add_argument('--no-trends', action='store_true')
    p.add_argument('--categories-file', type=str, default=None)
    a = p.parse_args(argv)
    if a.radar_db:
        os.environ['RADAR_DB'] = a.radar_db
    if a.limit < 1:
        print('[ref_batch] --limit 은 1 이상')
        return 2
    if a.per_category < 1:
        print('[ref_batch] --per-category 은 1 이상')
        return 2
    cats = load_categories(a.categories_file)
    if a.category != 'all' and a.category not in cats['categories']:
        print('[ref_batch] 모르는 카테고리: ' + str(a.category))
        return 2
    picked: list[dict] = []
    if a.urls is not None:
        targets = parse_urls(a.urls)
        if not targets:
            print('[ref_batch] --urls 가 비었음')
            return 2
    else:
        if a.category == 'all' and cats['order']:
            for cid in cats['order']:
                remain = a.limit - len(picked)
                if remain <= 0:
                    break
                picked.extend(select_targets(category=cid, limit=min(a.per_category, remain), min_views=a.min_views,
                                             days=a.days, min_duration=a.min_duration, max_duration=a.max_duration,
                                             exists=lambda v: ref_db.record_exists(v, db_path=a.db, db_dir=a.db_dir), cats=cats))
        else:
            picked = select_targets(category=None if a.category == 'all' else a.category, limit=a.limit,
                                    min_views=a.min_views, days=a.days, min_duration=a.min_duration,
                                    max_duration=a.max_duration,
                                    exists=lambda v: ref_db.record_exists(v, db_path=a.db, db_dir=a.db_dir), cats=cats)
        targets = [x['video_id'] for x in picked]
    targets = targets[:a.limit]
    mapping = load_category_map()
    for item in picked:
        vid = str(item.get('video_id') or '')
        if vid:
            mapping[vid] = {'category': item.get('category'), 'region': item.get('region'), 'keyword': item.get('keyword')}
    payload = None
    if a.dry_run:
        print('[ref_batch] dry_run 계획 %d건: %s' % (len(targets), ', '.join(targets) or '-'))
        print('[ref_batch] 요약 경로: ' + str(Path(a.out) if a.out else OUT_DIR / SUMMARY_NAME))
        print('[ref_batch] 급상승 키워드: dry-run 이라 생략')
        return 0
    if not a.no_trends:
        try:
            payload = ref_trends.collect(cats)
        except Exception as e:
            print('[ref_batch] 급상승 키워드 수집 실패: ' + type(e).__name__ + ': ' + str(e))
            payload = None
    res = run_batch(targets, limit=a.limit, db_path=a.db, db_dir=a.db_dir)

    recs = []
    try:
        rows = ref_db.list_records(db_path=a.db)
    except Exception:
        rows = []
    for r in rows[:a.summary_top]:
        rec = ref_db.load_record(r['video_id'], db_dir=a.db_dir)
        if rec is not None:
            recs.append(rec)
    if picked:
        save_category_map({k: v for k, v in mapping.items() if k in {str(x.get('video_id') or '') for x in picked}})
    md = render_summary(recs, top_n=a.summary_top, trends=payload, cats=cats, cat_map=mapping)
    try:
        w = write_summary(md, out=a.out, drive_dir=None if a.no_drive else resolve_drive_dir(a.drive_dir))
    except Exception as e:
        print('[ref_batch] 요약 쓰기 실패: ' + type(e).__name__ + ': ' + str(e))
        return 1
    print('[ref_batch] 후보 %d · 분석 %d · 건너뜀 %d · 실패 %d' % (len(targets), len(res['done']), len(res['skipped']), len(res['failed'])))
    for f in res['failed']:
        print('[ref_batch] 실패: ' + f['target'] + ' ' + f['error'])
    print('[ref_batch] 요약: ' + w['local'])
    print('[ref_batch] 드라이브: ' + str(w['drive'] or ('없음 ' + str(w['error'] or ''))))
    return 0 if res['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
