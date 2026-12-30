"""PubMed 논문 주제 은행 수집기(#360).
종료 코드: 0 성공, 2 인자 오류, 3 네트워크 또는 레이트리밋, 4 LLM 없음 또는 실패, 5 산출물 검증 실패.
"""
from __future__ import annotations
import argparse, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET, datetime, pathlib
from pathlib import Path

ROOT = pathlib.Path(__file__).resolve().parents[2]
EUTILS = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils'
SLEEP_SEC = 0.5
CAVEAT = '개인 차 있음 — 논문 조건·대상과 다르면 결과도 달라진다'

CATEGORIES = [
    ('strength', '근력/저항운동', '("resistance training"[tiab] OR "strength training"[tiab] OR "muscle hypertrophy"[tiab]) AND "Meta-Analysis"[Publication Type] AND ("2015"[PDAT] : "2026"[PDAT])'),
    ('endurance', '달리기/지구력', '("endurance training"[tiab] OR "aerobic exercise"[tiab] OR running[tiab] OR "VO2max"[tiab] OR "running economy"[tiab]) AND "Meta-Analysis"[Publication Type] AND ("2015"[PDAT] : "2026"[PDAT])'),
    ('sleep', '수면/회복', '(sleep[tiab] OR "sleep deprivation"[tiab] OR "sleep quality"[tiab] OR "sleep duration"[tiab]) AND "Meta-Analysis"[Publication Type] AND ("2015"[PDAT] : "2026"[PDAT])'),
    ('study', '공부법/기억', '("spaced repetition"[tiab] OR "retrieval practice"[tiab] OR "testing effect"[tiab] OR "distributed practice"[tiab] OR "spacing effect"[tiab] OR "self-testing"[tiab] OR "learning strategies"[tiab]) AND "Meta-Analysis"[Publication Type]'),
    ('skill', '기술습득/운동학습', '("motor learning"[tiab] OR "motor skill"[tiab] OR "skill acquisition"[tiab] OR "deliberate practice"[tiab] OR "practice variability"[tiab]) AND "Meta-Analysis"[Publication Type]'),
]

def _default_opener(url: str) -> str:
    return urllib.request.urlopen(url, timeout=30).read().decode('utf-8')

def eutils(endpoint: str, params: dict, *, opener=None, sleep=None) -> str:
    if opener is None:
        opener = _default_opener
    if sleep is None:
        sleep = time.sleep
    p = params.copy()
    p['tool'] = 'shortmaker'
    email = os.getenv('NCBI_EMAIL')
    if email:
        p['email'] = email
    url = f"{EUTILS}/{endpoint}?" + urllib.parse.urlencode(p)
    attempts = 0
    while True:
        sleep(SLEEP_SEC)
        try:
            return opener(url)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                attempts += 1
                if attempts >= 2:
                    raise RuntimeError('rate_limit')
                sleep(3)
                continue
            raise

def esearch(term: str, retmax: int = 10, *, opener=None, sleep=None) -> list[str]:
    resp = eutils('esearch.fcgi', {'db':'pubmed','term':term,'retmax':retmax,'retmode':'json','sort':'relevance'}, opener=opener, sleep=sleep)
    data = json.loads(resp)
    return data.get('esearchresult', {}).get('idlist', [])

def _text(el) -> str:
    if el is None:
        return ''
    return ''.join(el.itertext()).strip()

def _year(w) -> int | None:
    y = w.find('MedlineCitation/Article/Journal/JournalIssue/PubDate/Year')
    if y is not None and y.text and y.text.strip():
        return int(y.text.strip())
    md = w.find('MedlineCitation/Article/Journal/JournalIssue/PubDate/MedlineDate')
    if md is not None and md.text:
        m = re.search(r'(19|20)\d\d', md.text)
        if m:
            return int(m.group(0))
    return None

def _doi(w) -> str:
    lst = w.find('PubmedData/ArticleIdList')
    if lst is None:
        return ''
    for a in lst.findall('ArticleId'):
        if a.get('IdType') == 'doi':
            return (a.text or '').strip()
    return ''

