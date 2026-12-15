# -*- coding: utf-8 -*-
"""#362c 수리 청크 도구 — 코더가 못 맞춘 청크를 **지시서에 적힌 그대로**(기계적 치환) 적용하고,
적용 전/후 상태를 한 번에 확인한다.

    python docs/specs/362c_coder_tasks/chunk_tool.py --check
        청크 17장 각각의 대상 파일·OLD 일치 수(정확히 1이어야 정상)·파일 줄바꿈(CRLF 여부)을 출력한다.
    python docs/specs/362c_coder_tasks/chunk_tool.py --apply F05
        그 청크의 OLD 를 NEW 로 1곳 치환한다(이미 적용됨/불일치면 아무것도 하지 않고 그 사실만 출력).
    python docs/specs/362c_coder_tasks/chunk_tool.py --pending
        아직 적용되지 않은 청크 이름만 출력한다(적용 가능한 것 = OLD 1곳).

코더(`python -m studio.fallback_coder`)가 먼저다. 이 도구는 코더가 같은 청크를 2회 실패했을 때만
쓴다(클로드가 코드를 타이핑하지 않게 하려는 것이므로, 대신 기계 치환으로 정확히 적용한다).
"""
from __future__ import annotations

import ast
import io
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def chunks():
    out = []
    for f in sorted(HERE.glob("F[0-9][0-9].txt")):
        txt = io.open(f, encoding="utf-8").read()
        try:
            path = [ln for ln in txt.splitlines() if ln.startswith("대상 파일: ")][0][len("대상 파일: "):].strip()
            old = txt.split("---OLD---\n", 1)[1].split("---NEW---\n", 1)[0]
            new = txt.split("---NEW---\n", 1)[1].split("---END---", 1)[0]
        except IndexError:
            print("형식 오류:", f.name)
            continue
        out.append({"id": f.stem, "file": f, "path": path, "old": old, "new": new})
    return out


def load(path):
    p = ROOT / path
    b = p.read_bytes() if p.is_file() else None
    return p, b


def state(c):
    p, b = load(c["path"])
    if b is None:
        return p, "", -1, 0
    crlf = b.count(b"\r\n")
    txt = b.decode("utf-8").replace("\r\n", "\n")
    return p, txt, txt.count(c["old"]), crlf


def main(argv):
    argv = list(argv or sys.argv[1:])
    cs = chunks()
    if not cs:
        print("청크 파일 없음:", HERE)
        return 2
    if "--check" in argv:
        bad = 0
        for c in cs:
            p, txt, n, crlf = state(c)
            mark = "OK  " if n == 1 else ("적용됨" if n == 0 and c["new"] in txt else "불일치")
            if n != 1 and not (n == 0 and c["new"] in txt):
                bad += 1
            print("%s %-32s old=%d %s crlf=%d" % (c["id"], c["path"], n, mark, crlf))
        print("정상(1곳) 또는 적용완료: %d/%d · 손볼 것: %d" % (len(cs) - bad, len(cs), bad))
        return 0 if bad == 0 else 1
    if "--normalize" in argv:
        done = set()
        for c in cs:
            p, txt, n, crlf = state(c)
            if crlf and c["path"] not in done:
                done.add(c["path"])
                p.write_bytes(txt.encode("utf-8"))
                print("CRLF->LF", c["path"], crlf, "줄")
        print("정규화한 파일:", len(done))
        return 0
    if "--pending" in argv:
        left = []
        for c in cs:
            p, txt, n, crlf = state(c)
            if n == 1:
                left.append(c["id"])
        print(" ".join(left) or "(없음)")
        return 0
    if "--apply" in argv:
        i = argv.index("--apply")
        want = argv[i + 1] if len(argv) > i + 1 else ""
        target = [c for c in cs if c["id"].lower() == want.lower()]
        if not target:
            print("그런 청크 없음:", want)
            return 2
        c = target[0]
        p, txt, n, crlf = state(c)
        if crlf:
            print("CRLF 정규화:", c["path"], crlf, "줄")
        if n == 0 and c["new"] in txt:
            print("이미 적용됨:", c["id"])
            return 0
        if n != 1:
            print("적용 불가 — old 일치 %d곳:" % n, c["id"], c["path"])
            return 1
        out = txt.replace(c["old"], c["new"], 1)
        try:
            ast.parse(out)
        except SyntaxError as e:
            print("적용 취소 — 문법 오류가 생긴다:", e)
            return 1
        p.write_bytes(out.encode("utf-8"))
        print("적용 완료:", c["id"], c["path"])
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(None))
