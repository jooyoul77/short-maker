import subprocess, sys, json
from pathlib import Path
R = Path(__file__).resolve().parents[1]

def test_flyers_selftest():
    assert subprocess.run([sys.executable, str(R/"tools/longform_to_flyers.py"), "--selftest"]).returncode == 0

def test_flyers_dry_run(tmp_path):
    ch = tmp_path/"c.json"
    ch.write_text(json.dumps([{"start": i*100, "end": i*100+40, "title": f"제목{i}"} for i in range(6)]), encoding="utf-8")
    r = subprocess.run([sys.executable, str(R/"tools/longform_to_flyers.py"), "x.mp4", str(ch), "-o", str(tmp_path/"o"), "--dry-run"], capture_output=True)
    assert r.returncode == 0 and not (tmp_path/"o").exists()

def test_livingpick_selftest():
    assert subprocess.run([sys.executable, str(R/"scripts/livingpick_story_template.py"), "--selftest"]).returncode == 0
