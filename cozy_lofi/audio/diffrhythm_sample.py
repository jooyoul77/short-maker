"""DiffRhythm(ASLP-lab, Apache-2.0) 로 코지 로파이 인스트루멘탈 샘플을 뽑는다 (#326 · #329 비교용).

#326 은 기본값(steps 32 · cfg 4.0)으로 뽑았고, #329 는 cfg/steps 를 올려 '먹먹함'이 잡히는지 본다.
주의: 원본 `infer/infer.py` 의 `inference()` 는 steps=32 · cfg_strength=4.0 을 함수 안에 박아 두어
인자로 바꿀 수 없다. 그래서 같은 호출을 이 파일의 `sample_song()` 에서 직접 하되 steps/cfg 만 인자로 받는다
(디코드·피크 정규화 순서는 원본과 같다).

실행 예:
  D:\\tools\\DiffRhythm\\.venv\\Scripts\\python.exe cozy_lofi\\audio\\diffrhythm_sample.py \
      --seeds 7901 7902 --cfg 6.5 --steps 40 --tag tuned \
      --prompts "Lo-fi chillhop, clean Rhodes electric piano, ..." "Jazzhop lo-fi beats, ..."
"""
import argparse, json, os, sys, time
from pathlib import Path

ROOT = r"D:\tools\DiffRhythm"

# 빈 가사 = 인스트루멘탈.
# `infer_utils.parse_lyrics("")` 는 빈 목록을 돌려주고 lrc 토큰이 전부 0 이 된다(가사 없음).
# `[00:00.00] [inst]` 같은 구조 태그를 넣으면 parse_lyrics 가 lyric="[inst]" 로 읽어
# g2p 로 음소화한 뒤 보컬 토큰으로 모델에 들어간다 → 엉뚱한 허밍/발성이 섞일 수 있어 쓰지 않는다.
# 보컬을 누르는 것은 네거티브 스타일 프롬프트(infer/example/vocal.npy) 몫이다.
DEFAULT_PROMPT = ("Lo-fi chillhop, warm Rhodes electric piano, "
                  "soft boom-bap drums, cozy rainy night, relaxing")


def sample_song(cfm, vae, cond, text, start_time, end_frame, song_duration,
                pred_frames, style, neg, steps, cfg, decode_chunked=True):
    """infer.py `inference()` 와 같은 파이프라인, steps/cfg 만 바꿀 수 있게 한 것."""
    import torch
    from einops import rearrange
    from infer_utils import decode_audio

    with torch.inference_mode():
        latents, _ = cfm.sample(
            cond=cond,
            text=text,
            duration=end_frame,
            style_prompt=style,
            max_duration=end_frame,
            song_duration=song_duration,
            negative_style_prompt=neg,
            steps=steps,
            cfg_strength=cfg,
            start_time=start_time,
            latent_pred_segments=pred_frames,
            batch_infer_num=1,
        )
        out = []
        for latent in latents:
            latent = latent.to(torch.float32).transpose(1, 2)  # [b d t]
            audio = decode_audio(latent, vae, chunked=decode_chunked)
            audio = rearrange(audio, "b d n -> d (b n)")
            audio = (audio.to(torch.float32)
                     .div(torch.max(torch.abs(audio)))
                     .clamp(-1, 1)
                     .mul(32767)
                     .to(torch.int16)
                     .cpu())
            out.append(audio)
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--seeds", type=int, nargs="+", default=[7801, 7802])
    ap.add_argument("--audio-length", type=int, default=285,
                    help="95 = DiffRhythm-v1.2-base(95초), 96~285 = v1.2-full")
    ap.add_argument("--tag", default="full")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "samples" / "diffrhythm_raw"))
    ap.add_argument("--prompt", default=DEFAULT_PROMPT, help="모든 시드에 쓸 스타일 프롬프트")
    ap.add_argument("--prompts", nargs="+", default=None,
                    help="시드별 프롬프트(주면 --prompt 보다 우선). 개수는 --seeds 와 같게")
    ap.add_argument("--cfg", type=float, default=4.0, help="cfg_strength (원본 기본 4.0)")
    ap.add_argument("--steps", type=int, default=32, help="확산 스텝 (원본 기본 32)")
    a = ap.parse_args()
    if a.prompts and len(a.prompts) != len(a.seeds):
        raise SystemExit(f"--prompts 개수({len(a.prompts)})와 --seeds 개수({len(a.seeds)})가 다르다")
    prompts = a.prompts or [a.prompt] * len(a.seeds)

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
    from infer_utils import (get_lrc_token, get_negative_style_prompt,
                             get_reference_latent, get_style_prompt, prepare_model)

    max_frames = 2048 if a.audio_length == 95 else 6144
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    cfm, tok, muq, vae = prepare_model(max_frames, dev)
    # 가사 없음 = 인스트루멘탈(빈 lrc → all-zero 토큰) + 네거티브 스타일 프롬프트가 보컬을 누른다
    text, start_time, end_frame, song_duration = get_lrc_token(max_frames, "", tok, a.audio_length, dev)
    neg = get_negative_style_prompt(dev)
    cond, pred_frames = get_reference_latent(dev, max_frames, False, None, None, vae)
    out.mkdir(parents=True, exist_ok=True)
    for seed, prompt in zip(a.seeds, prompts):
        style = get_style_prompt(muq, prompt=prompt)
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
        t0 = time.time()
        songs = sample_song(cfm, vae, cond, text, start_time, end_frame, song_duration,
                            pred_frames, style, neg, a.steps, a.cfg)
        p = out / f"seed{seed}_{a.tag}.wav"
        torchaudio.save(str(p), songs[0], sample_rate=44100)
        print(json.dumps({"seed": seed, "path": str(p), "seconds": round(time.time() - t0, 1),
                          "length": round(songs[0].shape[-1] / 44100, 2),
                          "steps": a.steps, "cfg": a.cfg, "prompt": prompt,
                          "vram_peak_gb": (round(torch.cuda.max_memory_allocated() / 1e9, 2)
                                           if torch.cuda.is_available() else None)},
                         ensure_ascii=False), flush=True)
    print("[diffrhythm] done")


if __name__ == "__main__":
    main()
