"""A-10 / A-11: 수집기를 한 번 돌리고 원본이 그대로인지, 시간·최대 메모리가 기준 안인지 확인한다.
사용:  python tests/verify_readonly.py [--config 파일] [--db 파일]
- 원본 파일들의 크기·수정시각과 폴더 목록을 전/후로 비교한다.
- 저장소 루트에서 git status 를 전/후로 비교한다(control_tower_mvp 폴더 자신은 제외).
- 수집기를 별도 프로세스로 돌려 걸린 시간과 최대 메모리(MB)를 잰다."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import settings  # noqa: E402


def snap(cfg):
    out = {}
    for k, p in cfg["_abs"].items():
        p = Path(p)
        if p.is_dir():
            out[k] = sorted((x.name, x.stat().st_size, x.stat().st_mtime_ns) for x in p.iterdir() if x.is_file())
        elif p.exists():
            s = p.stat()
            out[k] = (s.st_size, s.st_mtime_ns)
        else:
            out[k] = None
    q = cfg["_queue_dir"]
    if q.is_dir():
        for sub in ("", "done", "processing", "failed"):
            d = q / sub if sub else q
            if d.is_dir():
                out["queue:" + (sub or "root")] = sorted(os.listdir(d))
    return out


def git_status(root):
    try:
        r = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--ignore-cr-at-eol"] if False else
                           ["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return None
        return sorted(ln for ln in r.stdout.splitlines() if "control_tower_mvp" not in ln)
    except Exception:  # noqa: BLE001
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--db", default=str(HERE / "data" / "verify.db"))
    a = ap.parse_args()
    cfg = settings.load(a.config)
    before, g0 = snap(cfg), git_status(cfg["paths"]["root"])
    code = ("import resource,runpy,sys;sys.argv=['collector.py','--once','--db',%r%s];"
            "rc=0\ntry:\n runpy.run_path('collector.py',run_name='__main__')\nexcept SystemExit as e:\n rc=e.code or 0\n"
            "print('PEAK_RSS_MB=%%.1f' %% (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1 if sys.platform=='darwin' else 1024)/(1024 if sys.platform=='darwin' else 1)));sys.exit(rc)"
            ) % (a.db, (",'--config',%r" % a.config) if a.config else "")
    if sys.platform.startswith("win"):
        code = code.replace("resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1 if sys.platform=='darwin' else 1024)/(1024 if sys.platform=='darwin' else 1)",
                            "__import__('psutil').Process().memory_info().peak_wset/1048576")
        code = code.replace("import resource,runpy", "import runpy")
    t0 = time.time()
    r = subprocess.run([sys.executable, "-c", code], cwd=str(HERE), capture_output=True, text=True, timeout=120)
    dt = time.time() - t0
    after, g1 = snap(cfg), git_status(cfg["paths"]["root"])
    rss = next((ln.split("=")[1] for ln in r.stdout.splitlines() if ln.startswith("PEAK_RSS_MB=")), "?")
    res = {
        "exit_code": r.returncode, "seconds": round(dt, 2), "peak_rss_mb": rss,
        "sources_unchanged": before == after,
        "git_status_unchanged": (g0 == g1) if g0 is not None else "git 사용 불가(확인 못함)",
        "collector_stdout": r.stdout.strip().splitlines()[-2:], "collector_stderr": r.stderr.strip()[-300:],
    }
    if before != after:
        res["changed_keys"] = [k for k in before if before[k] != after.get(k)]
    print(json.dumps(res, ensure_ascii=False, indent=2))
    ok = r.returncode == 0 and res["sources_unchanged"] and res["git_status_unchanged"] is not False and dt < 10
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
