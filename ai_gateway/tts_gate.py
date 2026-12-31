import re
import numpy as np

HANGUL_NUMS = "영공일이삼사오육칠팔구십백천만"

def _get_snippet(line, start, end):
    s = max(0, start - 10)
    e = min(len(line), end + 10)
    return line[s:e]

_PARTICLES = ("으로", "까지", "부터", "가량", "로", "이", "가", "은", "는", "을", "를", "에", "와", "과", "도", "만")


def _decimal_tail_zero(line, start):
    """'점' 뒤(start)에 이어지는 한글 숫자 낱말들의 마지막 글자가 공/영 이면 그 끝 위치, 아니면 None."""
    last, end, pos = "", start, start
    while True:
        m = re.compile(r"\s*([가-힣]+)").match(line, pos)
        if not m:
            break
        tok, core, stripped = m.group(1), m.group(1), False
        for p in _PARTICLES:
            if tok.endswith(p) and len(tok) > len(p):
                core, stripped = tok[: -len(p)], True
                break
        if not core or any(c not in HANGUL_NUMS for c in core):
            break
        last, end, pos = core[-1], m.end(), m.end()
        if stripped:
            break
    return end if last in ("공", "영") else None


def lint_tts_text(lines):
    issues = []
    unspaced_pattern = re.compile(rf"(?<=[{HANGUL_NUMS}])점|점(?=[{HANGUL_NUMS}])")
    for idx, line in enumerate(lines, 1):
        for m in unspaced_pattern.finditer(line):
            issues.append({"code": "unspaced_decimal", "line": idx, "snippet": _get_snippet(line, m.start(), m.end())})
        for m in re.finditer("점", line):
            end = _decimal_tail_zero(line, m.end())
            if end is not None:
                issues.append({"code": "trailing_zero", "line": idx, "snippet": _get_snippet(line, m.start(), end)})
    return issues


def ending_clipped(script, stt):
    if not stt:
        return True
        
    # 한글과 숫자만 남김
    script_clean = re.sub(r'[^0-9가-힣]', '', script)
    stt_clean = re.sub(r'[^0-9가-힣]', '', stt)
    
    if len(script_clean) < 2:
        target_suffix = script_clean
    else:
        target_suffix = script_clean[-2:]
        
    if not target_suffix:
        return False
        
    return not stt_clean.endswith(target_suffix)

def tail_abrupt(samples, sr, tail_ms=60, ratio=0.35):
    if samples is None or len(samples) == 0:
        return False
        
    samples = np.asarray(samples, dtype=float)
    win_size = int(sr * 0.01) # 10ms 윈도우
    if win_size <= 0:
        return False
        
    # 전체 RMS 계산 (10ms 단위)
    n_frames = len(samples) // win_size
    if n_frames == 0:
        # 전체 길이가 10ms 미만인 경우
        rms_all = np.sqrt(np.mean(samples**2)) if len(samples) > 0 else 0.0
        max_rms = rms_all
        tail_rms = rms_all
    else:
        trimmed = samples[:n_frames * win_size]
        frames = trimmed.reshape(n_frames, win_size)
        rms_per_frame = np.sqrt(np.mean(frames**2, axis=1))
        
        max_rms = np.max(rms_per_frame) if len(rms_per_frame) > 0 else 0.0
        
        # tail_ms 구간 (마지막 tail_ms)
        tail_frames_count = max(1, int(tail_ms / 10))
        tail_slice = rms_per_frame[-tail_frames_count:]
        tail_rms = np.mean(tail_slice) if len(tail_slice) > 0 else 0.0
        
    if max_rms == 0:
        return False
        
    return bool((tail_rms / max_rms) > ratio)

def check_paragraph(script, *, stt, samples, sr):
    problems = set()
    
    # 1. 린트 체크
    lints = lint_tts_text([script])
    for item in lints:
        problems.add(item["code"])
        
    # 2. ending_clipped 체크
    if ending_clipped(script, stt):
        problems.add("ending_clipped")
        
    # 3. tail_abrupt 체크
    if tail_abrupt(samples, sr):
        problems.add("tail_abrupt")
        
    prob_list = list(problems)
    return {
        "ok": len(prob_list) == 0,
        "problems": prob_list
    }
