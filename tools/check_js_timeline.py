"""web/timeline.js 의 시간 계산이 core/timeline.py 와 같은 값을 내는지 검사한다 (스펙 §10-2 주의).
사용: python tools/check_js_timeline.py [--kit mop]   (node 가 있어야 한다. 없으면 건너뜀)"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from studio.core import project as proj, timeline as T  # noqa: E402

JS = r"""
import { clipStarts, totalDuration, clipDuration, normalize } from '%s';
const p = JSON.parse(process.argv[2]);
normalize(p);
console.log(JSON.stringify({starts: clipStarts(p), total: totalDuration(p), durs: p.clips.map(clipDuration), meta: p.meta.duration, audio: p.audio.map(a => [a.in, a.out])}));
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", default="mop")
    kit = ap.parse_args().kit
    node = shutil.which("node")
    if not node:
        print("node 가 없어 JS 비교를 건너뜁니다 (브라우저 테스트로 대신 확인하세요).")
        return 0
    p = proj.load(kit)
    # 편집으로 생길 수 있는 값도 섞어서 비교한다
    p["clips"][0]["freeze_tail"] = 0.5
    p["clips"][0]["speed"] = 1.25
    py = json.loads(json.dumps(p))
    T.normalize(py)
    js_path = (ROOT / "studio" / "web" / "timeline.js").as_posix()
    tmp = ROOT / "studio" / "state" / "_cmp.mjs"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(JS % js_path.replace("\\", "/"), encoding="utf-8")
    out = subprocess.run([node, str(tmp), json.dumps(p)], capture_output=True, text=True, encoding="utf-8")
    tmp.unlink(missing_ok=True)
    if out.returncode != 0:
        print(out.stderr)
        return 1
    js = json.loads(out.stdout)
    ok = True
    for name, a, b in (("starts", T.clip_starts(py), js["starts"]), ("durs", [T.clip_duration(c) for c in py["clips"]], js["durs"]),
                       ("total", [T.total_duration(py)], [js["total"]]), ("meta.duration", [py["meta"]["duration"]], [js["meta"]]),
                       ("audio", [x for a_ in py["audio"] for x in (a_["in"], a_["out"])], [x for a_ in js["audio"] for x in a_])):
        same = len(a) == len(b) and all(abs(x - y) < 1e-9 for x, y in zip(a, b))
        ok &= same
        print(("OK  " if same else "NG  ") + name)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
