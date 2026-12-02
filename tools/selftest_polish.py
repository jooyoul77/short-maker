"""Phase 11 자체 점검 (GPU·비디오 인코딩 없음): 바이럴 자막 강조 / 훅 팝업 / 무음 정리 / 상수 / 실물 ASS / edge-tts 속도 비교.
  python tools/selftest_polish.py
"""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from studio.core import timeline  # noqa: E402
from studio.pipeline import highlight, render, scenes, tts  # noqa: E402

FAILS: list[str] = []
INFO: dict = {}


def chk(name: str, cond: bool, extra: str = "") -> None:
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}".rstrip())
    if not cond:
        FAILS.append(name)


def style(**hl) -> dict:
    return {"font": "Malgun Gothic", "size": 80, "primary": "&H00FFFFFF", "outline_color": "&H00000000", "back_color": "&H78000000",
            "border_style": 1, "outline": 6, "shadow": 3, "bold": True, "alignment": 2, "margin_l": 60, "margin_r": 60, "margin_v": 470,
            "highlight": {**{"enabled": True, "scale": 0}, **hl}}


def t1_highlight() -> None:
    st = style()    # scale 0: 크기 태그 없이 색 태그만 (정확한 문자열 비교용)
    r = highlight.markup("가격은 9,300원!", st)
    chk("1-1 가격 강조 + primary 복원", r"{\1c&H0000FFFF&}9,300원{\1c&H00FFFFFF&}" in r, r)
    r = highlight.markup("무조건 종결템", st)
    chk("1-2 키워드 2개 -> 태그 4개", r.count("{") == 4 and r"{\1c&H0000FFFF&}무조건" in r and r"{\1c&H0000FFFF&}종결템" in r, r)
    r = highlight.markup(r"딱 하나면\N9,900원", st)
    a, b = r.split(r"\N")
    chk("1-3 두 줄 각각 태그, 줄 안에서 닫힘", a.count("{") == 2 and b.count("{") == 2 and a.endswith("면") and b.endswith("}"), r)
    chk("1-4 enabled=false -> 입력 그대로", highlight.markup("가격은 9,300원!", style(enabled=False)) == "가격은 9,300원!")
    r = highlight.markup(render.ass_text("괄호 (테스트) {중괄호} 9,300원"), st)
    chk("1-5 ass_text 후 markup: 중괄호 -> ( ), 태그 정상", "(중괄호)" in r and r.count("{") == r.count("}") == 2, r)
    r = highlight.markup(" ".join(f"{i}개" for i in range(1, 9)), st)
    chk("1-6 태그 6쌍 초과 -> 3쌍만", r.count("{") == 6 and "3개" in r.split("{")[-1] + "3개", r)
    r = highlight.markup("딱 하나", style(scale=104))
    chk("1-7 scale 태그 + 복원(fscx100)", r"\fscx104\fscy104" in r and r"\fscx100\fscy100" in r, r)
    chk("1-8 빈 문자열/태그 없는 문장 원문 유지", highlight.markup("", st) == "" and highlight.markup("안녕하세요", st) == "안녕하세요")
    chk("1-9 g/L 앞뒤 영문자면 제외", highlight.markup("Lamp 5Lamp", st) == "Lamp 5Lamp")


def project_dict() -> dict:
    return {"meta": {"width": 1080, "height": 1920, "duration": 12.0, "title": "테스트 상품 9,900원"},
            "subtitle_styles": {"shorts": style(scale=104)},
            "export": {"hook": {"enabled": True, "text": "9,900원! 거품 디스펜서", "seconds": 1.5, "position": "top"}},
            "subtitles": [{"start": 0.0, "end": 2.0, "style": "shorts", "text": "지금 9,300원\n이게 종결템입니다"},
                          {"start": 2.0, "end": 4.0, "style": "shorts", "text": "무조건 딱 하나만 사세요"}]}


def t2_write_ass() -> None:
    out = Path(tempfile.mkdtemp()) / "t.ass"
    render.write_ass(project_dict(), out)
    raw = out.read_bytes()
    txt = raw.decode("utf-8")
    dl = [ln for ln in txt.splitlines() if ln.startswith("Dialogue")]
    hook = [ln for ln in dl if ",Hook," in ln]
    subs = [ln for ln in dl if ",Hook," not in ln]
    chk("2-1 Style: Hook 존재", "Style: Hook," in txt)
    chk("2-2 훅 팝업 태그", bool(hook) and r"\fad(60,180)" in hook[0] and r"\t(0,130,\fscx108\fscy108)" in hook[0] and r"\t(130,260,\fscx100\fscy100)" in hook[0])
    chk("2-3 훅 종료 0:00:01.50", bool(hook) and ",0:00:00.00,0:00:01.50,Hook," in hook[0], hook[0][:60] if hook else "")
    chk("2-4 자막에 \\1c 태그", all(r"\1c" in ln for ln in subs), str(len(subs)))
    chk("2-5 훅에는 \\1c 없음", bool(hook) and r"\1c" not in hook[0])
    chk("2-6 BOM 없음(첫 바이트 '[')", raw[:1] == b"[")
    INFO["ass_sample"] = dl


