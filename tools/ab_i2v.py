"""I2V A/B 비교 도구 (Phase 20): 같은 이미지·같은 시드·같은 프레임 수로 한 가지 값만 바꿔 렌더하고 4개 지표로 비교한다.

모드(--mode):
  strength  LTXVImgToVideo strength 비교            (기본, --values 기본 1.0,0.88)
  cfg       샘플러 CFG 비교                          (--values 기본 3.0,5.0 ; 첫 값이 기준)
  shift     LTXVScheduler max_shift 비교             (--values 기본 2.05,3.0 ; 첫 값이 기준)
  compress  LTXVPreprocess img_compression 비교       (--values 기본 0,10,15,20 ; 0=전처리 없음=기준)
  image     입력 이미지 비교 (--images-json: [{"label","path"}…], 기준=킷 씬 이미지가 맨 앞)
  prompt    한 줄 vs 긴 I2V 프롬프트(Phase 19)        (--values 무시)
--neg-candidate 를 주면 네거티브 프롬프트에서 움직임 억제어(inconsistent motion, jittery)를 뺀 실행을 하나 더 붙인다.
cfg 모드에서 --shift-candidate X 를 주면 기준 CFG 로 max_shift=X 렌더를 3번째 실행으로 덧붙인다.

규칙:
  * project.json·kits/·input/·assets/ 는 수정하지 않는다. 산출물은 output/_ab/<mode>_<YYYYMMDD_HHMM>/ 아래에만.
  * 모든 실행에서 --use-ck-attention 은 끈다(SHORTS_CK_ATTENTION=0). SHORTS_I2V_LONG 은 환경값 그대로 모든 실행에 동일 적용.
  * 한 실행이 실패해도 다음 값을 계속하고, 실패는 리포트 failed 목록에 남긴다.
  * 실행이 끝나면 리포트·시트·json 을 드라이브(shorts-queue\\rendered\\ab_reports)로 내보낸다. 끄는 방법은 --no-export-drive 하나뿐.
    (리포트 저장 실패가 본 작업을 실패시키지 않는다.)
  * --report-only <run_dir> [--verdict ...] 는 이미 끝난 실행의 result.json 으로 리포트만 다시 내보낸다.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DRIVE_DIR_DEFAULT = r"G:\내 드라이브\shorts-queue\rendered\ab_reports"
WORKFLOW = ROOT / "tools" / "ltxv_i2v_api.json"
DEFAULT_VALUES = {"strength": "1.0,0.88", "cfg": "3.0,5.0", "shift": "2.05,3.0", "compress": "0,10,15,20"}
NEG_REMOVE = "inconsistent motion,jittery"


# ------------------------------------------------------------------ 지표 (이전 strength/cfg 리포트와 같은 식)
def _load_gray(path: Path, w: int = 144, h: int = 256):
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(path))
    out = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(cv2.resize(fr, (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        out.append(g.astype("float32"))
    cap.release()
    return np.stack(out) if out else np.zeros((0, h, w), "float32")


def _ssim(a, b) -> float:
    c1, c2 = 6.5025, 58.5225
    ma, mb = a.mean(), b.mean()
    va, vb = a.var(), b.var()
    cv = ((a - ma) * (b - mb)).mean()
    return float(((2 * ma * mb + c1) * (2 * cv + c2)) / ((ma ** 2 + mb ** 2 + c1) * (va + vb + c2)))


def video_metrics(path: Path) -> dict:
    import cv2
    import numpy as np
    a = _load_gray(path)
    if len(a) < 3:
        raise RuntimeError(f"프레임이 너무 적습니다: {len(a)}")
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    fl = [float(np.linalg.norm(cv2.calcOpticalFlowFarneback(a[i].astype("uint8"), a[i + 1].astype("uint8"), None,
                                                            .5, 3, 15, 3, 5, 1.2, 0), axis=2).mean())
          for i in range(0, len(a) - 1, 4)]
    return {"frames": int(len(a)),
            "mean_frame_diff": round(float(d.mean()), 3),
            "first_last_diff": round(float(np.abs(a[-1] - a[0]).mean()), 2),
            "flow_px": round(float(np.mean(fl)), 3),
            "ssim_first_last": round(_ssim(a[0], a[-1]), 3)}


# ------------------------------------------------------------------ 워크플로 현재값
def workflow_defaults() -> dict:
    d = {"cfg": None, "steps": None, "max_shift": None, "base_shift": None, "terminal": None, "strength": None,
         "sampler": None, "shift_nodes": [], "motion_nodes": []}
    if not WORKFLOW.exists():
        return d
    wf = json.loads(WORKFLOW.read_text(encoding="utf-8"))
    for nid, n in wf.items():
        ct, inp = n.get("class_type"), n.get("inputs", {})
        if ct in ("SamplerCustom", "KSampler", "KSamplerAdvanced") and "cfg" in inp:
            d["cfg"] = inp["cfg"]
        if ct == "KSamplerSelect":
            d["sampler"] = inp.get("sampler_name")
        if ct == "LTXVScheduler":
            d.update(steps=inp.get("steps"), max_shift=inp.get("max_shift"), base_shift=inp.get("base_shift"),
                     terminal=inp.get("terminal"))
            d["shift_nodes"].append(f"{ct}(max_shift={inp.get('max_shift')}, base_shift={inp.get('base_shift')}, "
                                    f"terminal={inp.get('terminal')}, stretch={inp.get('stretch')})")
        if ct == "ModelSamplingSD3":
            d["shift_nodes"].append(f"{ct}(shift={inp.get('shift')})")
        if ct == "LTXVImgToVideo":
            d["strength"] = inp.get("strength")
        if ct in ("LTXVPreprocess", "LTXVImgToVideo", "LTXVConditioning"):
            d["motion_nodes"].append(ct)
    return d


# ------------------------------------------------------------------ 실행 계획
def _fmt(v: float) -> str:
    return f"{v:g}"


def plan_runs(mode: str, values: list[float], shift_candidate: float | None, dflt: dict,
              neg_candidate: bool = False, base_extra: list[str] | None = None,
              images: list[dict] | None = None, base_image: str = "") -> list[dict]:
    letters = "ABCDEFGH"
    base = {"cfg": dflt["cfg"], "shift": dflt["max_shift"], "strength": 1.0, "extra": [], "prompt_kind": None}
    if mode == "prompt":
        return [dict(base, tag="A_short", label="short prompt", prompt_kind="short"),
                dict(base, tag="B_long", label="long prompt", prompt_kind="long")]
    runs: list[dict] = []
    if mode == "image":
        for i, it in enumerate([{"label": "base_scene_image", "path": base_image}] + list(images or [])):
            runs.append(dict(base, tag=f"{letters[i]}_{it['label']}", label=f"image={it['label']}", extra=[], image=it["path"]))
        for r in runs:
            r["extra"] = list(base_extra or []) + r["extra"]
        return runs
    for i, v in enumerate(values):
        r = dict(base, tag=f"{letters[i]}_{mode}{_fmt(v)}", label=f"{mode}={_fmt(v)}", extra=[])
        if mode == "cfg":
            r["cfg"], r["extra"] = v, ["--cfg", str(v)]
        elif mode == "shift":
            r["shift"], r["extra"] = v, ["--max-shift", str(v)]
        elif mode == "compress":
            r["extra"] = ["--img-compression", str(int(v))]
            r["label"] = "img_compression=" + (str(int(v)) if v > 0 else "off")
        else:
            r["strength"] = v
        runs.append(r)
    if mode == "cfg" and shift_candidate is not None:
        i = len(runs)
        runs.append(dict(base, tag=f"{letters[i]}_shift{_fmt(shift_candidate)}", label=f"max_shift={_fmt(shift_candidate)}",
                         shift=shift_candidate, extra=["--max-shift", str(shift_candidate)]))
    if neg_candidate:
        i = len(runs)
        runs.append(dict(base, tag=f"{letters[i]}_neg_no_motion_suppress", label="negative: -inconsistent motion,-jittery",
                         extra=(["--img-compression", "0"] if mode == "compress" else []) + ["--neg-remove", NEG_REMOVE]))
    for r in runs:   # 운영 기본값(예: 채택된 압축 전처리)은 모든 실행에 먼저 깔고, 실행별 값이 뒤에서 덮어쓴다
        r["extra"] = list(base_extra or []) + r["extra"]
    return runs


def judge_numeric(runs: list[dict]) -> dict:
    """채택 조건 1·2(수치)만 자동 판정한다. 3(형태 유지)은 시트를 눈으로 보고 정한다."""
    ok = [r for r in runs if r.get("ok") and r.get("metrics")]
    if not ok:
        return {"verdict": "실행 전부 실패", "recommended": None, "numeric": []}
    base = ok[0]
    out, rec, best = [], None, 0.0
    for r in ok[1:]:
        f = r["metrics"]["flow_px"] / max(base["metrics"]["flow_px"], 0.01)
        up = r["metrics"]["mean_frame_diff"] > base["metrics"]["mean_frame_diff"]
        out.append({"tag": r["tag"], "flow_ratio": round(f, 2), "flow_ge_1_5x": bool(f >= 1.5),
                    "diff_increased": bool(up), "numeric_pass": bool(f >= 1.5 and up)})
        if f >= 1.5 and up and (rec is None or f > best):
            rec, best = r["tag"], f
    passed = [x["tag"] for x in out if x["numeric_pass"]]
    verdict = (f"수치 통과 후보 {', '.join(passed)} (최대 광류 {rec}; 형태 유지는 시트로 확인 필요)" if rec
               else "기본값 유지 (수치 기준 미달)")
    return {"verdict": verdict, "recommended": rec, "numeric": out}


# ------------------------------------------------------------------ 시트·리포트
def _sheet(entries: list[tuple[str, Path]], out: Path, th: int = 384) -> bool:
    """행=실행, 열=시작/중간/끝. 칸마다 값 라벨(ASCII)."""
    import cv2
    import numpy as np
    rows = []
    for label, vid in entries:
        cap = cv2.VideoCapture(str(vid))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        if n <= 0:
            cap.release()
            continue
        cells = []
        for k, pos in enumerate((0, n // 2, n - 1)):
            cap.set(cv2.CAP_PROP_POS_FRAMES, pos)
            ok, fr = cap.read()
            if not ok:
                fr = np.zeros((th, int(th * 9 / 16), 3), "uint8")
            h, w = fr.shape[:2]
            fr = cv2.resize(fr, (int(w * th / h), th), interpolation=cv2.INTER_AREA)
            cv2.rectangle(fr, (0, 0), (fr.shape[1], 26), (0, 0, 0), -1)
            cv2.putText(fr, f"{label} | {('start', 'mid', 'end')[k]}", (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                        (255, 255, 255), 1, cv2.LINE_AA)
            cells.append(fr)
        cap.release()
        rows.append(np.hstack(cells))
    if not rows:
        return False
    wmax = max(r.shape[1] for r in rows)
    rows = [np.pad(r, ((0, 0), (0, wmax - r.shape[1]), (0, 0))) for r in rows]
    out.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", np.vstack(rows))   # 경로에 한글이 있어도 안전하게 바이트로 쓴다
    if ok:
        out.write_bytes(buf.tobytes())
    return bool(ok)


def _git_commit() -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), capture_output=True, text=True,
                           timeout=15)
        return r.stdout.strip() or "unknown"
    except Exception:   # noqa: BLE001
        return "unknown"


def build_report_md(data: dict) -> str:
    runs = data["runs"]
    ok = [r for r in runs if r.get("ok") and r.get("metrics")]
    t = [f"- ① {data['generated_at']} · 커밋 {data['git_commit']}",
         f"- ② 실제 기본 CFG {data['default_cfg']} (max_shift {data['defaults'].get('max_shift')}, steps {data['defaults'].get('steps')})",
         f"- ③ 테스트한 값 {len(runs)}개: " + ", ".join(r["label"] for r in runs),
         f"- ④ 판정: {data['verdict']}"]
    if len(ok) >= 2:
        t.append("- ⑤ 근거: 광류 " + " / ".join(f"{r['label']} {r['metrics']['flow_px']}px" for r in ok)
                 + " (기준 대비 " + ", ".join(f"{x['tag']} ×{x['flow_ratio']}" for x in data["numeric"]) + ")")
    else:
        t.append("- ⑤ 근거: 비교 가능한 성공 실행이 2개 미만")
    L = ["# I2V A/B 리포트 (" + data["mode"] + ")", ""] + t + ["", "## 지표", "",
         "| 실행 | CFG | max_shift | steps | 프레임 간 변화량 | 첫-끝 차이 | 광류(px) | SSIM(첫/끝) | 초 | 성공 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in runs:
        m = r.get("metrics") or {}
        L.append(f"| {r['label']} | {r.get('cfg')} | {r.get('shift')} | {data['defaults'].get('steps')} | "
                 f"{m.get('mean_frame_diff', '-')} | {m.get('first_last_diff', '-')} | {m.get('flow_px', '-')} | "
                 f"{m.get('ssim_first_last', '-')} | {r.get('seconds', '-')} | {'O' if r.get('ok') else 'X'} |")
    c = data["conditions"]
    L += ["", "## 실행 조건", "",
          f"- 이미지: {c['image']} (kit {data['kit']}, scene {data['scene']})",
          f"- 시드 {data['seed']} · {data['width']}x{data['height']} · {data['frames']}프레임 · strength(기준) {data['defaults'].get('strength')}",
          f"- 프롬프트 모드: {c['prompt_mode']} · ck-attention: 끔(SHORTS_CK_ATTENTION=0)",
          f"- 워크플로 shift 노드: {', '.join(data['defaults'].get('shift_nodes') or ['없음'])}"]
    if data.get("failed"):
        L += ["", "## 실패", ""] + [f"- {f['tag']}: {f['error']}" for f in data["failed"]]
    if data.get("note"):
        L += ["", "## 메모", "", data["note"]]
    L += ["", "## 산출 파일", ""] + [f"- {x}" for x in data.get("files", [])]
    L += ["", "## 다음 후보", ""] + [f"- {x}" for x in data.get("next_candidates", [])]
    return "\n".join(L) + "\n"


def export_reports(data: dict, run_dir: Path, drive_dir: str | None) -> dict:
    """로컬 run_dir 에 리포트·시트를 쓰고 드라이브로 복사한다. 어떤 실패도 예외로 올리지 않는다."""
    info = {"local": str(run_dir), "drive": None, "copied": [], "errors": []}
    try:
        ts, mode = data["run_id"], data["mode"]
        entries = [(r["label"], run_dir / f"{r['tag']}.mp4") for r in data["runs"] if r.get("ok")]
        sheets = []
        try:
            if _sheet(entries, run_dir / f"ab_{mode}_compare_sheet.png"):
                sheets.append(f"ab_{mode}_compare_sheet.png")
            for label, vid in entries:
                if _sheet([(label, vid)], run_dir / f"ab_{mode}_{vid.stem}_sheet.png"):
                    sheets.append(f"ab_{mode}_{vid.stem}_sheet.png")
        except Exception as e:   # noqa: BLE001
            info["errors"].append(f"시트 생성 실패: {e}")
        vids = []
        for r in data["runs"]:
            src = run_dir / f"{r['tag']}.mp4"
            if r.get("ok") and src.exists():
                dst = run_dir / f"ab_{mode}_{r['tag']}.mp4"
                if not dst.exists():
                    shutil.copy2(src, dst)
                vids.append(dst.name)
        data["files"] = sheets + vids + [f"ab_report_{ts}.md", f"ab_report_{ts}.json", "ab_report_latest.md",
                                         "ab_report_latest.json"]
        data["drive_path"] = drive_dir
        md, js = build_report_md(data), json.dumps(data, ensure_ascii=False, indent=2)
        for name, txt in ((f"ab_report_{ts}.md", md), (f"ab_report_{ts}.json", js),
                          ("ab_report_latest.md", md), ("ab_report_latest.json", js)):
            (run_dir / name).write_text(txt, encoding="utf-8")
        if not drive_dir:
            return info
        dd = Path(drive_dir)
        if not dd.parent.parent.exists():   # 드라이브(…\shorts-queue)가 안 붙은 경우: 임의 경로를 만들지 않는다
            info["errors"].append(f"드라이브 미연결: {dd.parent.parent} 없음 (로컬 {run_dir} 에만 남김)")
            return info
        dd.mkdir(parents=True, exist_ok=True)
        info["drive"] = str(dd)
        for name in data["files"]:
            src = run_dir / name
            if not src.exists():
                continue
            try:
                shutil.copy2(src, dd / name)
                if (dd / name).stat().st_size == src.stat().st_size:
                    info["copied"].append(name)
                else:
                    info["errors"].append(f"크기 불일치: {name}")
            except Exception as e:   # noqa: BLE001
                info["errors"].append(f"복사 실패 {name}: {e}")
    except Exception as e:   # noqa: BLE001
        info["errors"].append(f"리포트 내보내기 실패: {e}")
    for er in info["errors"]:
        print("[ab][경고]", er, flush=True)
    return info


# ------------------------------------------------------------------ 실행
def next_candidates(mode: str, shift_tested: bool = False) -> list[str]:
    c = []
    if mode == "cfg" and not shift_tested:
        c.append("shift 비교: --mode shift --values 2.05,3.0 (LTXVScheduler max_shift)")
    c.append("입력 이미지 압축 전처리 10~20 (comfy_i2v.py --img-compression 15): 35 는 움직임이 4배 늘었지만 제품 형태가 무너졌다")
    c.append("네거티브 프롬프트의 움직임 억제어('inconsistent motion, jittery') 제거 비교")
    return c[:2]


def run_ab(args) -> dict:
    os.environ["SHORTS_CK_ATTENTION"] = "0"    # 모든 실행에서 ck-attention 끔
    from studio.pipeline import scenes as S
    kd = ROOT / "kits" / args.kit
    proj = json.loads((kd / "project.json").read_text(encoding="utf-8"))
    sc = next(s for s in proj["scenes"] if s["id"] == args.scene)
    img = sc.get("image") or ""
    if not (ROOT / img).exists():
        raise SystemExit(f"이미지 없음: {img}")
    script = json.loads((kd / "script.json").read_text(encoding="utf-8")) if (kd / "script.json").exists() else {}
    p_en = script.get("product_en") or "product"
    tpl = S.load_template("product_short")
    beat = next((b for b in tpl["beats"] if b["id"] == sc.get("beat")), None)
    idx = int(args.scene[1:])
    long_env = os.environ.get("SHORTS_I2V_LONG", "0").strip() == "1"
    saved = os.environ.get("SHORTS_I2V_LONG")
    os.environ["SHORTS_I2V_LONG"] = "0"
    p_short = S.draft_prompts(proj["meta"]["title"], sc["narration"], idx, beat, p_en)[1]
    os.environ["SHORTS_I2V_LONG"] = "1"
    p_long = S.draft_prompts(proj["meta"]["title"], sc["narration"], idx, beat, p_en)[1]
    if saved is None:
        os.environ.pop("SHORTS_I2V_LONG", None)
    else:
        os.environ["SHORTS_I2V_LONG"] = saved
    base_prompt = p_long if long_env else p_short

    dflt = workflow_defaults()
    values = [float(x) for x in (args.values or DEFAULT_VALUES.get(args.mode, "")).split(",") if x.strip()]
    base_extra: list[str] = []
    try:   # 운영 기본값(채택된 값)이 있으면 기준 실행에도 똑같이 깐다
        from studio.pipeline import i2v as _i2v
        base_extra = list(getattr(_i2v, "production_extra_args", lambda: [])())
    except Exception:   # noqa: BLE001
        base_extra = []
    images = json.loads(Path(args.images_json).read_text(encoding="utf-8")) if args.images_json else []
    runs = plan_runs(args.mode, values, args.shift_candidate, dflt, args.neg_candidate, base_extra, images, img)
    now = _dt.datetime.now()
    run_id = now.strftime("%Y%m%d_%H%M")
    run_dir = Path(args.out) if args.out else ROOT / "output" / "_ab" / f"{args.mode}_{run_id}"
    run_dir = run_dir if run_dir.is_absolute() else ROOT / run_dir
    run_dir.mkdir(parents=True, exist_ok=True)

    data = {"generated_at": now.strftime("%Y-%m-%d %H:%M:%S"), "run_id": run_id, "mode": args.mode,
            "tag": args.tag or f"ab_{args.mode}", "kit": args.kit, "scene": args.scene, "seed": args.seed,
            "width": args.width, "height": args.height, "frames": args.frames, "default_cfg": dflt["cfg"],
            "defaults": dflt, "runs": [], "failed": [],
            "conditions": {"image": img if args.mode != "image" else "; ".join(f"{r['label']}={r.get('image')}" for r in runs), "prompt_mode": "long" if long_env else "short", "ck_attention": "off"},
            "git_commit": _git_commit(), "verdict": "", "recommended": None, "numeric": [], "next_candidates": []}
    print(f"[ab] 모드={args.mode} 실행 {len(runs)}개 · 기본 cfg={dflt['cfg']} max_shift={dflt['max_shift']} "
          f"steps={dflt['steps']} · 시드 {args.seed} · {args.width}x{args.height} · {args.frames}f", flush=True)
    (run_dir / "prompts.json").write_text(json.dumps({"base_prompt": base_prompt, "short": p_short, "long": p_long},
                                                     ensure_ascii=False, indent=2), encoding="utf-8")
    if args.dry_run:
        for r in runs:
            print("[ab][dry-run]", r["tag"], r["extra"])
        return data

    W = None
    try:
        from studio import worker as W   # noqa: N812
        W.ensure_comfy(open(run_dir / "worker_ensure.log", "a", encoding="utf-8"))
    except Exception as e:   # noqa: BLE001
        print(f"[ab][경고] ComfyUI 준비 실패: {e}", flush=True)
    for r in runs:
        dst = run_dir / f"{r['tag']}.mp4"
        prompt = {"long": p_long, "short": p_short}.get(r.get("prompt_kind") or "", base_prompt)
        t0 = time.time()
        try:
            if W:
                W.comfy_free()
            out_arg = str(dst.relative_to(ROOT)) if str(dst).startswith(str(ROOT)) else str(dst)
            cmd = [sys.executable, "tools/comfy_i2v.py", "--image", r.get("image") or img, "--workflow", "tools/ltxv_i2v_api.json",
                   "--prompt", prompt, "--width", str(args.width), "--height", str(args.height),
                   "--length", str(args.frames), "--strength", str(r["strength"]), "--seed", str(args.seed),
                   "--out", out_arg] + r["extra"]
            p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
            r["seconds"] = round(time.time() - t0, 1)
            if p.returncode != 0 or not dst.exists():
                raise RuntimeError("\n".join((p.stdout + p.stderr).strip().splitlines()[-6:]) or f"rc={p.returncode}")
            r["metrics"] = video_metrics(dst)
            r["ok"], r["video"] = True, dst.name
            print(f"[ab] {r['label']} {r['metrics']['frames']}/{args.frames} frames {r['seconds']}s "
                  f"flow={r['metrics']['flow_px']} diff={r['metrics']['mean_frame_diff']}", flush=True)
        except Exception as e:   # noqa: BLE001
            r["ok"], r["seconds"], r["error"] = False, round(time.time() - t0, 1), str(e)
            data["failed"].append({"tag": r["tag"], "error": str(e)})
            print(f"[ab] {r['label']} 실패 {r['seconds']}s: {str(e)[:200]}", flush=True)
        data["runs"].append(r)
    if W:
        try:
            W.comfy_free()
        except Exception:   # noqa: BLE001
            pass
    j = judge_numeric(data["runs"])
    data.update(verdict=j["verdict"], recommended=j["recommended"], numeric=j["numeric"],
                next_candidates=next_candidates(args.mode, args.shift_candidate is not None))
    (run_dir / "result.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    info = export_reports(data, run_dir, args.drive_dir if args.export_drive else None)
    data["export"] = info
    print(f"[ab] 리포트: 로컬 {info['local']} · 드라이브 {info['drive'] or '미저장'} · 복사 {len(info['copied'])}개",
          flush=True)
    return data


def report_only(args) -> None:
    run_dir = Path(args.report_only)
    run_dir = run_dir if run_dir.is_absolute() else ROOT / run_dir
    data = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
    if args.verdict:
        data["verdict"] = args.verdict
    if args.recommended is not None:
        data["recommended"] = args.recommended or None
    if args.note:
        data["note"] = args.note
    if args.override:   # 한글 verdict/note/next_candidates 를 bat 인자 대신 UTF-8 json 파일로 넘긴다
        ov = json.loads(Path(args.override).read_text(encoding="utf-8"))
        for k in ("verdict", "recommended", "note", "next_candidates"):
            if k in ov:
                data[k] = ov[k]
    (run_dir / "result.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    info = export_reports(data, run_dir, args.drive_dir if args.export_drive else None)
    print(json.dumps(info, ensure_ascii=False, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["strength", "cfg", "shift", "compress", "image", "prompt"], default="strength")
    ap.add_argument("--images-json", default=None, help="--mode image: [{label,path}] json (path 는 프로젝트 루트 기준 상대 또는 절대)")
    ap.add_argument("--neg-candidate", action="store_true", help="네거티브에서 움직임 억제어를 뺀 실행 1개 추가")
    ap.add_argument("--values", default=None, help="쉼표 목록(첫 값=기준). 생략하면 모드별 기본값")
    ap.add_argument("--shift-candidate", type=float, default=None, help="cfg 모드에 max_shift 후보 실행 1개 추가")
    ap.add_argument("--kit", default="ramen_bowl")
    ap.add_argument("--scene", default="s03")
    ap.add_argument("--width", type=int, default=576)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--frames", "--length", dest="frames", type=int, default=97)
    ap.add_argument("--seed", type=int, default=12345)
    ap.add_argument("--out", default=None, help="기본 output/_ab/<mode>_<YYYYMMDD_HHMM>")
    ap.add_argument("--tag", default=None, help="리포트 접두어(기본 ab_<mode>)")
    ap.add_argument("--export-drive", dest="export_drive", action="store_true", default=True)
    ap.add_argument("--no-export-drive", dest="export_drive", action="store_false", help="드라이브 내보내기 끄기")
    ap.add_argument("--drive-dir", default=DRIVE_DIR_DEFAULT)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report-only", default=None, help="끝난 실행 폴더의 리포트만 다시 내보낸다")
    ap.add_argument("--verdict", default=None)
    ap.add_argument("--recommended", default=None)
    ap.add_argument("--note", default=None)
    ap.add_argument("--override", default=None, help="--report-only 와 함께: verdict/note/next_candidates 를 담은 UTF-8 json")
    args = ap.parse_args(argv)
    if args.report_only:
        report_only(args)
        return
    run_ab(args)


if __name__ == "__main__":
    main()