def efetch(ids: list[str], *, opener=None, sleep=None) -> list[dict]:
    if not ids:
        return []
    resp = eutils('efetch.fcgi', {'db':'pubmed','id':','.join(ids),'rettype':'abstract','retmode':'xml'}, opener=opener, sleep=sleep)
    root = ET.fromstring(resp)
    out = []
    for w in root.iter('PubmedArticle'):
        pmid_el = w.find('MedlineCitation/PMID')
        pmid = (pmid_el.text or '').strip() if pmid_el is not None else ''
        title = _text(w.find('MedlineCitation/Article/ArticleTitle'))
        journal_el = w.find('MedlineCitation/Article/Journal/ISOAbbreviation')
        if journal_el is None or not _text(journal_el):
            journal_el = w.find('MedlineCitation/Article/Journal/Title')
        journal = _text(journal_el)
        pubtypes = [_text(el) for el in w.findall('MedlineCitation/Article/PublicationTypeList/PublicationType')]
        abstract = []
        for el in w.findall('MedlineCitation/Article/Abstract/AbstractText'):
            label = el.get('Label')
            abstract.append(f"{label}: {_text(el)}" if label else _text(el))
        out.append({'pmid': pmid, 'title': title, 'journal': journal, 'year': _year(w), 'doi': _doi(w), 'pubtypes': pubtypes, 'abstract': abstract})
    return out

def _default_cache() -> pathlib.Path:
    return ROOT / 'data' / 'paper_topics' / f"raw_{datetime.date.today():%Y%m%d}.json"

