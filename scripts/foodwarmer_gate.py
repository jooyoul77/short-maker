import os
import sys
from pathlib import Path
import json
import re
import difflib
import numpy as np
import scipy.signal as signal
from scipy.ndimage import uniform_filter1d
from scipy.io import wavfile as _wf

sys.path.insert(0, r"D:/shorts-maker")
from ai_gateway import kinetic_subs as ks

VOX = Path(os.environ.get("FW_WD", r"D:/shorts-maker/work/foodwarmer_v4")) / "vox"
tts_text_path = VOX / "tts_text.txt"
meta_path = VOX / "meta.json"

if not tts_text_path.exists() or not meta_path.exists():
    print("Required files not found in VOX")
    sys.exit(1)

with open(tts_text_path, "r", encoding="utf-8") as f:
    lines = [line.strip() for line in f if line.strip()]

with open(meta_path, "r", encoding="utf-8") as f:
    meta = json.load(f)
sr = meta.get("sr", 24000)

def normalize_text(text):
    return re.sub(r'[\s,\.\!\?\-\~\'\"]+', '', text)

def compute_rms_db(audio):
    rms = np.sqrt(np.mean(audio**2))
    if rms < 1e-8:
        return -100.0
    return 20 * np.log10(rms)

results = []
all_pass = True

