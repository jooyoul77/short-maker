"""제품 쇼츠 '실사진 포커스 이동 + 음성·자막' 완성본 렌더러 (Phase 72, 작업 지시서 #66).

쿠팡 제품 쇼츠의 기본 파이프라인. AI 동영상(Wan 2.2/LTX I2V)·RIFE 를 전혀 쓰지 않는다.

  정지 사진(실제 상품 사진 우선, 부족한 장면만 FLUX.2 klein 4B 50mm 무인물 제품 컷)
  → 카메라 포커스 이동(줌인·좌우 패닝·디테일 크롭) · 쿠팡 리듬 컷(첫 컷 0.9~1.2초 · 본문 1.2~1.6초)
  → Qwen3-TTS 소희 내레이션 + 아나운서 방송 EQ 마스터링(-14 LUFS)
  → faster-whisper 단어 타임스탬프 동적 강조 자막(kinetic_subs, 큼직한 9:16 중앙)
  → 컷 전환 2번에 1번 kitchen_snap(-13 dB) → 1080x1920 30fps MP4 + 커버 + 리포트

주문서 (기존 product_short 키 + 아래):
  "real_photo_mode": true,
  "reference_images": [{"id": "full", "path": "kits/x/photos/1.jpg", "focus": [[0.5, 0.4]]}, "https://...jpg"],
  "stills": [{"id": "blade", "prompt": "(영문, 사람·손 없이 제품만)", "focus": [[0.5, 0.35]], "seed": 7}],
  "shot_plan": [{"match": "쓱 밀면", "visuals": ["blade", "full"]}],   # 문장 일부 → 그 문장 동안 쓸 장면 id
  "tts_instruct": "밝고 또렷한 아나운서 톤", "speaker": "Sohee"
  같은 id 가 reference_images 와 stills 에 다 있으면 실제 사진을 쓴다 (정지컷은 부족한 장면만 생성).
  (Phase 73) "external_clips": [{"id": "hand", "path": "dreamina_x.mp4"}] = 드라이브 shorts-queue/clips/ 외부 실사 클립.
  가로면 가운데 9:16, 세로면 6% 안전 크롭으로 워터마크를 빼고 shot_plan 에서 id 로 쓴다 (studio/pipeline/external_clips.py).
  "sfx_kind": "fabric_soft" (담요·침구용 부드러운 효과음), "sfx_gain_db": -15.

  studio\\.venv\\Scripts\\python.exe -m studio.pipeline.focus_short 주문서.json [--no-upload] [--reuse]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from studio.core.paths import ROOT
from studio.pipeline import product_hooks, product_meta
from studio.pipeline import real_photo as rp

W, H, FPS = 1080, 1920, 30
OUT_ROOT = ROOT / "output" / "focus_short"
RENDERED = ROOT / "rendered"
DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
NO_PEOPLE_NEG = ("hands, hand, fingers, arm, person, people, human, woman, man, face, body parts, "
                 "text, letters, words, logo, watermark, label text, blurry, deformed product, melted plastic, "
                 "floating objects, duplicate product, cartoon, illustration, CGI, plastic render, handwriting, notes, "
                 "paper, book, notebook, sticker, wide angle distortion, fisheye, bokeh, blurry background, "
                 "worn, old, aged, yellowed, discolored, frayed, torn edges, loose threads, stained, dirty, damaged")
# 단점·불편 설명 컷에서도 낡음·황변·헤짐·오염·파손 표현 금지 — 항상 깨끗한 새 제품 (주열님 지시 2026-12-20, short_27)
NEW_PRODUCT_RULE = ("always brand-new clean pristine product, even when illustrating a drawback; never worn, "
                    "yellowed, frayed, stained or damaged")
STILL_SUFFIX = ("product only, no people, no hands, empty scene, photorealistic real product photography, "
                "shot on 50mm standard lens, f/8, natural perspective, sharp focus, soft natural daylight, "
                "clean uncluttered surface, vertical 9:16, brand-new clean pristine product, "
                "no text, no letters, no words, no logo")
SUB_STYLE = {"size": 96, "margin_v": 640, "outline": 8, "shadow": 3}      # 큼직한 중앙 강조 자막 (y≈1100~1280)
SUB_MAX_CHARS = 10                                                       # 96px → 화면 폭 기준 한 줄 10자
RECENT_GUARD = 4                                                         # 같은 사진은 앞 4컷 안에 다시 쓰지 않음 (#87)
HOOK_STYLE = {"size": 112, "y": 300}                                   # BRAND §3: 위쪽 15.6%, 노란 굵은 글자


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _ff() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg 가 PATH 에 없습니다.")
    return exe


def _run(args: list[str], cwd: Path | None = None) -> None:
    r = subprocess.run([_ff(), "-y", "-hide_banner", "-loglevel", "error", *args], cwd=str(cwd or ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("ffmpeg 실패: " + r.stderr.strip()[-800:])


def _probe_dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def sentences(narration: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?？])\s+", narration.strip()) if s.strip()]


HOOK_INSTRUCT = ("쇼츠 첫 문장을 치고 들어가는 훅으로, 아주 힘차고 단호하게, 첫 음절부터 최대 음량으로 "
                 "시작해서 빠르게 던지듯, 질문 끝을 살짝 올려서")      # #265 tools/voice_tone_samples.py 와 같은 문장
HOOK_IMPACT = {"voice_hook_impact": True, "voice_hook_boost_db": 3.5, "voice_hook_boost_sec": 1.10,
               "voice_hook_gap_ms": 60, "voice_open_pop": True, "voice_pop_gain_db": -6.0}
POP_SFX = ROOT / "assets" / "sfx" / "plink" / "pop.wav"


def hook_params(order: dict) -> dict:
    """작업 지시서 #266: HOOK_IMPACT(B4 승인값) 위에 주문서 값을 덮는다(형 변환 포함)."""
    hp = dict(HOOK_IMPACT)
    for k, default in HOOK_IMPACT.items():
        v = order.get(k)
        if v is None:
            continue
        if isinstance(default, bool):
            hp[k] = v if isinstance(v, bool) else str(v).strip().lower() not in ("false", "0", "no", "off", "")
        elif isinstance(default, int):
            hp[k] = int(float(v))
        else:
            hp[k] = float(v)
    return hp


def split_hook(spoken: str, hook_text: str | None) -> tuple[str, str] | None:
    """읽을 대본에서 (훅 문장, 본문) 을 나눈다. 못 나누면 None(= 분리 안 함, 지금 동작)."""
    spoken = spoken.strip()
    ht = (hook_text or "").strip()
    hook = ht if ht and spoken.startswith(ht) else (sentences(spoken) or [""])[0]
    body = spoken[len(hook):].strip()
    if not hook or not body or len(hook) > 45 or hook[-1] not in ".!?？":
        return None
    return hook, body