def collect(per_cat: int = 10, *, opener=None, sleep=None, cache=None) -> dict:
    if cache is not None:
        cpath = pathlib.Path(cache)
        if cpath.exists():
            with open(cpath, 'r', encoding='utf-8') as f:
                return json.load(f)
    papers: dict[str, list[dict]] = {}
    cats: list[dict] = []
    notes: list[str] = []
    skipped = 0
    seen: set[str] = set()
    for slug, label, term in CATEGORIES:
        try:
            ids = esearch(term, per_cat, opener=opener, sleep=sleep)
            rows = efetch(ids, opener=opener, sleep=sleep)
        except RuntimeError as e:
            if 'rate_limit' in str(e):
                raise
            notes.append(f"{slug}: {e}")
            rows = []
        except Exception as e:
            notes.append(f"{slug}: {e}")
            rows = []
        keep: list[dict] = []
        for row in rows:
            if len(' '.join(row.get('abstract', []))) < 200:
                skipped += 1
                continue
            pmid = row.get('pmid', '')
            if pmid and pmid in seen:
                continue
            if pmid:
                seen.add(pmid)
            keep.append(row)
        papers[slug] = keep
        cats.append({'slug': slug, 'label': label, 'papers': len(keep)})
    out = {'categories': cats, 'papers': papers, 'skipped': skipped, 'notes': notes}
    if cache is not None:
        cpath = pathlib.Path(cache)
        cpath.parent.mkdir(parents=True, exist_ok=True)
        with open(cpath, 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
    return out

def build_prompt(cat_label: str, papers: list[dict]) -> str:
    head = (
        "---\n"
        "아래는 PubMed에서 실제 수집한 '" + cat_label + "' 분야 메타분석 논문 " + str(len(papers)) + "편의 제목·저널·연도·PMID·초록이다.\n"
        "유튜브 채널 '논문 기준(±) 실용 카툰'에 쓸 주제 6개를 JSON 배열로만 출력하라.\n"
        "각 항목 형식:\n"
        '{"no":1,"hook_title":"생활 장면이 보이는 한국어 제목(자극적 어그로·과장 금지, 25~45자)","protocol":"논문이 실제로 건 조건 1줄(대상·기간·빈도·강도)","baseline":"그 조건에서의 변화 기준선(±) 1줄","pmid":"제공된 PMID 중 하나"}\n'
        "규칙:\n"
        "(1) 초록에 없는 수치를 만들지 않는다. 초록에 구체 수치가 없으면 baseline은 '메타분석 경향: …' 으로 쓴다.\n"
        "(2) 6개는 서로 다른 논문에서 뽑는다.\n"
        "(3) pmid는 제공된 PMID 중에서만 고른다.\n"
        "(4) JSON 배열만 출력한다. 설명·머리말·코드펜스를 붙이지 않는다.\n"
        "데이터:\n"
        "---\n"
    )
    blocks: list[str] = []
    for p in papers:
        abstract = ' '.join(p.get('abstract', []) or [])[:900]
        blocks.append(
            "PMID: " + str(p.get('pmid', '')) + "\n"
            "제목: " + str(p.get('title', '')) + "\n"
            "저널: " + str(p.get('journal', '')) + " " + str(p.get('year', '')) + "\n"
            "초록: " + abstract
        )
    return head + "\n\n".join(blocks)


def parse_topics(text: str, expect: int = 6) -> list[dict]:
    if not isinstance(text, str) or not text.strip():
        return []
    body = text.strip()
    if body.startswith(''):
        body = re.sub(r'^[a-zA-Z]*\s*', '', body)
        body = re.sub(r'\s*$', '', body)
    i = body.find('[')
    j = body.rfind(']')
    if i < 0 or j <= i:
        return []
    try:
        data = json.loads(body[i:j + 1])
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    return [row for row in data if isinstance(row, dict)]

NUM_RE = re.compile('[0-9]+(?:[.][0-9]+)?[ ]*(?:%|kg|cm|회|분|시간|주|일|세트|km)')

def _abs_text(papers: list[dict]) -> str:
    return ''.join(p.get('abstract', '') for p in papers)

def numbers_grounded(topic: dict, papers: list[dict]) -> bool:
    text = _abs_text(papers)
    t = text.replace(' ', '')
    toks = NUM_RE.findall(topic.get('protocol','') + ' ' + topic.get('baseline',''))
    for tok in toks:
        m = re.match('[0-9]+(?:[.][0-9]+)?', tok)
        if not m:
            continue
        num = m.group(0)
        if '%' in tok:
            if f"{num}%" not in t:
                topic['baseline'] = '메타분석 경향: ' + NUM_RE.sub('', topic.get('baseline','')).strip()
                return False
        else:
            if num not in t:
                topic['baseline'] = '메타분석 경향: ' + NUM_RE.sub('', topic.get('baseline','')).strip()
                return False
    return True

NUM_RE = re.compile('[0-9]+(?:[.][0-9]+)?[ ]*(?:%|kg|cm|회|분|시간|주|일|세트|km)')

def _abs_text(papers: list[dict]) -> str:
    return ' '.join(str(p.get('abstract', '')) for p in papers)

def numbers_grounded(topic: dict, papers: list[dict]) -> bool:
    t = _abs_text(papers).replace(' ', '')
    toks = NUM_RE.findall(topic.get('protocol', '') + ' ' + topic.get('baseline', ''))
    for tok in toks:
        m = re.match('[0-9]+(?:[.][0-9]+)?', tok)
        if not m:
            continue
        num = m.group(0)
        need = num + '%' if '%' in tok else num
        if need not in t:
            topic['baseline'] = '메타분석 경향: ' + NUM_RE.sub('', topic.get('baseline', '')).strip()
            return False
    return True

NUM_RE = re.compile('[0-9]+(?:[.][0-9]+)?[ ]*(?:%|kg|cm|회|분|시간|주|일|세트|km)')

def _abs_text(papers: list[dict]) -> str:
    return ' '.join(str(p.get('abstract', '')) for p in papers)

def numbers_grounded(topic: dict, papers: list[dict]) -> bool:
    text = _abs_text(papers)
    t = text.replace(' ', '')
    toks = NUM_RE.findall(topic.get('protocol', '') + ' ' + topic.get('baseline', ''))
    for tok in toks:
        num = re.match('[0-9]+(?:[.][0-9]+)?', tok).group(0)
        need = num + '%' if '%' in tok else num
        if need not in t:
            topic['baseline'] = '메타분석 경향: ' + NUM_RE.sub('', topic.get('baseline', '')).strip()
            return False
    return True

NUM_RE = re.compile('[0-9]+(?:[.][0-9]+)?[ ]*(?:%|kg|cm|회|분|시간|주|일|세트|km)')

def _abs_text(papers: list[dict]) -> str:
    return ''.join(str(p.get('abstract', '') or '') for p in papers)

def numbers_grounded(topic: dict, papers: list[dict]) -> bool:
    t = _abs_text(papers).replace(' ', '')
    toks = NUM_RE.findall(topic.get('protocol', '') + ' ' + topic.get('baseline', ''))
    for tok in toks:
        num = re.match('[0-9]+(?:[.][0-9]+)?', tok).group(0)
        if '%' in tok:
            if (num + '%') not in t:
                topic['baseline'] = '메타분석 경향: ' + NUM_RE.sub('', topic.get('baseline', '')).strip()
                return False
        elif num not in t:
            topic['baseline'] = '메타분석 경향: ' + NUM_RE.sub('', topic.get('baseline', '')).strip()
            return False
    return True

def summarize(label: str, papers: list[dict], *, generate=None, stats=None) -> list[dict]:
    if generate is None:
        from studio import gemini_text
        generate = gemini_text.generate
    st = stats if stats is not None else {}
    st.setdefault('calls', 0)
    st.setdefault('llm_failed', 0)
    st.setdefault('failures', [])
    st.setdefault('dropped', 0)
    def attempt(prompt, tokens=3000):
        r = generate(prompt, config={'temperature': 0.15, 'maxOutputTokens': tokens})
        st['calls'] += 1
        text = r.get('text')
        if text is not None and r.get('error'):
            st['failures'].append(str(r.get('error')))
        if text is None:
            st['llm_failed'] += 1
            st['failures'].append(str(r.get('error')))
            st['provider'] = r.get('provider')
            st['model'] = r.get('model')
            return []
        st['provider'] = r.get('provider')
        st['model'] = r.get('model')
        return parse_topics(text)
    prompt = build_prompt(label, papers)
    topics = attempt(prompt)
    if not topics:
        topics = attempt(prompt + ' JSON 배열만 출력하라. 규칙 위반.', 8000)
    if not topics:
        return []
    ok = {p['pmid'] for p in papers}
    out = []
    for t in topics:
        if str(t.get('pmid')) not in ok:
            st['dropped'] += 1
            continue
        t['pmid'] = str(t['pmid'])
        t['grounded'] = numbers_grounded(t, papers)
        out.append(t)
    return out

class DBError(Exception):
    exit_code = 5


class LLMError(RuntimeError):
    pass


def build_db(*, generate=None, opener=None, sleep=None, per_cat: int = 10, cache=None, collected=None) -> dict:
    col = collected if collected is not None else collect(per_cat, opener=opener, sleep=sleep, cache=cache)
    stats = {'dropped': 0, 'failures': [], 'calls': 0, 'llm_failed': 0}
    topics = []
    n = 0
    for slug, label, _ in CATEGORIES:
        papers = col['papers'].get(slug, [])
        items = summarize(label, papers, generate=generate, stats=stats) if papers else []
        items = items[:6]
        if len(items) != 6:
            if stats['calls'] > 0 and stats['llm_failed'] == stats['calls']:
                raise LLMError('llm failed: ' + str(stats['failures']))
            raise DBError(slug + ': ' + str(len(items)) + ' topics')
        for item in items:
            n += 1
            pp = next(p for p in papers if p['pmid'] == item['pmid'])
            topics.append({'no': n, 'cat': label, 'slug': slug, 'hook_title': item.get('hook_title', ''), 'protocol': item.get('protocol', ''), 'baseline': item.get('baseline', ''), 'source': str(pp.get('journal', '')) + ' ' + str(pp.get('year', '')) + ' · PMID ' + pp['pmid'], 'pmid': pp['pmid'], 'year': pp.get('year'), 'doi': pp.get('doi', ''), 'grounded': bool(item.get('grounded', False)), 'caveat': CAVEAT})
    return {'schema': 'paper_topics_v1', 'built_at': datetime.date.today().isoformat(), 'source': 'PubMed E-utilities (esearch+efetch, Meta-Analysis[Publication Type])', 'total_papers': sum(len(v) for v in col['papers'].values()), 'per_category': per_cat, 'skipped': col.get('skipped', 0), 'categories': col['categories'], 'llm': {'provider': stats.get('provider'), 'model': stats.get('model'), 'calls': stats['calls'], 'failures': stats['failures']}, 'dropped': stats['dropped'], 'topics': topics}

MD_FOOTER = (
    '> 출처는 PubMed 원문(초록) 기준입니다.',
    "> 수치는 논문 초록에 적힌 값만 옮겼고, 초록에 없으면 '메타분석 경향'으로 적었습니다.",
    '> 개인 차 있음 — 논문 조건·대상과 다르면 결과도 달라집니다.',
)

def render_md(db: dict) -> str:
    lines = ['# 논문 기준(±) 주제 은행', '']
    for c in db['categories']:
        lines.append('## ' + c['label'])
        lines.append('')
        for t in db['topics']:
            if t['slug'] != c['slug']:
                continue
            lines += ['### ' + str(t['no']) + '. ' + t['hook_title'], '- 조건: ' + t['protocol'], '- 기준선(±): ' + t['baseline'], '- 출처: ' + t['source'], '']
    lines += list(MD_FOOTER)
    return chr(10).join(lines) + chr(10)

def _selftest() -> int:
    papers = [{'pmid':'1','title':'t','journal':'J','year':2020,'doi':'','pubtypes':[],'abstract':['strength rose 12% in adults']}]
    assert 'PMID: 1' in build_prompt('테스트', papers)
    assert len(parse_topics('[{' + chr(34) + 'a' + chr(34) + ':1}]')) == 1
    topic = {'protocol':'주 3회','baseline':'40% 증가'}; assert numbers_grounded(topic, papers) is False and topic['baseline'].startswith('메타분석 경향:')
    print('selftest OK'); return 0


def _count_opener(opener, cnt: list):
    def wrapped(url):
        cnt[0] += 1
        return (opener or _default_opener)(url)
    return wrapped

def _selftest() -> int:
    papers = [{'pmid':'1','title':'t','journal':'J','year':2020,'doi':'','pubtypes':[],'abstract':['strength rose 12% in adults']}]
    assert 'PMID: 1' in build_prompt('테스트', papers)
    assert len(parse_topics('[{' + chr(34) + 'a' + chr(34) + ':1}]')) == 1
    topic = {'protocol':'주 3회','baseline':'40% 증가'}
    assert numbers_grounded(topic, papers) is False and topic['baseline'].startswith('메타분석 경향:')
    print('selftest OK')
    return 0


def _count_opener(opener, cnt: list):
    def wrapped(url):
        cnt[0] += 1
        return (opener or _default_opener)(url)
    return wrapped

def _selftest() -> int:
    papers = [{'pmid':'1','title':'t','journal':'J','year':2020,'doi':'','pubtypes':[],'abstract':['strength rose 12% in adults']}]
    assert 'PMID: 1' in build_prompt('테스트', papers)
    assert len(parse_topics('[{' + chr(34) + 'a' + chr(34) + ':1}]')) == 1
    topic = {'protocol':'주 3회','baseline':'40% 증가'}; assert numbers_grounded(topic, papers) is False and topic['baseline'].startswith('메타분석 경향:')
    print('selftest OK'); return 0

def _count_opener(opener, cnt: list):
    def wrapped(url):
        cnt[0] += 1; return (opener or _default_opener)(url)
    return wrapped

def _selftest() -> int:
    papers = [{'pmid':'1','title':'t','journal':'J','year':2020,'doi':'','pubtypes':[],'abstract':['strength rose 12% in adults']}]
    assert 'PMID: 1' in build_prompt('테스트', papers)
    assert len(parse_topics('[{' + chr(34) + 'a' + chr(34) + ':1}]')) == 1
    topic = {'protocol':'주 3회','baseline':'40% 증가'}
    assert numbers_grounded(topic, papers) is False and topic['baseline'].startswith('메타분석 경향:')
    print('selftest OK')
    return 0


def _count_opener(opener, cnt: list):
    def wrapped(url):
        cnt[0] += 1
        return (opener or _default_opener)(url)
    return wrapped

def _print_collect(col: dict) -> None:
    for c in col['categories']:
        print(c['slug'] + ': ' + str(c['papers']))
    print('total: ' + str(sum(len(v) for v in col['papers'].values())) + ' skipped: ' + str(col.get('skipped', 0)))
    for slug, papers in col['papers'].items():
        print(slug + ' PMID ' + ','.join(p['pmid'] for p in papers))


def _write_db(db: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / 'paper_topics_db.json').write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'paper_topics_db.md').write_text(render_md(db), encoding='utf-8')
    bad = [t for t in db['topics'] if not t.get('grounded')]
    print('topics: ' + str(len(db['topics'])) + ' grounded_false: ' + str(len(bad)))
    for t in bad:
        print(str(t['no']) + ' ' + t['baseline'])

