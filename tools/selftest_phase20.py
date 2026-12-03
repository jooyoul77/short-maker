"""Phase 20 단위 테스트: ab_i2v 계획·지표·판정·시트·드라이브 내보내기 (GPU/ComfyUI 불필요)."""
import importlib.util, json, shutil, sys, tempfile
from pathlib import Path
import numpy as np, cv2

spec = importlib.util.spec_from_file_location("ab_i2v", Path(__file__).with_name("ab_i2v.py"))
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
ok = True
def check(name, cond):
    global ok
    print(("OK  " if cond else "FAIL"), name); ok = ok and bool(cond)

def make_video(path, speed, n=25):
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 24, (144, 256))
    for i in range(n):
        f = np.full((256, 144, 3), 200, np.uint8)
        x = int(20 + speed * i)
        cv2.rectangle(f, (x, 80), (x + 40, 180), (30, 90, 200), -1)
        cv2.putText(f, "t", (x + 5, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        vw.write(f)
    vw.release()

d = {"cfg": 3.0, "max_shift": 2.05, "steps": 30}
# 계획
r = ab.plan_runs("cfg", [3.0, 5.0], 3.0, d)
check("cfg 계획: 3개, 값/태그", len(r) == 3 and r[0]["cfg"] == 3.0 and r[1]["extra"] == ["--cfg", "5.0"] and r[2]["extra"] == ["--max-shift", "3.0"])
check("cfg 계획: 기준 실행도 --cfg 값을 명시(조건 고정)", r[0]["extra"] == ["--cfg", "3.0"])
r = ab.plan_runs("shift", [2.05, 3.0], None, d)
check("shift 계획", [x["extra"] for x in r] == [["--max-shift", "2.05"], ["--max-shift", "3.0"]])
r = ab.plan_runs("strength", [1.0, 0.88], None, d)
check("strength 계획(기존 동작)", [x["strength"] for x in r] == [1.0, 0.88] and all(not x["extra"] for x in r))
r = ab.plan_runs("compress", [0, 10, 15, 20], None, d, True, [])
check("compress 계획: 기준=전처리 off, 값별 --img-compression", [x["extra"][:2] for x in r[:4]] == [["--img-compression", "0"], ["--img-compression", "10"], ["--img-compression", "15"], ["--img-compression", "20"]])
check("neg 후보: 압축 off + --neg-remove", r[4]["extra"] == ["--img-compression", "0", "--neg-remove", ab.NEG_REMOVE])
r = ab.plan_runs("cfg", [3.0], None, d, False, ["--img-compression", "15"])
check("운영 기본값(base_extra)이 모든 실행에 깔림", r[0]["extra"][:2] == ["--img-compression", "15"])
r = ab.plan_runs("image", [], None, d, False, [], [{"label": "hand", "path": "x/hand.png"}], "assets/k/s03.png")
check("image 계획: 기준(킷 이미지)이 맨 앞, 실행별 image", [x["image"] for x in r] == ["assets/k/s03.png", "x/hand.png"] and r[1]["label"] == "image=hand")
check("prompt 계획", [x["prompt_kind"] for x in ab.plan_runs("prompt", [], None, d)] == ["short", "long"])

tmp = Path(tempfile.mkdtemp())
run = tmp / "run"; run.mkdir()
for tag, sp in (("A_cfg3", 1.5), ("B_cfg5", 1.65), ("C_shift3", 4.5)):
    make_video(run / f"{tag}.mp4", sp)
m = {t: ab.video_metrics(run / f"{t}.mp4") for t in ("A_cfg3", "B_cfg5", "C_shift3")}
check("지표 4종 존재", all({"mean_frame_diff", "first_last_diff", "flow_px", "ssim_first_last"} <= set(v) for v in m.values()))
check("빠른 영상이 프레임 간 변화량 더 큼", m["C_shift3"]["mean_frame_diff"] > m["A_cfg3"]["mean_frame_diff"])
m = {"A_cfg3": dict(m["A_cfg3"], flow_px=0.114, mean_frame_diff=0.78), "B_cfg5": dict(m["B_cfg5"], flow_px=0.112, mean_frame_diff=0.785),
     "C_shift3": dict(m["C_shift3"], flow_px=0.464, mean_frame_diff=1.96)}   # 판정 로직은 실제 측정값으로 검증
runs = [{"tag": t, "label": t, "ok": True, "metrics": m[t], "seconds": 1.0, "cfg": 3.0, "shift": 2.05} for t in m]
j = ab.judge_numeric(runs)
check("판정: 1.5배 이상만 후보", j["recommended"] == "C_shift3" and not j["numeric"][0]["numeric_pass"])
runs2 = [dict(runs[0]), dict(runs[1], metrics=dict(m["B_cfg5"], flow_px=m["A_cfg3"]["flow_px"] * 1.2))]
jj = ab.judge_numeric([runs[0], dict(runs[1], tag="X", metrics=dict(m["B_cfg5"], flow_px=0.2, mean_frame_diff=1.0)), dict(runs[2], tag="Y", metrics=dict(m["C_shift3"], flow_px=0.4, mean_frame_diff=1.5))])
check("판정: 통과 후보 중 최대 광류 추천", jj["recommended"] == "Y" and "X" in jj["verdict"])
check("판정: 미달이면 기본값 유지", ab.judge_numeric(runs2)["verdict"].startswith("기본값 유지"))
check("판정: 전부 실패", ab.judge_numeric([{"tag": "x", "ok": False}])["recommended"] is None)

def mkdata():
    return {"generated_at": "2026-12-03 12:00:00", "run_id": "20261203_1200", "mode": "cfg", "tag": "ab_cfg", "kit": "k", "scene": "s03",
            "seed": 1, "width": 144, "height": 256, "frames": 25, "default_cfg": 3.0, "defaults": dict(d, strength=1.0, shift_nodes=["LTXVScheduler(...)"]),
            "runs": runs + [{"tag": "D_bad", "label": "bad", "ok": False, "error": "OOM", "seconds": 2.0, "cfg": 7.0, "shift": 2.05}],
            "failed": [{"tag": "D_bad", "error": "OOM"}], "conditions": {"image": "a.png", "prompt_mode": "short"},
            "git_commit": "abc1234", "verdict": j["verdict"], "recommended": j["recommended"], "numeric": j["numeric"],
            "next_candidates": ["x", "y"]}
# 드라이브 내보내기 (임시 폴더를 '드라이브'로)
drv_root = tmp / "G" / "shorts-queue"; (drv_root).mkdir(parents=True)
drive_dir = str(drv_root / "rendered" / "ab_reports")
info = ab.export_reports(mkdata(), run, drive_dir)
dd = Path(drive_dir)
need = ["ab_report_latest.md", "ab_report_latest.json", "ab_report_20261203_1200.md", "ab_report_20261203_1200.json",
        "ab_cfg_compare_sheet.png", "ab_cfg_A_cfg3_sheet.png", "ab_cfg_A_cfg3.mp4"]
check("드라이브에 산출물 복사", all((dd / n).exists() for n in need) and not info["errors"])
check("복사 크기 일치", all((dd / n).stat().st_size == (run / n).stat().st_size for n in need))
md = (dd / "ab_report_latest.md").read_text(encoding="utf-8")
check("md 5줄 요약+표+실패+다음 후보", all(s in md for s in ("① ", "⑤ ", "| 실행 |", "## 실패", "## 다음 후보", "D_bad")))
js = json.loads((dd / "ab_report_latest.json").read_text(encoding="utf-8"))
check("json 키", {"generated_at", "kit", "scene", "seed", "default_cfg", "runs", "verdict", "recommended", "git_commit", "drive_path"} <= set(js))
img = cv2.imdecode(np.frombuffer((dd / "ab_cfg_compare_sheet.png").read_bytes(), np.uint8), 1)
check("비교 시트: 3열(시작/중간/끝) 3행", img is not None and img.shape[0] == 3 * 384)
# 이전 리포트 보존: 두 번째 실행(다른 run_id)
d2 = mkdata(); d2["run_id"] = "20261203_1300"
ab.export_reports(d2, run, drive_dir)
check("이전 리포트 아카이브 보존 + latest 갱신", (dd / "ab_report_20261203_1200.md").exists() and (dd / "ab_report_20261203_1300.md").exists())
# 드라이브 미연결
info2 = ab.export_reports(mkdata(), run, str(tmp / "NOPE" / "shorts-queue" / "rendered" / "ab_reports"))
check("드라이브 미연결: 예외 없이 보고, 임의 경로 미생성", info2["drive"] is None and info2["errors"] and not (tmp / "NOPE").exists())
# 내보내기 끄기
info3 = ab.export_reports(mkdata(), run, None)
check("--no-export-drive: 로컬만", info3["drive"] is None and (run / "ab_report_latest.md").exists())
# 리포트 실패가 예외를 올리지 않음
bad = mkdata(); bad["runs"] = None
try:
    ab.export_reports(bad, run, None); check("리포트 저장 실패해도 예외 없음", True)
except Exception as e:
    check(f"리포트 저장 실패해도 예외 없음 ({e})", False)
# argparse 호환
import argparse
ns = None
try:
    ab.main(["--mode", "cfg", "--values", "3.0,5.0", "--help"])
except SystemExit:
    pass
shutil.rmtree(tmp, ignore_errors=True)
print("PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
