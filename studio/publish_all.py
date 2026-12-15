from __future__ import annotations

import sys
import argparse
import json
import datetime
from pathlib import Path

from studio.publish_schedule import SCHEMA, CHANNELS, LATE_SKIP_MIN, RUNS_MAX, SCHEDULE_FILE, STATUS_FILE, DEFAULT_SCHEDULE, load_schedule
from studio.publish_times import jitter_for, planned_times
from studio.publish_due import due_slots
from studio.publish_status import record_status, status
from studio.publish_channels import channel_status
from studio.publish_run import run

def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--status', action='store_true')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--channel', choices=['all', 'youtube', 'naver', 'blogger', 'littly'], default='all')
    parser.add_argument('--retry-failed', action='store_true')
    parser.add_argument('--tick', action='store_true')
    parser.add_argument('--date')
    parser.add_argument('--root')
    args = parser.parse_args(argv)

    if args.root:
        root = Path(args.root)
    else:
        from studio.core.paths import ROOT
        root = ROOT

    if args.status:
        s = status(root=root)
        if args.json:
            print(json.dumps(s, ensure_ascii=False))
        else:
            for channel, info in s.get('channels', {}).items():
                print(f"{channel} {info.get('state','')} {info.get('pending',0)} {info.get('error','')}")
        return 0

    if args.tick or args.publish:
        r = run(args.channel, dry_run=not args.publish, retry_failed=args.retry_failed, root=root)
        if args.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            print(f"{len(r['ran'])} ran, {len(r['skipped'])} skipped, {len(r['failed'])} failed")
        if r.get('needs_login'):
            return 2
        if r.get('failed'):
            return 1
        return 0

    day = datetime.datetime.strptime(args.date, '%Y-%m-%d') if args.date else datetime.datetime.now()
    cfg = load_schedule(Path(root) / 'config' / 'publish_schedule.json')
    for p in planned_times(day, cfg):
        print(f"{p['slot']} | {p['channel']} | {p['base_at']} | {p['jitter_min']} | {p['target_at']} | 대기")
    return 0

if __name__ == "__main__":
    sys.exit(main())