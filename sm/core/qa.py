"""just qa 의 규격·문법·크기 검사(size-guard).

- 규격: 텍스트 파일 UTF-8(BOM 없음), 필수 문서 존재
- 문법: sm/ 의 모든 .py 컴파일
- 크기: 추적 파일 5MB 초과·영상/모델 확장자 금지 (tools/promote.size_guard 재사용)
"""
from __future__ import annotations

import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_DOCS = ("MODEL_CODING_GUIDELINES.md", "CLAUDE.md", "STANDARDS.md")
TEXT_EXT = {".py", ".md", ".json", ".txt", ".toml", ".yml", ".yaml"}


def check_spec(root: Path = ROOT) -> list[str]:
    errs = [f"필수 문서 없음: {d}" for d in REQUIRED_DOCS if not (root / d).is_file()]
    for p in (root / "sm").rglob("*"):
        if p.suffix in TEXT_EXT and p.is_file() and "node_modules" not in p.parts:
            b = p.read_bytes()
            if b.startswith(b"\xef\xbb\xbf"):
                errs.append(f"BOM: {p.relative_to(root)}")
            try:
                b.decode("utf-8")
            except UnicodeDecodeError:
                errs.append(f"UTF-8 아님: {p.relative_to(root)}")
    return errs


def check_syntax(root: Path = ROOT) -> list[str]:
    errs = []
    for p in (root / "sm").rglob("*.py"):
        try:
            py_compile.compile(str(p), doraise=True, cfile=str(Path(__import__("tempfile").gettempdir()) / "sm_pyc"))
        except py_compile.PyCompileError as e:
            errs.append(str(e).splitlines()[0])
    return errs


BASELINE = "sm/size_baseline.txt"  # 기존(레거시) 위반 목록 — 신규 위반만 실패 처리


def _offenders(root: Path) -> list[str]:
    import sys
    sys.path.insert(0, str(root))
    from tools.promote import size_guard
    return size_guard(root)


def write_baseline(root: Path = ROOT) -> int:
    paths = sorted(o.rsplit(" (", 1)[0] for o in _offenders(root))
    (root / BASELINE).write_text("\n".join(paths) + "\n", encoding="utf-8")
    return len(paths)


def check_size(root: Path = ROOT) -> list[str]:
    bf = root / BASELINE
    known = set(bf.read_text(encoding="utf-8").split("\n")) if bf.is_file() else set()
    return [o for o in _offenders(root) if o.rsplit(" (", 1)[0] not in known]


def run_all(root: Path = ROOT) -> dict[str, list[str]]:
    return {"spec": check_spec(root), "syntax": check_syntax(root), "size": check_size(root)}
