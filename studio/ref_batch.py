"""
떡상 레퍼런스 배치.
종료코드 0 성공, 1 일부 실패, 2 인자 오류.
"""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime
from pathlib import Path
from studio import radar_db, ref_analyze, ref_db
from studio.core.paths import ROOT

DEFAULT_LIMIT = 3
DEFAULT_MIN_VIEWS = 10000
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

def candidates(*, limit: int = DEFAULT_LIMIT, min_views: int = DEFAULT_MIN_VIEWS, days=None, top=None) -> list[dict]:
    if top is None:
        top = radar_db.top_videos
    try:
        rows = top(limit=max(limit * 4, 20), days=days)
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
        result.append({'video_id': video_id, 'views': views, 'title': str(row.get('title') or ''), 'viral_score': viral_score})
    return result

def pick(items, *, min_views: int = DEFAULT_MIN_VIEWS, limit: int = DEFAULT_LIMIT, exists=None) -> list[dict]:
    if limit <= 0:
        return []
    if exists is None:
        exists = ref_db.record_exists
    out: list[dict] = []
    seen: set[str] = set()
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
        if exists(vid):
            continue
        out.append(item)
        if len(out) >= limit:
            break
    return out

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

def render_summary(records, *, generated_at=None, top_n: int = 10) -> str:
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
    if not records:
        lines.append('> 아직 분석된 레퍼런스가 없습니다. 첫 배치가 끝나면 이 파일이 채워집니다.')
    else:
        for i, rec in enumerate(records[:top_n], start=1):
            src = (rec.get('source') or {}) if isinstance(rec, dict) else {}
            if not isinstance(src, dict):
                src = {}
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
            lines.append('## ' + str(i) + '. ' + str(title))
            lines.append('- `' + str(video_id) + '` · 조회 ' + format(views, ',') + '회 · ' + str(duration_sec) + '초 · ' + str(channel_title))
            lines.extend(_facts(rec))
            lines.append('')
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
    a = p.parse_args(argv)
    if a.radar_db:
        os.environ['RADAR_DB'] = a.radar_db
    if a.limit < 1:
        print('[ref_batch] --limit 은 1 이상')
        return 2
    if a.urls is not None:
        targets = parse_urls(a.urls)
        if not targets:
            print('[ref_batch] --urls 가 비었음')
            return 2
    else:
        targets = [x['video_id'] for x in pick(candidates(limit=a.limit, min_views=a.min_views, days=a.days), min_views=a.min_views, limit=a.limit, exists=lambda v: ref_db.record_exists(v, db_path=a.db, db_dir=a.db_dir))]
    targets = targets[:a.limit]
    if a.dry_run:
        print('[ref_batch] dry_run 계획 %d건: %s' % (len(targets), ', '.join(targets) or '-'))
        print('[ref_batch] 요약 경로: ' + str(Path(a.out) if a.out else OUT_DIR / SUMMARY_NAME))
        return 0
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
    md = render_summary(recs, top_n=a.summary_top)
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
