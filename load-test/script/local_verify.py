#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
생성한 CSV를 로컬 DB(localhost:3307, perf)에 적재하고 시나리오와 비교할 결과표를 만든다. NHN DB는 쓰지 않는다.

1. load-test/snapshot/<ID>.sql 이 조회하는 테이블만 골라, 기존 데이터를 지우고 보조 인덱스·FK 없이 다시 만들어
   load-test/out/data 의 CSV를 적재한다. CSV가 지난번 적재한 것과 같으면 건너뛴다
   (인덱스를 갱신하지 않아 적재가 빠르다. 원래 구조는 load-test/out/local-ddl/<테이블>.sql 에 저장)
2. 쿼리를 실행해, scenario.md 에서 같은 ID 태그가 달린 조건 원문과 함께
   load-test/out/snapshot/<ID 또는 절>.local.md 로 저장한다 (맞음/틀림은 판정하지 않음)

실행 (load-test 폴더에서)
  uv run python script/local_verify.py              # 전부 (T0~T8 절마다 문서 하나)
  uv run python script/local_verify.py T1           # 한 절
  uv run python script/local_verify.py T0-06        # 한 항목
  uv run python script/local_verify.py --reload     # CSV가 그대로여도 다시 적재
  uv run python script/local_verify.py --restore    # 테이블을 원래 구조(인덱스·FK)로 되돌림. 적재한 데이터는 지워짐
