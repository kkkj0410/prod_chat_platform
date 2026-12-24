#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
적재된 NHN DB를 조회해, 사람이 시나리오와 비교할 결과표를 만든다. (로컬 DB는 local_verify.py)

- load-test/snapshot/<ID>.sql 의 쿼리를 실행하고, scenario.md 에서 같은 ID 태그가 달린 조건 원문과 함께
  load-test/out/snapshot/<ID 또는 절>.md 로 저장 (덮어씀)
- 맞음/틀림을 판정하지 않는다. 판단은 결과표를 보는 사람이 한다
- 읽기 전용 트랜잭션으로 실행한다. 수천만 행을 훑으므로 부하 테스트 중에는 실행하지 않는다

실행 (load-test 폴더에서, NHN 서버·DB가 켜져 있어야 함)
  uv run python script/db_snapshot.py T0-06      # 한 항목 (T0처럼 절 전체, 생략하면 전부)
"""
import importlib.util
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pymysql

import trace_matrix

LOAD_TEST_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = LOAD_TEST_DIR / "snapshot"
OUT_DIR = LOAD_TEST_DIR / "out" / "snapshot"

# SQL로 볼 필요가 없는 항목. 그 외에 SQL 파일이 없는 항목은 필요한 테이블의 CSV를 만들지 않아 조회할 데이터가 없다
NOT_SQL = {
    "T8-01": "CSV 머리글과 DDL의 비교라 DB 조회로 볼 수 없음 (pytest가 확인)",
    "T8-02": "DB가 NOT NULL 컬럼에 NULL을 저장하지 않음. 어긋난 CSV 값은 적재 경고로 드러남",
}
NO_DATA = "필요한 테이블의 CSV를 만들지 않아 조회할 데이터가 없음"


def select_ids(targets):
    """['T0-06', 'T1'] -> {문서 이름: [테스트 ID]}. 비어 있으면 모든 절"""
    all_ids = sorted(trace_matrix.load_tests())
    selected = {}
    for target in targets or sorted({i[:2] for i in all_ids}):
        ids = [i for i in all_ids if i == target or i.startswith(target + "-")]
        if not ids:
            sys.exit(f"없는 ID 또는 절: {target} (예: T0-06, T1)")
        selected[target] = ids
    return selected


def read_queries(test_id):
    """<ID>.sql -> (참고 문장 또는 None, [(제목, 쿼리)]). SQL 파일이 없으면 None"""
    sql_file = SQL_DIR / f"{test_id}.sql"
    if not sql_file.exists():
        return None
    head, *parts = re.split(r"^-- ## ", sql_file.read_text(encoding="utf-8"), flags=re.M)
    note = re.search(r"^-- 참고: (.+)$", head, flags=re.M)
    queries = []
    for part in parts:
        title, sql = part.split("\n", 1)
        queries.append((title.strip(), sql.strip().rstrip(";")))
    return note and note.group(1), queries


def run_queries(cur, queries):
    """[(제목, 컬럼 이름, 행)]. 실패한 쿼리는 컬럼 자리에 None, 행 자리에 오류를 넣는다"""
    results = []
    cur.execute("START TRANSACTION READ ONLY")
    for title, sql in queries:
        try:
            cur.execute(sql)
            results.append((title, [d[0] for d in cur.description], cur.fetchall()))
        except pymysql.MySQLError as e:
            results.append((title, None, str(e)))
    return results


def cell(column, value):
    if value is None:
        return "NULL"
    is_count = isinstance(value, int) and not column.endswith("_id")   # ID는 검색하기 쉽게 쉼표 없이
    return f"{value:,}" if is_count else str(value)


def to_markdown(columns, rows):
    lines = ["| " + " | ".join(columns) + " |", "|" + " --- |" * len(columns)]
    lines += ["| " + " | ".join(cell(c, v) for c, v in zip(columns, row)) + " |" for row in rows]
    return "\n".join(lines)


def render(name, source, ids, results_by_id):
    """시나리오 원문과 조회 결과를 ID별로 나란히 놓은 문서"""
    tests, conditions = trace_matrix.load_tests(), trace_matrix.load_conditions()
    blocks = [f"# {name} 시나리오와 실제 데이터",
              f"- 조회 대상: {source}\n- 조회 시각: {datetime.now():%Y-%m-%d %H:%M:%S}"]
    for test_id in [i for i in ids if i in results_by_id]:
        note, results = results_by_id[test_id]
        scenario = "<br>".join(f"{trace_matrix.label(c)} (scenario.md:{c['line']})"
                               for c in conditions if test_id in c["tags"]) or "없음 (DDL 근거)"
        blocks += [f"---\n\n## {test_id}",
                   f"| | 원문 |\n| --- | --- |\n| **시나리오** | {scenario} |\n"
                   f"| **테스트 목록** | {trace_matrix.esc(tests[test_id]['content'])} |"]
        if note:
            blocks.append(f"> 참고: {note}")
        for title, columns, rows in results:
            blocks += [f"**{title}**", to_markdown(columns, rows) if columns else f"조회 실패: `{rows}`"]
    missing = [i for i in ids if i not in results_by_id]
    if missing:
        rows = [(i, trace_matrix.esc(tests[i]["content"]), NOT_SQL.get(i, NO_DATA)) for i in missing]
        blocks += ["---\n\n## 조회하지 못한 항목", to_markdown(["ID", "테스트 목록", "이유"], rows)]
    return "\n\n".join(blocks) + "\n"


def save(name, markdown):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / name
    out.write_text(markdown, encoding="utf-8")
    print(f"저장: {out}")


def ssh_tunnel():
    """데이터 준비 실행기의 터널을 그대로 쓴다 (파일명에 '-'가 있어 import 문으로는 못 불러옴)"""
    spec = importlib.util.spec_from_file_location("data_gen_run", Path(__file__).with_name("data-gen-run.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ssh_tunnel()


def main():
    selected = select_ids(sys.argv[1:])
    sql = {i: q for ids in selected.values() for i in ids if (q := read_queries(i))}
    db = os.getenv("DB_NAME", "perf")
    with ssh_tunnel():
        conn = pymysql.connect(host=os.getenv("DB_HOST", "localhost"), port=int(os.getenv("DB_PORT", 3308)),
                               user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", "1234"),
                               database=db, charset="utf8mb4", connect_timeout=15)
        try:
            results = {i: (note, run_queries(conn.cursor(), queries)) for i, (note, queries) in sql.items()}
        finally:
            conn.close()
    for name, ids in selected.items():
        save(f"{name}.md", render(name, f"NHN MySQL {db}", ids, results))


if __name__ == "__main__":
    main()
