#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
적재된 DB를 조회해, 사람이 시나리오와 비교할 결과표를 만든다.

- load-test/snapshot/<ID>.sql 의 쿼리를 차례로 실행해 load-test/out/snapshot/<ID>.md 로 저장 (덮어씀)
- 맞음/틀림을 판정하지 않는다. 판단은 결과표를 보는 사람이 한다
- 읽기 전용 트랜잭션으로 실행한다. 수천만 행을 훑으므로 부하 테스트 중에는 실행하지 않는다

실행 (load-test 폴더에서, NHN 서버·DB가 켜져 있어야 함)
  uv run python script/db_snapshot.py T0-06
"""
import importlib.util
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import pymysql

LOAD_TEST_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = LOAD_TEST_DIR / "snapshot"
OUT_DIR = LOAD_TEST_DIR / "out" / "snapshot"


def parse_sql(text):
    """'-- ## 제목' 줄로 나눈다 -> (머리말의 시나리오 줄, [(제목, 쿼리)])"""
    head, *parts = re.split(r"^-- ## ", text, flags=re.M)
    scenario = re.search(r"^-- (시나리오: .+)$", head, flags=re.M).group(1)
    queries = []
    for part in parts:
        title, sql = part.split("\n", 1)
        queries.append((title.strip(), sql.strip().rstrip(";")))
    return scenario, queries


def cell(column, value):
    if value is None:
        return "NULL"
    is_count = isinstance(value, int) and not column.endswith("_id")   # ID는 검색하기 쉽게 쉼표 없이
    return f"{value:,}" if is_count else str(value)


def to_markdown(columns, rows):
    lines = ["| " + " | ".join(columns) + " |", "|" + " --- |" * len(columns)]
    lines += ["| " + " | ".join(cell(c, v) for c, v in zip(columns, row)) + " |" for row in rows]
    return "\n".join(lines)


def render(test_id, source, scenario, results):
    blocks = [f"# {test_id} 실제 데이터", f"{scenario}", f"- 조회 대상: {source}\n- 조회 시각: {datetime.now():%Y-%m-%d %H:%M:%S}"]
    for title, columns, rows in results:
        blocks += [f"## {title}", to_markdown(columns, rows)]
    return "\n\n".join(blocks) + "\n"


def ssh_tunnel():
    """데이터 준비 실행기의 터널을 그대로 쓴다 (파일명에 '-'가 있어 import 문으로는 못 불러옴)"""
    spec = importlib.util.spec_from_file_location("data_gen_run", Path(__file__).with_name("data-gen-run.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ssh_tunnel()


def main():
    test_id = sys.argv[1] if len(sys.argv) > 1 else "T0-06"
    sql_file = SQL_DIR / f"{test_id}.sql"
    if not sql_file.exists():
        sys.exit(f"쿼리 파일 없음: {sql_file}")
    scenario, queries = parse_sql(sql_file.read_text(encoding="utf-8"))

    db = os.getenv("DB_NAME", "perf")
    results = []
    with ssh_tunnel():
        conn = pymysql.connect(host=os.getenv("DB_HOST", "localhost"), port=int(os.getenv("DB_PORT", 3308)),
                               user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", "1234"),
                               database=db, charset="utf8mb4", connect_timeout=15)
        try:
            cur = conn.cursor()
            cur.execute("START TRANSACTION READ ONLY")
            for title, sql in queries:
                started = time.time()
                cur.execute(sql)
                results.append((title, [d[0] for d in cur.description], cur.fetchall()))
                print(f"  {title} ({time.time() - started:.1f}초)")
        finally:
            conn.close()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{test_id}.md"
    out.write_text(render(test_id, f"MySQL {db}", scenario, results), encoding="utf-8")
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
