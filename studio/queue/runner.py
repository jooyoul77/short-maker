"""워커의 --git-store 루프 (#190): poll -> claim -> 기존 process()/process_task()/process_direct() -> complete/fail."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import notify
from .model import LOCAL_DIR, idempotency_key, kind_of
from .status import build_status
from .store import GitQueueStore

BEAT_SEC = 30
RENEW_SEC = 60
HUNG_SEC = 600          # 쉬는데 메인 루프가 이만큼 안 돌면 heartbeat 를 멈춘다(워치독이 다운으로 보게)


class Beater(threading.Thread):
    """30초마다 heartbeat, 60초마다 lease 연장. 작업 중이거나 메인 루프가 살아 있을 때만 찍는다."""

    def __init__(self, hb, busy, store=None, keys: set | None = None):
        super().__init__(daemon=True)
        self.hb, self.busy, self.store, self.keys = hb, busy, store, keys if keys is not None else set()
        self.ticked = time.monotonic()
        self.stop = threading.Event()

    def tick(self) -> None:
        self.ticked = time.monotonic()
        self.hb.beat()

    def run(self) -> None:
        renewed = time.monotonic()
        while not self.stop.wait(BEAT_SEC):
            try:
                if self.busy() or time.monotonic() - self.ticked < HUNG_SEC:
                    self.hb.beat()
                if self.store and time.monotonic() - renewed >= RENEW_SEC:
                    renewed = time.monotonic()
                    for k in list(self.keys):
                        self.store.renew(k, self.hb.worker_id)
            except Exception:
                pass


def new_files(d: Path, since: float) -> list[str]:
    try:
        return sorted(f.name for f in d.iterdir() if f.is_file() and f.stat().st_mtime >= since - 1)
    except OSError:
        return []


class StoreRunner:
    def __init__(self, worker, store: GitQueueStore, hb, drive_q: Path | None, fh, bridge: bool,
                 local_dir: Path | None = None):
        self.w, self.store, self.hb, self.fh, self.bridge = worker, store, hb, fh, bridge
        self.drive_q = drive_q
        self.local = Path(local_dir or LOCAL_DIR)
        self.keys: set = set()          # 지금 lease 를 쥔 항목
        self.heavy: set = set()
        self.code: set = set()
        self.stable: dict = {}
        self.pool = ThreadPoolExecutor(max_workers=8)
        self.beater = Beater(hb, lambda: bool(self.keys), store, self.keys) if hb else None

    def light(self, it: dict) -> bool:
        return it["kind"] == "task" and bool(self.w.LIGHT_TASK_RE.search(it["name"]))

    def lane(self, it: dict, data: bytes | None = None) -> str:
        if it["kind"] != "task":
            return "heavy"          # 주문·직행은 지금처럼 HEAVY_LOCK
        return self.w.lane_of(it["name"], data)

    def work_dir(self) -> Path:
        """드라이브가 있으면 거기(사진 상대경로·rendered·done 이 예전과 같게), 없으면 로컬 미러."""
        q = self.drive_q
        try:
            if q and (q / "orders").is_dir():
                self.w.ensure_dirs(q)
                return q
        except OSError:
            pass
        self.w.ensure_dirs_at(self.w.GITQ_DIR)
        return self.w.GITQ_DIR

    def execute(self, item: dict) -> None:
        key, name, kind = item["key"], item["name"], item["kind"]
        w = self.w
        t0 = time.time()
        try:
            qq = self.work_dir()
            stage = w.GITQ_DIR / "orders"
            stage.mkdir(parents=True, exist_ok=True)
            if kind == "task" and not name.startswith("claude_task_"):
                name = "claude_task_" + name
            f = stage / name
            f.write_bytes(item["data"])
            self.hb.start(kind, name)
            info: dict = {}
            if kind == "task":
                lane = w.lane_of(name, item.get("data"))
                extra = {"lane": lane} if lane == "code" else {}
                with w.lane_lock(lane):
                    if lane == "direct_script":       # #386: claude 없이 허용 스크립트 직행 실행
                        ok = w.process_direct_lane(qq, f, self.fh, result=info)
                    else:
                        ok = w.process_task(qq, f, self.fh, light=(lane == "light"), result=info, **extra)
                executed = bool(info.get("executed"))
            else:
                with w.HEAVY_LOCK:
                    ok = (w.process_direct if kind == "direct" else w.process)(qq, f, self.fh)
                executed = not f.exists()           # 파일을 가져가기 전에 실패하면 실행 안 한 것
            if ok:
                logs = sorted((qq / "done").glob(f"*_{f.stem}_result.log"))
                payload = {"rc": 0, "seconds": int(time.time() - t0),
                           "log": str(logs[-1] if logs else self.local / "worker.log"),
                           "outputs": new_files(qq / "rendered", t0)}
                if info.get("fallback"):
                    payload["fallback"] = info["fallback"]
                for k in ("claude_cost", "result", "ok", "script"):
                    if info.get(k) is not None:
                        payload[k] = info[k]
                self.store.complete(key, payload)
                self.hb.success()
            elif not executed:
                f.unlink(missing_ok=True)
                self.store.release(key, info.get("reason") or "실행 전 대기")
            else:
                self.failed(key, name, info.get("reason") or f"{kind} 실패 (워커 로그 참고)")
        except Exception as e:
            w.log(f"[queue] 실행 오류 {name}: {e}", self.fh)
            try:
                self.failed(key, name, f"{type(e).__name__}: {e}")
            except Exception as e2:
                w.log(f"[queue] 실패 기록 오류 {name}: {e2}", self.fh)
        finally:
            self.keys.discard(key)
            self.heavy.discard(key)
            self.code.discard(key)
            self.hb.finish()

    def failed(self, key: str, name: str, reason: str) -> None:
        state = self.store.fail(key, reason, self.w.read_tail(self.local / "worker.log", 120))
        if state == "dead_letter":
            notify.alert("dead_letter", "작업 3회 실패 — dead_letter 격리", [name, reason[:200]], self.local,
                         cause=name,
                         log=lambda m: self.w.log(m, self.fh))

    def step(self, once: bool = False) -> None:
        """한 바퀴: 복구 -> 가져오기 -> poll -> claim·실행."""
        self.beater.tick()
        _t = time.time()
        self.store.recover(self.hb.worker_id)
        if self.drive_q:
            try:
                self.store.import_drive(self.drive_q, None if once else self.stable)
            except OSError as e:
                self.w.log(f"[queue] 드라이브 접근 오류(GitHub 큐는 계속): {e}", self.fh)
        _t = self._slow("recover+import_drive", _t)
        logged_in = None
        _polled = self.store.poll(busy=bool(self.keys))
        _t = self._slow("poll(git pull·등록·push)", _t)
        for it in _polled:
            data = None
            if it["kind"] == "task":
                p = self.store.path_of(it["key"], it)
                try:
                    with open(p, "rb") as pf:
                        data = pf.read(4096) if p else None
                except (OSError, TypeError):
                    data = None
            lane = self.lane(it, data)
            heavy_lane = lane in ("heavy", "direct_script")
            if it["key"] in self.keys or (heavy_lane and self.heavy) or (lane == "code" and self.code):
                continue
            if it["kind"] == "task" and lane != "direct_script":
                if not self.bridge:
                    continue
                if logged_in is None:       # 로그인이 풀렸으면 claim 하지 않는다(커밋 반복 방지)
                    logged_in = self.w.claude_logged_in(self.fh)
                    if not logged_in:
                        self.w.log("[claude] 로그인 필요 - task 는 pending 유지", self.fh)
                if not logged_in:
                    continue
            got = self.store.claim(it["key"], self.hb.worker_id, self.hb.pid)
            if not got:
                continue
            self.keys.add(got["key"])
            if heavy_lane:
                self.heavy.add(got["key"])
            elif lane == "code":
                self.code.add(got["key"])
            if once:
                self.execute(got)
            else:
                self.pool.submit(self.execute, got)
        s = self.store.summary()
        self.hb.queue = {"pending": s["pending"] + s["failed"], "processing": s["processing"]}
        self.hb.consecutive_failures = s["consecutive_failures"]
        self.beater.tick()
        _t = time.time()
        build_status(s, self.local, mirror=self.drive_q / "rendered" if self.drive_q else None)
        self._slow("build_status(드라이브 미러)", _t)

    def _slow(self, what: str, t0: float, limit: float = 10.0) -> float:
        """한 바퀴 안에서 limit 초 넘게 걸린 구간을 로그에 남긴다(3분 공백 원인 추적용)."""
        now = time.time()
        if now - t0 > limit:
            self.w.log(f"[queue][느림] {what} {now - t0:.0f}s", self.fh)
        return now

    def dry_run(self) -> None:
        """읽기 전용: 아무것도 실행·기록·git 하지 않는다."""
        p = self.store.state_path
        if not p.exists():
            self.w.log("[queue][dry-run] state.json 없음: 현재 queue/orders 는 모두 archived 로 시드됩니다.", self.fh)
            return
        st = json.loads(p.read_text(encoding="utf-8"))
        ready = self.store.ready(st)
        for it in ready:
            self.w.log(f"[queue][dry-run] claim 예정: {it['name']} ({it['kind']}, {it['key']})", self.fh)
        for f in self.store.payloads("orders"):
            if idempotency_key(kind_of(f.name), f.read_bytes()) not in st["items"]:
                self.w.log(f"[queue][dry-run] 새 파일(pending 등록 예정): {f.name}", self.fh)
        for k, i in st["items"].items():
            if i["state"] == "archived":
                self.w.log(f"[queue][dry-run] archived(실행 안 함): {i['name']} {k}", self.fh)
        self.w.log(f"[queue][dry-run] pending {len(ready)}건 (아무것도 실행하지 않음)", self.fh)