"""
import argparse
import os
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymysql

import db_snapshot

LOAD_TEST_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LOAD_TEST_DIR / "data-gen"))
import load  # noqa: E402  (data-gen/load.py 의 테이블 적재 함수를 그대로 사용)

DATA_DIR = LOAD_TEST_DIR / "out" / "data"
DDL_DIR = LOAD_TEST_DIR / "out" / "local-ddl"
SPARE_BYTES = 2 * 1024 ** 3                  # 적재 후에도 남겨 둘 디스크 여유
WORKERS = 3                                  # 동시에 실행할 적재·조회 수
SERVER_SETTINGS = {                          # 실행하는 동안만 바꾸고 끝나면 되돌리는 서버 설정
    "local_infile": 1,
    "innodb_buffer_pool_size": 2 * 1024 ** 3,    # 기본 128MB로는 수천만 행 조인이 매우 느림
}

# load.py 기본 접속 대상은 NHN 터널(3308)이므로 로컬로 고정한다
load.HOST = "127.0.0.1"
load.PORT = int(os.getenv("LOCAL_DB_PORT", 3307))
load.DB = "perf"


def connect():
    conn = pymysql.connect(host=load.HOST, port=load.PORT, user=load.USER, password=load.PASSWORD,
                           database=load.DB, charset="utf8mb4", autocommit=True, connect_timeout=15)
    cur = conn.cursor()
    cur.execute("SET SESSION foreign_key_checks = 0")
    cur.execute("SET SESSION sql_log_bin = 0")
    cur.execute("SET SESSION join_buffer_size = 134217728")
    cur.execute("SET SESSION sort_buffer_size = 67108864")
    return conn


def tables_in(queries):
    """쿼리의 FROM/JOIN 대상 중 실제 테이블만 (WITH로 만든 임시 이름은 제외)"""
    sql = "\n".join(q for _, q in queries)
    names = set(re.findall(r"\b(?:FROM|JOIN)\s+`?(\w+)`?", sql, flags=re.I))
    return sorted(names - set(re.findall(r"\b(\w+)\s+AS\s*\(\s*SELECT", sql, flags=re.I)))


def save_ddl(cur, table):
    """원래 구조를 저장한다. 이미 인덱스를 뺀 상태면 처음 저장한 파일을 그대로 둔다"""
    cur.execute(f"SHOW CREATE TABLE `{table}`")
    ddl = cur.fetchone()[1]
    if ddl != without_indexes(ddl):
        DDL_DIR.mkdir(parents=True, exist_ok=True)
        (DDL_DIR / f"{table}.sql").write_text(ddl, encoding="utf-8")
    return ddl


def without_indexes(ddl):
    """CREATE TABLE 문에서 보조 인덱스와 FK 줄만 뺀다 (기본키는 유지)"""
    lines = [line for line in ddl.split("\n")
             if not re.match(r"\s*((UNIQUE |FULLTEXT |SPATIAL )?KEY|CONSTRAINT) ", line)]
    lines[-2] = lines[-2].rstrip(",")
    return "\n".join(lines)


def recreate(cur, table, ddl):
    cur.execute(f"DROP TABLE `{table}`")
    cur.execute(ddl)


def csv_mark(table):
    """적재한 CSV를 알아보는 표시. 테이블 COMMENT에 적어 두고 다음 실행 때 비교한다"""
    stat = (DATA_DIR / f"{table}.csv").stat()
    return f"csv {stat.st_size} {stat.st_mtime_ns}"


def load_table(table):
    conn = connect()
    try:
        cur = conn.cursor()
        recreate(cur, table, without_indexes(save_ddl(cur, table)))
        _, rows, _, warnings = load.load_one(table, str(DATA_DIR / f"{table}.csv"), truncate=False)
        print(f"  적재 {table} {rows:,}행, 경고 {sum(warnings.values())}건", flush=True)
        for (level, code, message), count in warnings.most_common(5):
            print(f"      └ {level} {code} x{count}: {message}")
        if not warnings:                     # 경고가 있으면 표시를 남기지 않아 다음에도 다시 적재하고 경고를 보여 준다
            cur.execute(f"ALTER TABLE `{table}` COMMENT = '{csv_mark(table)}'")
        return f"{table} {rows:,}행 (경고 {sum(warnings.values())}건)"
    finally:
        conn.close()


def load_changed(cur, tables, reload):
    """CSV가 바뀐 테이블만 적재하고, 테이블별 결과 문장을 돌려준다"""
    missing = [t for t in tables if not (DATA_DIR / f"{t}.csv").exists()]
    if missing:
        sys.exit(f"CSV 없음: {missing}")
    cur.execute("SET SESSION information_schema_stats_expiry = 0")
    cur.execute("SELECT table_name, table_comment, data_length + index_length FROM information_schema.tables "
                "WHERE table_schema = %s", (load.DB,))
    current = {name: (comment, size) for name, comment, size in cur.fetchall()}
    changed = [t for t in tables if reload or current[t][0] != csv_mark(t)]

    needed = sum((DATA_DIR / f"{t}.csv").stat().st_size - current[t][1] for t in changed) + SPARE_BYTES
    free = shutil.disk_usage(DATA_DIR).free
    if changed and free < needed:
        sys.exit(f"디스크 여유 부족: 필요 {needed / 1024 ** 3:.1f}GB, 여유 {free / 1024 ** 3:.1f}GB")

    changed.sort(key=lambda t: -(DATA_DIR / f"{t}.csv").stat().st_size)
    with ThreadPoolExecutor(WORKERS) as pool:
        loaded = list(pool.map(load_table, changed))
    return loaded + [f"{t} (지난번 적재한 데이터 그대로)" for t in tables if t not in changed]


def query(test_id, note, queries):
    conn = connect()
    try:
        results = db_snapshot.run_queries(conn.cursor(), queries)
    finally:
        conn.close()
    failed = [f"{title}: {rows}" for title, columns, rows in results if columns is None]
    print(f"  조회 {test_id}" + "".join(f"\n      └ 실패 {f}" for f in failed), flush=True)
    return test_id, (note, results), bool(failed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="*", help="T0-06 같은 ID 또는 T1 같은 절 (생략하면 전부)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--reload", action="store_true", help="CSV가 그대로여도 다시 적재")
    mode.add_argument("--restore", action="store_true", help="테이블을 원래 구조로 되돌림 (데이터는 지워짐)")
    args = ap.parse_args()

    selected = db_snapshot.select_ids(args.targets)
    sql = {i: q for ids in selected.values() for i in ids if (q := db_snapshot.read_queries(i))}
    tables = tables_in([query for _, queries in sql.values() for query in queries])

    conn = connect()
    cur = conn.cursor()
    if args.restore:
        for table in [t for t in tables if (DDL_DIR / f"{t}.sql").exists()]:
            recreate(cur, table, (DDL_DIR / f"{table}.sql").read_text(encoding="utf-8"))
            print(f"  {table} 원래 구조로 되돌림 (빈 테이블)")
        return

    before = {}
    try:
        for name, value in SERVER_SETTINGS.items():
            cur.execute(f"SELECT @@GLOBAL.{name}")
            before[name] = cur.fetchone()[0]
            cur.execute(f"SET GLOBAL {name} = {value}")
        loaded = load_changed(cur, tables, args.reload)
        with ThreadPoolExecutor(WORKERS) as pool:
            done = list(pool.map(lambda item: query(item[0], *item[1]), sql.items()))
    finally:
        for name, value in before.items():
            cur.execute(f"SET GLOBAL {name} = {value}")
        conn.close()

    results = {test_id: result for test_id, result, _ in done}
    source = f"로컬 MySQL {load.DB} (localhost:{load.PORT})\n- 적재: " + ", ".join(loaded)
    for name, ids in selected.items():
        db_snapshot.save(f"{name}.local.md", db_snapshot.render(name, source, ids, results))
    if any(failed for _, _, failed in done):
        sys.exit("실패한 조회가 있습니다. 위 메시지를 확인하세요.")


if __name__ == "__main__":
    main()
