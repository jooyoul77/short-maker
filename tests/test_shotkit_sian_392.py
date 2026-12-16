"""#392 shotkit 방식 HTML 시안 정형화 계약 테스트.

네트워크·LLM 호출 없음. 브랜드 락 2종, 모델 JSON → shotkit 문서 변환, vendor 검증기,
vendor 렌더러의 오프라인·결정적 출력, 1커맨드(main) 회수 경로만 검증한다.
"""
import json
from pathlib import Path

import pytest

from studio.shotkit_sian import brands, converter, pipeline

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "docs" / "specs" / "392_smoke_rabbit.json").read_text(encoding="utf-8"))
MODEL = json.loads((ROOT / "docs" / "specs" / "392_smoke_model_rabbit.json").read_text(encoding="utf-8"))


def _copy(obj):
    return json.loads(json.dumps(obj, ensure_ascii=False))


# ------------------------------------------------------------------ 브랜드 락
def test_living_brand_lock_has_the_three_fixed_colors():
    b = brands.load("living")
    assert b["palette"]["background"].upper() == "#FBF6EE"
    assert b["palette"]["ink"].upper() == "#2E2A26"
    assert b["palette"]["accent"].upper() == "#E1683C"
    assert b["fonts"]["display_font"].startswith("Jua")


def test_economy_brand_lock_has_the_three_fixed_colors():
    b = brands.load("economy")
    assert b["palette"]["background"].upper() == "#0B1220"
    # 골드는 액센트, 레드는 경고 역할로 고정한다(잉크는 네이비 위 가독용 흰 기운).
    assert b["palette"]["accent"].upper() == "#F5C451"
    assert b["palette"]["alert"].upper() == "#FF4D4F"


def test_channel_aliases_and_unknown_name():
    assert brands.resolve("리빙픽") == "living"
    assert brands.resolve("숫자로 읽는 세상") == "economy"
    with pytest.raises(ValueError):
        brands.resolve("sports")


# ------------------------------------------------------------------ 변환
def test_normalize_builds_shotkit_documents_with_references():
    brand = brands.load("living")
    shots_doc, overlays_doc, warnings = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    assert shots_doc["version"] == "1.2"
    assert shots_doc["brand_lock_ref"] == "brand-lock.snapshot.md"
    assert [s["id"] for s in shots_doc["shots"]] == [f"shot_{i:02d}" for i in range(1, 6)]
    assert [s["start"] for s in shots_doc["shots"]] == [0.0, 3.0, 6.0, 9.0, 15.5]
    assert shots_doc["project"]["duration_s"] == 20.0
    assert all(s["on_screen_text"] == f"text_{i:02d}" for i, s in enumerate(shots_doc["shots"], 1))
    assert len(overlays_doc["overlays"]) == 5
    for overlay in overlays_doc["overlays"]:
        assert overlay["color"].upper() in {v.upper() for v in brand["palette"].values()}
        assert overlay["font"] == brand["fonts"]["display_font"]
        assert overlay["exit"]["at"] > overlay["enter"]["at"]
    assert isinstance(warnings, list)


def test_normalize_tiles_timeline_and_maps_korean_enums():
    raw = {
        "title": "테스트",
        "series_lock": {"character": "토끼", "environment": "욕실", "lighting": "전구", "color_grade": "따뜻"},
        "shots": [
            {"beat": "hook", "start": 1.0, "end": 4.0, "framing": "클로즈업", "angle": "눈높이",
             "motion": "줌인", "subject": "화면 하나", "rationale": "이유", "text": "자막 하나"},
            {"beat": "pain", "start": 5.0, "end": 8.0, "framing": "와이드", "angle": "위에서",
             "motion": "고정", "subject": "화면 둘", "rationale": "이유 둘", "text": "자막 둘"},
        ],
    }
    shots_doc, overlays_doc, warnings = converter.normalize_generation(raw, SPEC, brands.load("living"))
    shots = shots_doc["shots"]
    assert shots[0]["start"] == 0.0 and shots[0]["end"] == 3.0
    assert shots[1]["start"] == 3.0 and shots[1]["end"] == 6.0  # 빈틈 제거
    assert shots[0]["framing"] == "CU" and shots[0]["angle"] == "eye-level" and shots[0]["motion"] == "push"
    assert shots[1]["framing"] == "WS" and shots[1]["angle"] == "high" and shots[1]["motion"] == "static"
    assert any("빈틈없이 다시 깔음" in w for w in warnings)
    assert overlays_doc["overlays"][0]["content"] == "자막 하나"


def test_normalize_rejects_missing_subject():
    raw = _copy(MODEL)
    raw["shots"][0]["subject"] = ""
    with pytest.raises(ValueError):
        converter.normalize_generation(raw, SPEC, brands.load("living"))


def test_offbrand_overlay_color_falls_back_to_palette():
    raw = _copy(MODEL)
    raw["shots"][0]["text"]["color"] = "#123456"
    shots_doc, overlays_doc, warnings = converter.normalize_generation(raw, SPEC, brands.load("living"))
    color = overlays_doc["overlays"][0]["color"].upper()
    assert color in {"#FBF6EE", "#2E2A26", "#E1683C", "#8A8078", "#EDE4D6"}
    assert any("#123456" in w for w in warnings)


