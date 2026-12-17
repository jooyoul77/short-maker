"""#393 bang-film 방식 고정 자산(캐릭터·세트장·소품) 계약 테스트.

네트워크·LLM 호출 없음. 바이블 규격, 잠금 주입(shotkit 1.3), `validate_bindings` 의 게이트,
`prompts.md` 결정성, `shotkit_sian_html.py --asset-kit` 1커맨드·`--check` 회수 경로를 고정한다.
"""
import json
from pathlib import Path

import pytest

from studio.asset_kit import bind, kit, scaffold
from studio.shotkit_sian import brands, converter, pipeline

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "docs" / "specs" / "393_smoke_asset_kit.json").read_text(encoding="utf-8"))
MODEL = json.loads((ROOT / "docs" / "specs" / "393_smoke_model_asset_kit.json").read_text(encoding="utf-8"))
KIT = ROOT / "assets" / "studio_kit"
KIT_INDEX = kit.load_kit(KIT)


def _copy(obj):
    return json.loads(json.dumps(obj, ensure_ascii=False))


def _docs(spec=None, kit_index=None, run_dir=None):
    shots_doc, overlays_doc, warnings = converter.normalize_generation(
        _copy(MODEL), _copy(spec or SPEC), brands.load("living"),
        kit=KIT_INDEX if kit_index is None else kit_index, run_dir=str(run_dir) if run_dir else None)
    return shots_doc, overlays_doc, warnings


def _validate(shots_doc, overlays_doc, spec=None, **kw):
    return bind.validate_bindings(KIT_INDEX, shots_doc, spec=spec or SPEC,
                                  overlays=overlays_doc["overlays"], **kw)


