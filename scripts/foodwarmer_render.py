import sys, os, subprocess, json, re
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from PIL import Image

WD = Path(os.environ.get("FW_WD", r"D:/shorts-maker/work/foodwarmer_v4"))
VOX = WD / "vox"
FRAMES_DIR = WD / "frames"
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.append(str(SCRIPTS_DIR))
sys.path.append(r"D:/shorts-maker")

from foodwarmer_sian import render_cut, CUT_CONFIGS, IMG_DIR
V5 = os.environ.get("FW_V5") == "1"
if V5:
    from foodwarmer_sian_v5 import custom_render_cut, CUTS as V5_CUTS
from ai_gateway import kinetic_subs as ks

def run_ff(cmd, cwd=None):
    res = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        print(res.stderr[-1500:])
        sys.exit(1)
    return res

script_lines = (VOX / "script.txt").read_text(encoding="utf-8").strip().splitlines()

d_list = []
wav_paths = []
for i in range(len(script_lines)):
    wpath = VOX / f"gate_{i}.wav"
    wav_paths.append(wpath)
    sr, data = wavfile.read(wpath)
    if data.dtype != np.int16:
        data = (data / np.max(np.abs(data)) * 32767).astype(np.int16)
    d_list.append(len(data) / sr)

GAP = 0.30
cuts = []
span = 0.0
for i, d in enumerate(d_list):
    dur = d + GAP if i < len(d_list) - 1 else d + 0.6
    cuts.append((span, dur, d))
    span += dur

FRAMES_DIR.mkdir(exist_ok=True)
for _f in FRAMES_DIR.glob('*.png'):
    _f.unlink()
clip_paths = []
for i in range(len(script_lines)):
    c_cfg = CUT_CONFIGS[i] if not V5 else None
    if V5:
        _n, _ph, _cr, _eff = V5_CUTS[i]
        img = custom_render_cut(_n, "", _ph, _cr, _eff)
    else:
        img = render_cut(i+1, "", IMG_DIR / f"{c_cfg[1]}.jpg", c_cfg[2], show_safe_area=False, show_number=False)
    w, h = img.size
    d_frames = int(cuts[i][1] * 30)
    clip_frames = []
    
    for f in range(d_frames):
        ratio = f / max(1, d_frames - 1)
        if i % 2 == 0:
            scale = 1.0 + 0.06 * ratio
        else:
            scale = 1.06 - 0.06 * ratio
        
        cx, cy = w / 2, h / 2
        if V5 and "steam" in _eff:
            img = custom_render_cut(_n, "", _ph, _cr, _eff, phase=(f / 30.0 % 2.0) / 2.0)
        frame = img.transform((w, h), Image.AFFINE, (1 / scale, 0, cx - cx / scale, 0, 1 / scale, cy - cy / scale), resample=Image.Resampling.BICUBIC)

        fpath = FRAMES_DIR / f"c{i}_{f:04d}.png"
        frame.save(fpath)
        clip_frames.append(fpath)
    
    c_mp4 = WD / f"clip_{i}.mp4"
    pat = str(FRAMES_DIR / f"c{i}_%04d.png")
    run_ff(["ffmpeg", "-y", "-framerate", "30", "-i", pat, "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-vf", "fade=t=in:st=0:d=0.10", str(c_mp4)])
    clip_paths.append(c_mp4)

list_txt = WD / "list.txt"
list_txt.write_text("\n".join([f"file '{p.name}'" for p in clip_paths]), encoding="utf-8")
silent_mp4 = WD / "silent.mp4"
run_ff(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_txt), "-c", "copy", str(silent_mp4)])

vox_filters = []
inputs = []
for i, wpath in enumerate(wav_paths):
    inputs.extend(["-i", str(wpath)])
    d_target = cuts[i][1]
    vox_filters.append(f"[{i}:a]aresample=48000,apad=whole_dur={d_target}[a{i}]")

