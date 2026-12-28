#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
측정 구간에 실행된 느린 쿼리 1개를 골라 EXPLAIN, EXPLAIN ANALYZE 결과를 남긴다

- 고르는 기준: 최대 실행 시간이 느린 쿼리 기준(long_query_time) 이상인 SELECT 중 총 실행 시간이 가장 긴 것
- 쿼리와 값은 MySQL의 performance_schema에 남은 실제 실행 예시를 그대로 쓴다
- 결과: load-test/out/metrics/<테스트 시각>/slow_query.md (느린 쿼리가 없으면 없다고 적음)

준비
  load-test/.env의 BASE_IP, DB_URL과 .ssh/stress.pem (WAS를 거치는 SSH 터널을 직접 열고 끝나면 닫음)
  DB 계정은 data-gen/load.py와 같은 환경변수(DB_USER, DB_PASSWORD, DB_NAME)와 기본값을 쓴다

실행: script/metrics.py가 조회 구간을 정해 run()을 부른다 (직접 실행하지 않음)

주의
- EXPLAIN ANALYZE는 쿼리를 실제로 한 번 실행한다. 읽기 전용으로 접속해 SELECT만 실행하고, 60초를 넘으면 멈춘다
- 부하가 끝난 뒤 실행하므로 시간은 부하 중과 다르다. 어느 단계가 오래 걸리는지를 볼 것
- 통계는 DB가 시작된 뒤의 누적값이라, DB를 재시작하지 않았으면 이전 테스트의 실행도 포함된다
"""
import os
import re
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pymysql

KST = timezone(timedelta(hours=9))
KEY_FILE = Path(__file__).resolve().parent.parent / ".ssh" / "stress.pem"
MARGIN = timedelta(seconds=60)      # 측정 종료 직후에 끝난 쿼리까지 포함할 여유
TUNNEL_WAIT_S = 15
MAX_EXECUTION_MS = 60_000

CANDIDATES = """
SELECT count_star, avg_timer_wait / 1e9, max_timer_wait / 1e9, sum_timer_wait / 1e12,
       sum_rows_examined / count_star, sum_rows_sent / count_star, first_seen, query_sample_text
FROM performance_schema.events_statements_summary_by_digest
WHERE schema_name = %s AND digest_text LIKE 'SELECT%%'
  AND last_seen >= FROM_UNIXTIME(%s) AND first_seen <= FROM_UNIXTIME(%s)
  AND max_timer_wait >= @@long_query_time * 1e12