def _mini_kit(tmp_path, status="approved"):
    """테스트용 작은 킷(캐릭터 1 · 세트 1 · 소품 1)."""
    root = tmp_path / "kit"
    scaffold.new_asset(root, "character", "test_rabbit", "테스트토끼",
                       "테스트토끼 = 회색 치비 토끼. 긴 귀와 분홍 헤어밴드.",
                       short="회색 치비 토끼, 분홍 헤어밴드.",
                       fixed=["회색 치비 토끼", "분홍 헤어밴드"], forbidden=["사람 얼굴"])
    scaffold.new_asset(root, "set", "test_bath", "테스트 욕실",
                       "아이보리 타일과 회색 줄눈의 욕실. 흰 욕조 하나.",
                       short="아이보리 타일 욕실.", fixed=["아이보리 타일", "회색 줄눈"],
                       lighting="따뜻한 전구색 간접광 한 곳.")
    scaffold.new_asset(root, "prop", "test_gel", "테스트 젤",
                       "테스트 젤 120ml 튜브 2개. 리틀리 [26번].",
                       short="테스트 젤, 리틀리 [26번].", fixed=["120ml 튜브 2개"],
                       product={"name": "테스트 젤", "spec": "120ml × 2개",
                                "price": "5,600원", "littly_no": "26"})
    if status == "approved":
        for path in root.glob("*/*/bible.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            data["image"]["status"] = "approved"
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return root


# ------------------------------------------------------------------ 바이블 규격
def test_seed_kit_has_the_first_studio_assets():
    assert KIT_INDEX["errors"] == []
    assert kit.asset_ids(KIT_INDEX, "character") == ["mini_rabbit"]
    assert kit.asset_ids(KIT_INDEX, "set") == ["kr_bathroom_01", "kr_bedroom_01", "kr_entrance_curtain_27"]
    assert kit.asset_ids(KIT_INDEX, "prop") == ["homsuta_mold_gel_26"]
    rabbit = KIT_INDEX["assets"]["character"]["mini_rabbit"]
    assert rabbit["lock_id"] == "lock_character_mini_rabbit"
    assert rabbit["token"] == "[gambar_mini_rabbit]"
    assert rabbit["image"]["path"] == "sheet.png"
    assert "분홍색 푹신한 헤어밴드" in rabbit["sentence"]
    assert KIT_INDEX["locks"]["lock_place_kr_bathroom_01"]["kind"] == "set"
    # 자리(placeholder) 이미지는 통과하되 경고로 남는다
    assert any("placeholder" in w or "자리" in w for w in KIT_INDEX["warnings"])


def test_fixed_token_must_appear_in_sentence():
    errors = kit.check_bible("character", "x", {
        "id": "x", "kind": "character", "name": "x", "token": "[gambar_x]",
        "sentence": "회색 토끼다.", "short": "회색 토끼.", "fixed": ["분홍 헤어밴드"]})
    assert any("글자 그대로 없다" in e for e in errors)


def test_forbidden_word_inside_sentence_is_self_contradiction():
    errors = kit.check_bible("set", "s", {
        "id": "s", "kind": "set", "name": "s", "token": "[gambar_s]", "sentence": "형광등이 있는 방.",
        "short": "형광등 방.", "fixed": ["형광등"], "lighting": "형광등 하나.",
        "forbidden": ["형광등"]})
    assert any("자기모순" in e for e in errors)


def test_bible_id_token_and_image_name_rules():
    errors = kit.check_bible("character", "abc", {
        "id": "other", "kind": "character", "name": "n", "token": "[gambar_zzz]",
        "sentence": "회색 토끼.", "short": "회색 토끼.", "fixed": [], "image": {"path": "face.png"}})
    joined = "\n".join(errors)
    assert "폴더 이름" in joined and "[gambar_abc]" in joined and "sheet.png" in joined
    bad_id = kit.check_bible("character", "ABC-def", {"id": "ABC-def", "kind": "character",
                                                    "name": "n", "sentence": "s", "short": "s", "fixed": []})
    assert any("소문자" in e for e in bad_id)


def test_broken_bible_is_reported_not_crashing(tmp_path):
    root = _mini_kit(tmp_path)
    (root / "characters" / "bad_rabbit").mkdir()
    (root / "characters" / "bad_rabbit" / "bible.json").write_text('{"id": "bad_rabbit"}', encoding="utf-8")
    loaded = kit.load_kit(root)
    assert loaded["errors"]
    assert "bad_rabbit" not in loaded["assets"]["character"]


def test_scaffold_creates_placeholder_slot_with_expected_size(tmp_path):
    root = _mini_kit(tmp_path)
    from PIL import Image
    bible = json.loads((root / "characters/test_rabbit/bible.json").read_text(encoding="utf-8"))
    assert bible["image"]["status"] == "approved"  # _mini_kit 가 승인으로 바꿨다
    fresh = tmp_path / "fresh"
    made = scaffold.new_asset(fresh, "character", "new_rabbit", "새 토끼",
                              "새 토끼 = 흰 토끼.", fixed=["흰 토끼"])
    assert made["lock"] == "lock_character_new_rabbit"
    assert (fresh / "characters/new_rabbit/sheet.png").exists()
    image = Image.open(fresh / "characters/new_rabbit/sheet.png")
    assert image.size == scaffold.SLOT_SIZE["character"]
    data = json.loads((fresh / "characters/new_rabbit/bible.json").read_text(encoding="utf-8"))
    assert data["image"]["status"] == "placeholder"  # 빈 슬롯은 승인본이 아니다
    with pytest.raises(kit.KitError):
        scaffold.new_asset(fresh, "character", "new_rabbit", "새 토끼", "새 토끼 = 흰 토끼.")


# ------------------------------------------------------------------ 잠금 주입
def test_normalize_with_kit_writes_shotkit_13_locks():
    shots_doc, overlays_doc, warnings = _docs(run_dir="out/x")
    assert shots_doc["version"] == "1.3"
    assert {lock["id"] for lock in shots_doc["locks"]} == {
        "lock_character_mini_rabbit", "lock_place_kr_bathroom_01",
        "lock_place_kr_bedroom_01", "lock_prop_homsuta_mold_gel_26"}
    assert shots_doc["shots"][0]["locks"] == ["lock_character_mini_rabbit", "lock_place_kr_bathroom_01"]
    assert shots_doc["shots"][4]["locks"] == [
        "lock_character_mini_rabbit", "lock_place_kr_bedroom_01", "lock_prop_homsuta_mold_gel_26"]
    rabbit_lock = next(lock for lock in shots_doc["locks"] if lock["kind"] == "character")
    assert rabbit_lock["sentence"] == KIT_INDEX["assets"]["character"]["mini_rabbit"]["sentence"]
    assert rabbit_lock["image"].endswith("characters/mini_rabbit/sheet.png")
    # series_lock 은 바이블 short 로 다시 쓴다(모델 문구는 버린다)
    assert shots_doc["series_lock"]["character"].startswith("하얀 2.5D 치비 토끼")
    assert any("다시 썼다" in w for w in warnings)


def test_normalize_without_kit_keeps_12_and_warns():
    shots_doc, _, warnings = converter.normalize_generation(_copy(MODEL), _copy(SPEC),
                                                           brands.load("living"))
    assert shots_doc["version"] == "1.2"
    assert "locks" not in shots_doc
    assert all("locks" not in shot for shot in shots_doc["shots"])
    assert any("--asset-kit 이 없어 무시" in w for w in warnings)


def test_unknown_asset_id_is_rejected():
    spec = _copy(SPEC)
    spec["assets"]["characters"] = ["ghost_rabbit"]
    with pytest.raises(ValueError, match="없는 자산 id"):
        converter.normalize_generation(_copy(MODEL), spec, brands.load("living"), kit=KIT_INDEX)


# ------------------------------------------------------------------ 검증 게이트
def test_validate_bindings_passes_on_seed_smoke():
    shots_doc, overlays_doc, _ = _docs()
    res = _validate(shots_doc, overlays_doc)
    assert res.errors == [], res.errors
    assert res.ok and len(res.report["shots"]) == 5
    assert res.prompts_sha256 and len(res.prompts_sha256) == 64
    rabbit = KIT_INDEX["assets"]["character"]["mini_rabbit"]
    for fixed in rabbit["fixed"]:
        assert fixed in res.prompts_md  # 바이블 문구가 프롬프트에 글자 그대로


def test_body_drift_from_bible_is_caught():
    shots_doc, overlays_doc, _ = _docs()
    shots_doc["locks"][0]["sentence"] += " 추가."
    res = _validate(shots_doc, overlays_doc)
    assert any("바이블 드리프트" in e for e in res.errors)


def test_missing_asset_is_caught():
    shots_doc, overlays_doc, _ = _docs()
    shots_doc["locks"].append({"id": "lock_character_ghost", "kind": "character",
                               "name": "유령", "sentence": "유령 토끼."})
    shots_doc["shots"][0]["locks"].append("lock_character_ghost")
    res = _validate(shots_doc, overlays_doc)
    assert any("없는 자산" in e for e in res.errors)


def test_series_lock_drift_is_caught():
    shots_doc, overlays_doc, _ = _docs()
    shots_doc["series_lock"]["character"] = "다른 캐릭터가 나온다"
    res = _validate(shots_doc, overlays_doc)
    assert any("series_lock.character" in e for e in res.errors)


def test_forbidden_phrase_in_subject_is_caught():
    shots_doc, overlays_doc, _ = _docs()
    shots_doc["shots"][3]["subject"] += " 99.9% 세정을 강조한다."
    res = _validate(shots_doc, overlays_doc)
    assert any("금지어 '99.9%'" in e for e in res.errors)


def test_prop_facts_must_match_spec_product():
    shots_doc, overlays_doc, _ = _docs()
    spec = _copy(SPEC)
    spec["product"]["spec"] = "200ml × 1개"
    res = _validate(shots_doc, overlays_doc, spec=spec)
    assert any("제품 불일치" in e for e in res.errors)


def test_cta_littly_number_is_required_on_last_shot():
    shots_doc, overlays_doc, _ = _docs()
    for overlay in overlays_doc["overlays"]:
        if overlay["shot_id"] == "shot_05":
            overlay["content"] = "프로필에서 보세요"
            overlay["kicker"] = "프로필 → litt.ly"
    shots_doc["shots"][4]["vo"] = "프로필에서 보세요"
    res = _validate(shots_doc, overlays_doc)
    assert any("CTA 누락" in e for e in res.errors)


def test_every_shot_needs_a_place_lock():
    shots_doc, overlays_doc, _ = _docs()
    shots_doc["shots"][1]["locks"] = ["lock_character_mini_rabbit"]
    res = _validate(shots_doc, overlays_doc)
    assert any("shot_02: 세트장 잠금이 없다" in e for e in res.errors)


def test_strict_assets_rejects_placeholder_slots():
    shots_doc, overlays_doc, _ = _docs()
    res = _validate(shots_doc, overlays_doc, strict=True)
    assert res.errors and any("placeholder" in e or "자리" in e for e in res.errors)


# ------------------------------------------------------------------ 프롬프트 문서
def test_prompts_are_deterministic_and_ordered():
    first = _docs()[0]
    res1 = _validate(first, _docs()[1])
    res2 = _validate(_docs()[0], _docs()[1])
    assert res1.prompts_md == res2.prompts_md
    block = res1.prompts_md.split("## shot_03")[1]
    order = [block.index(tag) for tag in ("[CHARACTERS]", "[LOCATION]", "[PROPS]", "[SHOT]")]
    assert order == sorted(order)
    assert "[gambar_homsuta_mold_gel_26]" in block
    assert "LIGHTING" in block and "GRADE" in block


def test_prompts_document_drift_is_detected():
    shots_doc, overlays_doc, _ = _docs()
    res = _validate(shots_doc, overlays_doc)
    stale = res.prompts_md.replace("[SHOT]", "[SHOT] ")
    res2 = _validate(shots_doc, overlays_doc, existing_prompts=stale)
    assert any("어긋난다" in e for e in res2.errors)


# ------------------------------------------------------------------ 1커맨드
def test_main_with_asset_kit_writes_bindings_and_prompts(tmp_path, capsys):
    run_dir = tmp_path / "run"
    rc = pipeline.main(["--spec", str(ROOT / "docs/specs/393_smoke_asset_kit.json"), "--channel", "living",
                        "--json-in", str(ROOT / "docs/specs/393_smoke_model_asset_kit.json"),
                        "--asset-kit", str(KIT), "--run-dir", str(run_dir),
                        "--rendered-at", "2026-12-17T00:00:00Z"])
    assert rc == 0
    res = json.loads(capsys.readouterr().out.strip().splitlines()[-1][7:])
    assert res["ok"] is True and res["task"] == "393"
    assert res["asset_kit"]["locks"] == 4
    for name in ("shots.json", "prompts.md", "asset-bindings.json", "run.json", "preview.html", "storyboard.md"):
        assert (run_dir / name).exists(), name
    shots_doc = json.loads((run_dir / "shots.json").read_text(encoding="utf-8"))
    assert shots_doc["version"] == "1.3"
    run_doc = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    inputs = run_doc["inputs"]
    assert inputs["asset_kit"] == "assets/studio_kit"
    assert len(inputs["asset_locks"]) == 4
    assert inputs["asset_prompts_sha256"] == bind.kitmod.sha256_file(run_dir / "prompts.md")
    storyboard = (run_dir / "storyboard.md").read_text(encoding="utf-8")
    assert "## 고정 자산 (4)" in storyboard and "미니토끼" in storyboard
    html = (run_dir / "preview.html").read_text(encoding="utf-8")
    assert html.count('class="sb-shot"') == 5 and "{{" not in html  # vendor 렌더가 그대로 돈다


def test_check_mode_passes_then_catches_tampered_prompts(tmp_path, capsys):
    run_dir = tmp_path / "run"
    assert pipeline.main(["--spec", str(ROOT / "docs/specs/393_smoke_asset_kit.json"),
                          "--channel", "living",
                          "--json-in", str(ROOT / "docs/specs/393_smoke_model_asset_kit.json"),
                          "--asset-kit", str(KIT), "--run-dir", str(run_dir),
                          "--rendered-at", "2026-12-17T00:00:00Z"]) == 0
    capsys.readouterr()
    assert pipeline.main(["--check", str(run_dir), "--asset-kit", str(KIT),
                          "--rendered-at", "2026-12-17T00:00:00Z"]) == 0
    with (run_dir / "prompts.md").open("a", encoding="utf-8") as handle:
        handle.write("\n손으로 고친 줄\n")
    assert pipeline.main(["--check", str(run_dir), "--asset-kit", str(KIT),
                          "--rendered-at", "2026-12-17T00:00:00Z"]) == 1
    res = json.loads(capsys.readouterr().out.strip().splitlines()[-1][7:])
    assert res["ok"] is False and any("어긋난다" in e for e in res["errors"])


def test_asset_kit_cli_lists_and_validates(capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location("asset_kit_cli", ROOT / "scripts" / "asset_kit.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    assert cli.main(["list", "--kit", str(KIT)]) == 0
    listed = json.loads(capsys.readouterr().out.strip().splitlines()[-1][7:])
    assert listed["count"] == 5 and {row["id"] for row in listed["assets"]} >= {"mini_rabbit", "kr_bathroom_01"}
    assert cli.main(["validate", "--kit", str(KIT)]) == 0
    assert cli.main(["validate", "--kit", str(KIT), "--strict"]) == 1
    assert cli.main(["new", "prop", "--id", "x", "--name", "x", "--sentence", "x"]) == 2


def test_lane_allows_asset_kit_flags():
    from studio import direct_lane
    args = direct_lane.validate_args("scripts/shotkit_sian_html.py",
                                     ["--spec", "docs/specs/393_smoke_asset_kit.json",
                                      "--asset-kit", "assets/studio_kit", "--strict-assets"])
    assert args == ["--spec", "docs/specs/393_smoke_asset_kit.json",
                    "--asset-kit", "assets/studio_kit", "--strict-assets"]