def test_prompt_carries_schema_enums_and_brand_palette():
    brand = brands.load("economy")
    prompt = converter.build_prompt(SPEC, brand)
    assert "JSON 객체 하나만" in prompt
    for token in ("ECU|CU|MCU|MS|MLS|WS|EWS", "eye-level|high|low|overhead|dutch",
                  "static|push|pull", "#0B1220", "#F5C451", "#FF4D4F",
                  "18~25초", "4.0초", "홈스타"):
        assert token in prompt, token


# ------------------------------------------------------------------ 검증·렌더
def test_vendor_validation_passes_on_converted_run(tmp_path):
    brand = brands.load("living")
    shots_doc, overlays_doc, _ = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    run_dir = tmp_path / "run"
    pipeline.write_run_dir(run_dir, shots_doc, overlays_doc, brand, created_at="2026-12-17T00:00:00Z")
    errors, warnings, validator = pipeline.validate_run(run_dir)
    assert errors == []
    assert validator == "shotkit"
    assert (run_dir / "shots.json").exists() and (run_dir / "text-overlays.json").exists()
    run_doc = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert len(run_doc["inputs"]["shots_sha256"]) == 64
    assert run_doc["inputs"]["brand_lock_source"] == "brand_packs/livingpick.md"


def test_recorded_hashes_match_the_bytes_on_disk(tmp_path):
    """Windows 텍스트 모드가 \\n 을 \\r\\n 으로 바꾸면 run.json 해시가 어긋나
    preview 가 'brand-lock 이 실행 후 바뀌었다'고 잘못 경고한다(#392 집 PC 1차 실행)."""
    import hashlib

    brand = brands.load("living")
    shots_doc, overlays_doc, _ = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    run_dir = tmp_path / "run"
    pipeline.write_run_dir(run_dir, shots_doc, overlays_doc, brand)
    run_doc = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    inputs = run_doc["inputs"]
    for name, key in (("shots.json", "shots_sha256"),
                      ("text-overlays.json", "text_overlays_sha256"),
                      ("brand-lock.snapshot.md", "brand_lock_sha256")):
        raw = (run_dir / name).read_bytes()
        assert b"\r\n" not in raw, name
        assert hashlib.sha256(raw).hexdigest() == inputs[key], name

    brand = brands.load("living")
    shots_doc, overlays_doc, _ = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    overlays_doc["overlays"][0]["color"] = "#123456"
    run_dir = tmp_path / "bad"
    pipeline.write_run_dir(run_dir, shots_doc, overlays_doc, brand)
    errors, _, _ = pipeline.validate_run(run_dir)
    assert any("brand" in e and "#123456" in e for e in errors)

    shots_doc, overlays_doc, _ = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    shots_doc["shots"][1]["start"] = 3.4  # 앞 컷과 겹침
    run_dir2 = tmp_path / "bad2"
    pipeline.write_run_dir(run_dir2, shots_doc, overlays_doc, brand)
    errors2, _, _ = pipeline.validate_run(run_dir2)
    assert any("timing" in e for e in errors2)


def test_render_is_offline_single_file_and_deterministic(tmp_path):
    brand = brands.load("living")
    shots_doc, overlays_doc, _ = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    run_dir = tmp_path / "run"
    pipeline.write_run_dir(run_dir, shots_doc, overlays_doc, brand, created_at="2026-12-17T00:00:00Z")
    out1 = tmp_path / "a.html"
    html1, _ = pipeline.render_preview(run_dir, out1, web_fonts=False, rendered_at="2026-12-17T00:00:00Z")
    html2, _ = pipeline.render_preview(run_dir, tmp_path / "b.html", web_fonts=False, rendered_at="2026-12-17T00:00:00Z")
    assert html1 == html2  # 렌더 시각을 고정하면 바이트 동일
    assert html1.startswith("<!DOCTYPE html>")
    assert "https://" not in html1 and "http://" not in html1  # 외부 폰트·CDATA 0
    assert "--sb-color-bg: #FBF6EE;" in html1 and "--sb-color-accent: #E1683C;" in html1
    assert html1.count('class="sb-shot"') == 5
    assert "휴, 오늘도 힘들었어" in html1 and "프로필에서 26번 보세요" in html1
    assert 'data-sketch="{&quot;' in html1  # 이미지 없이 계획에서 그리는 스케치
    assert "{{" not in html1


def test_economy_channel_renders_its_own_palette(tmp_path):
    brand = brands.load("economy")
    shots_doc, overlays_doc, warnings = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    run_dir = tmp_path / "econ"
    pipeline.write_run_dir(run_dir, shots_doc, overlays_doc, brand)
    errors, _, _ = pipeline.validate_run(run_dir)
    assert errors == []
    html_text, _ = pipeline.render_preview(run_dir, tmp_path / "econ.html", rendered_at="2026-12-17T00:00:00Z")
    assert "--sb-color-bg: #0B1220;" in html_text and "--sb-color-accent: #F5C451;" in html_text
    assert "#E1683C" not in html_text  # 리빙 액센트가 새지 않는다
    assert any("팔레트에 없어" in w for w in warnings)  # 모델이 준 리빙 색은 보정