ORDER BY sum_timer_wait DESC
"""


@contextmanager
def tunnel():
    """WAS를 거쳐 DB로 가는 SSH 터널을 비어 있는 로컬 포트에 열고, 끝나면 닫는다"""
    for key in ("BASE_IP", "DB_URL"):
        if not os.environ.get(key):
            sys.exit(f"load-test/.env에 {key}가 없습니다.")
    host, _, port = re.sub(r"^[a-z0-9+:]+://|/.*$", "", os.environ["DB_URL"]).partition(":")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        local = s.getsockname()[1]
    ssh = subprocess.Popen(
        ["ssh", "-i", str(KEY_FILE), "-N", "-L", f"127.0.0.1:{local}:{host}:{port or 3306}",
         "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ExitOnForwardFailure=yes",
         "-o", "StrictHostKeyChecking=accept-new", f"ubuntu@{os.environ['BASE_IP']}"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + TUNNEL_WAIT_S
        while True:
            try:
                socket.create_connection(("127.0.0.1", local), timeout=1).close()
                break
            except OSError:
                if ssh.poll() is not None or time.monotonic() > deadline:
                    sys.exit("DB로 가는 SSH 터널을 열지 못했습니다. WAS 서버와 SSH 키를 확인하세요.")
                time.sleep(0.5)
        yield local
    finally:
        ssh.terminate()
        ssh.wait()


def cell(value) -> str:
    return "-" if value is None else str(value).replace("|", "\\|")


def run(source: str, phases: list[tuple[str, datetime, datetime]], out_dir: Path):
    first, last = phases[0][1], phases[-1][2] + MARGIN
    schema = os.environ.get("DB_NAME") or "perf"
    with tunnel() as port:
        try:
            conn = pymysql.connect(host="127.0.0.1", port=port, user=os.environ.get("DB_USER") or "root",
                                   password=os.environ.get("DB_PASSWORD") or "1234", database=schema,
                                   charset="utf8mb4", autocommit=True, connect_timeout=10)
        except pymysql.Error as e:
            sys.exit(f"DB에 접속하지 못했습니다. (MySQL 오류 {e.args[0]})")
        with conn, conn.cursor() as cur:
            cur.execute("SET SESSION TRANSACTION READ ONLY")
            cur.execute(f"SET SESSION max_execution_time = {MAX_EXECUTION_MS}")
            cur.execute("SELECT @@long_query_time, @@performance_schema_max_sql_text_length")
            slow_s, max_length = cur.fetchone()
            cur.execute(CANDIDATES, (schema, first.timestamp(), last.timestamp()))
            rows = cur.fetchall()

            # 길어서 잘린 예시와 락을 거는 조회는 실행하지 않는다
            usable = [r for r in rows if r[-1] and len(r[-1].encode()) < max_length and not r[-1].endswith("...")
                      and re.match(r"\s*select\b", r[-1], re.I)
                      and not re.search(r"\bfor\s+(update|share)\b|\block\s+in\s+share\s+mode\b", r[-1], re.I)]
            lines = ["# 느린 쿼리 분석", "", f"- 대상: {source}",
                     f"- 기준: 최대 {slow_s:g}초 이상 걸린 SELECT 중 총 실행 시간이 가장 긴 1개"]
            if usable:
                lines += analyze(cur, usable[0], len(rows), rows.index(usable[0]))
            elif rows:
                lines += ["", f"느린 쿼리가 {len(rows)}종류 있지만, 예시가 잘렸거나 락을 거는 조회라 실행 계획을 확인하지 못했습니다."]
            else:
                lines += ["", "측정 구간에 느린 쿼리가 없습니다."]

    text = "\n".join(lines) + "\n"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "slow_query.md").write_text(text, encoding="utf-8")
    print(text)
    print("저장: slow_query.md")


def analyze(cur, row, total: int, skipped: int) -> list[str]:
    count, avg_ms, max_ms, sum_s, examined, sent, seen, sql = row
    lines = [f"- 느린 쿼리 {total}종류 중 1개" + (f" (총 시간이 더 긴 {skipped}종류는 예시가 잘렸거나 락을 걸어 제외)" if skipped else ""),
             "", "## 실행 통계", "",
             "| 실행 횟수 | 평균 (ms) | 최대 (ms) | 총 시간 (초) | 1회에 읽은 행 | 1회에 돌려준 행 |",
             "| ---: | ---: | ---: | ---: | ---: | ---: |",
             f"| {count:,} | {avg_ms:,.1f} | {max_ms:,.1f} | {sum_s:,.1f} | {examined:,.0f} | {sent:,.0f} |",
             "", f"> {seen:%Y-%m-%d %H:%M:%S} 이후의 누적값. DB를 재시작하지 않았으면 이전 테스트의 실행도 포함됨",
             "", "## 쿼리", "", "```sql", sql.strip(), "```", "", "## EXPLAIN", ""]
    cur.execute("EXPLAIN " + sql)
    lines += ["| " + " | ".join(c[0] for c in cur.description) + " |", "| :--- " * len(cur.description) + "|"]
    lines += ["| " + " | ".join(map(cell, r)) + " |" for r in cur.fetchall()]

    lines += ["", "## EXPLAIN ANALYZE", "",
              "> 부하가 끝난 뒤 한 번 실행한 결과. `actual time`은 1회 평균(ms)이므로 `loops`를 곱해야 그 단계의 전체 시간", ""]
    try:
        cur.execute("EXPLAIN ANALYZE " + sql)
        lines += ["```text", cur.fetchone()[0].rstrip(), "```"]
    except pymysql.Error as e:
        lines += [f"실행하지 못했습니다. (MySQL 오류 {e.args[0]}. 3024는 {MAX_EXECUTION_MS // 1000}초 초과)"]
    return lines