for i, text in enumerate(lines):
    target_norm = normalize_text(text)
    attempt_records = []
    best_candidate = None
    
    for k in range(9):
        wav_path = VOX / f"raw_{i}_{k}.wav"
        if not wav_path.exists():
            attempt_records.append({
                "k": k, "ratio": 0.0, "ok": False, "reasons": ["file_not_found"]
            })
            continue
            
        try:
            file_sr, audio = _wf.read(str(wav_path)); audio = audio.astype("float32") / (32768.0 if audio.dtype.kind == "i" else 1.0)
            if audio.ndim > 1:
                audio = np.mean(audio, axis=1)
        except Exception as e:
            attempt_records.append({
                "k": k, "ratio": 0.0, "ok": False, "reasons": [str(e)]
            })
            continue
            
        dur = len(audio) / file_sr
        reasons = []
        
        # 1) STT
        try:
            words = ks.transcribe_words(str(wav_path), model_size="small")
            stt_str = "".join([w.get("word", "") for w in words])
            from studio.pipeline.number_ko import normalize_tts_text as _ntt
            stt_norm = normalize_text(_ntt(stt_str))
            ratio = difflib.SequenceMatcher(None, target_norm, stt_norm).ratio()
        except Exception:
            ratio = 0.0
            stt_norm = ""
            
        if ratio < 0.85:
            reasons.append(f"stt_ratio_{ratio:.2f}<0.85")
            
        # Frame analysis (10ms)
        frame_length = int(file_sr * 0.01)
        if frame_length <= 0:
            frame_length = 240
        num_frames = len(audio) // frame_length
        if num_frames == 0:
            attempt_records.append({
                "k": k, "ratio": ratio, "ok": False, "reasons": ["audio_too_short"]
            })
            continue
            
        frame_rms_db = np.zeros(num_frames)
        for f_idx in range(num_frames):
            frame = audio[f_idx * frame_length : (f_idx + 1) * frame_length]
            frame_rms_db[f_idx] = compute_rms_db(frame)
            
        p95_db = np.percentile(frame_rms_db, 95)
        
        # 2) Start delay
        threshold_db = p95_db - 30
        active_frames = np.where(frame_rms_db > threshold_db)[0]
        if len(active_frames) > 0:
            start_time = active_frames[0] * 0.01
        else:
            start_time = dur
            
        if start_time > 0.35:
            reasons.append(f"start_delay_{start_time:.2f}s>0.35s")
            
        # 3) Tail gap & End silence
        if len(active_frames) > 0:
            last_active_time = (active_frames[-1] + 1) * 0.01
            tail_gap = dur - last_active_time
        else:
            tail_gap = 0.0
            
        if tail_gap < 0.06:
            reasons.append(f"tail_gap_{tail_gap:.2f}s<0.06s")
            
        tail_sample_len = int(file_sr * 0.03)
        if len(audio) >= tail_sample_len:
            tail_audio = audio[-tail_sample_len:]
        else:
            tail_audio = audio
        tail_db = compute_rms_db(tail_audio)
        
        if tail_db > p95_db - 35:
            reasons.append(f"tail_db_{tail_db:.1f}>p95-35")
            
        # 5) Duration
        if not (0.6 <= dur <= 8.0):
            reasons.append(f"dur_{dur:.2f}s_out_of_range")
            
        # 4) Breath analysis (2-8kHz outside active speech with 80ms protection)
        mask = np.zeros(num_frames, dtype=bool)
        if len(active_frames) > 0:
            protect_frames = int(0.08 / 0.01)
            start_f = max(0, active_frames[0] - protect_frames)
            end_f = min(num_frames, active_frames[-1] + 1 + protect_frames)
            mask[start_f:end_f] = True
            
        breath_frames = np.where(~mask)[0]
        if len(breath_frames) > 0:
            breath_audio_parts = [audio[bf * frame_length : (bf + 1) * frame_length] for bf in breath_frames]
            breath_audio = np.concatenate(breath_audio_parts)
        else:
            breath_audio = np.array([], dtype=np.float32)
            
        sos = signal.butter(4, [2000, 8000], btype='bandpass', fs=file_sr, output='sos')
        if len(breath_audio) > file_sr * 0.01:
            filtered_breath_before = signal.sosfiltfilt(sos, breath_audio)
            breath_before_db = compute_rms_db(filtered_breath_before)
        else:
            breath_before_db = -100.0
            
        # Simulate after suppression for report
        if len(audio) > file_sr * 0.01:
            full_filtered = signal.sosfiltfilt(sos, audio)
            full_mask = np.zeros(len(audio), dtype=float)
            if len(active_frames) > 0:
                p_s = max(0, int((active_frames[0] * 0.01 - 0.08) * file_sr))
                p_e = min(len(audio), int((active_frames[-1] * 0.01 + 0.01 + 0.08) * file_sr))
                full_mask[p_s:p_e] = 1.0
            else:
                full_mask[:] = 0.0
                
            smooth_win = int(0.04 * file_sr)
            if smooth_win > 0:
                full_mask = uniform_filter1d(full_mask, size=smooth_win)
                
            g = full_mask
            y_sim = audio - full_filtered * (1 - g)
            if len(breath_frames) > 0:
                sim_breath_parts = [y_sim[bf * frame_length : (bf + 1) * frame_length] for bf in breath_frames]
                sim_breath = np.concatenate(sim_breath_parts)
                filtered_breath_after = signal.sosfiltfilt(sos, sim_breath)
                breath_after_db = compute_rms_db(filtered_breath_after)
            else:
                breath_after_db = -100.0
        else:
            breath_after_db = -100.0
            
        ok = len(reasons) == 0
        attempt_records.append({
            "k": k,
            "ratio": ratio,
            "ok": ok,
            "reasons": reasons,
            "audio": audio,
            "file_sr": file_sr,
            "active_frames": active_frames,
            "breath_before_db": breath_before_db,
            "breath_after_db": breath_after_db
        })
        
    passed_attempts = [a for a in attempt_records if a["ok"]]
    if passed_attempts:
        passed_attempts.sort(key=lambda x: (-x["ratio"], x["k"]))
        chosen = passed_attempts[0]
        status = "PASS"
    else:
        all_pass = False
        valid_attempts = [a for a in attempt_records if "audio" in a]
        if valid_attempts:
            valid_attempts.sort(key=lambda x: (-x["ratio"], x["k"]))
            chosen = valid_attempts[0]
        else:
            chosen = attempt_records[0]
            chosen["audio"] = np.zeros(sr, dtype=np.float32)
            chosen["file_sr"] = sr
            chosen["active_frames"] = []
            chosen["breath_before_db"] = -100.0
            chosen["breath_after_db"] = -100.0
        status = "FAIL"
        
    # Process chosen audio
    audio_c = chosen["audio"]
    c_sr = chosen["file_sr"]
    active_frames = chosen.get("active_frames", [])
    
    sos = signal.butter(4, [2000, 8000], btype='bandpass', fs=c_sr, output='sos')
    full_filtered = signal.sosfiltfilt(sos, audio_c)
    
    full_mask = np.zeros(len(audio_c), dtype=float)
    if len(active_frames) > 0:
        p_s = max(0, int((active_frames[0] * 0.01 - 0.08) * c_sr))
        p_e = min(len(audio_c), int((active_frames[-1] * 0.01 + 0.01 + 0.08) * c_sr))
        full_mask[p_s:p_e] = 1.0
    else:
        full_mask[:] = 0.0
        
    smooth_win = int(0.04 * c_sr)
    if smooth_win > 0:
        full_mask = uniform_filter1d(full_mask, size=smooth_win)
        
    g = full_mask
    # 24dB attenuation outside mask means factor is 10^(-24/20) approx 0.0631
    # y = x - band * (1 - g) * attenuation_factor
    attenuation = 10.0 ** (-24 / 20.0)
    y = audio_c - full_filtered * (1.0 - g) * (1.0 - attenuation)
    
    # 15ms linear fade in/out
    fade_len = int(0.015 * c_sr)
    if len(y) >= 2 * fade_len:
        fade_in = np.linspace(0.0, 1.0, fade_len)
        fade_out = np.linspace(1.0, 0.0, fade_len)
        y[:fade_len] *= fade_in
        _h = int(c_sr * 0.005)  # 말소리 끝 = 5ms RMS 가 최대의 5% 이상인 마지막 프레임. 그 뒤 잡음 조각은 잘라 낸다(공식 audio_defects 대응)
        _n = len(y) // _h
        _r = np.sqrt((y[:_n * _h].reshape(_n, _h) ** 2).mean(1))
        _sp = np.where(_r > 0.05 * _r.max())[0]
        _end = min(len(y), (int(_sp[-1]) + 1) * _h + int(0.01 * c_sr)) if len(_sp) else len(y)
        _lvl = float(_r[_sp[-1]] / _r.max()) if len(_sp) else 0.0
        _hard = _lvl > 0.12  # 말소리가 큰 채로 끝나면(모델이 말끝을 자른 경우) 60ms 제곱 페이드, 부드럽게 끝나면 15ms
        _fo = min(int((0.06 if _hard else 0.015) * c_sr), _end)
        _g = np.linspace(1.0, 0.0, _fo)
        y[_end - _fo:_end] *= (_g ** 2 if _hard else _g)
        y[_end:] = 0.0
        
    # Ensure silence floor <= -45dB (soft clip/gate low parts if needed, or keep as is since breath/noise suppressed)
    out_wav_path = VOX / f"gate_{i}.wav"
    _wf.write(str(out_wav_path), c_sr, (np.clip(y, -1, 1) * 32767).astype('int16'))
    
    # Compute final metrics for report
    dur = len(audio_c) / c_sr
    if len(active_frames) > 0:
        start_delay = active_frames[0] * 0.01
        tail_gap = dur - (active_frames[-1] + 1) * 0.01
    else:
        start_delay = dur
        tail_gap = 0.0
        
    attempts_clean = []
    for a in attempt_records:
        attempts_clean.append({
            "k": a["k"],
            "ratio": a["ratio"],
            "ok": a["ok"],
            "reasons": a["reasons"]
        })
        
    results.append({
        "i": i,
        "text": text,
        "chosen_k": chosen["k"],
        "status": status,
        "ratio": chosen["ratio"],
        "start_delay": round(start_delay, 3),
        "tail_gap": round(tail_gap, 3),
        "dur": round(dur, 3),
        "breath_before_db": round(chosen.get("breath_before_db", -100.0), 1),
        "breath_after_db": round(chosen.get("breath_after_db", -100.0), 1),
        "attempts": attempts_clean
    })
    
    print(f"Line {i}: status={status}, chosen_k={chosen['k']}, ratio={chosen['ratio']:.2f}")

report = {
    "all_pass": all_pass,
    "results": results
}

report_path = VOX / "report.json"
with open(report_path, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print(f"all_pass: {all_pass}")
if not all_pass:
    sys.exit(2)