concat_inputs = "".join([f"[a{i}]" for i in range(len(wav_paths))])
vox_filters.append(f"{concat_inputs}concat=n={len(wav_paths)}:v=0:a=1[concat_a]")
mix_wav = WD / "voice_mix.wav"
run_ff(["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(vox_filters), "-map", "[concat_a]", str(mix_wav)])

probe = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(mix_wav)], stdout=subprocess.PIPE, text=True)
pdata = json.loads(probe.stdout)
loud_res = subprocess.run(["ffmpeg", "-i", str(mix_wav), "-af", "loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-"], stderr=subprocess.PIPE, text=True)
loud_json = json.loads(loud_res.stderr[loud_res.stderr.rindex("{"):loud_res.stderr.rindex("}") + 1])

measured_i = loud_json["input_i"]
measured_tp = loud_json["input_tp"]
measured_lra = loud_json["input_lra"]
measured_thresh = loud_json["input_thresh"]
target_offset = loud_json["target_offset"]

voice_wav = WD / "voice.wav"
norm_filter = f"loudnorm=I=-14:TP=-1.5:LRA=9:measured_I={measured_i}:measured_TP={measured_tp}:measured_LRA={measured_lra}:measured_thresh={measured_thresh}:offset={target_offset}"
run_ff(["ffmpeg", "-y", "-i", str(mix_wav), "-af", norm_filter, "-ar", "48000", str(voice_wav)])

ass_lines = [
    "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "ScaledBorderAndShadow: yes", "",
    "[V4+ Styles]", "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    "Style: S,Malgun Gothic,64,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,0,2,40,40,455,1", "",
    "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
]

srt_lines = []
max_len = 0

def format_time_ass(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def format_time_srt(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

highlight_pattern = re.compile(r"1,000|1,783|천|두 시간|안 밀리고|터치|돌돌|설명란|고정댓글")

for i, line_text in enumerate(script_lines):
    start_time = cuts[i][0] + max(0.0, ks.align_to_script(ks.transcribe_words(str(VOX/f"gate_{i}.wav"), model_size="small"), line_text)[0]["start"] - 0.05) if ks.align_to_script(ks.transcribe_words(str(VOX/f"gate_{i}.wav"), model_size="small"), line_text) else cuts[i][0]
    end_time = cuts[i][0] + cuts[i][2] + 0.25
    
    words = line_text.split()
    lines_formatted = []
    curr_line = ""
    for w in words:
        if len(curr_line) + len(w) + 1 <= 12:
            curr_line = (curr_line + " " + w).strip()
        else:
            lines_formatted.append(curr_line)
            curr_line = w
    if curr_line:
        lines_formatted.append(curr_line)
    
    joined_text = "\\N".join(lines_formatted)
    for lt in lines_formatted:
        if len(lt) > max_len:
            max_len = len(lt)
            
    match = highlight_pattern.search(line_text)
    if match:
        target = match.group(0)
        highlighted = line_text.replace(target, f"{{\\c&H004AD5FF&}}{target}{{\\c&H00FFFFFF&}}", 1)
        # Re-apply line wrap logic for highlighted text if needed, or simplify
        display_text = "\\N".join([l if target not in l else l.replace(target, f"{{\\c&H004AD5FF&}}{target}{{\\c&H00FFFFFF&}}") for l in lines_formatted])
    else:
        words_all = line_text.split()
        if words_all:
            longest = max(words_all, key=len)
            display_text = "\\N".join([l if longest not in l else l.replace(longest, f"{{\\c&H004AD5FF&}}{longest}{{\\c&H00FFFFFF&}}") for l in lines_formatted])
        else:
            display_text = joined_text

    ass_lines.append(f"Dialogue: 0,{format_time_ass(start_time)},{format_time_ass(end_time)},S,,0,0,0,,{display_text}")
    srt_lines.append(f"{i+1}\n{format_time_srt(start_time)} --> {format_time_srt(end_time)}\n{joined_text}\n")

(WD / "subs.ass").write_text("\n".join(ass_lines), encoding="utf-8-sig")
(WD / "subs.srt").write_text("\n".join(srt_lines), encoding="utf-8")

final_mp4 = WD / "foodwarmer_v5.mp4"
run_ff([
    "ffmpeg", "-y",
    "-i", str(silent_mp4),
    "-i", str(voice_wav),
    "-vf", "subtitles=subs.ass",
    "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
    "-shortest", "-movflags", "+faststart",
    str(final_mp4)
], cwd=str(WD))

print(f"총 길이: {span:.2f}초 | 자막 최장 글자수: {max_len} | 컷 수: {len(script_lines)}")

