"""스케줄러용 무창 진입점: stdout/stderr 를 logs/daily_points.log 에 추가 기록 후 --live 실행."""
import sys, os, time
from pathlib import Path
root = Path(__file__).resolve().parents[1]
os.environ["PYTHONUTF8"] = "1"
(root / "logs").mkdir(exist_ok=True)
sys.stdout = sys.stderr = open(root / "logs" / "daily_points.log", "a", encoding="utf-8", buffering=1)
print(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} start ===")
sys.path.insert(0, str(root / "tools"))
import daily_points_runner
raise SystemExit(daily_points_runner.main(["--live"]))
