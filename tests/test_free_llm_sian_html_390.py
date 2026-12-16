"""#390 무료 LLM 스토리보드 JSON → 반응형 HTML 시안(scripts/free_llm_sian_html.py) 계약 테스트.

네트워크·LLM 호출 없음: 렌더/파싱/프롬프트/main(fake generate) 만 검증한다.
"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "docs" / "specs" / "390_rabbit_mold_sian_spec.json"


def _load():
    spec = importlib.util.spec_from_file_location("free_llm_sian_html", ROOT / "scripts" / "free_llm_sian_html.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = _load()
SPEC = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

FAKE = {
    "title": "미니토끼 욕실 · 곰팡이 젤",
    "hook_text": "휴, 오늘도 힘들었어...",
    "hook_style": "pain",
    "character_lock": "하얀 치비 토끼 + 파스텔 헤어밴드",
    "style_lock": "아이보리 타일 욕실, 따뜻한 실내등",
    "total_sec": 19.0,
    "cuts": [
        {"no": 1, "start": 0.0, "end": 2.8, "shot": "카툰", "screen": "욕조에 들어가는 미니토끼",
         "camera": "고정", "wan22": True, "wan22_motion": "bunny sinks into bath, sighs",
         "subtitle": "휴, 오늘도 힘들었어", "vo": "휴, 오늘도 힘들었어", "sfx": "물 첨벙", "purpose": "공감 훅"},
        {"no": 2, "start": 2.8, "end": 5.6, "shot": "실사+토끼 합성", "screen": "타일 틈 곰팡이 발견 경악",
         "camera": "줌인", "wan22": True, "wan22_motion": "bunny gasps in comic shock",
         "subtitle": "헉! 곰팡이?!", "vo": "헉! 곰팡이?!", "sfx": "두둥탁", "purpose": "반전"},
        {"no": 3, "start": 5.6, "end": 8.4, "shot": "카툰", "screen": "락스+휴지 대신 젤 선택",
         "camera": "고정", "wan22": True, "wan22_motion": "bunny picks up the gel tube",
         "subtitle": "이거지!", "vo": "이거지!", "sfx": "반짝", "purpose": "선택"},
        {"no": 4, "start": 8.4, "end": 14.4, "shot": "실사",
         "screen": "실사 욕실 비포 → 젤 도포 → 애프터", "camera": "정지", "wan22": False,
         "wan22_motion": "", "subtitle": "바르고 말끔하게", "vo": "", "sfx": "찌걱찌걱", "purpose": "실사 신뢰",
         "sub_shots": [
             {"label": "비포", "seconds": 1.8, "screen": "검은 곰팡이", "subtitle": "비포", "vo": ""},
             {"label": "젤 도포", "seconds": 2.0, "screen": "젤 바르기", "subtitle": "젤", "vo": "바르고"},
             {"label": "애프터", "seconds": 2.2, "screen": "말끔한 타일", "subtitle": "애프터", "vo": "말끔하게"},
         ]},
        {"no": 5, "start": 14.4, "end": 19.0, "shot": "카툰", "screen": "무드등 침대에서 쿨쿨 잠",
         "camera": "슬로우 아웃", "wan22": True, "wan22_motion": "bunny sleeps under mood lamp",
         "subtitle": "프로필에서 26번 보세요", "vo": "프로필에서 스물여섯 번 보세요",
         "sfx": "자장가", "purpose": "마무리 + CTA"},
    ],
    "cta": {"text": "프로필에서 26번 보세요", "badge": "프로필 → litt.ly [26번]",
            "tts": "프로필에서 스물여섯 번 보세요", "start": 16.5},
    "checklist": ["실사 사진은 실물 사용"],
}


def test_spec_has_required_concept_fields():
    for k in ("title", "product", "character_lock", "style_lock", "story_beats", "must_include", "must_not", "target", "cta"):
        assert SPEC.get(k), k
    assert SPEC["product"]["littly_no"] == "26" and SPEC["product"]["price"] == "5,600원"
    assert SPEC["target"]["cuts_min"] == 4 and SPEC["target"]["cuts_max"] == 5


def test_build_prompt_contains_concept_and_schema():
    p = M.build_prompt(SPEC)
    assert "JSON 객체 하나만" in p and '"cuts"' in p and '"wan22_motion"' in p
    assert "휴, 오늘도 힘들었어..." in p and "홈스타 바르는 곰팡이 싹 세정제" in p
    assert "리틀리" in p and "26" in p and "18~25초" in p and "4.0초" in p


def test_extract_json_strips_fence_and_chatter():
    txt = "설명입니다\n```json\n{\"cuts\": [1,2,3], \"t\": 1}\n```\n끝"
    assert M.extract_json(txt)["t"] == 1
    for bad in ("no json here", "[1,2,3]", "{broken"):
        try:
            M.extract_json(bad)
            raise AssertionError("should fail: " + bad)
        except ValueError:
            pass


def test_normalize_computes_times_and_kinds_and_warnings():
    sb, warns = M.normalize_storyboard(json.loads(json.dumps(FAKE)), SPEC)
    cuts = sb["cuts"]
    assert [c["kind"] for c in cuts] == ["cartoon", "composite", "cartoon", "real", "cartoon"]
    assert sb["total_sec"] == 19.0
    assert [c["start"] for c in cuts] == [0.0, 2.8, 5.6, 8.4, 14.4]
    assert cuts[3]["wan22"] is False and cuts[0]["wan22"] is True
    assert len(cuts[3]["sub_shots"]) == 3
    assert isinstance(warns, list) and "총 길이" not in " ".join(warns)  # 19.0초는 목표 안
    assert any("컷 #4" in w for w in warns)  # 6.0초 컷 → 내부 분할 확인 경고
    # 종료 없이 duration 만 있어도 계산
    raw = {"cuts": [{"no": 1, "duration": 3, "shot": "카툰", "screen": "a"},
                    {"no": 2, "start": 3.0, "end": 6.5, "shot": "실사", "screen": "b"}]}
    sb2, _ = M.normalize_storyboard(raw, SPEC)
    assert [c["dur"] for c in sb2["cuts"]] == [3.0, 3.5] and sb2["total_sec"] == 6.5


def test_render_html_is_standalone_responsive_and_escapes():
    sb, _ = M.normalize_storyboard(json.loads(json.dumps(FAKE)), SPEC)
    h = M.render_html(sb, {"provider": "gemini", "model": "fake", "generated_at": "2026-12-17 08:30:00", "json_bytes": 1})
    assert h.startswith("<!doctype html>") and 'name="viewport"' in h
    assert "<style>" in h and "application/json" in h and h.count("<article") == 5
    assert "http://" not in h.replace("http://www.w3.org", "") and "https://" not in h  # 외부 CDN 0
    assert "Wan2.2 I2V ON" in h and "Wan2.2 정지컷" in h and "프로필 → litt.ly [26번]" in h
    assert "휴, 오늘도 힘들었어" in h and "내부 비트 3개" in h
    # XSS 이스케이프
    sb["cuts"][0]["subtitle"] = "<script>alert(1)</script>"
    h2 = M.render_html(sb, {"provider": "p", "model": "m", "generated_at": "t", "json_bytes": 1})
    assert "<script>alert(1)</script>" not in h2 and "&lt;script&gt;alert(1)&lt;/script&gt;" in h2


def test_main_with_fake_generate_writes_files(tmp_path, monkeypatch):
    calls = []

    def fake_gen(prompt, config):
        calls.append((prompt, config))
        calls_ = calls
        if len(calls_) == 1:   # 첫 응답은 깨진 JSON → 교정 요청 1회 유도
            return {"text": "미안, JSON 아님", "provider": "gemini", "model": "fake-flash", "error": None}
        return {"text": "```json\n" + json.dumps(FAKE, ensure_ascii=False) + "\n```",
                "provider": "gemini", "model": "fake-flash", "error": None}

    monkeypatch.setattr(M, "_default_generate", fake_gen)
    out = tmp_path / "sian.html"
    js = tmp_path / "sian.json"
    rc = M.main(["--spec", str(SPEC_PATH), "--out", str(out), "--json-out", str(js),
                 "--no-upload", "--attempts", "3"])
    assert rc == 0 and len(calls) == 2 and "교정 요청" in calls[1][0]
    assert out.read_text(encoding="utf-8").startswith("<!doctype html>")
    data = json.loads(js.read_text(encoding="utf-8"))
    assert data["meta"]["provider"] == "gemini" and data["meta"]["model"] == "fake-flash"
    assert data["storyboard"]["total_sec"] == 19.0 and len(data["storyboard"]["cuts"]) == 5
    assert data["html_bytes"] == out.stat().st_size


def test_main_fails_honestly_when_llm_gives_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(M, "_default_generate", lambda p, c: {"text": None, "provider": None, "model": None, "error": "연결 실패"})
    rc = M.main(["--spec", str(SPEC_PATH), "--out", str(tmp_path / "x.html"), "--no-upload", "--attempts", "2"])
    assert rc == 1 and not (tmp_path / "x.html").exists()
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith("RESULT ") and json.loads(last[7:])["ok"] is False
