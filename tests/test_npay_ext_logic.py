"""내 줍줍 확장 계약 테스트 — node 로 tests/js/npay_ext_contract.mjs 실행(네트워크·브라우저 불필요)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_contract():
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_contract.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_background_smoke():
    """가짜 chrome 으로 background.runAll 검증(어댑터 있음/없음, 로그인 화면 중단)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_bg_smoke.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_etoland_contract():
    """이토랜드 일일적립 수집기 계약(설계서 §9)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_etoland_contract.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_etoland_flow():
    """이토랜드 수집 → auto 링크 교체, 실패 시 보존, live 비활성(가짜 chrome·fetch 스텁)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_etoland_flow.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_visit_contract():
    """어댑터 visit 모드·팝업 선택자·runAdapter(설계서 §11)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_visit_contract.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_imports_resolve():
    """모든 확장 JS 의 import 가 실제 export 와 맞는지(실크롬 로드 실패 회귀 방지)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_imports_check.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_collect_contract():
    """어댑터 collect 모드(설계서 §13)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_collect_contract.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_collect_flow():
    """허브 collect → 큐 추가 → 방문 → 완료 기록(설계서 §13.3)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_collect_flow.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_npay_ext_runmode_contract():
    """팝업 ?run= 자동 실행 모드 파서(설계서 §14)."""
    r = subprocess.run(["node", str(ROOT / "tests" / "js" / "npay_ext_runmode_contract.mjs")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(ROOT))
    assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
    assert "PASS" in r.stdout
