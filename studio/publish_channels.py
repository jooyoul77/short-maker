from __future__ import annotations

import json
import pathlib
import datetime
from studio.publish_schedule import CHANNELS, STATUS_FILE


def _j(p: pathlib.Path) -> dict:
    try:
        with p.open() as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return {}


def youtube_status(*, root, now) -> dict:
    root = pathlib.Path(root)
    rendered = root / 'rendered'
    files = sorted(rendered.glob('*_upload_report.json')) if rendered.exists() else []
    by_ep = {}
    
    for file in files:
        data = _j(file)
        ep = str(data.get('episode', '') or file.name.replace('_upload_report.json', ''))
        at = str(data.get('finished_at', ''))
        if not ep or not at:
            continue
        item = {
            'episode': ep,
            'ok': bool(data.get('ok', False)),
            'status': data.get('status', ''),
            'url': data.get('url', ''),
            'error': data.get('error', ''),
            'at': at
        }
        prev = by_ep.get(ep)
        if prev is None or item['at'] >= prev['at']:
            by_ep[ep] = item
    
    items = sorted(by_ep.values(), key=lambda x: x['episode'])
    ok = all(item['ok'] for item in items) if items else False
    last = {}
    
    if items:
        last_item = max(items, key=lambda x: x['at'])
        last = {
            'at': last_item['at'],
            'url': last_item['url'],
            'error': last_item['error']
        }
    
    state = 'published' if ok else ('failed' if items else 'none')
    pending = 0
    
    return {
        'channel': 'youtube',
        'ok': ok,
        'state': state,
        'last': last,
        'items': items,
        'pending': pending,
        'error': ''
    }


def naver_status(*, root, now) -> dict:
    root = pathlib.Path(root)
    status_path = root / 'blog_auto' / 'state' / 'status.json'
    
    if not status_path.exists():
        return {
            'channel': 'naver',
            'ok': False,
            'state': 'none',
            'last': {'at': '', 'url': '', 'error': ''},
            'items': [],
            'pending': 0,
            'error': ''
        }
    
    try:
        with status_path.open() as f:
            status_data = json.load(f)
    except Exception:
        return {
            'channel': 'naver',
            'ok': False,
            'state': 'none',
            'last': {'at': '', 'url': '', 'error': ''},
            'items': [],
            'pending': 0,
            'error': 'failed to read status.json'
        }
    
    now_date = now.strftime('%Y-%m-%d')
    
    if status_data.get('day') != now_date:
        return {
            'channel': 'naver',
            'ok': False,
            'state': 'none',
            'last': {'at': '', 'url': '', 'error': ''},
            'items': [],
            'pending': 0,
            'error': ''
        }
    
    items = []
    
    for slot, info in status_data.get('slots', {}).items():
        if slot.startswith('naver_') or slot.startswith('magazine_'):
            items.append({
                'slot': slot,
                'state': info.get('state', ''),
                'url': info.get('url', ''),
                'error': info.get('error', ''),
                'title': info.get('title', '')
            })
    
    ok = all(item['state'] == 'published' for item in items) if items else False
    last = {}
    
    if items:
        last_item = items[-1]
        last = {
            'at': '',
            'url': last_item['url'],
            'error': last_item['error']
        }
    
    draft_path = root / 'blog_drafts'
    pending = 0
    
    if draft_path.exists():
        for file in draft_path.iterdir():
            if file.is_file() and not file.name.startswith('.') and not file.name.startswith('done') and not file.name.startswith('failed'):
                pending += 1
    
    return {
        'channel': 'naver',
        'ok': ok,
        'state': 'published' if ok else ('failed' if items else 'none'),
        'last': last,
        'items': items,
        'pending': pending,
        'error': ''
    }


def channel_status(channel: str, *, root=None, now=None) -> dict:
    if root is None:
        from studio.core.paths import ROOT
        root = ROOT
    
    if now is None:
        now = datetime.datetime.now()
    
    try:
        if channel == 'youtube':
            return youtube_status(root=root, now=now)
        elif channel == 'naver':
            return naver_status(root=root, now=now)
        elif channel == 'blogger':
            from studio.publish_channels_blog import blogger_status
            return blogger_status(root=root, now=now)
        elif channel == 'littly':
            from studio.publish_channels_blog import littly_status
            return littly_status(root=root, now=now)
        else:
            return {
                'channel': channel,
                'ok': False,
                'state': 'error',
                'last': {'at': '', 'url': '', 'error': ''},
                'items': [],
                'pending': 0,
                'error': f'unknown channel: {channel}'
            }
    except Exception as e:
        return {
            'channel': channel,
            'ok': False,
            'state': 'error',
            'last': {'at': '', 'url': '', 'error': ''},
            'items': [],
            'pending': 0,
            'error': str(e)
        }