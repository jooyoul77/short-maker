"""DiffRhythm(ASLP-lab, Apache-2.0) 로 코지 로파이 인스트루멘탈 샘플을 뽑는다 (#326 비교용).
실행: D:\tools\DiffRhythm\.venv\Scripts\python.exe cozy_lofi\audio\diffrhythm_sample.py --seeds 7801 7802 --audio-length 285 --tag full
"""
import argparse, json, os, sys, time
from pathlib import Path

ROOT = r"D:\tools\DiffRhythm"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--seeds", type=int, nargs="+", default=[7801, 7802])
    ap.add_argument("--audio-length", type=int, default=285,
                    help="95 = DiffRhythm-v1.2-base(95초), 96~285 = v1.2-full")
    ap.add_argument("--tag", default="full")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "samples" / "diffrhythm_raw"))
    ap.add_argument("--prompt", default=("Lo-fi chillhop, warm Rhodes electric piano, "
                                         "soft boom-bap drums, cozy rainy night, relaxing"))
    a = ap.parse_args()
    out = Path(a.out).resolve()
    root = Path(a.root)
    os.chdir(root)  # config/, infer/example/vocal.npy 가 cwd 기준 상대경로
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "infer"))

    import espeakng_loader
    os.environ["PHONEMIZER_ESPEAK_LIBRARY"] = str(espeakng_loader.get_library_path())
    from phonemizer.backend.espeak.wrapper import EspeakWrapper
    os.environ.setdefault("ESPEAK_DATA_PATH", str(espeakng_loader.get_data_path()))  # 휠 DLL 의 하드코딩 경로 우회
    EspeakWrapper.set_library(os.environ["PHONEMIZER_ESPEAK_LIBRARY"])

    import torch, torchaudio
    from infer import inference
    from infer_utils import (get_lrc_token, get_negative_style_prompt,
                             get_reference_latent, get_style_prompt, prepare_model)

    max_frames = 2048 if a.audio_length == 95 else 6144
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    cfm, tok, muq, vae = prepare_model(max_frames, dev)
    # 가사 없음 = 인스트루멘탈(빈 lrc) + 네거티브 스타일 프롬프트가 보컬을 누른다
    text, start_time, end_frame, song_duration = get_lrc_token(max_frames, "", tok, a.audio_length, dev)
    style = get_style_prompt(muq, prompt=a.prompt)
    neg = get_negative_style_prompt(dev)
    cond, pred_frames = get_reference_latent(dev, max_frames, False, None, None, vae)
    out.mkdir(parents=True, exist_ok=True)
    for seed in a.seeds:
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        t0 = time.time()
        songs = inference(cfm_model=cfm, vae_model=vae, cond=cond, text=text, duration=end_frame,
                          style_prompt=style, negative_style_prompt=neg, start_time=start_time,
                          pred_frames=pred_frames, batch_infer_num=1,
                          song_duration=song_duration, chunked=True)
        p = out / f"seed{seed}_{a.tag}.wav"
        torchaudio.save(str(p), songs[0], sample_rate=44100)
        print(json.dumps({"seed": seed, "path": str(p), "seconds": round(time.time() - t0, 1),
                          "length": round(songs[0].shape[-1] / 44100, 2),
                          "vram_peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)},
                         ensure_ascii=False), flush=True)
    print("[diffrhythm] done")


if __name__ == "__main__":
    main()
