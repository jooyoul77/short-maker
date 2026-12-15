"""ACE-Step 1.5 로 코지 로파이 인스트루멘탈 샘플을 뽑는다 (#323 비교용).
실행: D:\\tools\\ACE-Step-1.5\\.venv\\Scripts\\python.exe cozy_lofi\\audio\\acestep_sample.py --seeds 7801 7802
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, r"D:\tools\ACE-Step-1.5")  # editable 설치가 없을 때 대비
from acestep.handler import AceStepHandler
from acestep.llm_inference import LLMHandler
from acestep.inference import GenerationParams, GenerationConfig, generate_music

ROOT = Path(r"D:\tools\ACE-Step-1.5")
CAPTION = ("lo-fi chillhop, warm Rhodes electric piano, soft boom-bap drums, "
           "subtle forest rain and night crickets ambience, cozy, relaxing, nostalgic")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "samples" / "acestep_raw"))
    ap.add_argument("--seeds", type=int, nargs="+", default=[7801, 7802])
    ap.add_argument("--backend", default="vllm", choices=["vllm", "pt"])
    ap.add_argument("--lm", default="acestep-5Hz-lm-1.7B")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    dit = AceStepHandler()
    msg, ok = dit.initialize_service(project_root=a.root, config_path="acestep-v15-turbo", device="cuda",
                                     offload_to_cpu=True, quantization="int8_weight_only")
    print("[acestep] dit:", msg, ok)
    llm = LLMHandler()
    msg, ok = llm.initialize(checkpoint_dir=str(Path(a.root) / "checkpoints"), lm_model_path=a.lm,
                             backend=a.backend, device="cuda", offload_to_cpu=True)
    print("[acestep] llm:", msg, ok)
    for i, seed in enumerate(a.seeds, 1):
        params = GenerationParams(
            task_type="text2music", caption=CAPTION, lyrics="[Instrumental]", instrumental=True,
            vocal_language="unknown", bpm=78, keyscale="", timesignature="", duration=120.0,
            inference_steps=8, shift=3.0, guidance_scale=1.0, seed=seed,
            thinking=True, use_cot_metas=True, use_cot_caption=True, use_cot_lyrics=False, use_cot_language=False,
        )
        cfg = GenerationConfig(batch_size=1, audio_format="wav", use_random_seed=False, seeds=[seed])
        t0 = time.time()
        r = generate_music(dit, llm, params, cfg, save_dir=str(out / f"take{i}"))
        if not r.success:
            print(f"[acestep] seed {seed} 실패: {r.error}")
            raise SystemExit(1)
        for au in r.audios:
            print(json.dumps({"seed": seed, "path": au["path"], "seconds": round(time.time() - t0, 1),
                              "sr": au.get("sample_rate")}, ensure_ascii=False))
    print("[acestep] done")


if __name__ == "__main__":
    main()
