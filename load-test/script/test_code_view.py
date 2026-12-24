#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
시나리오 / 테스트 목록 / 테스트 코드를 ID별로 나란히 붙인 문서를 만든다 (사람이 비교하며 읽는 용도).

원문과 코드를 그대로 복사하기만 하고, 요약하거나 맞는지 판단하지 않는다.
출력: load-test/out/test-code-view/T0.md (자동 생성, 실행할 때마다 덮어씀)

실행: python load-test/script/test_code_view.py        # §0 (T0-xx)
      python load-test/script/test_code_view.py T1     # §1 (T1-xx)
"""
import ast
import glob
import io
import os
import re
import sys

from trace_matrix import ROOT, label, load_conditions, load_tests, esc, read

OUT_DIR = os.path.join(ROOT, "load-test", "out", "test-code-view")


def load_code(section):
    """test_s<절>_*.py의 함수 → ({테스트 ID: [(파일:줄, 코드)]}, [공통 함수 (파일:줄, 코드)])"""
    tests, helpers = {}, []
    for path in sorted(glob.glob(os.path.join(ROOT, "load-test", "tests", f"test_s{section[1:]}_*.py"))):
        lines = read(path)
        for node in ast.parse("\n".join(lines)).body:
            if not isinstance(node, ast.FunctionDef):
                continue
            start = min([node.lineno] + [d.lineno for d in node.decorator_list])
            item = (f"{os.path.relpath(path, ROOT)}:{start}".replace("\\", "/"), "\n".join(lines[start - 1:node.end_lineno]))
            m = re.match(r"test_T(\d)_(\d\d)_", node.name)
            if m:
                tests.setdefault(f"T{m.group(1)}-{m.group(2)}", []).append(item)
            else:
                helpers.append(item)
    return tests, helpers


def code_block(item):
    return [f"`{item[0]}`", "```python", item[1], "```", ""]


def main():
    section = sys.argv[1] if len(sys.argv) > 1 else "T0"
    if not re.fullmatch(r"T\d", section):
        print(f"절은 T0, T1 형태로 적으세요: {section}")
        return 2
    tests = {t: v for t, v in load_tests().items() if t.startswith(section)}
    conds = load_conditions()
    code, helpers = load_code(section)
    ids = sorted(set(tests) | set(code))

    o = [f"# {section} 시나리오 / 테스트 목록 / 테스트 코드", "",
         "> 자동 생성 파일입니다. 원문과 코드를 그대로 붙인 것이며, 맞는지는 판단하지 않았습니다.",
         f"> 다시 만들기: `python load-test/script/test_code_view.py {section}`", ""]
    for t in ids:
        scenario = [f"{label(c)} (`scenario.md:{c['line']}`)" for c in conds if t in c["tags"]]
        o += ["---", "", f"## {t}", "", "| | 원문 |", "| :--- | :--- |"]
        o += [f"| **시나리오** | {s} |" for s in scenario] or ["| **시나리오** | (태그 없음) |"]
        o += [f"| **테스트 목록** | {esc(tests[t]['content']) if t in tests else '(목록에 없음)'} |", ""]
        for item in code.get(t, []):
            o += code_block(item)
        if t not in code:
            o += ["(테스트 코드 없음)", ""]
    if helpers:
        o += ["---", "", "## 위 코드에서 쓰는 공통 함수", ""]
        for item in helpers:
            o += code_block(item)

    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, f"{section}.md")
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(o) + "\n")
    print(f"저장: {os.path.relpath(out, ROOT)}")
    print(f"  테스트 {len(ids)}개 / 코드 함수 {sum(map(len, code.values()))}개")
    for name, missing in (("코드 없음", set(tests) - set(code)), ("목록에 없음", set(code) - set(tests))):
        if missing:
            print(f"  {name}: {', '.join(sorted(missing))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
