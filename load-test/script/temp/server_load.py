#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WAS 서버에서 실행되는 적재기. nhn_load.py가 서버로 올려 실행하므로 직접 실행하지 않는다.

- 파일이 다 올라온 테이블(<테이블>.ok)부터 압축을 풀면서 BATCH_ROWS 행마다 커밋한다
- 행이 있는 테이블에는 넣지 않는다
- 결과는 log.txt에 남긴다. 마지막 줄은 END
"""
import csv
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pymysql  # noqa: E402  (nhn_load.py가 함께 올린 것)

BATCH_ROWS = 500_000
WORKERS = 4
END = "전체 종료"


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def connect(conf):
    conn = pymysql.connect(host=conf["host"], port=conf["port"], user=conf["user"], password=conf["password"],
                           database=conf["db"], charset="utf8mb4", local_infile=True, autocommit=False, connect_timeout=20)
    conn.cursor().execute("SET SESSION foreign_key_checks=0, unique_checks=0")
    return conn


def wait_rollback(cur, table):
    """이 테이블에 넣다가 중단한 적재가 있으면 DB가 되돌리기를 끝낼 때까지 기다린다"""
    waiting = False
    while True:
        cur.execute("SELECT COUNT(*) FROM information_schema.innodb_trx t "
                    "LEFT JOIN information_schema.processlist p ON p.id = t.trx_mysql_thread_id "
                    "WHERE t.trx_state = 'ROLLING BACK' AND (p.info IS NULL OR p.info LIKE %s)", (f"%INTO TABLE `{table}`%",))
        if cur.fetchone()[0] == 0:
            return
        if not waiting:
            log(table, "이전 적재의 롤백을 기다림")
            waiting = True
        time.sleep(10)


class Feeder:
    """압축을 푼 CSV를 BATCH_ROWS 줄씩 FIFO로 넘긴다 (디스크에 풀지 않음)"""

    def __init__(self, source, fifo):
        self.source, self.fifo = source, fifo
        self.rest, self.lines, self.eof = b"", 0, False

    def feed(self):
        need = BATCH_ROWS
        with open(self.fifo, "wb") as out:
            while need:
                block = self.rest or self.source.read1(1 << 20)
                self.rest = b""
                if not block:
                    self.eof = True
                    return
                count = block.count(b"\n")
                if count > need:
                    end = -1
                    for _ in range(need):
                        end = block.index(b"\n", end + 1)
                    block, self.rest, count = block[:end + 1], block[end + 1:], need
                out.write(block)
                self.lines += count
                need -= count


def load(conf, table):
    while not os.path.exists(f"{HERE}/{table}.ok"):
        time.sleep(3)
    conn = connect(conf)
    cur = conn.cursor()
    wait_rollback(cur, table)
    conn.commit()
    cur.execute(f"SELECT 1 FROM `{table}` LIMIT 1")
    if cur.fetchone():
        raise RuntimeError("테이블에 이미 행이 있어 넣지 않음")

    unzip = subprocess.Popen(["zstd", "-dc", f"{HERE}/{table}.csv.zst"], stdout=subprocess.PIPE)
    columns = next(csv.reader([unzip.stdout.readline().decode("utf-8")]))
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = %s AND table_name = %s AND data_type = 'bit'", (conf["db"], table))
    bits = {r[0] for r in cur.fetchall()} & set(columns)
    column_sql = ", ".join(f"@{c}" if c in bits else f"`{c}`" for c in columns)
    set_sql = " SET " + ", ".join(f"`{c}` = CAST(@{c} AS UNSIGNED)" for c in sorted(bits)) if bits else ""

    fifo = f"{HERE}/{table}.fifo"
    if os.path.exists(fifo):
        os.remove(fifo)
    os.mkfifo(fifo)
    feeder = Feeder(unzip.stdout, fifo)
    rows, warnings, started, logged = 0, 0, time.time(), 0
    while not feeder.eof:
        thread = threading.Thread(target=feeder.feed, daemon=True)
        thread.start()
        cur.execute(f"LOAD DATA LOCAL INFILE '{fifo}' INTO TABLE `{table}` CHARACTER SET utf8mb4 "
                    f"FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '\"' ESCAPED BY '\\\\' "
                    f"LINES TERMINATED BY '\\n' ({column_sql}){set_sql}")
        rows += cur.rowcount
        cur.execute("SELECT @@warning_count")
        count = cur.fetchone()[0]
        if count:
            cur.execute("SHOW WARNINGS LIMIT 2")
            log(table, f"경고 {count}건", cur.fetchall())
        warnings += count
        conn.commit()
        thread.join()
        if time.time() - logged > 40:
            logged = time.time()
            log(table, f"{rows:,} 행 {time.time() - started:.0f}초")
    if unzip.wait() != 0:
        raise RuntimeError("압축을 푸는 중 오류")
    os.remove(fifo)
    cur.execute(f"SELECT COUNT(*) FROM `{table}`")
    in_db = cur.fetchone()[0]
    result = "완료" if in_db == feeder.lines == rows else "불일치"
    log(result, table, f"DB {in_db:,} / CSV {feeder.lines:,} 경고 {warnings}건 {time.time() - started:.0f}초")


def main():
    with open(f"{HERE}/conf.json", encoding="utf-8") as f:
        conf = json.load(f)

    def job(table):
        try:
            load(conf, table)
        except Exception as e:
            log("실패", table, repr(e)[:250])

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(job, conf["tables"]))
    log(END)


if __name__ == "__main__":
    main()