def _print_collect(col: dict) -> None:
    for c in col['categories']:
        print(c['slug'] + ': ' + str(c['papers']))
    print('total: ' + str(sum(len(v) for v in col['papers'].values())) + ' skipped: ' + str(col.get('skipped', 0)))
    for c in col['categories']:
        papers = col['papers'].get(c['slug'], [])
        if papers:
            print(c['slug'] + ' PMID ' + ','.join(p['pmid'] for p in papers))


def _write_db(db: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / 'paper_topics_db.json').write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'paper_topics_db.md').write_text(render_md(db), encoding='utf-8')
    bad = [t for t in db['topics'] if not t.get('grounded')]
    print('topics: ' + str(len(db['topics'])) + ' grounded_false: ' + str(len(bad)))
    for t in bad:
        print(str(t['no']) + ' ' + t['baseline'])

def _print_collect(col: dict) -> None:
    for c in col['categories']:
        print(c['slug'] + ': ' + str(c['papers']))
    print('total: ' + str(sum(len(v) for v in col['papers'].values())) + ' skipped: ' + str(col.get('skipped', 0)))
    for c in col['categories']:
        papers = col['papers'].get(c['slug'], [])
        if papers:
            print(c['slug'] + ' PMID ' + ','.join(p['pmid'] for p in papers))