def _concat_gap(a: Path, b: Path, out: Path, gap_ms: int) -> None:
    gap = max(int(gap_ms), 0) / 1000
    fc = (f"[0:a]aresample=48000,aformat=channel_layouts=mono,apad=pad_dur={gap:.3f}[h];"
          "[1:a]aresample=48000,aformat=channel_layouts=mono[b];[h][b]concat=n=2:v=0:a=1[o]")
    _run(["-i", str(a), "-i", str(b), "-filter_complex", fc, "-map", "[o]",
          "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(out)])


def _trim_pcm(wav: Path, keep_lead_ms: float = 0.0, keep_tail_ms: float = 80.0, thresh_db: float = -45.0) -> dict:
    """16bit 모노 PCM 을 샘플 단위로 앞뒤 무음 트림(silenceremove 는 0.00초 시작을 보장하지 못했다)."""
    import array
    import wave
    with wave.open(str(wav)) as w:
        ch, sw, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())
    if ch != 1 or sw != 2:
        raise ValueError("16bit 모노 PCM 만 지원")
    a = array.array("h")
    a.frombytes(frames)
    th = int(32768 * 10 ** (thresh_db / 20))
    idx = [i for i, v in enumerate(a) if abs(v) > th]
    if not idx:
        return {"lead_silence": 0.0, "trimmed": False, "seconds": len(a) / rate}
    first = max(idx[0] - int(rate * keep_lead_ms / 1000), 0)
    last = min(idx[-1] + 1 + int(rate * keep_tail_ms / 1000), len(a))
    out = a[first:last]
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(out.tobytes())
    lead = next((i for i, v in enumerate(out) if abs(v) > th), 0)
    return {"lead_silence": round(lead / rate, 3), "trimmed": True, "seconds": round(len(out) / rate, 3)}


# ===================================================================== 1) 장면 소스
def _cover_fit(src: Path, dst: Path) -> Path:
    """정지컷(이미 세로)은 9:16 꽉 채움, 고품질 리사이즈."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.crop((l, t, l + W, t + H)).save(dst)
    return dst


def collect_visuals(order: dict, work: Path, bases: list[Path], reuse: bool = False) -> tuple[dict, list[str]]:
    """{id: {"path", "source": "real_photo"|"flux_still", "focus": [...], ...}} 와 경고."""
    warns: list[str] = []
    vis: dict[str, dict] = {}
    img = work / "img"
    bg = "white" if str(order.get("real_photo_fit") or "").lower() == "white" else "blur"
    for k, ref in enumerate(order.get("reference_images") or []):
        meta = ref if isinstance(ref, dict) else {"path": ref}
        # 작업 지시서 #86: "scenes": [장면 id…] 로 사진을 장면에 고정 (같은 id 가 이미 있으면 먼저 온 사진 유지)
        ids = [str(x) for x in (meta.get("scenes") or [])] or [str(meta.get("id") or f"real{k + 1:02d}")]
        src_ref = str(meta.get("path") or meta.get("url") or "")
        src, err = rp._resolve(src_ref, bases, img / "real_src")
        if err:
            warns.append("실사진: " + err)
            continue
        for vid in ids:
            if vid in vis:
                continue
            dst = img / f"real_{vid}.png"
            try:
                from PIL import Image
                with Image.open(src) as im:
                    tall = im.height / max(1, im.width) >= 1.6
                (_cover_fit(src, dst) if tall else rp.fit_9x16(src, dst, W, H, bg))
            except Exception as e:  # noqa: BLE001
                warns.append(f"실사진을 열 수 없습니다 ({src_ref}): {e}")
                break
            vis[vid] = {"id": vid, "path": dst, "source": "real_photo", "origin": src_ref,
                        "focus": meta.get("focus") or [list(p) for p in rp.FOCUS_POINTS[:2]], "fitted": "cover" if tall else bg}
    if order.get("external_clips"):     # Phase 73: 외부 실사 클립 (shorts-queue/clips/, 워터마크 자동 크롭)
        from studio.pipeline import external_clips as xc
        cv, cw = xc.collect(order, work, bases, reuse)
        vis.update(cv)
        warns += cw
    stills = order.get("stills") or ([] if len(vis) >= 3 else default_stills(order))
    need = [s for s in stills if str(s.get("id")) not in vis]
    if need:
        vis.update(generate_stills(need, img, order, reuse, warns))
    return vis, warns


HAND_PHRASE = re.compile(r"(first[- ]person\s+)?(close[- ]up\s+of\s+)?(a\s+)?(person'?s\s+|someone'?s\s+)?"
                         r"hands?\s+(using|holding|with)\s+", re.I)


def default_stills(order: dict) -> list[dict]:
    """주문서에 stills·실사진이 부족할 때 product_en 으로 만드는 기본 정지컷 4장 (전체·디테일·사용 장소·구성품).
    product_en 에 '손으로 쓰는' 문구가 있으면 떼어 내고 제품 이름만 쓴다."""
    prod = HAND_PHRASE.sub("", str(order.get("product_en") or "")).strip(" ,")
    if not prod:
        return []
    prod = prod.split(",")[0].strip()
    return [
        {"id": "full", "prompt": f"{prod}, front three-quarter view on a light wooden kitchen countertop, bright clean home"},
        {"id": "detail", "prompt": f"macro close-up detail of the key working part of {prod}, detail shot",
         "focus": [[0.5, 0.5], [0.4, 0.45]]},
        {"id": "place", "prompt": f"{prod} in its everyday place in a tidy modern home, neat and organized, side view"},
        {"id": "set", "prompt": f"top-down flat lay of {prod} with its included parts neatly arranged on a light wooden surface"},
    ]


def generate_stills(stills: list[dict], img: Path, order: dict, reuse: bool, warns: list[str]) -> dict:
    """FLUX.2 klein 4B 50mm 표준 화각·f/8 무인물 제품 정지컷 (STILL_SUFFIX). 손·사람 단어가 있으면 만들지 않는다.
    deep_focus_realism 프리셋은 '펼친 책·손글씨 메모·창틀' 같은 장면 문구가 섞여 제품 컷에 글자가 생겨 쓰지 않는다."""
    from ai_gateway import router
    from ai_gateway.quality_gate import NEGATED, HAND_PATTERNS
    out: dict[str, dict] = {}
    models = None
    for i, s in enumerate(stills):
        sid = str(s["id"])
        raw = img / f"still_{sid}_raw.png"
        dst = img / f"still_{sid}.png"
        prompt = f"{s['prompt'].rstrip(', ')}, {STILL_SUFFIX}"
        clean = NEGATED.sub(" ", prompt)
        if any(re.search(p, clean, re.I) for p in HAND_PATTERNS):
            warns.append(f"정지컷 {sid}: 손/사람 단어가 있어 생성하지 않았습니다 (prompt 수정 필요)")
            continue
        if not (reuse and raw.exists()):
            if models is None:
                from ai_gateway import registry
                models = registry.detect_installed()
            seed = int(s.get("seed", int(order.get("seed", 7200)) + i))
            log(f"정지컷 생성 {sid} (flux2_klein_4b · 50mm · 시드 {seed})")
            res = router.route_and_run("image_product", {
                "model": order.get("still_model") or "flux2_klein_4b", "prompt": prompt,
                "negative": NO_PEOPLE_NEG, "seed": seed,
                "width": 768, "height": 1344, "out_path": str(raw)}, models=models)
            if not res.get("ok"):
                r = res.get("result") or {}
                warns.append(f"정지컷 {sid} 생성 실패: {r.get('error') or res.get('error')}")
                continue
        _cover_fit(raw, dst)
        out[sid] = {"id": sid, "path": dst, "source": "flux_still", "model": order.get("still_model") or "flux2_klein_4b",
                    "prompt": prompt, "focus": s.get("focus") or [[0.5, 0.45]]}
    return out


# ===================================================================== 2) 음성
def _speak_gemini(text: str, out: Path, order: dict) -> dict:
    """주문서 tts_engine=gemini: Gemini TTS(tts_voice, 예 ko-kr-podcaster-4) → 기본 목소리(Kore). 실패하면 ok=False."""
    from studio.pipeline import gemini_tts as G
    from ai_gateway.voice_guard import strict_voice
    errs = []
    voices = [order.get("tts_voice") or "ko-kr-podcaster-4"]
    if not strict_voice(order):                  # #408: strict 면 지정 성우만 (Kore 로 바꾸지 않는다)
        voices.append(G.DEFAULT_VOICE)
    for voice in dict.fromkeys(voices):
        try:
            model = G.synth(text, out, voice=voice, style=order.get("gemini_style") or order.get("tts_instruct"))
            return {"ok": True, "model": f"gemini:{model}", "result": {"speaker": voice}}
        except Exception as e:      # noqa: BLE001
            errs.append(f"{voice}: {str(e)[:160]}")
    return {"ok": False, "error": " | ".join(errs)}


def _speak_order(text: str, out: Path, order: dict) -> dict:
    from ai_gateway import speak
    from ai_gateway.voice_guard import block_fallback
    if order.get("tts_engine") == "gemini":
        r = _speak_gemini(text, out, order)
        if r.get("ok"):
            return r
        block_fallback("gemini", "qwen3_tts", r.get("error"), order, log)
        log(f"Gemini TTS 실패 → Qwen3-TTS 로 대체: {r.get('error')}")
    # no_edge_tts: 기계음(Edge) 폴백 금지 — Qwen3-TTS 로 강제하고 실패하면 오류로 멈춘다
    kw = {"model": "qwen3_tts"} if order.get("no_edge_tts") or order.get("tts_engine") else {}
    r = speak(text, str(out), speaker=order.get("speaker") or "Sohee",
              instruct=order.get("tts_instruct") or "밝고 또렷한 홈쇼핑 아나운서 톤, 조금 빠르게", **kw)
    model = r.get("model")
    if r.get("ok") and (r.get("fallback_from") or (model and model != "qwen3_tts")):
        block_fallback("qwen3_tts", model, "Qwen3-TTS 실패/미설치", order, log)
    return r


def splice_sentences(raw: Path, old_text: str, fixes: list[dict], order: dict, work: Path, words=None, *,
                     speak=None) -> bool:
    """원본 음성(voice_raw.wav)에서 문제 문장 구간만 새로 합성한 소리로 바꿔 끼운다.
    문장 경계를 못 잡거나 합성에 실패하면 False (호출 쪽이 전체를 다시 합성)."""
    import wave
    sents = sentences(old_text)
    if not sents or any(not 0 <= f["index"] < len(sents) for f in fixes):
        return False
    if words is None:
        from ai_gateway import kinetic_subs as ks
        words = ks.transcribe_words(raw, script=old_text)      # 프롬프트 없이 전사 → 대본 정렬(short_23)
    if len(words) != sum(len(s.split()) for s in sents):
        return False

    def pcm(src: Path, dst: Path, rate: int | None = None):
        _run(["-i", str(src), *(["-ar", str(rate)] if rate else []), "-ac", "1", "-c:a", "pcm_s16le", str(dst)])
        with wave.open(str(dst)) as w:
            return w.getframerate(), w.readframes(w.getnframes())

    rate, data = pcm(raw, work / "splice_base.wav")
    bounds, wi = [0], 0
    for s in sents[:-1]:                      # 경계 = 앞 문장 끝과 다음 문장 시작의 가운데
        wi += len(s.split())
        bounds.append(int((words[wi - 1]["end"] + words[wi]["start"]) / 2 * rate) * 2)
    bounds.append(len(data))
    parts = [data[bounds[i]:bounds[i + 1]] for i in range(len(sents))]
    gap = bytes(int(rate * 0.12) * 2)
    for f in fixes:
        new = work / f"resynth_{f['index']:02d}.wav"
        if not (speak or _speak_order)(f["tts"], new, order).get("ok"):
            return False
        parts[f["index"]] = gap + pcm(new, work / f"resynth_{f['index']:02d}_pcm.wav", rate)[1] + gap
        log(f"문장 {f['index'] + 1} 만 다시 합성: {f['tts']}")
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(parts))
    return True


def _precheck(raw: Path, plan: dict, order: dict, work: Path) -> dict:
    """작업 지시서 #184: 컷별 음성 선검증 → 실패 컷 재합성 → 통과 컷 잠금."""
    from studio.tools import voice_precheck as vc
    speaker, instruct = vc._voice(order)
    rep = vc.locked_report(work, raw, plan, order)
    if rep is None:
        rep = vc.precheck_voice(raw, plan, speaker=speaker, instruct=instruct, work=work,
                                critical_terms=order.get("critical_terms"))
        if rep["status"] == "fail" and rep["failed"]:
            log(f"발음 선검증 실패 컷 {rep['failed']} — 그 컷만 다시 합성")
            rep = vc.splice_failed(raw, plan, rep["failed"], order, work, report=rep)
        if rep["status"] != "skipped":
            vc.lock_and_save(work, rep, plan)
    if rep["status"] == "skipped":
        log(f"경고: 발음 선검증 건너뜀 ({rep['reason']}) — 업로드 게이트에서 검사")
    elif not rep["ok"]:
        raise RuntimeError(f"발음 선검증 실패: 컷 {rep['failed']} / {rep['reason']}")
    return {k: rep[k] for k in ("status", "failed", "worst_cer", "cached")}


def _preflight(raw: Path, order: dict, work: Path) -> dict | None:
    """#296: 합성 직후·voice_precheck 앞의 길이 사전검증. 제품 쇼츠는 경고만(차단 없음), 어떤 예외도 밖으로 내지 않는다."""
    try:
        from studio import preflight_audio_timing as pft
        tempo = float(order.get("voice_tempo") or 1.0)
        sec = pft.default_probe(raw) / (tempo if tempo > 0 else 1.0)
        _code, res = pft.enforce(order, profile="shorts_product", mode="measured", total=sec, work=work,
                                 name=order.get("name") or work.name)
        if res is None:
            return None
        return {k: res.get(k) for k in ("verdict", "total_sec", "min", "max", "warning", "report_path")}
    except Exception as e:      # noqa: BLE001
        log(f"길이 사전검증 건너뜀: {type(e).__name__}")
        return None


def make_voice(order: dict, work: Path, reuse: bool = False) -> dict:
    from ai_gateway.audio_mastering import master_announcer_voice, measure_loudness
    raw, out, meta = work / "voice_raw.wav", work / "narration.wav", work / "voice_info.json"
    from studio.tools import voice_plan as vp
    from studio.tools import voice_precheck as vc
    info: dict = {}
    override = order.get("tts_text_override")      # 작업 지시서 #103: STT 게이트가 재띄어쓰기한 대본
    old = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    fixes = order.get("tts_resynth")                # 작업 지시서 #110: 문제 문장만 다시 합성
    # 작업 지시서 #184: 화면 표기(narration)는 그대로 두고, TTS 가 읽을 문자열(spoken)을 컷별로 만든다.
    # tts_text(게이트·사이드카용)는 숫자 표기를 예전대로 둔다 — voice_plan 모듈 설명 참고.
    plan = vp.build_plan(override or order["narration"], order, llm=False if override else None)
    spoken = vp.join_cuts([x["spoken"] for x in plan["cuts"]])
    tts_text = override or vp.join_cuts([x["gate"] for x in plan["cuts"]])
    same = old.get("spoken_text") == spoken if "spoken_text" in old else old.get("tts_text") == tts_text
    hp = hook_params(order)                         # 작업 지시서 #266: 훅 임팩트(B4) 기본
    split = split_hook(spoken, order.get("hook_text")) if hp["voice_hook_impact"] else None
    if same and bool((old.get("hook_impact") or {}).get("applied")) != bool(split):
        same = False

    def keep(extra: dict) -> None:
        info.update(old)
        info.update(extra)
        meta.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")

    if fixes and raw.exists() and old and splice_sentences(raw, old.get("tts_text") or "", fixes, order, work):
        keep({"tts_text": override, "spoken_text": spoken,
              "resynth_sentences": [x["index"] + 1 for x in fixes]})
    elif reuse and raw.exists() and old and not fixes and same:
        info.update(old)
        info["reused"] = True
    elif (reuse and raw.exists() and old and not fixes and not split
          and vc.assemble_from_lock(raw, plan, order, work)):
        log("잠긴 컷은 그대로 두고 바뀐 컷만 다시 합성")
        keep({"tts_text": tts_text, "spoken_text": spoken, "reused": "partial"})
    else:
        if spoken != order["narration"]:
            log(f"TTS 읽기 변환: {order['narration']} → {spoken}")
        if reuse and split and raw.exists() and old:
            log("훅 임팩트 모드: 컷 잠금 재조립 생략")
        r, done = {}, False
        if split:
            log("Qwen3-TTS 훅 분리 합성 (훅 전용 지시 + 본문)")
            hook_wav, body_wav = work / "voice_hook.wav", work / "voice_body.wav"
            rh_ = _speak_order(split[0], hook_wav, {**order, "tts_instruct": order.get("voice_hook_instruct") or HOOK_INSTRUCT})
            rb_ = _speak_order(split[1], body_wav, order) if rh_.get("ok") else {}
            if rh_.get("ok") and rb_.get("ok"):
                _concat_gap(hook_wav, body_wav, raw, hp["voice_hook_gap_ms"])
                r, done = rb_, True
            else:
                log("훅 분리 합성 실패 → 전체 합성")
                split = None
        if not done:
            log("Qwen3-TTS(소희) 내레이션 합성")
            r = _speak_order(spoken, raw, order)
        res = r.get("result") or {}
        if not r.get("ok"):
            raise RuntimeError(f"TTS 실패: {res.get('error') or r.get('error')}")
        info.update({"tts_text": tts_text, "spoken_text": spoken, "engine": r.get("model"),
                     "speaker": res.get("speaker"),
                     "fallback": r.get("fallback_from") or (r.get("model") != "qwen3_tts" or None)})
        info["hook_impact"] = ({"applied": True, "hook": split[0]} if split else {"applied": False})
        meta.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    try:      # #298: 대본 말맛 검수(경고·기록만). 끄기: 주문서 natural_ok:false · SHORTS_NATURAL=0
        from studio import script_naturalness as _sn
        _nat = _sn.render_check(order.get("narration"), work, profile="shorts", order=order)
        if _nat:
            info["naturalness"] = {k: _nat[k] for k in ("verdict", "score", "metrics")}
    except Exception:
        pass
    info["preflight"] = _preflight(raw, order, work)
    if order.get("voice_precheck") is not False:      # 작업 지시서 #184: 불합격이면 렌더로 넘어가지 않는다
        info["precheck"] = _precheck(raw, plan, order, work)
        if (info.get("hook_impact") or {}).get("applied") and 1 in (info["precheck"].get("failed") or []):
            log("훅 문장 재합성: 훅 지시 대신 본문 지시로 읽힘")
        meta.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    # 말 앞뒤 무음 정리 + 쇼츠 템포(atempo) — 소희 기본 속도가 느리면 tempo 로 당긴다
    tempo = float(order.get("voice_tempo") or 1.0)
    trimmed = work / "voice_trim.wav"
    hi = info.get("hook_impact") or {}
    if hi.get("applied"):          # 분리 합성본: atempo 만 → 샘플 단위 트림(앞무음 0.00초)
        af = f"atempo={tempo:.3f}" if abs(tempo - 1.0) > 1e-3 else "anull"
        _run(["-i", str(raw), "-af", af, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(trimmed)])
        tr = _trim_pcm(trimmed, keep_lead_ms=0.0)
        info["hook_impact"] = {**hi, "boost_db": hp["voice_hook_boost_db"], "boost_sec": hp["voice_hook_boost_sec"],
                               "gap_ms": hp["voice_hook_gap_ms"], "open_pop": hp["voice_open_pop"],
                               "pop_gain_db": hp["voice_pop_gain_db"], "lead_silence": tr["lead_silence"]}
    else:
        af = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
              "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse")
        if abs(tempo - 1.0) > 1e-3:
            af += f",atempo={tempo:.3f}"
        _run(["-i", str(raw), "-af", af, "-ar", "48000", "-ac", "1", str(trimmed)])
    max_gap = int(order.get("voice_max_gap_ms", 250) or 0)   # 내부 무음 상한(KPI ⑤): 넘는 무음은 0.2초만 남긴다
    if max_gap > 0:
        gapped = work / "voice_gap.wav"
        _run(["-i", str(trimmed), "-af",
              f"silenceremove=stop_periods=-1:stop_duration={max_gap / 1000:g}:stop_threshold=-40dB:stop_silence=0.2:detection=peak",
              "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(gapped)])
        if gapped.exists() and gapped.stat().st_size > 1000:
            trimmed = gapped
    m = master_announcer_voice(trimmed, out)
    info.update({"mastering": m["filter"], "tempo": tempo, "loudness": measure_loudness(out),
                 "seconds": round(_probe_dur(out), 3), "path": str(out)})
    try:      # #298: 제미나이 무료 음성 감수 1콜(실패는 skip). 끄기: 주문서 audio_judge:false · SHORTS_AUDIO_JUDGE=0
        from studio import audio_judge_gemini as _ajg
        _aj = _ajg.judge(out, script=str(order.get("narration") or ""), profile="shorts", work=work, name=work.name, order=order)
        info["audio_judge"] = {k: _aj.get(k) for k in ("status", "score", "verdict", "one_line", "model", "reason")}
    except Exception:
        pass
    meta.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return info


# ===================================================================== 3) 컷 계획
def plan_cuts(total: float, cues: list[float], rh: dict) -> list[float]:
    fr = rp.plan_scene(total, FPS, rh, hook=True, cues=[int(round(c * FPS)) for c in cues])
    return [f / FPS for f in fr]


def assign_shots(cuts: list[float], sent_spans: list[tuple[float, float, str]], order: dict, vis: dict,
                 rh: dict) -> list[dict]:
    """컷마다 (장면 id, 카메라 움직임). 문장 → shot_plan.visuals 를 돌려 쓰고, 연속 같은 장면이면 다음 후보로."""
    plan = order.get("shot_plan") or []
    ids_all = list(vis)
    cycle = list(rh["motion"]["cycle"]) or ["zoom_in"]
    shots, t, prev = [], 0.0, None
    count: dict[str, int] = {}      # 작업 지시서 #87: 영상 전체 사진별 사용 횟수
    last: dict[str, int] = {}       # 마지막으로 쓴 컷 번호
    from studio.pipeline.external_clips import ClipCursor
    cursor = ClipCursor()
    for k, d in enumerate(cuts):
        mid = t + d / 2
        si = next((i for i, (a, b, _) in enumerate(sent_spans) if a <= mid < b), len(sent_spans) - 1)
        text = sent_spans[si][2] if sent_spans else ""
        cands = next(([v for v in p.get("visuals", []) if v in vis] for p in plan
                      if p.get("match") and str(p["match"]) in text), [])
        from_all = not cands                                    # 문장 후보가 아예 없을 때만 전체로 넓힘 (#88)
        cands = cands or ids_all
        recent = {v for v, i in last.items() if k - i < RECENT_GUARD}
        order_key = sorted(cands, key=lambda v: (count.get(v, 0), last.get(v, -99)))
        vid = next((v for v in order_key if v not in recent), None)
        if vid is None:
            if from_all:
                wide = sorted((v for v in ids_all if v not in recent), key=lambda v: (count.get(v, 0), last.get(v, -99)))
                vid = wide[0] if wide else order_key[0]
            else:            # 문장 후보 중 가장 덜 쓴 사진을 그대로 다시 쓴다 (다른 문장 사진 끌어오기 금지)
                vid = order_key[0]
        if vid == prev and len(ids_all) > 1:                  # 연속 같은 사진은 절대 금지
            alt = [v for v in order_key if v != prev] or [v for v in ids_all if v != prev]
            vid = alt[0]
        count[vid] = count.get(vid, 0) + 1
        last[vid] = k
        if vis[vid]["source"] == "external_clip":      # 외부 클립: 카메라 움직임 없이 클립 구간을 그대로
            v = vis[vid]
            a, b = cursor.take(vid, d, float(v["clip"]["duration"]), float(v.get("skip_head", 0.0)))
            shots.append({"i": k, "start": round(t, 3), "dur": round(d, 3), "visual": vid, "source": "external_clip",
                          "move": "clip", "clip_in": a, "clip_out": b, "sentence": si + 1})
            prev, t = vid, t + d
            continue
        move = cycle[k % len(cycle)]
        if k == 0:
            move = "zoom_in"                                    # 첫 컷: 전체 → 줌인 (훅)
        kb = rp._kb(move, rh, k, False)
        if move == "focus_detail":
            fp = vis[vid]["focus"]
            fx, fy = fp[(k // 2) % len(fp)]
            kb.update({"fx": float(fx), "fy": float(fy)})
            if order.get("focus_detail_static"):               # 모션 제거: 디테일 크롭 고정(줌 변화 없음)
                kb["z1"] = kb["z0"]
        shots.append({"i": k, "start": round(t, 3), "dur": round(d, 3), "visual": vid,
                      "source": vis[vid]["source"], "move": move, "kb": kb, "sentence": si + 1})
        prev, t = vid, t + d
    for a, b in order.get("cut_swaps") or []:          # 비슷한 사진 하드컷 경계 정리: 인접 두 컷의 사진만 맞바꾼다(움직임 순서 유지)
        sa, sb = shots[int(a)], shots[int(b)]
        if "clip" in (sa["move"], sb["move"]):
            continue
        sa["visual"], sb["visual"] = sb["visual"], sa["visual"]
        sa["source"], sb["source"] = vis[sa["visual"]]["source"], vis[sb["visual"]]["source"]
        for sh in (sa, sb):
            if sh["move"] == "focus_detail":
                fx, fy = vis[sh["visual"]]["focus"][(sh["i"] // 2) % len(vis[sh["visual"]]["focus"])]
                sh["kb"].update({"fx": float(fx), "fy": float(fy)})
    return shots


def _photo_stats(shots: list[dict]) -> dict:
    """작업 지시서 #87 검수용: 사진 id별 사용 컷 수·최대 재사용·같은 사진이 다시 나온 최소 간격(컷)."""
    usage: dict[str, int] = {}
    last: dict[str, int] = {}
    gap = None
    for s in shots:
        v = str(s["visual"])
        if v == "compare":
            continue
        usage[v] = usage.get(v, 0) + 1
        if v in last:
            g = s["i"] - last[v]
            gap = g if gap is None else min(gap, g)
        last[v] = s["i"]
    return {"photo_usage": usage, "photo_max_reuse": max(usage.values(), default=0), "photo_min_gap_cuts": gap}


# ===================================================================== 4) 자막 (kinetic_subs)
def build_subs(words: list[dict], hook_text: str | None, hook_sec: float, out: Path, margin_v: int | None = None) -> Path:
    from ai_gateway import kinetic_subs as ks
    style = {**ks.STYLE, **SUB_STYLE}
    if margin_v is not None:                      # 주문서 sub_margin_v: 자막을 하단 안전영역으로 이동
        style["margin_v"] = int(margin_v)
    head = ks.ass_header(style)
    hook_style = (f"Style: Hook,Malgun Gothic,{HOOK_STYLE['size']},&H0000E5FF,&H0000E5FF,&H00111111,&H59000000,"
                  f"-1,0,0,0,100,100,0,0,1,14,4,8,60,60,{HOOK_STYLE['y'] - 60},1\n")
    head = head.replace("\n\n[Events]", "\n" + hook_style + "\n[Events]")
    body = "".join(f"Dialogue: 1,{ks._ts(e['start'])},{ks._ts(e['end'])},Kinetic,,0,0,0,,{e['text']}\n"
                   for e in ks.build_events(words, style, SUB_MAX_CHARS))
    if hook_text:
        lines = _wrap_hook(hook_text)
        pop = "{\\fscx55\\fscy55\\t(0,90,\\fscx112\\fscy112)\\t(90,180,\\fscx100\\fscy100)\\fad(0,120)}"
        body = f"Dialogue: 2,{ks._ts(0)},{ks._ts(hook_sec)},Hook,,0,0,0,,{pop}{lines}\n" + body
    out.write_text(head + body, encoding="utf-8-sig")
    return out


def _wrap_hook(text: str, n: int = 9) -> str:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len((cur + " " + w).replace(" ", "")) > n:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    return "\\N".join(lines[:2])


def write_srt(words: list[dict], out: Path) -> Path:
    """화면 자막 줄과 같은 .srt — 업로드 게이트의 자막 숫자·타이밍 검사용 (작업 지시서 #110)."""
    from ai_gateway import kinetic_subs as ks

    def ts(x: float) -> str:
        ms = int(round(max(0.0, x) * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    lines = ks.group_lines(words, SUB_MAX_CHARS)
    blocks = []
    for i, ln in enumerate(lines):
        end = ln[-1]["end"] + 0.4
        if i + 1 < len(lines):
            end = min(end, lines[i + 1][0]["start"])
        blocks.append(f"{i + 1}\n{ts(ln[0]['start'])} --> {ts(end)}\n{' '.join(w['word'] for w in ln)}\n")
    out.write_text("\n".join(blocks), encoding="utf-8")
    return out


# ===================================================================== 5) 렌더
VIDEO_ENGINE: str | None = None     # CLI --engine 이 채운다. None 이면 주문서·환경변수·기본(remotion)


def render_segments(shots: list[dict], vis: dict, work: Path, lock: dict | None = None,
                    engine: str | None = None) -> Path:
    """lock({컷 번호: video_manifest 항목})이 있으면 해시가 맞는 세그먼트는 다시 렌더하지 않는다 (#197).

    기본 엔진은 Remotion(`ProductShots`, 서브픽셀 줌/팬). lock 재렌더·`--engine ffmpeg`·Remotion 실패 시 FFmpeg zoompan 경로."""
    from studio.pipeline import ffmpeg as ff
    from studio.pipeline import product_engine as pe
    engine = engine or VIDEO_ENGINE or pe.DEFAULT_ENGINE
    if engine == "remotion" and not lock:
        try:
            return pe.render_shots(shots, vis, work, W, H, FPS, _run)
        except Exception as e:  # noqa: BLE001  무인 워커가 멈추지 않게 FFmpeg 로 되돌린다
            print(f"[engine] Remotion 실패 → ffmpeg 롤백: {str(e)[:300]}", flush=True)
    seg_dir = work / "seg"
    kept: set[int] = set()
    if lock:
        from studio.tools.video_precheck import check_cut_lock
        kept = set(check_cut_lock(shots, seg_dir, lock)["locked"])
    elif seg_dir.exists():
        shutil.rmtree(seg_dir)
    seg_dir.mkdir(parents=True, exist_ok=True)
    lst = []
    for s in shots:
        if s["source"] == "external_clip":   # 이미 1080x1920 으로 크롭된 클립의 구간 (모자라면 마지막 프레임 유지)
            seg_len = s["clip_out"] - s["clip_in"]
            clip = {"id": f"c{s['i'] + 1:03d}", "kind": "video", "src": str(Path(vis[s["visual"]]["path"]).resolve()),
                    "in": s["clip_in"], "out": s["clip_out"], "freeze_tail": max(0.0, s["dur"] - seg_len)}
        else:
            clip = {"id": f"c{s['i'] + 1:03d}", "kind": "still", "src": str(vis[s["visual"]]["path"]),
                    "in": 0.0, "out": s["dur"], "kb": s["kb"]}
        name = f"seg_{s['i'] + 1:03d}.mp4"
        if s["i"] + 1 not in kept:
            args, _ = ff.segment_args(clip, name, W, H, FPS)
            _run(args, seg_dir)
        lst.append(f"file '{name}'")
    (seg_dir / "list.txt").write_text("\n".join(lst) + "\n", encoding="utf-8")
    video = work / "video_noaudio.mp4"
    _run(["-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", str(video)], seg_dir)
    return video


def sfx_events(shots: list[dict], kind: str, every: int, total: float, min_gap: float = 1.2,
               max_events: int = 8) -> list[float]:
    """컷 전환 2번에 1번, 화면 컷과 정확히 맞춘 시각 (-0.01초). 서로 1.2초 이상."""
    sw = [s["start"] for s in shots[1:]]
    out: list[float] = []
    for t in sw[::max(1, every)]:
        t = round(max(0.0, t - 0.01), 3)
        if t > total - 0.2 or (out and t - out[-1] < min_gap):
            continue
        out.append(t)
        if len(out) >= max_events:
            break
    return out


def audio_chain(n_sfx: int, gain_db: float, times: list[float], total: float, *, pop_idx: int | None = None,
                pop_gain_db: float = -6.0, hook_boost: dict | None = None, lufs: float = -14.0,
                tp: float = -1.5) -> list[str]:
    """mux 의 오디오 필터 조각(문자열). 리프트는 loudnorm **뒤**에 올려야 살아남는다(#265 실측)."""
    parts, labels = [], []
    for k, t in enumerate(times):
        ms = int(round(t * 1000))
        parts.append(f"[{k + 2}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={gain_db}dB,"
                     f"adelay={ms}|{ms}[s{k}]")
        labels.append(f"[s{k}]")
    if pop_idx is not None:                      # 0ms 오프닝 팝 (adelay 없음)
        parts.append(f"[{pop_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={pop_gain_db}dB[p]")
        labels.append("[p]")
    parts.append("[1:a]aformat=sample_rates=48000:channel_layouts=stereo,apad[v]")
    tail = ""
    if hook_boost:
        lufs, tp = min(lufs, -14.5), min(tp, -2.0)
        tail = (f",volume=enable='lt(t,{hook_boost['sec']})':volume={hook_boost['db']}dB,"
                "alimiter=level_in=1:level=false:limit=0.891:attack=5:release=50")
    parts.append(f"[v]{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:normalize=0,"
                 f"atrim=0:{total:.3f},loudnorm=I={lufs}:TP={tp}:LRA=7{tail}[a]")
    return parts


def mux(video: Path, voice: Path, sfx: Path, times: list[float], gain_db: float, ass: Path, out: Path,
        total: float, overlays: list[dict] | None = None, *, hook_boost: dict | None = None,
        open_pop: Path | None = None, pop_gain_db: float = -6.0, lufs: float = -14.0, tp: float = -1.5) -> None:
    inputs = ["-i", str(video), "-i", str(voice)]
    for _ in times:
        inputs += ["-i", str(sfx)]
    pop_idx = None
    if open_pop:
        pop_idx = 2 + len(times)
        inputs += ["-i", str(open_pop)]
    parts = audio_chain(len(times), gain_db, times, total, pop_idx=pop_idx, pop_gain_db=pop_gain_db,
                        hook_boost=hook_boost, lufs=lufs, tp=tp)
    labels = [None] * (len(times) + (1 if open_pop else 0))
    prev = "[0:v]"
    for k, o in enumerate(overlays or []):          # 상단 둥근 배지 (구간별 enable)
        idx = len(labels) + 2 + k
        inputs += ["-loop", "1", "-t", f"{total:.3f}", "-i", str(o["path"])]
        parts.append(f"{prev}[{idx}:v]overlay={o['x']}:{o['y']}:enable='between(t,{o['start']:.3f},{o['end']:.3f})'[o{k}]")
        prev = f"[o{k}]"
    parts.append(f"{prev}ass={ass.name},format=yuv420p[vo]")
    _run([*inputs, "-filter_complex", ";".join(parts), "-map", "[vo]", "-map", "[a]",
          "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-r", str(FPS), "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart",
          str(out.resolve())], ass.parent)


# ===================================================================== 5-b) 고정 틀: 배지 + 마지막 BEFORE vs AFTER 분할 컷 (작업 지시서 #76)
BADGE_STYLE = {"before": ((55, 55, 60, 235), (255, 255, 255)),
               "after": ((255, 229, 0, 245), (17, 17, 17)),
               "spec": ((255, 255, 255, 238), (17, 17, 17)),
               "cta": ((255, 229, 0, 245), (17, 17, 17))}
BADGE_XY = (48, 90)          # 상단 둥근 배지 왼쪽 위 (스펙 배지는 오른쪽 끝 정렬)


def make_badge(text: str, kind: str, out: Path, size: int = 54) -> Path:
    """상단 둥근 배지 PNG(RGBA). kind: before(회색)|after(노랑)|spec(흰색)."""
    from PIL import Image, ImageDraw, ImageFont
    from studio.pipeline.cover import find_font
    fill, fg = BADGE_STYLE[kind]
    font = ImageFont.truetype(str(find_font()), size)
    l, t, r, b = font.getbbox(text)
    padx, pady = 34, 20
    w, h = (r - l) + padx * 2, (b - t) + pady * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=fill, outline=(17, 17, 17, 255), width=4)
    d.text((padx - l, pady - t), text, font=font, fill=fg)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def _badge_text(label: str, text: str | None) -> str:
    return f"{label} · {text}" if text else label


def compare_ids(order: dict, vis: dict) -> tuple[str, str] | None:
    """BEFORE/AFTER 분할 컷에 쓸 장면 id. 주문서 "compare": {"before","after"} 또는 id 가 'before'·'after'. "compare": false 면 끔."""
    c = order.get("compare")
    if c is False:
        return None
    c = c if isinstance(c, dict) else {}
    b, a = str(c.get("before") or "before"), str(c.get("after") or "after")
    return (b, a) if b in vis and a in vis and vis[b]["source"] != "external_clip" and vis[a]["source"] != "external_clip" else None


def make_compare(before: Path, after: Path, order: dict, out: Path) -> Path:
    """1080x1920 상하 분할: 위 BEFORE · 아래 AFTER (각 1080x960 가운데 크롭) + 가운데 흰 구분선·VS + 배지."""
    from PIL import Image, ImageDraw, ImageFont
    from studio.pipeline.cover import find_font
    bd = order.get("badges") or {}
    canvas = Image.new("RGB", (W, H), (17, 17, 17))
    half = H // 2
    for k, src in enumerate((before, after)):
        im = Image.open(src).convert("RGB")
        top = (im.height - half) // 2
        canvas.paste(im.crop((0, top, W, top + half)), (0, k * half))
    d = ImageDraw.Draw(canvas)
    d.rectangle((0, half - 6, W, half + 6), fill=(255, 255, 255))
    vf = ImageFont.truetype(str(find_font()), 60)
    d.ellipse((W // 2 - 62, half - 62, W // 2 + 62, half + 62), fill=(17, 17, 17), outline=(255, 229, 0), width=6)
    d.text((W // 2, half), "VS", font=vf, fill=(255, 229, 0), anchor="mm")
    tmp = out.parent / "badges"
    for k, (kind, label) in enumerate((("before", "BEFORE"), ("after", "AFTER"))):
        b = Image.open(make_badge(_badge_text(label, bd.get(kind)), kind, tmp / f"cmp_{kind}.png"))
        canvas.paste(b, (BADGE_XY[0], BADGE_XY[1] if k == 0 else half + 40), b)
        if k == 1:
            ab = b
    if bd.get("spec"):
        b = Image.open(make_badge(str(bd["spec"]), "spec", tmp / "cmp_spec.png"))
        y = half + 40
        if BADGE_XY[0] + ab.width + 24 > W - BADGE_XY[0] - b.width:   # #86: AFTER 배지와 겹치면 아래 줄로
            y = half + 40 + ab.height + 16
        canvas.paste(b, (W - BADGE_XY[0] - b.width, y), b)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return out


def apply_compare(shots: list[dict], total: float, vis: dict, ids: tuple[str, str], order: dict, rh: dict,
                  work: Path) -> tuple[list[dict], float]:
    """마지막 compare_sec(기본 3.0)초를 분할 컷 1개로 바꾼다. 반환: (새 shots, 분할 컷 시작 시각)."""
    cs = min(float(order.get("compare_sec", 3.0)), total / 2)
    t0 = round(round((total - cs) * FPS) / FPS, 3)
    keep = [dict(s) for s in shots if s["start"] < t0 - 0.3]
    last = keep[-1]
    last["dur"] = round(t0 - last["start"], 3)
    vis["compare"] = {"id": "compare", "path": make_compare(vis[ids[0]]["path"], vis[ids[1]]["path"], order,
                                                             work / "img" / "compare.png"),
                      "source": "compare", "focus": [[0.5, 0.5]]}
    k = len(keep)
    keep.append({"i": k, "start": t0, "dur": round(total - t0, 3), "visual": "compare", "source": "compare",
                 "move": "zoom_in", "kb": rp._kb("zoom_in", rh, k, False), "sentence": last["sentence"]})
    return keep, t0


def badge_overlays(shots: list[dict], vis: dict, order: dict, t_end: float, work: Path) -> list[dict]:
    """컷 전환마다 상단 상태 배지(BEFORE/AFTER, id 가 before*/after* 인 장면) + 스펙 배지. t_end 이후는 분할 컷이 자체 배지."""
    bd = order.get("badges") or {}
    out: list[dict] = []
    cur = None
    for s in shots:
        if s["start"] >= t_end - 1e-6:
            break
        vid = str(s["visual"])
        kind = "before" if vid.startswith("before") else "after" if vid.startswith("after") else None
        end = min(s["start"] + s["dur"], t_end)
        if kind and cur and cur["kind"] == kind and abs(cur["end"] - s["start"]) < 1e-3:
            cur["end"] = end
        elif kind:
            cur = {"kind": kind, "start": s["start"], "end": end}
            out.append(cur)
        else:
            cur = None
    from PIL import Image
    res = []
    for o in out:
        label = "BEFORE" if o["kind"] == "before" else "AFTER"
        p = make_badge(_badge_text(label, bd.get(o["kind"])), o["kind"], work / "badges" / f"{o['kind']}.png")
        res.append({**o, "path": p, "x": BADGE_XY[0], "y": BADGE_XY[1]})
    if bd.get("spec"):
        p = make_badge(str(bd["spec"]), "spec", work / "badges" / "spec.png", 46)
        with Image.open(p) as im:
            sw = im.width
        res.append({"kind": "spec", "start": min(float(order.get("hook_seconds", 1.8)), t_end), "end": t_end,  # 훅 자막과 안 겹치게
                    "path": p, "x": W - BADGE_XY[0] - sw,
                    "y": BADGE_XY[1] + 96 if res else BADGE_XY[1]})
    return res


def cta_text(order: dict) -> str:
    """#203: 마지막 CTA 배지 문구. 번호가 있으면 '프로필 → litt.ly [12번]', 없으면 '프로필 → litt.ly'.
    make_badge 가 한 줄 전용이므로 줄바꿈을 넣지 않는다."""
    n = str(order.get("product_number") or order.get("littly_no") or "").strip()
    return f"프로필 → litt.ly [{n}번]" if n else "프로필 → litt.ly"


CTA_FONT_SIZE = 72     # 88 이상 금지: 폭 908px+ 로 오른쪽 UI 버튼과 겹친다
CTA_Y = 1360           # 자막 하단 y≈1280 아래, 하단 UI y≈1500 위
CTA_SEC_DEFAULT = 4.0  # 주문서 cta_sec 가 있으면 그 값을 우선


def cta_overlay(order: dict, total: float, work: Path) -> dict | None:
    """마지막 cta_sec(기본 4.0)초 하단 CTA 배지 오버레이."""
    text = cta_text(order)
    from PIL import Image
    p = make_badge(text, "cta", work / "badges" / "cta.png", CTA_FONT_SIZE)
    with Image.open(p) as im:
        w = im.width
    start = max(0.0, round(total - float(order.get("cta_sec", CTA_SEC_DEFAULT)), 3))
    return {"kind": "cta", "start": start, "end": total, "path": p, "x": (W - w) // 2, "y": CTA_Y}


def make_cover(vis_path: Path, title: str, out: Path) -> Path:
    """대표 장면 + 위쪽 굵은 흰 글자(검정 테두리) 1~2줄, 핵심어 옐로."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    from studio.pipeline.cover import find_font
    im = Image.open(vis_path).convert("RGB").resize((W, H))
    font = ImageFont.truetype(str(find_font()), 112)
    lines = [ln for ln in title.split("\n") if ln.strip()][:2]
    if len(lines) == 1 and " " in lines[0] and font.getlength(lines[0]) > W - 2 * 100:
        ws = lines[0].split(" ")                      # 한 줄이 넘치면 공백 기준 균형 2줄
        cut = min(range(1, len(ws)), key=lambda k: abs(font.getlength(" ".join(ws[:k])) - font.getlength(" ".join(ws[k:]))))
        lines = [" ".join(ws[:cut]), " ".join(ws[cut:])]
    _meas = ImageDraw.Draw(im)
    size = 112
    while size > 60 and max(_meas.textlength(ln, font=font) for ln in lines) + 24 > W - 2 * 100:
        size -= 4                                     # 좌우 안전 여백 100px(테두리 포함)
        font = ImageFont.truetype(str(find_font()), size)
    shadow = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shadow)
    d = ImageDraw.Draw(im)
    y = 230
    pos = []
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=font)
        x = (W - w) / 2
        pos.append((x, y, ln, i))
        sd.text((x, y + 10), ln, font=font, fill=150, stroke_width=12, stroke_fill=150)
        y += 140
    im.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(14)))
    for x, y, ln, i in pos:
        d.text((x, y), ln, font=font, fill=(255, 229, 0) if i == 0 else (255, 255, 255),
               stroke_width=12, stroke_fill=(17, 17, 17))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


# ===================================================================== 진입점
def build(order: dict, out_dir: Path | None = None, upload: bool = True, reuse: bool = False,
          bases: list[Path] | None = None, video_name: str | None = None) -> dict:
    """완성본을 out_dir 에 {이름}.mp4(video_name 으로 변경 가능)·{이름}_cover.png·{이름}_report.json 으로 만든다.
    반환: 리포트 dict (outputs 에 파일 이름)."""
    from ai_gateway import kinetic_subs as ks
    from ai_gateway.audio_mastering import measure_loudness
    from ai_gateway.quality_gate import check_shorts_order
    from studio.pipeline import audio_kit
    from studio.pipeline import living_slots
    order = living_slots.apply_slots(order)      # B안: why_need·use_scene 슬롯 (없으면 그대로)
    name = str(order.get("output_name") or order.get("kit") or "focus_short")
    work = OUT_ROOT / name
    work.mkdir(parents=True, exist_ok=True)
    out_dir = Path(out_dir or RENDERED)
    t0 = time.time()
    rep: dict = {"schema": "focus_short_report_v1", "phase": order.get("phase", 72),
                 "task": order.get("task", "작업 지시서 #66"), "id": name,
                 "title": order.get("title"), "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "pipeline": "real_photo_mode(실사진·정지컷 포커스 이동) + Qwen3-TTS 소희 + 아나운서 마스터링 + "
                             "kinetic_subs + kitchen_snap", "ai_video_used": False, "no_i2v": True}

    order = product_meta.apply_order_defaults(order)      # 작업 지시서 #193: 리틀리 번호·가격 정리
    order, hook = product_hooks.apply_order(order)        # 도입부 훅 변주 (hook_fields 없으면 그대로)
    rep["hook"] = hook

    gate = check_shorts_order(order)
    rep["quality_gate"] = {"passes": gate["passes"], "reasons": gate["reasons"], "metrics": gate["metrics"]}
    if not gate["passes"]:
        raise RuntimeError("quality_gate 차단: " + " / ".join(gate["reasons"]))
    log("quality_gate 통과")

    vis, warns = collect_visuals(order, work, [*(bases or []), ROOT, ROOT / "kits" / str(order.get("kit") or "")], reuse)
    if not vis:
        raise RuntimeError("쓸 수 있는 사진/정지컷이 없습니다: " + " / ".join(warns))
    rep["warnings"] = warns

    voice = make_voice(order, work, reuse)
    narr = Path(voice["path"])
    log(f"내레이션 {voice['seconds']}s · {voice['loudness']}")
    winfo: dict = {}
    # short_23: 대본을 whisper 프롬프트로 넣으면 단어 시각이 말 위치에서 밀렸다(v1 1.4초 이르게·v3 24초 뒤) →
    # 프롬프트 없이 전사하고 글자만 대본에 맞춘다 (업로드 게이트의 prompt 없는 STT 와 같은 기준)
    words = ks.transcribe_words(narr, script=order["narration"], info=winfo)
    sents = sentences(order["narration"])
    # 문장 구간: 대본 어절 순서대로 문장마다 어절 수만큼 묶는다
    spans, wi = [], 0
    for s in sents:
        n = len(s.split())
        ws = words[wi:wi + n]
        if ws:
            spans.append((ws[0]["start"], ws[-1]["end"], s))
        wi += n
    tail = float(order.get("tail_sec", 0.45))
    total = round(round((voice["seconds"] + tail) * FPS) / FPS, 3)
    spans = [(0.0 if i == 0 else a, spans[i + 1][0] if i + 1 < len(spans) else total, s)
             for i, (a, b, s) in enumerate(spans)]
    rh = rp.load_rhythm()
    line_starts = [ln[0]["start"] for ln in ks.group_lines(words, SUB_MAX_CHARS)]
    cuts = plan_cuts(total, line_starts, rh)
    shots = assign_shots(cuts, spans, order, vis, rh)
    overlays: list[dict] = []
    cids = compare_ids(order, vis)
    t_cmp = total
    if cids and len(shots) >= 3:                      # 작업 지시서 #76: 마지막 3초 BEFORE vs AFTER 상하 분할
        shots, t_cmp = apply_compare(shots, total, vis, cids, order, rh, work)
        rep["compare"] = {"before": cids[0], "after": cids[1], "start_sec": t_cmp, "dur_sec": round(total - t_cmp, 3)}
    overlays = badge_overlays(shots, vis, order, t_cmp, work)
    cta = cta_overlay(order, total, work)
    if cta:
        overlays.append(cta)
        if order.get("product_number"):
            rep["product_number"] = str(order["product_number"])
        rep["cta_text"] = cta_text(order)
    if order.get("coupang_link"):
        rep["coupang_link"] = order["coupang_link"]
    rep["badges"] = [{k: (str(v) if k == "path" else v) for k, v in o.items() if k != "path"} for o in overlays]
    log(f"컷 {len(shots)}개 · 첫 컷 {cuts[0]:.2f}s · 평균 {total / len(cuts):.2f}s")

    ass = build_subs(words, order.get("hook_text"), float(order.get("hook_seconds", 1.8)), work / "subs.ass",
                     order.get("sub_margin_v"))
    from studio.tools import video_precheck as vpc
    use_precheck = order.get("video_precheck", True) is not False
    lock = None
    if use_precheck:
        for s in shots:               # 같은 id 의 그림이 바뀌면 컷 해시도 바뀐다
            s["src_sha"] = vpc._sha(vis[s["visual"]]["path"])
        if order.get("video_manifest_lock") is True:
            lock = vpc.locked_cuts(work)
    from studio.pipeline import product_engine as _pe
    _eng = _pe.resolve_engine(order, VIDEO_ENGINE)
    rep["video_engine"] = _eng
    video = render_segments(shots, vis, work, lock=lock, engine=_eng)
    kind = str(order.get("sfx_kind") or rh["sfx"].get("kind") or "kitchen_snap")
    sfx_path = audio_kit.ensure(kind) if kind in audio_kit.SFX else None
    times = sfx_events(shots, kind, int(rh["sfx"].get("every_n_cuts", 2)), total) if sfx_path else []
    gain = float(order.get("sfx_gain_db", -13.0))
    final = out_dir / (video_name or f"{name}.mp4")
    out_dir.mkdir(parents=True, exist_ok=True)
    hi = voice.get("hook_impact") or {}
    hx: dict = {}
    if hi.get("applied"):                              # #266: 분리 합성이 실제로 됐을 때만 리프트·팝
        hx["hook_boost"] = {"db": hi["boost_db"], "sec": hi["boost_sec"]}
        if hi.get("open_pop") and POP_SFX.is_file():
            hx.update(open_pop=POP_SFX, pop_gain_db=hi["pop_gain_db"])
        elif hi.get("open_pop"):
            log("오프닝 팝 파일 없음 — 팝만 건너뜀")
    if sfx_path:
        mux(video, narr, sfx_path, times, gain, ass, final, total, overlays, **hx)
    else:
        mux(video, narr, narr, [], gain, ass, final, total, overlays, **hx)
    # short_23 v4: 업로드 게이트는 완성 영상 소리를 prompt 없이 다시 받아써 자막 시각과 대조한다.
    # narration.wav 로 잰 단어 시각이 영상 소리로 잰 시각과 1초 넘게 갈린 컷(컷12 58.62 ↔ 59.70)이 있었다 →
    # 한 번 구운 영상 소리를 그대로 다시 들어 단어 시각을 잡고 자막만 다시 굽는다.
    # 컷·효과음·오디오는 그대로 두므로(같은 입력으로 mux 재실행) 게이트가 재는 것과 같은 소리·같은 시각이 된다.
    try:
        retimed = ks.transcribe_words(final, script=order["narration"])
    except Exception as e:  # noqa: BLE001 — 재전사 실패로 렌더를 버리지 않는다(자막 시각은 narration 기준 유지)
        log(f"경고: 완성 영상 재전사 실패 — 자막 시각 유지: {e}")
        retimed = None
    if retimed:
        words = ks.clamp_word_starts(retimed, final)      # 앞 무음/앞 단어 꼬리를 붙인 단어 시작을 실제 말 시작 쪽으로(최대 0.9초)
        winfo["retime"] = {"words": len(words)}
        ass = build_subs(words, order.get("hook_text"), float(order.get("hook_seconds", 1.8)), work / "subs.ass",
                     order.get("sub_margin_v"))
        if sfx_path:
            mux(video, narr, sfx_path, times, gain, ass, final, total, overlays, **hx)
        else:
            mux(video, narr, narr, [], gain, ass, final, total, overlays, **hx)
    srt = write_srt(words, final.with_suffix(".srt"))
    from studio.pipeline import script_sidecar as _sc        # #123: 이 mp4 가 실제로 읽은 대본을 옆에 남긴다
    _sc.write(final, voice.get("tts_text") or order["narration"], kind="focus_short", name=name,
              narration=order["narration"])
    from ai_gateway import voice_guard as _vg                # #408: 업로드 게이트가 읽는 성우 메타
    gem = order.get("tts_engine") == "gemini"
    _vg.write_voice_sidecar(
        final,
        {"engine": "gemini" if gem else "qwen3_tts",
         "voice_id": (order.get("tts_voice") or "ko-kr-podcaster-4") if gem else (order.get("speaker") or "Sohee")},
        {"engine": voice.get("engine"), "voice_id": voice.get("speaker")}, audio=narr)

    def _video_rerender(failed: list[int], _round: int) -> dict:
        """실패 컷만 다시 렌더 → concat → mux (#197)."""
        try:
            keep = {str(c["cut"]): {**c, "status": "pass"}
                    for c in vpc.check_cut_lock(shots, work / "seg")["cuts"] if c["cut"] not in failed}
            v = render_segments(shots, vis, work, lock=keep, engine=_eng)
            mux(v, narr, sfx_path or narr, times, gain, ass, final, total, overlays, **hx)
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)[:300]}

    rep["kpi"], kpi_fail = None, None
    if use_precheck:                                          # #197: 결과는 리포트만, 렌더를 실패시키지 않는다
        try:
            vrep = vpc.precheck_video(final, shots=shots, words=words, srt=srt, work=work,
                                      rerender=_video_rerender if order.get("video_precheck_rerender") else None,
                                      kpi_profile="product", sound_kw={"cuts": shots},
                                      hook_texts=[order["hook_text"]] if order.get("hook_text") else None,
                                      voice_report=vpc.load_voice_report(work),
                                      strict_kpi=order.get("strict_kpi") is True)
            rep["video_precheck"] = vrep
            vpc.lock_and_save(work, vrep, shots)
            log(f"영상 선검증: {vrep['status']} {vrep['reason']}")
            kpi = vrep.get("kpi")
            if kpi:                                           # #199: 품질 KPI 성적표
                rep["kpi"] = kpi
                vpc.kpi_save(work, kpi)
                log(kpi["line"])
                if order.get("strict_kpi") is True and not kpi["ok"]:
                    kpi_fail = kpi["line"]
        except Exception as e:  # noqa: BLE001
            log(f"경고: 영상 선검증 실패: {e}")
    cv = order.get("cover_visual") if order.get("cover_visual") in vis else shots[0]["visual"]
    cover_src = vis[cv]["path"]
    if vis[cv]["source"] == "external_clip":        # 클립이면 가운데 프레임을 커버 배경으로
        cover_src = work / f"cover_frame_{cv}.png"
        _run(["-ss", f"{vis[cv]['clip']['duration'] / 2:.2f}", "-i", str(vis[cv]["path"]), "-frames:v", "1",
              str(cover_src)])
    cover =make_cover(cover_src, str(order.get("cover_title") or order.get("hook_text") or name), out_dir / f"{name}_cover.png")
    meta_file = None                                      # 작업 지시서 #193: 리틀리 번호가 있는 주문만
    if product_meta.littly_number(order):
        try:
            meta_file = product_meta.write_meta(order, out_dir, name)
        except Exception as e:  # noqa: BLE001 — 메타 실패로 렌더를 버리지 않는다
            rep["meta_error"] = str(e)
            log(f"경고: 메타 생성 실패: {e}")

    # ---------------------------------------------------------------- 리포트
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate", "-of", "json", str(final)], capture_output=True, text=True)
    st = (json.loads(p.stdout or "{}").get("streams") or [{}])[0]
    durs = [s["dur"] for s in shots]
    srcs = {k: sum(1 for s in shots if s["source"] == k) for k in ("real_photo", "flux_still", "external_clip")}
    xclips = [{"id": v["id"], "origin": v.get("origin"), **v["clip"],
               "used_segments": [[s["clip_in"], s["clip_out"]] for s in shots if s["visual"] == v["id"]]}
              for v in vis.values() if v["source"] == "external_clip"]
    if xclips:
        rep["external_clips"] = xclips
        rep["watermark_removed"] = all(c["watermark"]["removed"] for c in xclips)
    rep.update({
        "outputs": {"video": final.name, "cover": cover.name, "report": f"{name}_report.json"},
        "video": {"width": st.get("width"), "height": st.get("height"), "fps": st.get("r_frame_rate"),
                  "duration_sec": round(_probe_dur(final), 3)},
        "total_duration_sec": round(total, 3),
        "cuts": {"count": len(durs), "first_cut_sec": round(durs[0], 3), "avg_cut_sec": round(sum(durs) / len(durs), 3),
                 "min_cut_sec": round(min(durs), 3), "max_cut_sec": round(max(durs), 3),
                 "rhythm": {k: rh[k] for k in ("hook_cut_sec", "body_cut_sec", "hook_cut_target_sec", "body_cut_target_sec")},
                 "in_target": 0.9 <= durs[0] <= 1.2 and 1.2 <= sum(durs[1:]) / max(1, len(durs) - 1) <= 1.6},
        "image_sources": {
            "summary": {"real_photo_images": sum(1 for v in vis.values() if v["source"] == "real_photo"),
                        "flux_still_images": sum(1 for v in vis.values() if v["source"] == "flux_still"),
                        "external_clips": len(xclips), "cuts_by_source": srcs},
            "images": [{"id": v["id"], "source": v["source"],
                        "label": {"real_photo": "실사", "external_clip": "외부 실사 클립", "compare": "BEFORE/AFTER 분할"}.get(v["source"], "정지컷"),
                        "file": str(Path(v["path"]).relative_to(ROOT)), **({"origin": v["origin"]} if v.get("origin") else {}),
                        **({"model": v["model"], "prompt": v["prompt"]} if v.get("model") else {})} for v in vis.values()]},
        "shots": shots,
        **_photo_stats(shots),
        "tts_text": voice.get("tts_text") or order["narration"],
        "youtube_uploaded": False,
        **({"images": order["images"]} if order.get("images") else {}),
        "voice": {"hook_impact": {k: hi.get(k) for k in ("applied", "hook", "boost_db", "boost_sec", "gap_ms",
                                                         "open_pop", "pop_gain_db")}},
        "audio": {"tts": {k: voice.get(k) for k in ("engine", "speaker", "fallback", "tempo", "seconds")},
                  "mastering": voice["mastering"], "narration_loudness": voice["loudness"],
                  "final_loudness": measure_loudness(final),
                  "sfx": {"kind": kind, "gain_db": gain, "times": times, "every_n_cuts": rh["sfx"].get("every_n_cuts")}},
        "subtitles": {"engine": "faster-whisper kinetic_subs", "whisper": {k: winfo.get(k) for k in ("model", "device", "elapsed_sec")},
                      "retime_after_mux": bool(winfo.get("retime")),
                      "style": {**SUB_STYLE, "position": "9:16 중앙 아래(y≈1100~1280)", "active": "#FFE500 팝업"},
                      "lines": [" ".join(w["word"] for w in ln) for ln in ks.group_lines(words, SUB_MAX_CHARS)],
                      "hook": order.get("hook_text"), "hook_style": hook["style"]},
        "elapsed_sec": round(time.time() - t0, 1), "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    if meta_file:
        rep["outputs"]["meta"] = meta_file.name
    lufs = (rep["audio"]["final_loudness"] or {}).get("lufs")
    rep["lufs"] = lufs
    rep["lufs_ok"] = lufs is not None and -15.5 <= lufs <= -13.5
    rep["quality_gate_passed"] = gate["passes"]
    rep_path = out_dir / f"{name}_report.json"
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if kpi_fail:                       # 리포트는 남기고, 불합격 영상은 드라이브로 보내지 않는다
        raise RuntimeError("품질 KPI 불합격: " + kpi_fail)
    files = [final, cover, rep_path, srt] + ([meta_file] if meta_file else []) + [final.with_suffix(".voice.json")]
    if upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            for f in files:
                tmp = DRIVE_OUT / (f.name + ".part")
                shutil.copy2(f, tmp)
                tmp.replace(DRIVE_OUT / f.name)
            rep["uploaded_to"] = str(DRIVE_OUT)
            log(f"드라이브 업로드: {', '.join(f.name for f in files)}")
        except OSError as e:
            rep["upload_error"] = str(e)
            log(f"드라이브 업로드 실패: {e}")
        rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        if rep.get("uploaded_to"):
            shutil.copy2(rep_path, DRIVE_OUT / rep_path.name)
    log(f"완료: {final.name} {rep['video']['duration_sec']}s · 컷 {len(durs)} · 평균 {rep['cuts']['avg_cut_sec']}s · {lufs} LUFS")
    return rep


def make_clip_spec(order: dict, final: Path, meta: Path | None = None, out_dir: Path | None = None) -> Path:
    """#286 C-3: 렌더 결과에서 네이버 클립 스펙 JSON 만 만든다(`<name>_clip_spec.json`). 브라우저는 열지 않는다.
    category1/2 는 docs/clip_specs/naver_clip_example.json 기본값, product_name 은 주문서에 있으면 채우고 없으면 빈 값."""
    from studio.uploaders import naver_clip_uploader as clip
    final = Path(final)
    out_dir = Path(out_dir) if out_dir else final.parent
    name = final.stem[:-6] if final.stem.endswith("_final") else final.stem
    base = json.loads((ROOT / "docs" / "clip_specs" / "naver_clip_example.json").read_text(encoding="utf-8-sig"))
    m = None
    if meta and Path(meta).is_file():
        m = clip.yu.parse_meta(Path(meta).read_text(encoding="utf-8-sig"))
    p = clip.build_payload(final, m, title=order.get("title"), description=order.get("description"))
    spec = {"video": str(final), "description": p["clip_text"],
            "category1": base["category1"], "category2": base["category2"],
            "product_name": str(order.get("product_name") or order.get("product_ko") or ""),
            "cover_index": base.get("cover_index", 1), "ai_use": True,
            "narration": order.get("narration") or "", "eye_checked": False}
    dst = out_dir / f"{name}_clip_spec.json"
    dst.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return dst


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("order")
    ap.add_argument("--out", default=None, help="결과 폴더 (기본 rendered/)")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--reuse", action="store_true", help="이미 만든 정지컷·TTS 원본 재사용")
    ap.add_argument("--engine", choices=["remotion", "ffmpeg"], default=None,
                    help="영상 합성 엔진. 기본 remotion(서브픽셀 줌/팬), ffmpeg=구 zoompan 롤백")
    ap.add_argument("--clip", action="store_true", help="#286: 렌더 뒤 네이버 클립 스펙 JSON(<name>_clip_spec.json)만 만든다(브라우저 안 연다)")
    ap.add_argument("--clip-publish", action="store_true", help="#286: 미구현(주열님 1건 확인 뒤) — 주면 clip_publish_locked 로그 후 종료")
    a = ap.parse_args(argv)
    if a.clip_publish:
        print("clip_publish_locked: 클립 자동 등록은 주열님 1건 테스트 확인 전까지 잠겨 있습니다", flush=True)
        return 2
    global VIDEO_ENGINE
    VIDEO_ENGINE = a.engine
    order = json.loads(Path(a.order).read_text(encoding="utf-8-sig"))
    q = DRIVE_OUT.parent                         # 드라이브 shorts-queue/ (blog_drafts/·clips/ 상대 경로용)
    rep = build(order, Path(a.out) if a.out else None, upload=not a.no_upload, reuse=a.reuse,
                bases=[Path(a.order).parent, q, q / "clips"])
    if a.clip:
        out = Path(a.out) if a.out else ROOT / "rendered"
        o = rep["outputs"]
        spec = make_clip_spec(order, out / o["video"], (out / o["meta"]) if o.get("meta") else None, out)
        print(f"클립 스펙 저장: {spec}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
