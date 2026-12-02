"""Phase 16 자체 테스트: 카메라/화풍 태그, radar_targets, worker git 큐 이중화(dry-run·단위, 실제 주문 실행 없음)."""
import json, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
fails = []
def check(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: fails.append(m)

# 1) scenes
from studio.pipeline import scenes
tpl = json.loads((ROOT / "studio/templates/product_short.json").read_text(encoding="utf-8"))
CAMS = ["dolly in", "top-down view", "slow orbit", "tracking shot"]
STY = ["clean studio lighting", "warm 35mm film aesthetic"]
TAIL = "no text, no letters, no words, no signage"
used_cam, used_sty = set(), set()
for i, b in enumerate(tpl["beats"], 1):
    img, v = scenes.draft_prompts("쿠쿠 스피드팟", b["script"], i, b, "white electric pressure multi-cooker")
    cam, sty = scenes.camera_style(b["id"], i)
    check(cam in v and sty in v, f"{b['id']}: i2v 에 '{cam}' + '{sty}'")
    check(sty in img, f"{b['id']}: image 에 화풍 '{sty}'")
    check(img.endswith(TAIL) and v.endswith(TAIL), f"{b['id']}: no-text 꼬리 유지(맨 끝)")
    check(img.count("no letters") == 1 and v.count("no letters") == 1, f"{b['id']}: 꼬리 중복 없음")
    for bad in ("call to action", "tap the link", "link below"):
        check(bad not in img.lower() and bad not in v.lower(), f"{b['id']}: 금지어 '{bad}' 없음")
    used_cam.add(cam); used_sty.add(sty)
check(used_cam == set(CAMS), f"4가지 카메라 모두 사용: {sorted(used_cam)}")
check(used_sty == set(STY), "2가지 화풍 모두 사용")
check(scenes.camera_style("kit", 4)[0] == "top-down view", "kit 씬=top-down view")
for i in range(1, 6):
    img, v = scenes.draft_prompts("테스트", "허리가 아파요", i)
    cam, sty = scenes.camera_style(None, i)
    check(cam in v and sty in img and img.endswith(TAIL) and v.endswith(TAIL), f"템플릿 없음 씬{i}: {cam}/{sty}")

# 2) radar targets
cfg = json.loads((ROOT / "config/radar_targets.json").read_text(encoding="utf-8"))
kws = [k["keyword"] for k in cfg["keywords"]]
check("study lofi" not in kws and "lofi study" in kws and "study music" in kws, f"키워드 교체: {kws}")
check(len(kws) <= cfg["options"]["max_keywords"], f"키워드 {len(kws)}개 <= max_keywords")
check(len(kws) * 100 <= cfg["options"]["max_units_per_run"], "search.list 비용이 max_units_per_run 이내")

# 3) worker git queue (임시 저장소, 주문 실행 없음)
from studio import worker
tmp = Path(tempfile.mkdtemp())
def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)
git(tmp, "init", "--bare", "-b", "main", "remote.git")
git(tmp, "clone", "remote.git", "work"); w = tmp / "work"
git(w, "config", "user.email", "t@t"); git(w, "config", "user.name", "t")
(w / "queue/orders").mkdir(parents=True)
(w / "queue/orders/old_order.json").write_text('{"kit":"oldkit"}', encoding="utf-8")
(w / "queue/orders/README.md").write_text("x")
git(w, "add", "-A"); git(w, "commit", "-m", "init"); git(w, "push", "origin", "HEAD:main")
# 워커용 두 번째 클론
git(tmp, "clone", "remote.git", "wk"); wk = tmp / "wk"
files = worker.git_queue_fetch(repo=wk)
check([n for n, _ in files] == ["old_order.json"], "README.md 제외, json 만 수집")
seen = {worker._sig(n, d) for n, d in files}          # 기준선
check(worker.gitq_pick(files, seen, False) == [], "기준선 이후 기존 주문은 재실행 대상 아님")
# 새 주문/지시서/깨진 JSON push
(w / "queue/orders/new_order.json").write_text(json.dumps({"kit": "speedpot", "output_name": "sp3", "upscale": True}), encoding="utf-8")
(w / "queue/orders/broken.json").write_text("{not json", encoding="utf-8")
(w / "queue/orders/do_this.txt").write_text("hello task", encoding="utf-8")
(w / "queue/orders/bad_kit.json").write_text('{"kit":"BAD KIT!"}', encoding="utf-8")
git(w, "add", "-A"); git(w, "commit", "-m", "new"); git(w, "push", "origin", "HEAD:main")
files = worker.git_queue_fetch(repo=wk)
names = sorted(n for n, _ in files)
check(names == ["bad_kit.json", "broken.json", "do_this.txt", "new_order.json", "old_order.json"], f"새 파일 감지: {names}")
check((wk / "queue/orders/new_order.json").exists(), "git pull 로 작업트리 갱신")
p1 = [n for n, _, _ in worker.gitq_pick(files, seen, bridge=False)]
check(sorted(p1) == ["bad_kit.json", "new_order.json"], f"bridge 꺼짐: .txt/깨진JSON 제외 -> {p1}")
p2 = [n for n, _, _ in worker.gitq_pick(files, seen, bridge=True)]
check("do_this.txt" in p2, "bridge 켜짐: .txt 포함")
# dry-run: 실행/기록 없음
calls = []
worker.process = lambda *a, **k: calls.append(("process", a)) or True
worker.process_task = lambda *a, **k: calls.append(("task", a)) or True
seen2 = set(seen)
done = worker.run_git_queue(files, None, None, bridge=True, dry_run=True, seen=seen2, mirror=tmp / "mirror")
check(sorted(done) == ["do_this.txt", "new_order.json"], f"dry-run 대상: {done}")
check(calls == [] and seen2 == seen and not (tmp / "mirror").exists(), "dry-run: 실행·상태기록·폴더생성 없음")
# 실제 경로(process 는 mock): 미러 큐에 놓고 process 호출, 상태 기록
saved = []
done = worker.run_git_queue(files, None, None, bridge=True, mirror=tmp / "mirror", seen=seen2, state_save=lambda s: saved.append(len(s)))
kinds = sorted(c[0] for c in calls)
check(kinds == ["process", "task"], f"mock 실행 경로: {kinds}")
check((tmp / "mirror/orders/new_order.json").exists(), "미러 orders/ 에 주문 배치")
check(worker.gitq_pick(files, seen2, True) == [], "처리 후 같은 파일 재실행 안 됨")
# 내용이 바뀐 같은 이름 = 새 주문
check(worker._sig("a.json", b"1") != worker._sig("a.json", b"2"), "같은 이름·다른 내용 구분")
# 네트워크 실패 시 [] (죽지 않음)
git(wk, "remote", "set-url", "origin", str(tmp / "nope.git"))
check(worker.git_queue_fetch(repo=wk) == [], "원격 접근 실패 -> [] 반환")
# main --git-dry-run (인자 파싱) 도 실제 실행 없이 종료
print("\nALL PASS" if not fails else f"\nFAILED {len(fails)}: {fails[:5]}")
sys.exit(1 if fails else 0)
