"""로컬 렌더 결과 품질 게이트: ffprobe 로 규격(1080x1920·길이·오디오 제외) 확인."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def probe(mp4: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)],
                       capture_output=True, text=True, encoding="utf-8")
    return json.loads(r.stdout or "{}")


def check(mp4: Path, min_sec: float = 3.0, max_sec: float = 60.0) -> list[str]:
    mp4 = Path(mp4)
    if not mp4.is_file() or mp4.stat().st_size == 0:
        return ["파일 없음/빈 파일"]
    d = probe(mp4)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        return ["영상 스트림 없음"]
    errs = []
    if (v.get("width"), v.get("height")) != (1080, 1920):
        errs.append(f"해상도 {v.get('width')}x{v.get('height')} != 1080x1920")
    dur = float(d.get("format", {}).get("duration", 0) or 0)
    if not min_sec <= dur <= max_sec:
        errs.append(f"길이 {dur:.1f}s 범위 밖")
    if mp4.stat().st_size > 50 * 1024 * 1024:
        errs.append("50MB 초과")
    return errs


def check_sian_contract(contract: dict | Path | str) -> list[str]:
    """시안 계약서(sian_contract.json) 검사. 빈 리스트=PASS, 하나라도 있으면 QA_FAILED.

    - renderer == 'StoryGenNews', character_allowed == false
    - required_per_cut(chart·real_media) 이 모든 컷에 있어야 함. 실사는 source 가 채워져야 함.
    """
    if not isinstance(contract, dict):
        try:
            contract = json.loads(Path(contract).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            return [f"QA_FAILED: 계약서 읽기 실패({e})"]
    errs = []
    if contract.get("renderer") != "StoryGenNews":
        errs.append(f"renderer {contract.get('renderer')!r} != 'StoryGenNews'")
    if contract.get("character_allowed") is not False:
        errs.append("character_allowed 는 false 여야 함")
    cuts = contract.get("cuts") or []
    if not cuts:
        errs.append("cuts 없음")
    need = contract.get("required_per_cut") or ["chart", "real_media"]
    for c in cuts:
        cid = c.get("id", "?")
        if "chart" in need and not (c.get("chart") or {}).get("type"):
            errs.append(f"{cid}: 차트 누락")
        if "real_media" in need:
            rm = c.get("real_media") or {}
            if not rm.get("slot") or not rm.get("source"):
                errs.append(f"{cid}: 실사 누락(source 없음)")
    errs += _check_story_rules(contract, cuts)
    errs += _check_writing_pipeline(contract)
    return [f"QA_FAILED: {e}" for e in errs] + check_cnn_standard(contract)


def _check_story_rules(contract: dict, cuts: list) -> list[str]:
    """기승전결·훅 규칙(story_rules). 규칙 블록이 없으면 검사 생략(구 계약서 호환)."""
    sr = contract.get("story_rules")
    if not sr:
        return []
    errs = []
    sp = contract.get("script_pipeline") or {}
    if sp.get("final_by") != "claude" or sp.get("draft_by") != "free_api_or_local_llm":
        errs.append("script_pipeline: 초안=무료API·로컬LLM, 최종=claude 로 고정해야 함")
    hook = next((c for c in cuts if c.get("role") == "hook"), None)
    if not hook:
        errs.append("hook 컷 없음")
    else:
        style = hook.get("hook_style")
        if style not in (sr.get("hook_styles") or []):
            errs.append(f"{hook.get('id','?')}: hook_style {style!r} 허용 목록 밖")
        elif sr.get("no_repeat_prev_hook") and style == sr.get("prev_hook_style"):
            errs.append(f"{hook.get('id','?')}: 직전 편과 같은 훅 스타일({style})")
        if (hook.get("end", 0) - hook.get("start", 0)) > 5:
            errs.append(f"{hook.get('id','?')}: 훅 컷이 너무 김")
    text = " ".join(c.get("tts_text", "") for c in cuts)
    for w in sr.get("banned_connectors") or []:
        if w in text:
            errs.append(f"대본에 단순 나열 접속사 {w!r} 사용")
    markers = {c.get("flow_marker") for c in cuts}
    for w in sr.get("flow", []):
        if w not in markers:
            errs.append(f"흐름 마커 {w!r} 컷 없음(그런데→그래서)")
    win = sr.get("setup_window_sec", 10)
    setup = [c for c in cuts if c.get("start", 0) < win and c.get("setup")]
    have = {k for c in setup for k, v in c["setup"].items() if v}
    for k in sr.get("setup_must_have", []):
        if k not in have:
            errs.append(f"{win}초 안에 {k} 누락")
    if sr.get("screen_sync_required"):
        for c in cuts:
            if c.get("role") != "outro" and not c.get("screen_ref"):
                errs.append(f"{c.get('id','?')}: 화면 연동(screen_ref) 누락")
    return errs


def check_cnn_standard(data: dict) -> list[str]:
    """CNN 경제 쇼츠 표준: S1~S6 6컷 · 전환 8프레임(0.25초) 이상.

    Remotion props(renderer.skin='cnn*') 또는 시안 계약서(style='cnn_news'/skin='cnn*') 대상.
    대상이 아니면 []. 모든 에러는 'QA_FAILED: ' 접두어를 포함한다.
    """
    if not isinstance(data, dict):
        return []
    renderer = data.get("renderer")
    props = isinstance(renderer, dict)
    if props:
        if not str(renderer.get("skin") or "").startswith("cnn"):
            return []
    elif not (str(data.get("skin") or "").startswith("cnn") or data.get("style") == "cnn_news"):
        return []
    shots = data.get("shots") or data.get("cuts") or []
    ids = [c.get("id") for c in shots if isinstance(c, dict)]
    want = ["S1", "S2", "S3", "S4", "S5", "S6"]
    errs = []
    if ids != want:
        errs.append(f"QA_FAILED: 컷 구성은 S1~S6 6컷이어야 함(현재 {len(ids)}컷)")
    fmt = data.get("format") or {}
    tf = fmt.get("transition_frames")
    if tf is None:
        if props:
            errs.append("QA_FAILED: transition_frames 없음(0.25초 이상 전환 필요)")
    elif tf < 8:
        errs.append(f"QA_FAILED: transition_frames {tf} < 8 (0.25초 이상 전환)")
    return errs


def _check_writing_pipeline(contract: dict) -> list[str]:
    """편집자·첫 독자 4단계(writing_pipeline). 블록이 없으면 생략(구 계약서 호환)."""
    wp = contract.get("writing_pipeline")
    if not wp:
        return []
    errs = []
    want = ["materials", "structure_options", "draft", "first_reader_review"]
    if wp.get("steps") != want:
        errs.append(f"writing_pipeline.steps 는 {want} 여야 함")
    opts = wp.get("structure_options") or []
    if len(opts) != 3 or len(set(opts)) != 3:
        errs.append("writing_pipeline: 구조안은 서로 다른 3종이어야 함")
    if wp.get("chosen_structure") not in opts:
        errs.append("writing_pipeline: chosen_structure 가 구조안 3종 중 하나가 아님")
    fr = wp.get("first_reader") or {}
    if fr.get("new_session") is not True:
        errs.append("writing_pipeline: 첫 독자 감수는 새 세션이어야 함")
    lo, hi = (fr.get("cut_ratio_range") or [0, 0])[:2]
    if not (0 < lo <= fr.get("cut_ratio_target", 0) <= hi <= 0.15):
        errs.append("writing_pipeline: 삭제율 목표/범위(8~12%) 이상")
    return errs
