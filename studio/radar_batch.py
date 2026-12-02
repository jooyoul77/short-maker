"""주기적 DB 수집 CLI: 등록된 키워드·경쟁 채널을 한 번에 긁어 viral_radar.db 에 쌓고 backup() 까지.

  python -m studio.radar_batch                 # 목록 파일(studio/state/radar_watch.json) 전체
  python -m studio.radar_batch --keywords "로파이,쇼츠 꿀팁" --channels "@채널1"   # 목록에 추가해 저장 후 실행
  python -m studio.radar_batch --list          # 등록 목록 보기
  python -m studio.radar_batch --no-channels   # 채널 분석 생략(쿼터 절약)
목록 파일 예: {"keywords": ["로파이 플레이리스트"], "channels": ["@example"]}
쿼터: 키워드 1개 ≈ 100+α 유닛(search), 채널 ≈ 소량. 하루 1회 권장. 종료코드 0=전부 성공, 1=일부 실패.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from studio import radar, radar_db
from studio.core.paths import ROOT
from studio.env import load_env

WATCH = ROOT / "studio" / "state" / "radar_watch.json"
LOG = ROOT / "output" / "radar" / "batch.log"


def load_watch() -> dict:
    try:
        d = json.loads(WATCH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        d = {}
    return {"keywords": list(d.get("keywords") or []), "channels": list(d.get("channels") or [])}


def save_watch(d: dict) -> None:
    WATCH.parent.mkdir(parents=True, exist_ok=True)
    WATCH.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def log(msg: str, fh) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    fh.write(line + "\n"); fh.flush()


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="떡상 레이더 일괄 수집")
    ap.add_argument("--keywords", default=None, help="쉼표로 구분, 목록에 추가")
    ap.add_argument("--channels", default=None, help="쉼표로 구분(URL/@핸들), 목록에 추가")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-channels", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="6시간 캐시 무시(쿼터 사용)")
    a = ap.parse_args(argv)
    load_env()
    w = load_watch()
    changed = False
    for key, raw in (("keywords", a.keywords), ("channels", a.channels)):
        for x in [t.strip() for t in (raw or "").split(",") if t.strip()]:
            if x not in w[key]:
                w[key].append(x); changed = True
    if changed:
        save_watch(w)
    if a.list:
        print(json.dumps(w, ensure_ascii=False, indent=2)); return 0
    if not w["keywords"] and not w["channels"]:
        print(f"등록된 키워드/채널이 없습니다. --keywords/--channels 로 추가하거나 {WATCH} 를 편집하세요."); return 2
    LOG.parent.mkdir(parents=True, exist_ok=True)
    fails = 0
    with open(LOG, "a", encoding="utf-8") as fh:
        log(f"=== 일괄 수집 시작: 키워드 {len(w['keywords'])}개, 채널 {0 if a.no_channels else len(w['channels'])}개", fh)
        for kw in w["keywords"]:
            try:
                r = radar.search_viral(kw, refresh=a.refresh)
                log(f"키워드 '{kw}': {len(r['results'])}건 cached={r['cached']} {r.get('warning') or ''}", fh)
            except radar.RadarError as e:
                fails += 1; log(f"키워드 '{kw}' 실패: {e}", fh)
                if e.quota:
                    log("유튜브 쿼터 초과 - 남은 키워드 중단", fh); break
        if not a.no_channels:
            for ch in w["channels"]:
                try:
                    r = radar.analyze_channel(ch)
                    log(f"채널 '{r['channel']['title']}': 영상 {len(r['videos'])}건 공식={'있음' if r['summary'] else '없음'} {r.get('warning') or ''}", fh)
                except radar.RadarError as e:
                    fails += 1; log(f"채널 '{ch}' 실패: {e}", fh)
                    if e.quota:
                        log("유튜브 쿼터 초과 - 남은 채널 중단", fh); break
        log(f"DB: {json.dumps(radar_db.stats(), ensure_ascii=False)}", fh)
        log("백업: " + radar_db.backup(), fh)
        log(f"=== 완료 (실패 {fails}) ===", fh)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
