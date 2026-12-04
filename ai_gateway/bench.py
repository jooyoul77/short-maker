"""동일 조건 평가 하네스 (Phase 39).

  studio\\.venv\\Scripts\\python.exe -m ai_gateway.bench --suite ai_gateway/bench_suite.json
  --list            설치 탐지 결과만 출력
  --models a,b      특정 모델만 (기본: installed=true 전부)
  --only image|text 한쪽만
  --publish         결과 2개를 구글 드라이브 shorts-queue/rendered/ 에 복사 (bench_report.json · bench_grid.png)
  --grid-only       기존 bench_report.json 으로 비교표 PNG 만 다시 그림

설치(installed=true) 모델만 같은 시드·프롬프트·해상도로 순차 실행한다. 모델이 바뀔 때마다 ComfyUI /free ·
Ollama keep_alive=0 으로 VRAM 을 비워 측정이 섞이지 않게 한다. 대용량 모델은 절대 자동으로 받지 않는다.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_gateway import registry  # noqa: E402
from ai_gateway.adapters import ComfyImageAdapter, OllamaTextAdapter  # noqa: E402
from ai_gateway.adapters.base import ImageRequest, TextRequest, gpu_used_mb  # noqa: E402

OUT = ROOT / "output" / "bench"
DEFAULT_SUITE = Path(__file__).resolve().parent / "bench_suite.json"


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


# --------------------------------------------------------------------------- 텍스트 채점 (규칙 기반)
def score_text(text: str, checks: dict | None) -> dict:
    checks = checks or {}
    res: dict = {"pass": True, "fails": []}
    if checks.get("lines"):
        lines = [ln for ln in text.strip().splitlines() if ln.strip()]
        res["lines"] = len(lines)
        if len(lines) != checks["lines"]:
            res["fails"].append(f"줄 수 {len(lines)} (기대 {checks['lines']})")
    for b in checks.get("banned", []):
        if b in text:
            res["fails"].append(f"금지어 '{b}'")
    if checks.get("no_latin") and re.search(r"[A-Za-z]{2,}", text):
        res["fails"].append("영어 혼입")
    if checks.get("json"):
        try:
            j = json.loads(text)
            items = j.get("items") if isinstance(j, dict) else j
            res["items"] = len(items) if isinstance(items, list) else 0
            if checks.get("items") and res["items"] != checks["items"]:
                res["fails"].append(f"항목 {res['items']}개 (기대 {checks['items']})")
        except Exception as e:  # noqa: BLE001
            res["fails"].append(f"JSON 파싱 실패: {e}")
    res["pass"] = not res["fails"]
    return res


# --------------------------------------------------------------------------- 실행
def select_models(models: list[dict], kind: str, only_ids: list[str] | None) -> list[dict]:
    sel = [m for m in models if m["kind"] == kind and m.get("installed")]
    if only_ids:
        sel = [m for m in sel if m["id"] in only_ids or m.get("ollama_name") in only_ids]
    return sel


def ensure_comfy(comfy: ComfyImageAdapter) -> bool:
    if comfy.is_up():
        return True
    try:
        from studio import worker as Wk
        log("ComfyUI 가 꺼져 있어 켭니다 (최대 7분)")
        OUT.mkdir(parents=True, exist_ok=True)
        Wk.ensure_comfy(open(OUT / "comfy.log", "a", encoding="utf-8"))
        return comfy.is_up()
    except Exception as e:  # noqa: BLE001
        log(f"ComfyUI 시작 실패: {e}")
        return False


def run_suite(suite: dict, models: list[dict], only: str | None = None, only_ids: list[str] | None = None,
              comfy: ComfyImageAdapter | None = None, ollama: OllamaTextAdapter | None = None,
              out_dir: Path = OUT) -> dict:
    comfy = comfy or ComfyImageAdapter(registry.COMFY_URL)
    ollama = ollama or OllamaTextAdapter(registry.OLLAMA_URL)
    img_models = select_models(models, "image", only_ids) if only != "text" else []
    txt_models = select_models(models, "text", only_ids) if only != "image" else []
    report = {"suite": suite.get("name"), "started": datetime.now().isoformat(timespec="seconds"),
              "conditions": {"image": {k: suite["image"][k] for k in ("seed", "width", "height")},
                             "text": {k: suite["text"][k] for k in ("seed", "temperature", "max_tokens")}},
              "models": registry.public_view(models), "image_results": [], "text_results": [],
              "scenario_labels": [{"id": s["id"], "label": s.get("label", s["id"])}
                                  for s in suite["image"]["scenarios"] + suite["text"]["scenarios"]]}
    (out_dir / "img").mkdir(parents=True, exist_ok=True)

    # ---- 이미지
    if img_models:
        for m in txt_models:                 # 텍스트 모델이 VRAM 에 남아 있으면 내린다
            ollama.unload(m.get("ollama_name", m["id"]))
        if not ensure_comfy(comfy):
            for m in img_models:
                for sc in suite["image"]["scenarios"]:
                    report["image_results"].append({"scenario": sc["id"], "ok": False, "model": m["id"],
                                                    "commercial_ok": m["commercial_ok"], "license": m["license"],
                                                    "error": "ComfyUI 꺼짐"})
        else:
            for m in img_models:
                comfy.free()
                time.sleep(2)
                for sc in suite["image"]["scenarios"]:
                    req = ImageRequest(model=m["id"], prompt=sc["prompt"], seed=suite["image"]["seed"],
                                       width=suite["image"]["width"], height=suite["image"]["height"],
                                       negative=suite["image"].get("negative", ""),
                                       out_path=str(out_dir / "img" / f"{sc['id']}__{m['id']}.png"))
                    r = comfy.generate(m, req)
                    log(f"[image] {m['id']:<16} {sc['id']:<15} ok={r.ok} {r.elapsed_sec:.1f}s "
                        f"VRAM {r.peak_vram_mb}MB {r.error or ''}")
                    report["image_results"].append({"scenario": sc["id"], **r.to_dict()})
            comfy.free()

    # ---- 텍스트
    tsuite = suite["text"]
    for m in txt_models:
        for sc in tsuite["scenarios"]:
            req = TextRequest(model=m["id"], prompt=sc["prompt"], system=sc.get("system", ""),
                              temperature=tsuite["temperature"], seed=tsuite["seed"],
                              max_tokens=tsuite.get("max_tokens", 600), json_mode=bool(sc.get("json_mode")))
            r = ollama.generate(m, req)
            d = {"scenario": sc["id"], **r.to_dict(), "score": score_text(r.text, sc.get("checks")) if r.ok else None}
            log(f"[text ] {m['id']:<16} {sc['id']:<15} ok={r.ok} {r.elapsed_sec:.1f}s {r.tokens_per_sec} tok/s "
                f"VRAM {r.peak_vram_mb}MB 채점={'통과' if d['score'] and d['score']['pass'] else d['score'] and d['score']['fails']}")
            report["text_results"].append(d)
        ollama.unload(m.get("ollama_name", m["id"]))

    report["summary"] = summarize(report)
    report["finished"] = datetime.now().isoformat(timespec="seconds")
    return report


def summarize(report: dict) -> list[dict]:
    rows: dict[str, dict] = {}
    for kind in ("image", "text"):
        for r in report[f"{kind}_results"]:
            s = rows.setdefault(r["model"], {"model": r["model"], "kind": kind, "runs": 0, "ok": 0, "sec": [],
                                             "peak_vram_mb": None, "commercial_ok": r.get("commercial_ok"),
                                             "license": r.get("license"), "tps": [], "score_pass": 0})
            s["runs"] += 1
            s["ok"] += int(bool(r.get("ok")))
            if r.get("ok"):
                s["sec"].append(r["elapsed_sec"])
            if r.get("tokens_per_sec"):
                s["tps"].append(r["tokens_per_sec"])
            if r.get("peak_vram_mb") is not None:
                s["peak_vram_mb"] = max(s["peak_vram_mb"] or 0, r["peak_vram_mb"])
            if (r.get("score") or {}).get("pass"):
                s["score_pass"] += 1
    out = []
    for s in rows.values():
        s["avg_sec"] = round(sum(s["sec"]) / len(s["sec"]), 2) if s["sec"] else None
        s["avg_tokens_per_sec"] = round(sum(s["tps"]) / len(s["tps"]), 1) if s["tps"] else None
        del s["sec"], s["tps"]
        if s["kind"] == "image":
            del s["avg_tokens_per_sec"], s["score_pass"]
        out.append(s)
    return out


# --------------------------------------------------------------------------- 비교표 PNG
def _font(size: int, weight: str = "bold"):
    try:
        from stats_longform.common import font
        return font(size, weight)
    except Exception:
        from PIL import ImageFont
        for p in ("C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/malgun.ttf"):
            if Path(p).exists():
                return ImageFont.truetype(p, size)
        return ImageFont.load_default()


def cell_label(r: dict) -> tuple[str, str, tuple]:
    """(1줄: 모델명, 2줄: '12.3초 | 9,812MB | 상업OK', 상업 색)"""
    vram = f"{r['peak_vram_mb']:,}MB" if r.get("peak_vram_mb") is not None else "VRAM ?"
    sec = f"{r['elapsed_sec']:.1f}초" if r.get("ok") else "실패"
    com = "상업OK" if r.get("commercial_ok") else "상업주의"
    return r["model"], f"{sec} | {vram} | {com}", ((46, 204, 113) if r.get("commercial_ok") else (255, 159, 67))


def _wrap(draw, text: str, fnt, width: int) -> list[str]:
    lines = []
    for para in text.splitlines() or [""]:
        cur = ""
        for ch in para:
            if draw.textlength(cur + ch, font=fnt) > width:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
    return lines


def _row_label(d, label: str, sid: str, x: int, cy: int, width: int, f_row, f_small, ink, muted) -> None:
    """왼쪽 행 이름 (길면 줄바꿈해 카드와 겹치지 않게)."""
    lines = _wrap(d, label, f_row, width)
    y = cy - (len(lines) * 38 + 30) // 2
    for k, ln in enumerate(lines):
        d.text((x, y + k * 38), ln, font=f_row, fill=ink)
    d.text((x, y + len(lines) * 38 + 2), sid, font=f_small, fill=muted)


def build_grid(report: dict, out_png: Path, cell_w: int = 380) -> Path:
    from PIL import Image, ImageDraw
    BG, INK, MUTED, CARD = (11, 18, 32), (244, 246, 251), (150, 160, 182), (22, 32, 52)
    scen = list(dict.fromkeys(r["scenario"] for r in report["image_results"]))
    mods = list(dict.fromkeys(r["model"] for r in report["image_results"]))
    by = {(r["scenario"], r["model"]): r for r in report["image_results"]}
    labels = {s["id"]: s.get("label", s["id"]) for s in report.get("scenario_labels", [])}
    cell_h = int(cell_w * 16 / 9)
    PAD, LAB_H, ROW_LAB_W, TITLE_H = 24, 92, 200, 130
    f_title, f_model, f_meta, f_row = _font(44, "black"), _font(30, "bold"), _font(25, "bold"), _font(30, "bold")
    f_txt, f_small = _font(22, "regular"), _font(20, "regular")

    txt = report.get("text_results", [])
    tscen = list(dict.fromkeys(r["scenario"] for r in txt))
    tmods = list(dict.fromkeys(r["model"] for r in txt))
    W = max(ROW_LAB_W + PAD + max(1, len(mods)) * (cell_w + PAD), 1400)
    tcard_w = (W - ROW_LAB_W - PAD * (len(tmods) + 1)) // max(1, len(tmods)) if tmods else 0
    TCARD_H = 360
    H = TITLE_H + len(scen) * (LAB_H + cell_h + PAD) + PAD
    if txt:
        H += 70 + len(tscen) * (TCARD_H + PAD)
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    c = report.get("conditions", {}).get("image", {})
    d.text((PAD, 24), "로컬 AI 동일 조건 벤치마크", font=f_title, fill=INK)
    d.text((PAD, 82), f"{report.get('suite', '')} · 시드 {c.get('seed')} · {c.get('width')}x{c.get('height')} · "
                      f"{report.get('started', '')[:16].replace('T', ' ')}", font=f_small, fill=MUTED)
    y = TITLE_H
    for s in scen:
        _row_label(d, labels.get(s, s), s, PAD, y + LAB_H + cell_h // 2, ROW_LAB_W - PAD, f_row, f_small, INK, MUTED)
        for j, mname in enumerate(mods):
            x = ROW_LAB_W + PAD + j * (cell_w + PAD)
            r = by.get((s, mname))
            if not r:
                continue
            name, meta, col = cell_label(r)
            d.rounded_rectangle((x, y, x + cell_w, y + LAB_H - 8), 12, fill=CARD)
            d.text((x + 14, y + 8), name, font=f_model, fill=INK)
            d.text((x + 14, y + 48), meta, font=f_meta, fill=col)
            box = (x, y + LAB_H, x + cell_w, y + LAB_H + cell_h)
            if r.get("ok") and r.get("path") and Path(r["path"]).exists():
                th = Image.open(r["path"]).convert("RGB")
                th.thumbnail((cell_w, cell_h), Image.LANCZOS)
                im.paste(th, (x + (cell_w - th.width) // 2, y + LAB_H + (cell_h - th.height) // 2))
            else:
                d.rectangle(box, fill=(40, 20, 28))
                for k, ln in enumerate(_wrap(d, r.get("error") or "실패", f_small, cell_w - 28)[:12]):
                    d.text((x + 14, y + LAB_H + 20 + k * 28), ln, font=f_small, fill=(255, 120, 120))
        y += LAB_H + cell_h + PAD
    if txt:
        d.text((PAD, y + 10), "텍스트 시나리오 (temperature 0.3 · 시드 42)", font=f_row, fill=INK)
        y += 70
        tby = {(r["scenario"], r["model"]): r for r in txt}
        for s in tscen:
            _row_label(d, labels.get(s, s), s, PAD, y + TCARD_H // 2, ROW_LAB_W - PAD, f_row, f_small, INK, MUTED)
            for j, mname in enumerate(tmods):
                r = tby.get((s, mname))
                if not r:
                    continue
                x = ROW_LAB_W + PAD + j * (tcard_w + PAD)
                d.rounded_rectangle((x, y, x + tcard_w, y + TCARD_H), 14, fill=CARD)
                tps = f" | {r['tokens_per_sec']}tok/s" if r.get("tokens_per_sec") else ""
                vram = f"{r['peak_vram_mb']:,}MB" if r.get("peak_vram_mb") is not None else "VRAM ?"
                sc = r.get("score") or {}
                grade = "규칙 통과" if sc.get("pass") else ("규칙 미달: " + ", ".join(sc.get("fails", []))[:40] if sc else "실패")
                d.text((x + 14, y + 10), mname, font=f_model, fill=INK)
                d.text((x + 14, y + 50), f"{r['elapsed_sec']:.1f}초{tps} | {vram} | "
                                         f"{'상업OK' if r.get('commercial_ok') else '상업주의'}",
                       font=f_meta, fill=(46, 204, 113) if r.get("commercial_ok") else (255, 159, 67))
                d.text((x + 14, y + 86), grade, font=f_small, fill=(120, 200, 255) if sc.get("pass") else (255, 150, 120))
                body = r.get("text") or r.get("error") or ""
                lines = _wrap(d, body, f_txt, tcard_w - 28)
                for k, ln in enumerate(lines[:8]):
                    d.text((x + 14, y + 124 + k * 29), ln, font=f_txt, fill=INK if r.get("ok") else (255, 120, 120))
                if len(lines) > 8:
                    d.text((x + 14, y + 124 + 8 * 29), "…", font=f_txt, fill=MUTED)
            y += TCARD_H + PAD
    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png)
    return out_png


def publish(paths: list[Path]) -> list[str]:
    """구글 드라이브(데스크톱 동기화) shorts-queue/rendered/ 에 복사."""
    try:
        from studio.worker import find_queue
        q = find_queue(None)
    except Exception:
        q = None
    if not q:
        log("shorts-queue 폴더를 못 찾아 드라이브 업로드 생략")
        return []
    dst = q / "rendered"
    dst.mkdir(exist_ok=True)
    out = []
    for p in paths:
        shutil.copy2(p, dst / p.name)
        out.append(str(dst / p.name))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ai_gateway 동일 조건 벤치마크")
    ap.add_argument("--suite", default=str(DEFAULT_SUITE))
    ap.add_argument("--models", default="")
    ap.add_argument("--only", choices=("image", "text"))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--grid-only", action="store_true")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    out_dir = Path(a.out)
    suite = json.loads(Path(a.suite).read_text(encoding="utf-8"))
    rp, gp = out_dir / "bench_report.json", out_dir / "bench_grid.png"
    if a.grid_only:
        build_grid(json.loads(rp.read_text(encoding="utf-8")), gp)
        log(f"비교표: {gp}")
        if a.publish:
            for p in publish([rp, gp]):
                log(f"드라이브: {p}")
        return 0
    models = registry.detect_installed()
    for m in models:
        log(f"{'설치' if m['installed'] else '미설치'} {m['id']:<16} {m['kind']:<5} {m['license']:<15} "
            f"상업{'OK' if m['commercial_ok'] else '주의'}" + ("" if m["installed"] else f"  ({m.get('download', '')})"))
    if a.list:
        return 0
    log(f"GPU 사용량(시작): {gpu_used_mb()}MB")
    report = run_suite(suite, models, a.only, [x for x in a.models.split(",") if x], out_dir=out_dir)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    build_grid(report, gp)
    log(f"리포트: {rp}\n비교표: {gp}")
    for s in report["summary"]:
        log(f"  {s['model']:<16} 성공 {s['ok']}/{s['runs']} 평균 {s['avg_sec']}s 피크 {s['peak_vram_mb']}MB "
            f"상업{'OK' if s['commercial_ok'] else '주의'}")
    if a.publish:
        for p in publish([rp, gp]):
            log(f"드라이브: {p}")
    return 0 if all(s["ok"] == s["runs"] for s in report["summary"]) else 1


if __name__ == "__main__":
    sys.exit(main())
