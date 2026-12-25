#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
로컬 DB(localhost:3307, perf)에 이미 적재된 데이터를 조회해, 시각 규칙 시나리오(T0)와 나란히 놓은 문서를 남긴다.

- load-test/snapshot/T0-*.sql 을 실행하고 시나리오 원문, 테스트 목록과 함께
  load-test/out/snapshot/test_s0_time_YYYYMMDD_HHMMSS.md 로 저장 (실행할 때마다 새 파일, 맞음/틀림은 판정하지 않음)
- 데이터를 적재하거나 지우지 않는다. 적재본이 out/data의 CSV와 다르면 중단한다 (적재는 local_verify.py)

실행 (load-test 폴더에서, 약 9분)
  uv run python script/snap.py
"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import db_snapshot
import local_verify
import trace_matrix

SECTION = "T0"
OUT_NAME = "test_s0_time"                    # 결과 파일 이름 앞부분
SCENARIO_TESTS = local_verify.LOAD_TEST_DIR.parent / "docs" / "load-test" / "scenario-tests.md"
BUFFER_POOL = "innodb_buffer_pool_size"      # 조회하는 동안만 올리고 끝나면 되돌리는 서버 설정

# SQL 파일이 없는 항목(T0-09~11)의 이유
db_snapshot.NO_DATA = ("필요한 테이블(workout_request, workout_history, review)의 CSV를 만들지 않음. "
                       "로컬 perf에 남은 행은 2026-11-20에 만든 이전 데이터라 이번 적재분과 이어지지 않아 제외")


def load_tests():
    """trace_matrix.load_tests()는 뒤쪽 보충 표에 다시 나온 ID(T0-11, T0-12)의 설명을 빈칸으로 읽으므로 첫 행으로 채운다"""
    tests = original_load_tests()
    text = SCENARIO_TESTS.read_text(encoding="utf-8")
    for test_id, test in tests.items():
        if not test["content"] and (m := re.search(rf"^\| {test_id} \| [^|]* \| (.+) \| [^|]+ \|$", text, flags=re.M)):
            test["content"] = m[1]
    return tests


original_load_tests = trace_matrix.load_tests
trace_matrix.load_tests = load_tests


def check_loaded(cur, tables):
    cur.execute("SELECT table_name, table_comment FROM information_schema.tables WHERE table_schema = %s",
                (local_verify.load.DB,))
    comments = dict(cur.fetchall())
    stale = [t for t in tables if not (local_verify.DATA_DIR / f"{t}.csv").exists()
             or comments.get(t) != local_verify.csv_mark(t)]
    if stale:
        sys.exit(f"적재본이 CSV와 다름: {stale}")


def run(sql):
    """[(테스트 ID, 결과, 실패 여부)]"""
    conn = local_verify.connect()
    cur = conn.cursor()
    try:
        check_loaded(cur, local_verify.tables_in([q for _, queries in sql.values() for q in queries]))
        cur.execute(f"SELECT @@GLOBAL.{BUFFER_POOL}")
        before = cur.fetchone()[0]
        try:
            cur.execute(f"SET GLOBAL {BUFFER_POOL} = {local_verify.SERVER_SETTINGS[BUFFER_POOL]}")
            with ThreadPoolExecutor(local_verify.WORKERS) as pool:
                return list(pool.map(lambda item: local_verify.query(item[0], *item[1]), sql.items()))
        finally:
            cur.execute(f"SET GLOBAL {BUFFER_POOL} = {before}")
    finally:
        conn.close()


def main():
    ids = db_snapshot.select_ids([SECTION])[SECTION]
    sql = {i: q for i in ids if (q := db_snapshot.read_queries(i))}
    done = run(sql)
    source = f"로컬 MySQL {local_verify.load.DB} (localhost:{local_verify.load.PORT}), 기존 적재 데이터 (재적재 없음)"
    markdown = db_snapshot.render(f"{OUT_NAME} ({SECTION})", source, ids, {i: r for i, r, _ in done})
    db_snapshot.save(f"{OUT_NAME}_{datetime.now():%Y%m%d_%H%M%S}.md", markdown)
    if any(failed for _, _, failed in done):
        sys.exit("실패한 조회가 있습니다. 위 메시지를 확인하세요.")


if __name__ == "__main__":
    main()
