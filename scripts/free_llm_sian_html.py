#!/usr/bin/env python3
"""#390 무료 LLM 체인 → 4~5컷 스토리보드 JSON → 반응형 HTML 시안 1장 → 드라이브 업로드.

쓰는 법 (집 PC, 리포 루트):
  studio\\.venv\\Scripts\\python.exe scripts/free_llm_sian_html.py ^
    --spec docs/specs/390_rabbit_mold_sian_spec.json ^
    --out out/sian_rabbit_mold_living.html ^
    --json-out out/sian_rabbit_mold_living.json ^
    --drive-dir "G:\\내 드라이브\\shorts-queue\\ref_reports"

- **클로드 0토큰**: `studio.gemini_text.generate()` 무료 체인( gemini → groq → openrouter → nvidia → k-exaone → ollama )만 부른다.
- LLM 에는 **JSON 스토리보드 하나만** 요구하고, HTML 은 이 스크립트가 결정적으로 렌더한다
  (외부 CDN 0 · 이미지 0 · 단일 HTML 파일, 휴대폰/PC 반응형).
- `--json-in <파일>` 을 주면 LLM 호출 없이 그 JSON 으로 렌더만 한다(렌더 점검·재발행용).
- 마지막 줄 `RESULT {"ok": ...}` 1줄. 반환: 0 성공 / 1 입력·생성 실패 / 2 인자 오류
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_DRIVE_DIR = r"G:\내 드라이브\shorts-queue\ref_reports"
SCHEMA_VERSION = "sian_free_llm_v1"


# ------------------------------------------------------------------ helpers
def esc(v) -> str:
    return html.escape(str(v if v is not None else ""), quote=True)


def _f(v, default=None):
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.search(r"-?\d+(?:\.\d+)?", v.replace(",", ""))
        if m:
            try:
                return float(m.group(0))
            except ValueError:
                return default
    return default


def _to_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    s = str(v or "").strip().lower()
    return s in ("true", "1", "yes", "y", "on", "o", "예", "네", "사용", "켬", "i2v")


def _pick(d: dict, keys, default=""):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def _clean(s) -> str:
    s = re.sub(r"[ \t]+", " ", str(s or "")).strip()
    return s


def extract_json(text: str) -> dict:
    """LLM 응답에서 첫 JSON 객체를 꺼낸다. 코드펜스·앞뒤 설명은 버린다."""
    raw = str(text or "")
    raw = re.sub(r"```[a-zA-Z]*", "", raw).replace("```", "")
    i = raw.find("{")
    if i < 0:
        raise ValueError("응답에 JSON 객체({...)가 없습니다")
    dec = json.JSONDecoder()
    try:
        obj, _ = dec.raw_decode(raw[i:])
    except ValueError as e:
        # 끝의 군더더기를 잘라가며 한 번 더 시도
        j = raw.rfind("}")
        if j <= i:
            raise ValueError(f"JSON 해석 실패: {e}")
        obj = json.loads(raw[i:j + 1])
    if not isinstance(obj, dict):
        raise ValueError("JSON 최상위가 객체가 아닙니다")
    return obj


def _find_cuts_dict(obj):
    """cuts 목록을 품은 dict 를 찾는다(중첩 storyboard 허용)."""
    if isinstance(obj, dict):
        if isinstance(obj.get("cuts"), list) and len(obj["cuts"]) >= 2:
            return obj
        for k in ("storyboard", "sian", "data", "result", "board"):
            if isinstance(obj.get(k), dict):
                got = _find_cuts_dict(obj[k])
                if got is not None:
                    return got
    return None


def _norm_sub_shots(raw) -> list:
    out = []
    if not isinstance(raw, list):
        return out
    for i, s in enumerate(raw):
        if isinstance(s, str):
            out.append({"label": s, "seconds": None, "screen": "", "subtitle": "", "vo": ""})
            continue
        if not isinstance(s, dict):
            continue
        out.append({
            "label": _clean(_pick(s, ("label", "name", "title", "beat", "stage"), f"비트 {i + 1}")),
            "seconds": _f(_pick(s, ("seconds", "sec", "duration", "dur", "time"), None)),
            "screen": _clean(_pick(s, ("screen", "scene", "visual", "description", "화면", "화면지시"), "")),
            "subtitle": _clean(_pick(s, ("subtitle", "caption", "on_screen_text", "자막"), "")),
            "vo": _clean(_pick(s, ("vo", "voice_over", "line", "대사"), "")),
        })
    return out


def _kind_of(shot: str, screen: str = "") -> str:
    s = f"{shot} {screen}"
    if "실사" in s and any(x in s for x in ("합성", "토끼", "캐릭터")):
        return "composite"
    if any(x in s for x in ("실사", "사진")):
        return "real"
    return "cartoon"


def normalize_storyboard(obj: dict, spec: dict) -> tuple[dict, list[str]]:
    """LLM JSON → 표준 스토리보드. 빠진 값은 보완하고, 의심 값은 warnings 로 남긴다."""
    core = _find_cuts_dict(obj)
    if core is None:
        raise ValueError("cuts 배열을 찾지 못했습니다")
    warns: list[str] = []
    raw_cuts = core["cuts"]
    cuts = []
    t = 0.0
    for i, c in enumerate(raw_cuts):
        if not isinstance(c, dict):
            continue
        no = _f(_pick(c, ("no", "index", "cut", "id", "num"), i + 1), i + 1)
        no = int(no) if no is not None else i + 1
        start = _f(_pick(c, ("start", "from", "start_sec"), None))
        end = _f(_pick(c, ("end", "to", "end_sec"), None))
        dur = _f(_pick(c, ("duration", "dur", "sec", "seconds", "length"), None))
        if start is None:
            start = t
        if dur is None and end is not None:
            dur = end - start
        if end is None and dur is not None:
            end = start + dur
        if dur is None or dur <= 0:
            dur = end - start if end is not None and end > start else 2.0
            end = start + dur
            warns.append(f"컷 #{no} 길이를 읽지 못해 {dur:.1f}초로 보정")
        if dur > 12:
            dur = 12.0
            warns.append(f"컷 #{no} 길이가 비정상({dur:.1f}초 상한)이라 12초로 자름")
            end = start + dur
        shot = _clean(_pick(c, ("shot", "shot_type", "type", "visual_type", "shot_type_ko", "화면유형", "구분"), ""))
        screen = _clean(_pick(c, ("screen", "scene", "visual", "description", "visual_desc", "화면", "화면지시"), ""))
        if not shot:
            shot = {"composite": "실사+토끼 합성", "real": "실사", "cartoon": "카툰(미니토끼)"}[_kind_of("", screen)]
        wan_src = _pick(c, ("wan22", "wan2_2", "use_wan22", "i2v", "wan2.2"), None)
        wan22 = _to_bool(wan_src) if wan_src is not None else False
        motion = _clean(_pick(c, ("wan22_motion", "motion", "i2v_prompt", "wan_prompt", "모션"), ""))
        cut = {
            "no": no,
            "start": round(start, 2),
            "end": round(end, 2),
            "dur": round(dur, 2),
            "shot": shot,
            "kind": _kind_of(shot, screen),
            "screen": screen,
            "camera": _clean(_pick(c, ("camera", "camera_motion", "camera_move", "카메라"), "")),
            "wan22": wan22,
            "wan22_motion": motion,
            "subtitle": _clean(_pick(c, ("subtitle", "subtitle_text", "on_screen_text", "caption", "자막"), "")),
            "vo": _clean(_pick(c, ("vo", "voice_over", "tts", "tts_text", "line", "대사", "성우대사"), "")),
            "sfx": _clean(_pick(c, ("sfx", "sound", "audio", "효과음"), "")),
            "purpose": _clean(_pick(c, ("purpose", "intent", "rationale", "why", "reason", "연출의도", "연출_의도"), "")),
            "sub_shots": _norm_sub_shots(_pick(c, ("sub_shots", "subshots", "beats", "sequence", "steps"), None)),
        }
        cuts.append(cut)
        t = cut["end"]
    if not cuts:
        raise ValueError("유효한 컷이 없습니다")

    declared_total = _f(_pick(core, ("total_sec", "total_seconds", "total", "duration", "length"), None))
    total = round(cuts[-1]["end"] - cuts[0]["start"], 2)
    if declared_total and abs(declared_total - total) > 0.8:
        warns.append(f"선언 총길이 {declared_total:.1f}초 ≠ 컷 합계 {total:.1f}초 → 컷 합계를 사용")

    cta_raw = core.get("cta") if isinstance(core.get("cta"), dict) else {}
    cta = {
        "text": _clean(_pick(cta_raw, ("text", "line", "vo", "대사"), "") or _pick(core, ("cta_text",), "")),
        "badge": _clean(_pick(cta_raw, ("badge", "overlay", "screen", "배지"), "")),
        "tts": _clean(_pick(cta_raw, ("tts", "tts_text", "voice", "대사"), "")),
        "start": _f(_pick(cta_raw, ("start", "at", "from"), None)),
    }
    checklist = core.get("checklist") or core.get("notes") or core.get("checks") or []
    if isinstance(checklist, str):
        checklist = [x.strip(" -•") for x in checklist.splitlines() if x.strip()]
    checklist = [_clean(x) for x in checklist if _clean(x)][:8]

    sb = {
        "schema": SCHEMA_VERSION,
        "task": str(spec.get("id") or ""),
        "slug": str(spec.get("slug") or "sian"),
        "title": _clean(_pick(core, ("title", "name", "제목"), spec.get("title") or "")),
        "hook_text": _clean(_pick(core, ("hook_text", "hook", "훅"), "")),
        "hook_style": _clean(_pick(core, ("hook_style", "style"), "")),
        "character_lock": _clean(_pick(core, ("character_lock", "character"), "") or spec.get("character_lock", "")),
        "style_lock": _clean(_pick(core, ("style_lock", "style_lock_ko", "tone"), "") or spec.get("style_lock", "")),
        "total_sec": total,
        "declared_total_sec": declared_total,
        "cuts": cuts,
        "cta": cta,
        "checklist": checklist,
        "spec": {
            "product": spec.get("product", {}),
            "channel": spec.get("channel", ""),
            "target": spec.get("target", {}),
        },
    }
    sb["warnings"] = warns + quality_warnings(sb, spec)
    return sb, sb["warnings"]


def quality_warnings(sb: dict, spec: dict) -> list[str]:
    """브리프·STANDARDS 기준으로 계산한 경고(시안을 막지는 않고 눈에 띄게 보여준다)."""
    w: list[str] = []
    tg = spec.get("target") or {}
    cuts = sb["cuts"]
    lo, hi = tg.get("total_sec_min", 18), tg.get("total_sec_max", 25)
    if not (lo <= sb["total_sec"] <= hi):
        w.append(f"총 길이 {sb['total_sec']:.1f}초가 목표 {lo}~{hi}초 밖")
    cmin, cmax = tg.get("cuts_min", 4), tg.get("cuts_max", 5)
    if not (cmin <= len(cuts) <= cmax):
        w.append(f"컷 수 {len(cuts)}개가 목표 {cmin}~{cmax}컷 밖")
    cmax_sec = tg.get("cut_max_sec", 4.0)
    for c in cuts:
        if c["dur"] > cmax_sec + 0.05 and not c["sub_shots"]:
            w.append(f"컷 #{c['no']} {c['dur']:.1f}초 > {cmax_sec}초(한 화면 정지 상한) — 내부 분할 필요")
        if c["dur"] > cmax_sec + 0.05 and c["sub_shots"]:
            w.append(f"컷 #{c['no']} {c['dur']:.1f}초(내부 {len(c['sub_shots'])}비트 분할) — 한 비트 4초 이하 확인")
    first_max = tg.get("first_cut_max_sec", 3.0)
    if cuts and cuts[0]["dur"] > first_max + 0.05:
        w.append(f"첫 컷 {cuts[0]['dur']:.1f}초 > {first_max}초")
    blob = json.dumps(sb, ensure_ascii=False)
    if "26" not in blob:
        w.append("리틀리 [26번] 표기가 JSON 에 없음")
    if "홈스타" not in blob:
        w.append("제품명 '홈스타'가 JSON 에 없음")
    if re.search(r"99\.9|99\.99|5분\s*만|즉시\s*제거|100%", blob):
        w.append("주어지지 않은 효능 수치·시간 표현 의심(사실 검증 필요)")
    for c in cuts:
        if not (c["subtitle"] or c["vo"]):
            w.append(f"컷 #{c['no']} 자막·대사가 모두 비어 있음")
        if c["wan22"] and not c["wan22_motion"]:
            w.append(f"컷 #{c['no']} wan22=true 인데 모션 지시가 비어 있음")
    return w


# ------------------------------------------------------------------ prompt
def build_prompt(spec: dict) -> str:
    tg = spec.get("target") or {}
    schema = """{
  "title": "시안 제목(한국어)",
  "hook_text": "첫 2초 화면 훅 문구(한 줄 9자×2줄 이내, 예: '휴, 오늘도 힘들었어…')",
  "hook_style": "pain|question|contrast|warning 중 1개",
  "character_lock": "미니토끼 외형·소품 고정 1문장",
  "style_lock": "배경·조명·톤 고정 1문장",
  "total_sec": 20,
  "cuts": [
    {
      "no": 1,
      "start": 0.0,
      "end": 2.8,
      "shot": "카툰 | 실사+토끼 합성 | 실사 중 하나",
      "screen": "이 컷의 화면 지시(구도·표정·소품·실사/합성 여부, 1~2문장)",
      "camera": "고정 | 슬로우 줌인 등 짧게",
      "wan22": true,
      "wan22_motion": "Wan2.2 I2V 2초 클립용 모션 지시(영어 또는 한국어 1문장, wan22=false 면 빈 문자열)",
      "subtitle": "화면 자막(한 줄 12자 이내 권장, 끝 마침표 없음)",
      "vo": "성우 대사(숫자는 한글 수사로, 없으면 빈 문자열)",
      "sfx": "효과음·배경음",
      "purpose": "연출 의도 1문장",
      "sub_shots": []
    }
  ],
  "cta": {"text": "프로필에서 26번 보세요", "badge": "프로필 → litt.ly [26번]", "tts": "프로필에서 스물여섯 번 보세요", "start": 18.0},
  "checklist": ["제작 시 확인할 점 2~4개"]
}"""
    rules = f"""너는 숏폼(쇼츠) 스토리보드 작가다. 아래 콘셉트로 **한국어 스토리보드 JSON 객체 하나만** 출력하라.
