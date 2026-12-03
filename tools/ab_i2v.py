"""Phase 19 A/B: 같은 씬·같은 시드로 기존(한 줄) vs 확장 I2V 프롬프트를 1클립씩 렌더해 비교한다.
project.json 은 건드리지 않는다. 결과: output/i2v_ab/<kit>_<scene>_{A_short,B_long}.mp4 (+ prompts.json)."""
import argparse, json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio.pipeline import scenes as S  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", default="ramen_bowl")
    ap.add_argument("--scene", default="s03")
    ap.add_argument("--seed", type=int, default=12345)
    ap.add_argument("--width", type=int, default=576)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--length", type=int, default=97)
    a = ap.parse_args()
    kd = ROOT / "kits" / a.kit
    proj = json.loads((kd / "project.json").read_text(encoding="utf-8"))
    sc = next(s for s in proj["scenes"] if s["id"] == a.scene)
    img = sc.get("image") or ""
    if not (ROOT / img).exists():
        raise SystemExit(f"이미지 없음: {img}")
    script = json.loads((kd / "script.json").read_text(encoding="utf-8")) if (kd / "script.json").exists() else {}
    p_en = script.get("product_en") or "product"
    tpl = S.load_template("product_short")
    beat = next((b for b in tpl["beats"] if b["id"] == sc.get("beat")), None)
    idx = int(a.scene[1:])
    os.environ["SHORTS_I2V_LONG"] = "0"
    A = S.draft_prompts(proj["meta"]["title"], sc["narration"], idx, beat, p_en)[1]
    os.environ["SHORTS_I2V_LONG"] = "1"
    B = S.draft_prompts(proj["meta"]["title"], sc["narration"], idx, beat, p_en)[1]
    out = ROOT / "output" / "i2v_ab"
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompts.json").write_text(json.dumps({"A_short": A, "B_long": B, "seed": a.seed, "image": img},
                                                ensure_ascii=False, indent=2), encoding="utf-8")
    from studio import worker as W
    fh = open(out / "worker_ensure.log", "a", encoding="utf-8")
    W.ensure_comfy(fh)
    res = {}
    for tag, prompt in (("A_short", A), ("B_long", B)):
        dst = out / f"{a.kit}_{a.scene}_{tag}.mp4"
        t0 = time.time()
        W.comfy_free()
        cmd = [sys.executable, "tools/comfy_i2v.py", "--image", img, "--workflow", "tools/ltxv_i2v_api.json",
               "--prompt", prompt, "--width", str(a.width), "--height", str(a.height), "--length", str(a.length),
               "--strength", "1.0", "--seed", str(a.seed), "--out", str(dst.relative_to(ROOT))]
        r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
        res[tag] = {"rc": r.returncode, "sec": round(time.time() - t0, 1), "file": str(dst),
                    "tail": "\n".join((r.stdout + r.stderr).strip().splitlines()[-4:])}
        print(tag, res[tag]["rc"], res[tag]["sec"], "s")
    W.comfy_free()
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