def write_wav(path: Path, parts: list[tuple[float, bool]]) -> None:
    import math
    sr = 48000
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        for secs, tone in parts:
            n = int(sr * secs)
            if tone:
                buf = b"".join(int(12000 * math.sin(2 * math.pi * 440 * i / sr)).to_bytes(2, "little", signed=True) * 2 for i in range(n))
            else:
                buf = b"\x00\x00\x00\x00" * n
            w.writeframes(buf)


def t3_trim() -> None:
    d = Path(tempfile.mkdtemp())
    try:
        w = d / "a.wav"
        write_wav(w, [(1.0, False), (0.6, True), (1.0, False)])
        b, a = tts.trim_silence(w)
        INFO["trim"] = (b, a)
        chk("3-1 trim_silence 1.0s무음+0.6s톤+1.0s무음", abs(b - 2.6) < 0.05 and abs(a - 0.6) <= 0.2 and abs(tts.wav_seconds(w) - a) < 0.01, f"before={b:.2f} after={a:.2f}")
        s = d / "short.wav"
        write_wav(s, [(0.5, False), (0.1, True), (0.5, False)])
        orig = s.read_bytes()
        b2, a2 = tts.trim_silence(s)
        chk("3-2 결과 0.2s 미만이면 원본 유지", s.read_bytes() == orig and a2 == b2, f"{b2:.2f}->{a2:.2f}")
        chk("3-3 임시 .tmp 파일 남지 않음", not list(d.glob("*.tmp.wav")))
    except Exception as e:
        chk("3 trim_silence 실행", False, f"{type(e).__name__}: {e} (ffmpeg 필요)")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t4_consts() -> None:
    chk("4-1 timeline.GAP <= 0.25", timeline.GAP <= 0.25, str(timeline.GAP))
    chk("4-2 scenes.DEFAULT_RATE == +15%", scenes.DEFAULT_RATE == "+15%")
    chk("4-3 HOOK_DEFAULT seconds == 1.5", render.HOOK_DEFAULT["seconds"] == 1.5)


def t5_real_ass() -> None:
    f = ROOT / "kits" / "mop" / "project.json"
    out = ROOT / "output" / "_selftest" / "mop_viral.ass"
    from studio import presets
    if f.exists():
        p = json.loads(f.read_text(encoding="utf-8"))   # 읽기만 한다
        p, _ = presets.apply_many(p, subtitle="viral", export="viral_30fps")   # 메모리에서만 적용
        src = "kits/mop/project.json (읽기 전용, 프리셋은 메모리에서만 적용)"
    else:
        p, src = project_dict(), "임시 dict (kits/mop/project.json 없음)"
    n = render.write_ass(p, out)
    dl = [ln for ln in out.read_text(encoding="utf-8").splitlines() if ln.startswith("Dialogue")]
    tagged = sum(1 for ln in dl if r"\1c" in ln and ",Hook," not in ln)
    chk("5 실물 ASS 생성", out.exists() and n > 0, f"{src} / 자막 {n}개, 강조 태그 줄 {tagged}개")
    print("   Dialogue 샘플:")
    for ln in dl[:5]:
        print("   ", ln[:150])
    INFO["real_ass"] = dl[:5]


def t6_edge_tts() -> None:
    text = "지금 9,300원, 이게 종결템입니다"
    d = Path(tempfile.mkdtemp())
    try:
        import edge_tts   # noqa: F401
        from studio.pipeline import ffmpeg as ff
        res = {}
        for rate in ("+8%", "+15%"):
            mp3 = d / f"r{rate.strip('+%')}.mp3"
            tts.synth_with_retry(text, "ko-KR-SunHiNeural", rate, mp3)
            res[rate] = ff.probe_duration(mp3)
        INFO["edge"] = res
        print(f"[INFO] 6 edge-tts 실측: +8% = {res['+8%']:.2f}s, +15% = {res['+15%']:.2f}s (차이 {res['+8%'] - res['+15%']:.2f}s)")
    except Exception as e:
        INFO["edge"] = f"건너뜀({type(e).__name__}: {str(e)[:100]})"
        print(f"[SKIP] 6 edge-tts 실측 건너뜀({type(e).__name__}: {str(e)[:100]})")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t7_compile() -> None:
    r = subprocess.run([sys.executable, "-m", "compileall", "-q", "studio", "tools"], cwd=str(ROOT), capture_output=True, text=True)
    chk("7-1 compileall", r.returncode == 0, (r.stdout + r.stderr).strip()[:200])
    node = shutil.which("node")
    if not node:
        print("[SKIP] 7-2 node 없음 - node --check 생략")
        return
    r = subprocess.run([node, "--check", str(ROOT / "studio" / "web" / "app.js")], capture_output=True, text=True)
    chk("7-2 node --check app.js", r.returncode == 0, (r.stderr or "").strip()[:200])


def main() -> int:
    for fn in (t1_highlight, t2_write_ass, t3_trim, t4_consts, t5_real_ass, t6_edge_tts, t7_compile):
        try:
            fn()
        except Exception as e:
            chk(fn.__name__, False, f"{type(e).__name__}: {e}")
    print("ALL PASS" if not FAILS else "FAIL: " + ", ".join(FAILS))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
