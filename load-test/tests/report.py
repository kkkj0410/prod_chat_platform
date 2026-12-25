#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
쿼리 결과(out/query/*.json)를 시나리오 원문, 테스트 항목과 함께 놓은 문서를 만든다. DB에 접속하지 않는다.

- 출력: load-test/out/snapshot/<년월일_시분초>/<테스트 파일명>.md. 결과표마다 바로 아래에 사용한 쿼리를 토글로 넣는다
- 디렉터리는 실행할 때마다 새로 만든다. script/run_tests.py로 실행하면 모든 테스트의 문서가 한 디렉터리에 모인다
- 맞음/틀림을 판정하지 않는다. 판단은 결과표를 보는 사람이 한다

보통은 각 테스트가 불러 쓴다. 문서만 다시 만들 때 (load-test 폴더에서)
  uv run python tests/report.py out/query/test_s0_time_20261225_101500.json
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import db

LOAD_TEST_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = LOAD_TEST_DIR / "out" / "snapshot"
RUN_ENV = "SNAPSHOT_RUN"          # run_tests.py가 정해 주는 디렉터리 이름. 없으면 지금 시각
sys.path.insert(0, str(LOAD_TEST_DIR / "script"))
import trace_matrix  # noqa: E402  (scenario.md, scenario-tests.md 읽기)


def cell(column, value):
    if value is None:
        return "NULL"
    is_count = isinstance(value, int) and not column.endswith("_id")   # ID는 검색하기 쉽게 쉼표 없이
    return f"{value:,}" if is_count else str(value)


def result_table(results):
    """같은 제목의 결과들을 한 표로 이어 붙인다"""
    ok = [r for r in results if "error" not in r]
    blocks = []
    if ok:
        columns = ok[0]["columns"]
        rows = [row for r in ok for row in r["rows"]]
        blocks.append("\n".join(["| " + " | ".join(columns) + " |", "|" + " --- |" * len(columns)] +
                                ["| " + " | ".join(cell(c, v) for c, v in zip(columns, row)) + " |" for row in rows]))
    blocks += [f"조회 실패: `{r['error']}`" for r in results if "error" in r]
    return "\n\n".join(blocks)


def query_toggle(results):
    sql = "\n\n".join(r["sql"] + ";" for r in results)
    return f"<details>\n<summary>사용한 쿼리</summary>\n\n```sql\n{sql}\n```\n\n</details>"


def render(data):
    tests, conditions = trace_matrix.load_tests(), trace_matrix.load_conditions()
    blocks = [f"# {data['name']}",
              f"- 조회 대상: 로컬 MySQL perf\n- 조회 시각: {data['queried_at']}"]
    for test_id, items in data["tests"].items():
        scenario = "<br>".join(f"{trace_matrix.label(c)} (scenario.md:{c['line']})"
                               for c in conditions if test_id in c["tags"]) or "없음 (DDL 근거)"
        blocks.append(f"---\n\n## {test_id}\n\n| | 원문 |\n| --- | --- |\n| **시나리오** | {scenario} |\n"
                      f"| **테스트 항목** | {trace_matrix.esc(tests[test_id]['content'])} |")
        for item in items:
            blocks += [f"**{item['title']}**", result_table(item["results"]), query_toggle(item["results"])]
    return "\n\n".join(blocks) + "\n"


def run_name():
    return f"{datetime.now():%Y%m%d_%H%M%S}"


def make(query_file):
    data = json.loads(Path(query_file).read_text(encoding="utf-8"))
    out = OUT_DIR / (os.environ.get(RUN_ENV) or run_name()) / f"{data['name']}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data), encoding="utf-8")
    print(f"저장: {out}")
    return out


def run(test_file, queries):
    """테스트 파일 하나의 실행: 쿼리 실행 → 결과 저장 → 문서 생성"""
    query_file, ok = db.run(Path(test_file).stem, queries)
    make(query_file)
    if not ok:
        sys.exit("실패한 쿼리가 있습니다. 결과 문서의 '조회 실패'를 확인하세요.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("사용법: python tests/report.py <out/query/*.json>")
    make(sys.argv[1])