def _write_db(db: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / 'paper_topics_db.json').write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'paper_topics_db.md').write_text(render_md(db), encoding='utf-8')
    bad = [t for t in db['topics'] if not t.get('grounded')]
    print('topics: ' + str(len(db['topics'])) + ' grounded_false: ' + str(len(bad)))
    for t in bad:
        print(str(t['no']) + ' ' + t['baseline'])

def main(argv=None, *, generate=None, opener=None, sleep=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--collect-only', action='store_true')
    ap.add_argument('--build', action='store_true')
    ap.add_argument('--md', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--cache')
    ap.add_argument('--offline')
    ap.add_argument('--out-dir', default=str(ROOT / 'docs' / 'specs'))
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if args.offline and not (args.collect_only or args.md):
        args.build = True
    if not (args.collect_only or args.build or args.md):
        ap.print_help()
        return 2
    cnt = [0]; op = _count_opener(opener, cnt); out = pathlib.Path(args.out_dir); rc = 0
    collected = json.loads(pathlib.Path(args.offline).read_text(encoding='utf-8')) if args.offline else None
    cache = args.cache or (None if args.offline else _default_cache())
    try:
        if args.build:
            _write_db(build_db(generate=generate, opener=op, sleep=sleep, cache=cache, collected=collected), out)
        elif args.collect_only:
            _print_collect(collected or collect(opener=op, sleep=sleep, cache=cache))
        else:
            db = json.loads((out / 'paper_topics_db.json').read_text(encoding='utf-8')); (out / 'paper_topics_db.md').write_text(render_md(db), encoding='utf-8')
    except DBError as e:
        print('DBError', e); rc = 5
    except LLMError as e:
        print('LLMError', e); rc = 4
    except (RuntimeError, OSError) as e:
        print('network', e); rc = 3
    print('requests: ' + str(cnt[0])); return rc

if __name__ == '__main__':
    sys.exit(main())