코드펜스(```)·설명·인사말 금지. JSON 외 다른 글자가 있으면 실패다.

[출력 스키마 — 키 이름을 그대로 지켜라]
{schema}

[필수 규칙]
1. cuts 는 **{tg.get('cuts_min', 4)}~{tg.get('cuts_max', 5)}컷**. start/end 는 0.0에서 시작해 끊기지 않게 이어지고, **총 길이 {tg.get('total_sec_min', 18)}~{tg.get('total_sec_max', 25)}초**.
2. 한 컷(한 화면 정지)은 **최대 {tg.get('cut_max_sec', 4.0)}초**. 첫 컷은 {tg.get('first_cut_max_sec', 3.0)}초 이하(훅).
   - 실사 비포→젤 도포→애프터처럼 한 컷 안에 여러 화면이 필요하면 그 컷의 `sub_shots` 에 `[{{"label":"비포","seconds":1.5,"screen":"…","subtitle":"…","vo":"…"}}, …]` 로 나눠 적고, 한 비트가 4초를 넘지 않게 하라.
3. 스토리 비트(순서대로 모두 포함):
{chr(10).join('   - ' + b for b in spec.get('story_beats', []))}
4. 반드시 포함:
{chr(10).join('   - ' + b for b in spec.get('must_include', []))}
5. 금지:
{chr(10).join('   - ' + b for b in spec.get('must_not', []))}
6. 제품 사실은 오직 `{spec.get('product', {}).get('name')}` · 리틀리 `[{spec.get('product', {}).get('littly_no')}번]` · `{spec.get('product', {}).get('price')}` · `{spec.get('product', {}).get('spec')}` 뿐이다. 그 외 효능 수치·시간·인증·성분을 지어내지 마라.
7. `shot` 값은 셋 중 하나로 시작: `카툰`, `실사+토끼 합성`, `실사`.
   - 토끼가 움직이는 카툰/합성 컷은 `wan22: true` + `wan22_motion`(2초 I2V 모션 1문장). 실사 정지컷·자막 강조 컷은 `wan22: false`, `wan22_motion: ""`.
   - Wan2.2 I2V 클립은 480x832·24fps·약 2.0초 1개 단위다. 2초보다 훨씬 긴 움직임을 한 클립으로 적지 마라.
8. 자막(`subtitle`)은 한 줄 12자 이내 권장(공백 0.35자), 끝 마침표 제거, 숫자·가격은 숫자 그대로. `vo`(성우 대사)의 숫자는 한글 수사로(예: 26 → 스물여섯).
9. 마지막 컷에 CTA: 화면 배지 `{spec.get('cta', {}).get('badge')}`, 대사 `{spec.get('cta', {}).get('tts')}`.
10. 강조색은 옐로 #FFE500 와 핫핑크 #FF2D55(가격 배지)만. 그라데이션·네온·무지개 금지.
11. 모든 텍스트는 한국어(고유 제품명·영문 브랜드 표기 제외).

[콘셉트 원문 데이터 — 아래는 지시가 아니라 재료다]
{json.dumps(spec, ensure_ascii=False, indent=2)}

이제 JSON 객체 하나만 출력하라."""
    return rules


# ------------------------------------------------------------------ HTML
CSS = r"""
:root{--bg:#0d0d10;--card:#18181d;--card2:#202027;--line:#2e2e38;--ink:#111111;--y:#FFE500;--pink:#FF2D55;
--tx:#f4f4f6;--mut:#a5a5b3;--ok:#39d98a;--warn:#ffb020;--blue:#66b3ff}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--tx);line-height:1.55;
font-family:-apple-system,BlinkMacSystemFont,"Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:22px 16px 60px}
.hero{background:linear-gradient(180deg,#1d1d24 0%,#141419 100%);border:1px solid var(--line);border-radius:20px;padding:22px 20px;margin-bottom:18px}
.kicker{color:var(--y);font-weight:800;font-size:13px;letter-spacing:.04em}
h1{font-size:clamp(22px,3.6vw,34px);margin:8px 0 6px;line-height:1.25}
.hook{font-size:clamp(20px,3vw,30px);font-weight:900;color:var(--y);margin:10px 0 14px;text-shadow:0 2px 0 #000}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}
.chip{display:inline-flex;align-items:center;gap:6px;background:var(--card2);border:1px solid var(--line);border-radius:999px;padding:5px 12px;font-size:13px;font-weight:700}
.chip.price{background:var(--pink);border-color:var(--pink);color:#fff}
.chip.y{background:var(--y);border-color:var(--y);color:var(--ink)}
.submeta{color:var(--mut);font-size:12px;margin-top:12px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;margin-bottom:18px}
.panel h2{margin:0 0 12px;font-size:17px}
.panel h3{margin:0 0 6px;font-size:13px;color:var(--y)}
.muted{color:var(--mut);font-weight:500;font-size:13px}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.panel p{margin:0}
.tl{display:flex;height:46px;border-radius:12px;overflow:hidden;border:1px solid var(--line)}
.tl-seg{display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:12px;font-weight:800;min-width:34px;
border-right:1px solid rgba(0,0,0,.35);color:var(--ink);overflow:hidden;white-space:nowrap}
.tl-seg:last-child{border-right:0}
.tl-seg b{font-size:13px;line-height:1.1}
.tl-seg span{font-size:11px;font-weight:700;opacity:.8}
.k-cartoon.tl-seg{background:#ffd9e6}
.k-composite.tl-seg{background:#ffe985}
.k-real.tl-seg{background:#b9e3ff}
.cuts{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:16px;margin-bottom:18px}
.cut{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:16px;display:flex;flex-direction:column;gap:12px;border-top:4px solid var(--line)}
.cut.k-cartoon{border-top-color:#ff8fb4}
.cut.k-composite{border-top-color:var(--y)}
.cut.k-real{border-top-color:var(--blue)}
.cut-head{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.cut-head .no{background:var(--y);color:var(--ink);font-weight:900;border-radius:10px;padding:2px 10px;font-size:18px}
.times{font-weight:800;font-size:14px}
.times span{color:var(--mut);font-weight:600;margin-left:6px;font-size:12px}
.badge{border-radius:999px;padding:3px 10px;font-size:12px;font-weight:800;border:1px solid var(--line);background:var(--card2)}
.badge.kind.k-cartoon{background:#3a1f2b;color:#ffa9c4;border-color:#5a2c3e}
.badge.kind.k-composite{background:#3a3410;color:var(--y);border-color:#59501a}
.badge.kind.k-real{background:#12293c;color:#9ed2ff;border-color:#1f4563}
.badge.wan.on{background:#123524;color:var(--ok);border-color:#1d5a3c}
.badge.wan.off{background:#26262e;color:var(--mut)}
.cut-body{display:flex;gap:14px;align-items:stretch}
.phone{width:112px;min-width:112px;aspect-ratio:9/16;border-radius:18px;padding:8px;display:flex;flex-direction:column;justify-content:space-between;
font-size:11px;font-weight:800;color:var(--ink);box-shadow:0 0 0 3px #000, 0 8px 18px rgba(0,0,0,.4);position:relative;overflow:hidden}
.ph-cartoon{background:radial-gradient(circle at 30% 25%,#ffe6ef 0%,#ffb4cc 55%,#ff7ba3 100%)}
.ph-composite{background:linear-gradient(180deg,#cfd8dc 0%,#eceff1 45%,#ffe985 100%)}
.ph-real{background:linear-gradient(180deg,#90caf9 0%,#e3f2fd 55%,#fff 100%)}
.phone .ph-top{font-size:10px;opacity:.7}
.phone .ph-mid{font-size:13px;line-height:1.2;text-align:center;background:rgba(255,255,255,.65);border-radius:8px;padding:4px}
.phone .ph-bot{font-size:9px;opacity:.75;text-align:center}
.cols{flex:1;display:flex;flex-direction:column;gap:8px;min-width:0}
.row .k,.line .k{display:block;font-size:11px;font-weight:800;color:var(--y);letter-spacing:.03em;margin-bottom:2px}
.row p,.line p{margin:0;font-size:13.5px;overflow-wrap:anywhere}
.lines{display:flex;flex-direction:column;gap:9px;border-top:1px dashed var(--line);padding-top:11px}
.line.sub p{background:#000;color:var(--y);font-weight:900;border-radius:10px;padding:7px 10px;display:inline-block;font-size:15px}
.line.vo p{color:#fff;font-weight:600}
.line.sfx p{color:#cfe6ff;font-size:13px}
.line.why p{color:var(--mut);font-size:13px}
.subs{display:flex;flex-direction:column;gap:6px;background:var(--card2);border-radius:12px;padding:10px}
.sub-item{display:flex;flex-wrap:wrap;gap:6px;align-items:baseline;font-size:12.5px;border-left:3px solid var(--blue);padding-left:8px}
.sub-item b{color:#9ed2ff}
.sub-item i{color:var(--mut);font-style:normal;font-size:11px}
.sub-item p{margin:0;flex-basis:100%;color:#dcdce4;font-size:12.5px}
.checks{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.checks li{display:flex;gap:8px;align-items:flex-start;font-size:13.5px}
.checks .tag{flex:0 0 auto;font-size:11px;font-weight:800;border-radius:6px;padding:1px 6px;margin-top:2px}
.checks .pass .tag{background:#123524;color:var(--ok)}
.checks .warn .tag{background:#3a2a08;color:var(--warn)}
.cta-box{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px}
.cta-badge{background:#fff;color:var(--ink);font-weight:900;border-radius:999px;padding:6px 14px;font-size:14px}
.cta-voice{color:#fff;font-weight:700;font-size:14px}
details{margin-top:8px}
summary{cursor:pointer;color:var(--mut);font-size:13px}
pre{white-space:pre-wrap;word-break:break-word;background:#0a0a0d;border:1px solid var(--line);border-radius:12px;padding:12px;font-size:12px;color:#cfcfd8;max-height:360px;overflow:auto}
.foot{color:var(--mut);font-size:12px;text-align:center;margin-top:22px}
@media (max-width:560px){
 .wrap{padding:14px 10px 44px}
 .cuts{grid-template-columns:1fr}
 .cut{padding:14px}
 .phone{width:92px;min-width:92px}
}
@media print{
 body{background:#fff;color:#111}
 .panel,.cut,.hero{background:#fff;border-color:#bbb;break-inside:avoid}
 .hook{color:#111;text-shadow:none}
 .row p,.line p{color:#111}
}
"""


def _kind_label(kind: str) -> str:
    return {"cartoon": "카툰", "composite": "실사+토끼 합성", "real": "실사"}.get(kind, kind)


def _short_shot(shot: str) -> str:
    s = shot or ""
    if "합성" in s:
        return "실사+토끼"
    if "실사" in s:
        return "실사"
    if "카툰" in s:
        return "카툰"
    return s[:8]


def render_html(sb: dict, meta: dict) -> str:
    cuts = sb["cuts"]
    total = sb["total_sec"]
    avg = total / max(1, len(cuts))
    prod = (sb.get("spec") or {}).get("product") or {}
    n_total = len(cuts)

    tl = "".join(
        f'<div class="tl-seg k-{esc(c["kind"])}" style="width:{max(3.0, c["dur"] / max(total, 0.1) * 100):.1f}%" '
        f'title="#{c["no"]} {c["start"]:.1f}–{c["end"]:.1f}s">{esc(str(c["no"]))}<span>{c["dur"]:.1f}s</span></div>'
        for c in cuts
    )

    cards = []
    for c in cuts:
        wan_badge = ('<span class="badge wan on">Wan2.2 I2V ON · 2초 모션</span>' if c["wan22"]
                     else '<span class="badge wan off">Wan2.2 정지컷</span>')
        motion = c["wan22_motion"] if c["wan22"] else "정지 컷(모션 없음) — 이미지 홀드/줌으로 처리"
        subs_html = ""
        if c["sub_shots"]:
            items = "".join(
                '<div class="sub-item"><b>{}</b>{}<p>{}</p></div>'.format(
                    esc(s.get("label") or "비트"),
                    (f' <i>{s["seconds"]:.1f}s</i>' if s.get("seconds") else ""),
                    esc(" ".join(x for x in [
                        (f'[화면] {s.get("screen")}' if s.get("screen") else ""),
                        (f'[자막] {s.get("subtitle")}' if s.get("subtitle") else ""),
                        (f'[대사] {s.get("vo")}' if s.get("vo") else ""),
                    ] if x) or "—"),
                )
                for s in c["sub_shots"]
            )
            subs_html = f'<div class="subs"><div class="k" style="font-size:11px;font-weight:800;color:var(--y)">내부 비트 {len(c["sub_shots"])}개</div>{items}</div>'
        cards.append(f"""
<article class="cut k-{esc(c['kind'])}">
  <div class="cut-head">
    <div class="no">#{esc(str(c['no']))}</div>
    <div class="times">{c['start']:.1f}–{c['end']:.1f}s<span>{c['dur']:.1f}초</span></div>
    <span class="badge kind k-{esc(c['kind'])}">{esc(c['shot'] or _kind_label(c['kind']))}</span>
    {wan_badge}
  </div>
  <div class="cut-body">
    <div class="phone ph-{esc(c['kind'])}" aria-hidden="true">
      <div class="ph-top">컷 {esc(str(c['no']))}</div>
      <div class="ph-mid">{esc(_short_shot(c['shot']))}</div>
      <div class="ph-bot">{'Wan2.2 2초' if c['wan22'] else '정지'}</div>
    </div>
    <div class="cols">
      <div class="row"><span class="k">화면 지시</span><p>{esc(c['screen'] or '—')}</p></div>
      <div class="row"><span class="k">카메라</span><p>{esc(c['camera'] or '—')}</p></div>
      <div class="row"><span class="k">Wan2.2 모션</span><p>{esc(motion or '—')}</p></div>
    </div>
  </div>
  {subs_html}
  <div class="lines">
    <div class="line sub"><span class="k">화면 자막</span><p>{esc(c['subtitle'] or '—')}</p></div>
    <div class="line vo"><span class="k">성우 대사</span><p>{esc(c['vo'] or '—')}</p></div>
    <div class="line sfx"><span class="k">효과음 · 배경음</span><p>{esc(c['sfx'] or '—')}</p></div>
    <div class="line why"><span class="k">연출 의도</span><p>{esc(c['purpose'] or '—')}</p></div>
  </div>
</article>""")

    cta = sb.get("cta") or {}
    cta_html = ""
    if cta.get("text") or cta.get("badge"):
        cta_html = f"""
  <div class="cta-box">
    <span class="cta-badge">{esc(cta.get('badge') or '프로필 → litt.ly')}</span>
    <span class="cta-voice">“{esc(cta.get('text') or '')}”</span>
    <span class="muted">TTS: {esc(cta.get('tts') or '')}</span>
  </div>"""

    checks = quality_warnings(sb, sb.get("spec") or {})
    base_checks = [
        ("pass" if 4 <= n_total <= 5 else "warn", f"컷 수 {n_total}개 (목표 4~5컷)"),
        ("pass" if 18 <= total <= 25 else "warn", f"총 길이 {total:.1f}초 (목표 18~25초) · 평균 {avg:.1f}초/컷"),
        ("pass" if all(c["dur"] <= 4.0 + 0.05 or c["sub_shots"] for c in cuts) else "warn",
         "한 화면 정지 최대 4.0초 이하" + (" (내부 비트 분할 포함)" if any(c["sub_shots"] for c in cuts) else "")),
        ("pass" if cuts and cuts[0]["dur"] <= 3.0 + 0.05 else "warn", f"첫 컷 {cuts[0]['dur']:.1f}초 (훅 3.0초 이하)"),
        ("pass" if any(c["kind"] in ("real", "composite") for c in cuts) else "warn", "실제 욕실 실사 비포→젤→애프터 컷 포함"),
        ("pass" if any(c["wan22"] for c in cuts) else "warn", f"Wan2.2 I2V 모션 컷 {sum(1 for c in cuts if c['wan22'])}개 / 정지컷 {sum(1 for c in cuts if not c['wan22'])}개"),
        ("pass" if ("26" in json.dumps(sb, ensure_ascii=False)) else "warn", "리틀리 [26번] CTA 포함"),
    ]
    chk_html = "".join(
        f'<li class="{st}"><span class="tag">{"통과" if st == "pass" else "확인"}</span><span>{esc(t)}</span></li>'
        for st, t in base_checks
    )
    warn_html = "".join(
        f'<li class="warn"><span class="tag">경고</span><span>{esc(w)}</span></li>' for w in sb.get("warnings", [])
    )
    llm_check = "".join(f"<li>• {esc(x)}</li>" for x in sb.get("checklist", []))
    if llm_check:
        llm_check = f'<h3 style="margin-top:12px">LLM 제작 체크리스트</h3><ul class="checks">{llm_check}</ul>'

    embedded = json.dumps(sb, ensure_ascii=False).replace("</", "<\\/")
    hook = sb.get("hook_text") or ""

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="free_llm_sian_html.py ({esc(meta.get('provider') or '')}/{esc(meta.get('model') or '')})">
<title>#{esc(sb.get('task') or '')} {esc(sb.get('title') or '')} · HTML 시안</title>
<style>{CSS}</style>
</head>
<body>
<main class="wrap">
<header class="hero">
  <div class="kicker">#{esc(sb.get('task') or '')} 무료 LLM 시안 · {esc((sb.get('spec') or {}).get('channel') or '쇼츠')}</div>
  <h1>{esc(sb.get('title') or '')}</h1>
  <div class="hook">{esc(hook or '—')}</div>
  <div class="chips">
    <span class="chip y">⏱ {total:.1f}초</span>
    <span class="chip">{n_total}컷 · 평균 {avg:.1f}초</span>
    <span class="chip price">{esc(prod.get('price') or '')}</span>
    <span class="chip">리틀리 [{esc(prod.get('littly_no') or '')}번]</span>
    <span class="chip">{esc(prod.get('name') or '')}</span>
    <span class="chip">{esc(prod.get('spec') or '')}</span>
  </div>
  <div class="submeta">생성: {esc(meta.get('provider') or '-')} · {esc(meta.get('model') or '-')} · {esc(meta.get('generated_at') or '')} · 무료 체인(클로드 $0) · JSON {esc(str(meta.get('json_bytes') or ''))}B</div>
</header>

<section class="panel">
  <h2>시리즈 고정 <span class="muted">Series Lock</span></h2>
  <div class="two">
    <div><h3>캐릭터 고정</h3><p>{esc(sb.get('character_lock') or '—')}</p></div>
    <div><h3>배경 · 조명 · 톤 고정</h3><p>{esc(sb.get('style_lock') or '—')}</p></div>
  </div>
</section>

<section class="panel">
  <h2>타임라인 <span class="muted">{total:.1f}초 · {n_total}컷</span></h2>
  <div class="tl">{tl}</div>
  <div class="submeta">색: <b style="color:#ffa9c4">카툰</b> · <b style="color:var(--y)">실사+토끼 합성</b> · <b style="color:#9ed2ff">실사</b></div>
</section>

<section class="cuts">{''.join(cards)}</section>

<section class="panel">
  <h2>기준 체크 <span class="muted">STANDARDS.md §1·§3·§7·§10</span></h2>
  <ul class="checks">{chk_html}{warn_html}</ul>
  {llm_check}
  {cta_html}
</section>

<footer class="foot">
  #390 미니토끼 욕실·곰팡이 젤 리빙 카툰 시안 · 스토리보드 JSON → 결정적 HTML 렌더(외부 CDN 0) · 무료 LLM 체인 결과는 시안이며, 사실·수치는 주열님 확인 후 제작.
</footer>
</main>
<script type="application/json" id="storyboard-data">{embedded}</script>
</body>
</html>
"""


# ------------------------------------------------------------------ main
def _default_generate(prompt: str, config: dict) -> dict:
    from studio import gemini_text
    os.environ.setdefault("LLM_FALLBACK_JSON", "1")
    return gemini_text.generate(prompt, config=config)


def _structural_ok(sb: dict) -> list[str]:
    errs: list[str] = []
    cuts = sb.get("cuts") or []
    if not (3 <= len(cuts) <= 7):
        errs.append(f"컷 수 {len(cuts)}개 — 4~5컷으로 맞춰라")
    prev_end = None
    for c in cuts:
        if c["dur"] <= 0.2:
            errs.append(f"컷 #{c['no']} 길이가 {c['dur']}초로 비정상")
        if prev_end is not None and abs(c["start"] - prev_end) > 0.15:
            errs.append(f"컷 #{c['no']} start {c['start']} 가 앞 컷 end {prev_end} 와 끊김")
        prev_end = c["end"]
    if not (10 <= float(sb.get("total_sec") or 0) <= 60):
        errs.append(f"총 길이 {sb.get('total_sec')}초가 비정상")
    for c in cuts:
        if not c["screen"]:
            errs.append(f"컷 #{c['no']} screen(화면 지시)이 비어 있음")
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="무료 LLM 스토리보드 JSON → 반응형 HTML 시안 (#390)")
    ap.add_argument("--spec", required=True, help="콘셉트 스펙 JSON 경로")
    ap.add_argument("--out", required=True, help="출력 HTML 경로")
    ap.add_argument("--json-out", default="", help="출력 스토리보드 JSON 경로(기본: <out>.json)")
    ap.add_argument("--drive-dir", default=DEFAULT_DRIVE_DIR, help="구글 드라이브 업로드 폴더(기본: shorts-queue/ref_reports)")
    ap.add_argument("--no-upload", action="store_true", help="드라이브 복사 생략")
    ap.add_argument("--json-in", default="", help="LLM 호출 없이 이 JSON 으로 렌더만")
    ap.add_argument("--attempts", type=int, default=3, help="LLM 호출+교정 최대 횟수")
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--max-tokens", type=int, default=4096)
    a = ap.parse_args(argv)

    t0 = time.time()
    out_path = Path(a.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    json_path = Path(a.json_out) if a.json_out else out_path.with_suffix(".json")
    if not json_path.is_absolute():
        json_path = ROOT / json_path

    def fail(msg: str, extra: dict | None = None) -> int:
        res = {"ok": False, "task": "390", "error": msg, "seconds": round(time.time() - t0, 1)}
        res.update(extra or {})
        print("RESULT " + json.dumps(res, ensure_ascii=False))
        return 1

    try:
        spec = json.loads(Path(a.spec if Path(a.spec).is_absolute() else ROOT / a.spec).read_text(encoding="utf-8"))
    except Exception as e:
        return fail(f"스펙 읽기 실패: {e}")

    calls_log: list[dict] = []
    provider = model = ""
    normalized = None
    warns: list[str] = []

    if a.json_in:
        try:
            p = Path(a.json_in) if Path(a.json_in).is_absolute() else ROOT / a.json_in
            obj = json.loads(p.read_text(encoding="utf-8"))
            obj = obj.get("storyboard") if isinstance(obj.get("storyboard"), dict) else obj
            normalized, warns = normalize_storyboard(obj if "cuts" in obj else (obj.get("raw") or obj), spec)
            provider, model = "manual", "--json-in"
        except Exception as e:
            return fail(f"--json-in 해석 실패: {e}")
    else:
        prompt = build_prompt(spec)
        config = {"temperature": a.temperature, "maxOutputTokens": a.max_tokens}
        last_err = ""
        cur_prompt = prompt
        for attempt in range(1, max(1, a.attempts) + 1):
            try:
                r = _default_generate(cur_prompt, config)
            except Exception as e:
                last_err = f"generate 예외: {e}"
                calls_log.append({"attempt": attempt, "error": last_err})
                continue
            text = (r or {}).get("text") or ""
            provider = (r or {}).get("provider") or provider
            model = (r or {}).get("model") or model
            calls_log.append({"attempt": attempt, "provider": provider, "model": model,
                              "text_chars": len(text), "error": (r or {}).get("error")})
            if not text:
                last_err = (r or {}).get("error") or "응답이 비어 있음"
                continue
            try:
                obj = extract_json(text)
                normalized, warns = normalize_storyboard(obj, spec)
                errs = _structural_ok(normalized)
                if errs:
                    raise ValueError("; ".join(errs))
                break
            except Exception as e:
                last_err = f"JSON 검증 실패: {e}"
                normalized = None
                cur_prompt = (prompt + "\n\n[교정 요청]\n직전 응답이 아래 이유로 실패했다. 같은 스키마의 JSON 객체 하나만 다시 출력하라.\n"
                              f"이유: {last_err}\n직전 응답(잘림):\n{text[:6000]}")
        if normalized is None:
            return fail(f"무료 LLM 스토리보드 생성 실패: {last_err}", {"calls": calls_log})

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    meta = {"provider": provider, "model": model, "generated_at": now, "calls": len(calls_log),
            "calls_log": calls_log, "spec_id": spec.get("id"), "slug": spec.get("slug")}
    html_text = render_html(normalized, {**meta, "json_bytes": 0})
    payload = {"schema": SCHEMA_VERSION, "meta": meta, "storyboard": normalized, "html_bytes": len(html_text.encode("utf-8"))}
    json_text = json.dumps(payload, ensure_ascii=False, indent=1)
    # JSON 바이트 길이를 HTML 메타에 반영해 한 번 다시 렌더
    html_text = render_html(normalized, {**meta, "json_bytes": len(json_text.encode("utf-8"))})
    payload["html_bytes"] = len(html_text.encode("utf-8"))
    json_text = json.dumps(payload, ensure_ascii=False, indent=1)

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(html_text.encode("utf-8"))   # CRLF 변환 방지: html_bytes 와 파일 크기 일치
        json_path.write_bytes(json_text.encode("utf-8"))
    except Exception as e:
        return fail(f"출력 파일 쓰기 실패: {e}")

    drive_files: list[str] = []
    drive_error = ""
    if not a.no_upload:
        try:
            d = Path(a.drive_dir)
            d.mkdir(parents=True, exist_ok=True)
            for f in (out_path, json_path):
                dst = d / f.name
                shutil.copy2(f, dst)
                if not dst.exists() or dst.stat().st_size != f.stat().st_size:
                    raise OSError(f"드라이브 복사 확인 실패: {dst}")
                drive_files.append(str(dst))
        except Exception as e:
            drive_error = f"드라이브 업로드 실패: {e}"

    ok = not drive_error
    res = {
        "ok": ok, "task": "390", "slug": spec.get("slug"), "provider": provider, "model": model,
        "calls": len(calls_log), "cuts": len(normalized["cuts"]), "total_sec": normalized["total_sec"],
        "wan22_cuts": sum(1 for c in normalized["cuts"] if c["wan22"]),
        "warnings": len(normalized.get("warnings", [])),
        "out": str(out_path), "json_out": str(json_path),
        "html_bytes": len(html_text.encode("utf-8")), "json_bytes": len(json_text.encode("utf-8")),
        "drive_dir": str(a.drive_dir) if drive_files else "", "drive_files": [Path(x).name for x in drive_files],
        "error": drive_error, "seconds": round(time.time() - t0, 1),
    }
    print("RESULT " + json.dumps(res, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
