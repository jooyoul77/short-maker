"""GitHub 단일 큐 저장소 (#190). 폴더가 진실, queue/state.json 은 메타.

queue/orders(pending·failed·archived) -> processing -> done | dead_letter
CLI: python -m studio.queue.store --summary | --doctor
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from studio import alerts, gitlock
from . import heartbeat as hbm
from .model import (ARCHIVED, DEAD, DONE, FAILED, LOCAL_DIR, MAX_ATTEMPTS, MAX_LEASE_RECOVERIES, PENDING, PROCESSING,
                    RETRY_DELAYS, ROOT, SCHEMA, fmt, idempotency_key, kind_of, lease, lease_expired, normalize, parse,
                    read_json, write_json)

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GIT_LOCK = threading.Lock()
SKIP = {".gitkeep", "readme.md"}
DIRS = {PENDING: "orders", FAILED: "orders", ARCHIVED: "orders", PROCESSING: "processing", DONE: "done", DEAD: "dead_letter"}
SECRET_RE = re.compile(r"(sk-ant-[\w-]+|\b\d{8,10}:[\w-]{30,}|AIza[\w-]{30,}|gh[pousr]_\w{20,})")


def mask(text: str) -> str:
    return SECRET_RE.sub("***", text or "")


class GitQueueStore:
    def __init__(self, root: Path = ROOT, git=None, clock=datetime.now, alive=hbm.pid_alive,
                 local_dir: Path | None = None, log=None, branch: str = "main"):
        """git: None=실제 git, False=끔, 함수(args)->(rc, 출력)=주입(테스트)."""
        self.root = Path(root)
        self.q = self.root / "queue"
        self.state_path = self.q / "state.json"
        self.git = self._git_run if git is None else git
        self.clock, self.alive, self.branch = clock, alive, branch
        self.local = Path(local_dir) if local_dir else LOCAL_DIR
        self.log = log or (lambda m: print(m, flush=True))
        self.lock = threading.RLock()
        self.git_error: str | None = None
        self._noted: set = set()

    # ------------------------------------------------------------- git
    def _git_run(self, args: list[str]) -> tuple[int, str]:
        try:
            r = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, timeout=90, creationflags=NOWIN,
                               env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        except (OSError, subprocess.TimeoutExpired) as e:
            return 1, f"{type(e).__name__}: {e}"
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    def _on_branch(self) -> bool:
        rc, out = self.git(["rev-parse", "--abbrev-ref", "HEAD"])
        ok = rc == 0 and out.strip().splitlines()[-1:] == [self.branch]
        if not ok:
            self.git_error = f"현재 브랜치가 {self.branch} 가 아님 - git 동기화 건너뜀"
            self.log(f"[queue] {self.git_error}")
        return ok

    def _rebase(self) -> bool:
        rc, out = self.git(["pull", "--rebase", "--autostash", "origin", self.branch])
        if rc != 0:
            self.git(["rebase", "--abort"])
            self.git_error = f"pull --rebase 실패: {out.strip()[-200:]}"
            self.log(f"[queue] {self.git_error}")
        return rc == 0

    def pull(self, busy: bool = False) -> None:
        """busy(작업 중)면 작업트리를 건드리지 않는 --ff-only 만 한다."""
        if not self.git:
            return
        with GIT_LOCK, gitlock.push_lock(self.root):
            if not self._on_branch():
                return
            rc, out = self.git(["pull", "--ff-only", "origin", self.branch])
            if rc != 0 and not busy:
                self._rebase()
            elif rc != 0:
                self.log(f"[queue] pull --ff-only 실패(작업 중이라 다음에): {out.strip()[-160:]}")

    def sync(self, message: str) -> bool:
        """queue/ 만 커밋하고 push. 실패해도 로컬 상태·커밋은 남기고 계속."""
        if not self.git:
            return True
        with GIT_LOCK, gitlock.push_lock(self.root):
            if not self._on_branch():
                return False
            self.git(["add", "-A", "--", "queue"])
            if self.git(["diff", "--cached", "--quiet", "--", "queue"])[0] != 0:
                rc, out = self.git(["commit", "-m", message, "--", "queue"])
                if rc != 0:
                    self.git_error = f"commit 실패: {out.strip()[-200:]}"
                    self.log(f"[queue] {self.git_error}")
                    return False
            for attempt in range(4):
                rc, out = self.git(["push", "origin", self.branch])
                if rc == 0:
                    self.git_error = None
                    return True
                if attempt == 3 or not self._rebase():
                    break
            self.git_error = f"push 실패(로컬 커밋만 남김): {out.strip()[-200:]}"
            self.log(f"[queue] {self.git_error}")
            return False

    # ------------------------------------------------------------- 상태
    def load(self) -> dict:
        if not self.state_path.exists():
            return self._seed()
        st = read_json(self.state_path)
        if not isinstance(st, dict) or st.get("schema") != SCHEMA:
            # 깨진 파일을 새로 시드하면 대기 작업이 전부 archived 가 되므로 멈춘다
            raise RuntimeError(f"queue/state.json 을 읽을 수 없습니다 (직접 확인 필요): {self.state_path}")
        st.setdefault("items", {})
        st.setdefault("counters", {"consecutive_failures": 0, "last_success_at": None})
        st.setdefault("archive", [])
        return st

    def save(self, st: dict) -> None:
        if not write_json(self.state_path, st):
            raise OSError(f"state.json 저장 실패: {self.state_path}")

    def payloads(self, folder: str) -> list[Path]:
        d = self.q / folder
        if not d.is_dir():
            return []
        return [f for f in sorted(d.iterdir()) if f.is_file() and f.name.lower() not in SKIP
                and f.suffix.lower() in (".txt", ".json") and not f.name.endswith((".result.json", ".error.json"))]

    def _new_item(self, name: str, kind: str, state: str, source: str) -> dict:
        t = fmt(self.clock())
        return {"name": name, "kind": kind, "state": state, "attempts": 0, "lease_recoveries": 0, "lease": None,
                "created_at": t, "updated_at": t, "pending_since": t, "next_retry_at": None, "last_error": None,
                "result": None, "source": source, "archived_at": t if state == ARCHIVED else None}

    def _seed(self) -> dict:
        """컷오버: 이미 queue/orders 에 있던 것은 전부 archived (재실행 금지)."""
        st = {"schema": SCHEMA, "cutover_at": fmt(self.clock()), "items": {},
              "counters": {"consecutive_failures": 0, "last_success_at": None}, "archive": []}
        for f in self.payloads("orders"):
            kind = kind_of(f.name)
            st["items"][idempotency_key(kind, f.read_bytes())] = self._new_item(f.name, kind, ARCHIVED, "github")
            st["archive"].append(f.name)
        for n in ("orders", "processing", "done", "dead_letter"):
            (self.q / n).mkdir(parents=True, exist_ok=True)
            if not any((self.q / n).iterdir()):
                (self.q / n / ".gitkeep").write_text("", encoding="utf-8")
        self.save(st)
        self.log(f"[queue] 컷오버 시드: 기존 {len(st['archive'])}개 archived")
        return st

    def _find(self, key: str, kind: str, folder: str, idx: dict | None = None) -> Path | None:
        if idx is not None:     # reconcile 1회 동안 폴더당 1번만 읽고 해시(항목×파일 O(N²) 방지)
            if folder not in idx:
                m: dict = {}
                for f in self.payloads(folder):
                    k = kind_of(f.name)
                    m.setdefault((k, idempotency_key(k, f.read_bytes())), f)
                idx[folder] = m
            return idx[folder].get((kind, key))
        for f in self.payloads(folder):
            if kind_of(f.name) == kind and idempotency_key(kind, f.read_bytes()) == key:
                return f
        return None

    def path_of(self, key: str, item: dict) -> Path | None:
        return self._find(key, item["kind"], DIRS[item["state"]])

    def reconcile(self, st: dict) -> None:
        """폴더가 진실: state.json 과 파일 위치가 어긋나면 state 를 고친다."""
        idx: dict = {}
        for key, it in st["items"].items():
            if it["state"] == ARCHIVED or self._find(key, it["kind"], DIRS[it["state"]], idx):
                continue
            old = it["state"]
            for new, folder in ((DONE, "done"), (DEAD, "dead_letter"), (PROCESSING, "processing"), (PENDING, "orders")):
                f = self._find(key, it["kind"], folder, idx)
                if f:
                    if new == PENDING:
                        if old in (DONE, DEAD):
                            it["attempts"] = 0       # 사람이 orders 로 되돌림 = 수동 재시도
                        it["pending_since"] = fmt(self.clock())
                    it.update(state=new, name=f.name, lease=None, updated_at=fmt(self.clock()))
                    break
            else:
                if old in (DONE, DEAD):
                    continue
                it.update(state=ARCHIVED, lease=None, last_error="payload 파일 없음", archived_at=fmt(self.clock()))
            self.log(f"[queue] 보정(폴더 우선): {it['name']} {old} -> {it['state']}")
        self._note_orphans(st)

    def _note_orphans(self, st: dict) -> None:
        """processing 폴더에 있으나 상태 파일에 없는 파일(워커가 세지 않는 고아)을 로그로만 알린다. 파일은 건드리지 않는다."""
        for f in self.payloads("processing"):
            kind = kind_of(f.name)
            key = idempotency_key(kind, f.read_bytes())
            if key not in st["items"] and ("orphan", f.name) not in self._noted:
                self._noted.add(("orphan", f.name))
                self.log(f"[queue] 고아 파일(상태에 없음) processing/{f.name}")

    def register(self, st: dict) -> None:
        # 예전 GitHub 이중화가 이미 실행한 파일(sig = name:sha1[:16])은 다시 돌리지 않는다
        old = set(read_json(self.local / "gitq_seen.json", []) or [])
        for f in self.payloads("orders"):
            data, kind = f.read_bytes(), kind_of(f.name)
            key = idempotency_key(kind, data)
            it = st["items"].get(key)
            if it:
                if it["name"] != f.name and (key, f.name) not in self._noted:
                    self._noted.add((key, f.name))
                    self.log(f"[queue] duplicate {key} {f.name}")
                continue
            ran = any(f"{f.name}:{hashlib.sha1(d).hexdigest()[:16]}" in old for d in (data, normalize(data)))
            st["items"][key] = self._new_item(f.name, kind, ARCHIVED if ran else PENDING, "github")
            if ran:
                st["archive"].append(f.name)
            self.log(f"[queue] 등록 {st['items'][key]['state']} {key} {f.name}")

    def ready(self, st: dict) -> list[dict]:
        now = self.clock()
        out = [dict(it, key=k) for k, it in st["items"].items()
               if it["state"] in (PENDING, FAILED) and (parse(it.get("next_retry_at")) or now) <= now]
        return sorted(out, key=lambda x: (x["created_at"], x["name"]))

    def poll(self, busy: bool = False) -> list[dict]:
        """pull -> 보정 -> 새 파일 등록 -> 실행 가능한 항목 목록."""
        with self.lock:
            t0 = time.monotonic()
            tm: dict = {}

            def lap(name: str) -> None:
                nonlocal t0
                t1 = time.monotonic()
                tm[name], t0 = round(t1 - t0, 2), t1
            self.pull(busy)
            lap("pull")
            existed = self.state_path.exists()
            st = self.load()
            before = json.dumps(st, sort_keys=True)
            lap("load")
            self.reconcile(st)
            lap("reconcile")
            self.register(st)
            lap("register")
            if json.dumps(st, sort_keys=True) != before or not existed:
                self.save(st)
                self.sync("[queue] poll 등록·보정")
            lap("save_sync")
            if sum(tm.values()) >= 5:       # 느릴 때만 단계별 로그
                self.log(f"[queue] poll 느림 {tm}")
            return self.ready(st)

    def _move(self, src: Path, folder: str, key: str) -> Path:
        d = self.q / folder
        d.mkdir(parents=True, exist_ok=True)
        dst = d / src.name
        if dst.exists():
            dst = d / f"{src.stem}__{key[3:11]}{src.suffix}"
        os.rename(src, dst)           # 원본이 이미 없으면 예외 = 다른 쪽이 먼저 가져감
        return dst

    def _commit(self, st: dict, key: str) -> None:
        it = st["items"][key]
        it["updated_at"] = fmt(self.clock())
        self.save(st)
        self.sync(alerts.take_tag(self.root) + f"[queue] {it['state']} {key} {it['name']}")

    def claim(self, key: str, owner: str, pid: int) -> dict | None:
        with self.lock:
            st = self.load()
            it = st["items"].get(key)
            if not it or it["state"] not in (PENDING, FAILED):
                return None
            src = self.path_of(key, it)
            if not src:
                return None
            try:
                dst = self._move(src, "processing", key)
                data = dst.read_bytes()
            except OSError:
                return None
            it.update(state=PROCESSING, name=dst.name, lease=lease(owner, pid, self.clock()), next_retry_at=None)
            self._commit(st, key)
            return dict(it, key=key, data=data)

    def renew(self, key: str, owner: str) -> bool:
        """lease 연장. 커밋은 다음 전이 때 함께 한다."""
        with self.lock:
            st = self.load()
            it = st["items"].get(key)
            if not it or it["state"] != PROCESSING or (it.get("lease") or {}).get("owner") != owner:
                return False
            it["lease"] = lease(owner, it["lease"]["pid"], self.clock(), it["lease"]["acquired_at"])
            self.save(st)
            return True

    def complete(self, key: str, result: dict) -> bool:
        with self.lock:
            st = self.load()
            it = st["items"].get(key)
            src = it and self.path_of(key, it)
            if not src or it["state"] in (DONE, DEAD, ARCHIVED):
                return False
            dst = self._move(src, "done", key)
            res = dict(result, finished_at=fmt(self.clock()))
            write_json(dst.with_name(dst.name + ".result.json"), res)
            it.update(state=DONE, name=dst.name, lease=None, last_error=None, result=res)
            st["counters"] = {"consecutive_failures": 0, "last_success_at": res["finished_at"]}
            self._commit(st, key)
            return True

    def _dead_letter(self, st: dict, key: str, src: Path, error: str, log_tail: str) -> None:
        it = st["items"][key]
        dst = self._move(src, "dead_letter", key)
        write_json(dst.with_name(dst.name + ".error.json"),
                   {"key": key, "name": dst.name, "attempts": it["attempts"], "last_error": mask(error),
                    "log_tail": mask("\n".join(log_tail.splitlines()[-120:])), "at": fmt(self.clock())})
        it.update(state=DEAD, name=dst.name, lease=None, next_retry_at=None, last_error=mask(error)[:500])
        st["counters"]["consecutive_failures"] = st["counters"].get("consecutive_failures", 0) + 1
        alerts.record("dead_letter", dst.name, mask(error)[:160], f"queue/dead_letter/{dst.name}.error.json", source="worker", root=self.root, now=self.clock().astimezone())

    def fail(self, key: str, error: str, log_tail: str = "") -> str | None:
        """-> 'failed'(재시도 대기) | 'dead_letter' | None."""
        with self.lock:
            st = self.load()
            it = st["items"].get(key)
            src = it and self.path_of(key, it)
            if not src or it["state"] in (DONE, DEAD, ARCHIVED):
                return None
            it["attempts"] += 1
            if it["attempts"] >= MAX_ATTEMPTS:
                self._dead_letter(st, key, src, error, log_tail)
            else:
                if it["state"] == PROCESSING:
                    src = self._move(src, "orders", key)
                now = self.clock()
                delay = RETRY_DELAYS[min(it["attempts"], len(RETRY_DELAYS)) - 1]
                it.update(state=FAILED, name=src.name, lease=None, last_error=mask(error)[:500], pending_since=fmt(now),
                          next_retry_at=fmt(now + timedelta(seconds=delay)))
            self._commit(st, key)
            return it["state"]

    def release(self, key: str, reason: str = "", delay: int = 600) -> bool:
        """실행하지 못함(로그인 필요 등): 시도 횟수 없이 pending 으로."""
        with self.lock:
            st = self.load()
            it = st["items"].get(key)
            src = it and self.path_of(key, it)
            if not src or it["state"] != PROCESSING:
                return False
            dst = self._move(src, "orders", key)
            it.update(state=PENDING, name=dst.name, lease=None, last_error=reason[:500],
                      next_retry_at=fmt(self.clock() + timedelta(seconds=delay)))
            self._commit(st, key)
            return True

    def _owner_dead(self, ls: dict | None, hb: dict | None) -> bool:
        if not ls:
            return True
        age = hbm.beat_age(hb, self.clock())
        if hb and hb.get("worker_id") != ls.get("owner") and (age is None or age > hbm.STALE_SEC):
            return True
        return not self.alive(ls.get("pid"))

    def recover(self, owner: str | None = None) -> list[str]:
        """lease 만료 + 소유자 사망 증거가 있을 때만 pending 으로. owner(자기 자신)의 것은 건드리지 않는다."""
        with self.lock:
            st = self.load()
            hb = hbm.read_heartbeat(self.local / hbm.NAME)
            out = []
            for key, it in list(st["items"].items()):
                ls = it.get("lease")
                if it["state"] != PROCESSING or not lease_expired(ls, self.clock()):
                    continue
                if (owner and (ls or {}).get("owner") == owner) or not self._owner_dead(ls, hb):
                    continue
                src = self.path_of(key, it)
                if not src:
                    continue
                it["lease_recoveries"] += 1
                if it["lease_recoveries"] > MAX_LEASE_RECOVERIES:
                    self._dead_letter(st, key, src, f"lease 복구 {MAX_LEASE_RECOVERIES}회 초과 (워커가 반복해서 죽음)", "")
                else:
                    dst = self._move(src, "orders", key)
                    it.update(state=PENDING, name=dst.name, lease=None, pending_since=fmt(self.clock()))
                self.log(f"[queue] lease 만료 복구: {it['name']} -> {it['state']}")
                self._commit(st, key)
                out.append(key)
            return out

    def import_drive(self, drive_q: Path, stable: dict | None = None) -> list[str]:
        """드라이브 orders/*.json, 루트 claude_task_*.txt·direct_run_*.json 을 읽기 전용으로 가져온다.
        stable(dict)을 주면 크기·mtime 이 두 번 연속 같은 파일만(동기화 중인 반쪽 파일 방지)."""
        drive_q = Path(drive_q)
        rec_path = self.local / "legacy_import.json"
        with self.lock:
            st = self.load()
            cutover = parse(st.get("cutover_at"))
            rec = read_json(rec_path, {}) or {}
            files = (sorted((drive_q / "orders").glob("*.json")) + sorted(drive_q.glob("claude_task_*.txt"))
                     + sorted(drive_q.glob("direct_run_*.json")))
            added, changed = [], False
            for f in files:
                try:
                    s = f.stat()
                    sig = f"{s.st_size}:{s.st_mtime_ns}"
                    if (rec.get(str(f)) or {}).get("sig") == sig:
                        continue
                    if cutover and datetime.fromtimestamp(s.st_mtime) < cutover:
                        rec[str(f)] = {"name": f.name, "sig": sig, "imported": False, "why": "컷오버 이전"}
                        changed = True
                        continue
                    if stable is not None and stable.get(str(f)) != sig:
                        stable[str(f)] = sig
                        continue
                    data = f.read_bytes()
                    if not data.strip():
                        continue
                    kind = kind_of(f.name)
                    if kind != "task":
                        json.loads(data.decode("utf-8-sig"))
                except (OSError, ValueError):
                    continue
                key = idempotency_key(kind, data)
                rec[str(f)] = {"name": f.name, "sig": sig, "imported": True, "key": key}
                changed = True
                if key in st["items"]:
                    self.log(f"[queue] duplicate {key} {f.name}")
                    continue
                dst = self.q / "orders" / f.name
                if dst.exists():
                    dst = dst.with_name(f"{f.stem}__{key[3:11]}{f.suffix}")
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(normalize(data))
                st["items"][key] = self._new_item(dst.name, kind, PENDING, "drive-import")
                added.append(dst.name)
            if added:
                self.save(st)
                self.sync(f"[queue] pending drive-import {', '.join(added)}")
                self.log(f"[queue] 드라이브에서 가져옴: {', '.join(added)}")
            if changed:
                write_json(rec_path, rec)
            return added

    def summary(self) -> dict:
        """읽기 전용 (state.json 이 없으면 0)."""
        st = read_json(self.state_path, {}) or {}
        now = self.clock()
        items = st.get("items", {})
        n = {s: sum(1 for i in items.values() if i["state"] == s)
             for s in (PENDING, PROCESSING, FAILED, DONE, DEAD, ARCHIVED)}
        waits = [parse(i.get("pending_since") or i.get("created_at")) for i in items.values()
                 if i["state"] in (PENDING, FAILED)]
        return {"pending": n[PENDING], "processing": n[PROCESSING], "failed": n[FAILED], "done": n[DONE],
                "done_today": sum(1 for i in items.values() if i["state"] == DONE and i["updated_at"][:10] == fmt(now)[:10]),
                "dead_letter": n[DEAD], "archived": n[ARCHIVED],
                "dead_keys": sorted(k for k, i in items.items() if i["state"] == DEAD),
                "dead_names": {k: i.get("name") or k for k, i in items.items() if i["state"] == DEAD},
                "oldest_pending_min": int(max(((now - t).total_seconds() / 60 for t in waits if t), default=0)),
                "consecutive_failures": st.get("counters", {}).get("consecutive_failures", 0),
                "last_success_at": st.get("counters", {}).get("last_success_at"), "git_error": self.git_error}


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.queue.store")
    ap.add_argument("--summary", action="store_true", help="상태별 개수 (읽기 전용)")
    ap.add_argument("--doctor", action="store_true", help="폴더-상태 보정(없으면 시드) 후 목록 출력 (커밋·push 안 함)")
    a = ap.parse_args(argv)
    s = GitQueueStore(git=False)
    if a.doctor:
        st = s.load()
        s.reconcile(st)
        s.save(st)
        for k, i in st["items"].items():
            print(f"{i['state']:<12}{k}  {i['name']}")
    d = s.summary()
    print(f"pending={d['pending']} processing={d['processing']} failed={d['failed']} done={d['done']} "
          f"dead_letter={d['dead_letter']} archived={d['archived']} oldest_pending_min={d['oldest_pending_min']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