def test_web_fonts_flag_is_opt_in(tmp_path):
    brand = brands.load("living")
    shots_doc, overlays_doc, _ = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    run_dir = tmp_path / "run"
    pipeline.write_run_dir(run_dir, shots_doc, overlays_doc, brand)
    html_text, _ = pipeline.render_preview(run_dir, tmp_path / "x.html", web_fonts=True,
                                           rendered_at="2026-12-17T00:00:00Z")
    assert "fonts.googleapis.com" in html_text


# ------------------------------------------------------------------ 1커맨드
def test_main_with_fake_free_llm_repairs_broken_json(tmp_path, monkeypatch):
    calls = []

    def fake_generate(prompt, config):
        calls.append(prompt)
        if len(calls) == 1:
            return {"text": "죄송합니다 JSON 이 아닙니다", "provider": "groq", "model": "fake", "error": None}
        return {"text": "```json\n" + json.dumps(MODEL, ensure_ascii=False) + "\n```",
                "provider": "groq", "model": "fake", "error": None}

    monkeypatch.setattr(pipeline, "_default_generate", fake_generate)
    out = tmp_path / "sian.html"
    run_dir = tmp_path / "run"
    rc = pipeline.main([
        "--spec", str(ROOT / "docs" / "specs" / "392_smoke_rabbit.json"),
        "--channel", "living", "--out", str(out), "--run-dir", str(run_dir),
        "--attempts", "3", "--rendered-at", "2026-12-17T00:00:00Z",
    ])
    assert rc == 0
    assert len(calls) == 2 and "교정 요청" in calls[1]
    assert out.exists() and out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    assert (run_dir / "preview.html").exists()
    data = json.loads((run_dir / "text-overlays.json").read_text(encoding="utf-8"))
    assert len(data["overlays"]) == 5


def test_main_fails_honestly_when_free_llm_returns_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pipeline, "_default_generate",
                        lambda p, c: {"text": None, "provider": None, "model": None, "error": "연결 실패"})
    rc = pipeline.main([
        "--spec", str(ROOT / "docs" / "specs" / "392_smoke_rabbit.json"),
        "--channel", "living", "--out", str(tmp_path / "x.html"), "--run-dir", str(tmp_path / "run"),
        "--attempts", "2",
    ])
    assert rc == 1
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last.startswith("RESULT ") and json.loads(last[7:])["ok"] is False


def test_check_mode_rerenders_existing_run(tmp_path, capsys):
    brand = brands.load("living")
    shots_doc, overlays_doc, _ = converter.normalize_generation(_copy(MODEL), SPEC, brand)
    run_dir = tmp_path / "run"
    pipeline.write_run_dir(run_dir, shots_doc, overlays_doc, brand)
    out = tmp_path / "check.html"
    rc = pipeline.main(["--check", str(run_dir), "--out", str(out), "--rendered-at", "2026-12-17T00:00:00Z"])
    assert rc == 0 and out.exists()
    res = json.loads(capsys.readouterr().out.strip().splitlines()[-1][7:])
    assert res["ok"] is True and res["validator"] == "shotkit"


def test_extract_json_strips_fence_and_chatter():
    assert converter.extract_json("설명\n```json\n{\"a\": 1}\n```\n끝")["a"] == 1
    for bad in ("no json", "[1,2]", "{broken"):
        with pytest.raises(ValueError):
            converter.extract_json(bad)


# ------------------------------------------------------------------ 큐 직행 주문
def test_queue_order_is_a_valid_direct_lane_order():
    from studio import direct_lane

    order_path = next((p for p in (
        ROOT / "queue" / "orders" / "claude_task_392_shotkit_sian_smoke.txt",
        ROOT / "queue" / "processing" / "claude_task_392_shotkit_sian_smoke.txt",
        ROOT / "queue" / "done" / "claude_task_392_shotkit_sian_smoke.txt",
    ) if p.exists()), None)
    assert order_path is not None, "392 직행 주문서를 찾지 못함(큐 폴더 확인)"
    text = order_path.read_text(encoding="utf-8")
    assert direct_lane.is_direct_order(text)
    order = direct_lane.parse_order(text)
    assert order["script"] == "scripts/shotkit_sian_html.py"
    assert order["mode"] == "file" and order["name"] == "sian_392_living"
    assert "--spec" in order["args"] and "docs/specs/392_smoke_rabbit.json" in order["args"]
    assert "--drive-dir" in order["args"]
    argv = direct_lane.build_argv(order, python="python")
    assert argv[:2] == ["python", str(ROOT / "scripts" / "shotkit_sian_html.py")]
    with pytest.raises(ValueError):
        direct_lane.validate_args("scripts/shotkit_sian_html.py", ["--nope", "x"])

