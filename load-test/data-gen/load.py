#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CSV -> MySQL 고속 적재기 (LOAD DATA LOCAL INFILE, 테이블 병렬 적재)

사용 예
  python load.py                                      # load-test/out/data 의 모든 CSV 적재
  python load.py member address                       # 테이블명으로 지정
  python load.py ../out/data/chat_message.csv         # 파일 경로로 지정
  python load.py --truncate --workers 6               # 적재 전 비우고 6개 병렬
  python load.py --dir ./big

의존성: pip install pymysql
"""
import argparse
import csv
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import pymysql

HOST = os.getenv("DB_HOST", "localhost")
PORT = int(os.getenv("DB_PORT", 3308))
USER = os.getenv("DB_USER", "root")
PASSWORD = os.getenv("DB_PASSWORD", "1234")
DB = os.getenv("DB_NAME", "perf")
DEFAULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "data")   # member_data.py 출력 위치

LOAD_ORDER = ["review_category", "review_tag", "report_reason", "member_withdraw_reason", "image", "banner", "member",
              "address", "workout_time", "term", "member_image", "workout_partner_request", "workout_partner", "chat_room",
              "chat_participant", "chat_message", "message_read_status", "workout_request", "workout_request_snapshot",
              "workout_history", "chat_notice_message", "review", "review_tag_relation", "review_tag_count",
              "review_reminder_log", "notification", "refresh_token", "fcm_token", "favorite", "report", "member_report",
              "chat_room_report", "active_member_stat", "api_stat", "banner_dismiss_log",
              "recommendation_app_feedback_dismiss_log", "app_feedback", "workout_reward_claim"]

def get_bit_cols(cur, table):
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema=%s AND table_name=%s AND data_type='bit'",
        (DB, table))
    return {r[0] for r in cur.fetchall()}

def connect():
    conn = pymysql.connect(host=HOST, port=PORT, user=USER, password=PASSWORD, database=DB,
                           charset="utf8mb4", local_infile=True, autocommit=False)
    cur = conn.cursor()
    # 세션 단위 가속 옵션 (FK/유니크 검사 끄면 테이블 순서와 무관하게 병렬 적재 가능)
    cur.execute("SET SESSION foreign_key_checks=0")
    cur.execute("SET SESSION unique_checks=0")
    try:
        cur.execute("SET SESSION sql_log_bin=0")          # 바이너리 로그 생략 (권한 없으면 무시)
    except Exception:
        pass
    return conn


def load_one(table, path, truncate):
    t0 = time.time()
    with open(path, encoding="utf-8", newline="") as f:
        cols = next(csv.reader(f))
    p = os.path.abspath(path).replace("\\", "/").replace("'", "\\'")
    conn = connect()
    try:
        cur = conn.cursor()
        bc = get_bit_cols(cur, table) & set(cols)
        col_sql = ", ".join(f"@{c}" if c in bc else f"`{c}`" for c in cols)
        set_sql = (" SET " + ", ".join(f"`{c}` = CAST(@{c} AS UNSIGNED)" for c in sorted(bc))) if bc else ""
        if truncate:
            cur.execute(f"TRUNCATE TABLE `{table}`")
        cur.execute(
            f"LOAD DATA LOCAL INFILE '{p}' INTO TABLE `{table}` CHARACTER SET utf8mb4 "
            f"FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '\"' ESCAPED BY '\\\\' "
            f"LINES TERMINATED BY '\\n' IGNORE 1 LINES ({col_sql}){set_sql}")
        rows = cur.rowcount
        cur.execute("SHOW WARNINGS")
        raw = cur.fetchall()
        warns = Counter((lvl, code, re.sub(r" at row \d+", "", msg)) for lvl, code, msg in raw)
        conn.commit()
        return table, rows, time.time() - t0, warns
    finally:
        conn.close()

def resolve(args):
    """인자(테이블명 또는 CSV 경로) -> [(table, path)]"""
    if not args.targets:
        names = [f[:-4] for f in os.listdir(args.dir) if f.endswith(".csv")]
        paths = {n: os.path.join(args.dir, n + ".csv") for n in names}
    else:
        paths = {}
        for t in args.targets:
            if t.lower().endswith(".csv"):
                paths[os.path.basename(t)[:-4]] = t
            else:
                paths[t] = os.path.join(args.dir, t + ".csv")
    missing = [n for n, p in paths.items() if not os.path.exists(p)]
    if missing:
        sys.exit(f"CSV 없음: {missing}")
    known = [n for n in LOAD_ORDER if n in paths]
    unknown = [n for n in paths if n not in LOAD_ORDER]
    return [(n, paths[n]) for n in known + unknown]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="*", help="테이블명 또는 CSV 경로 (생략 시 폴더 전체)")
    ap.add_argument("--dir", default=DEFAULT_DIR, help="CSV 폴더 (기본: load-test/out/data, 실행 위치와 무관)")
    ap.add_argument("--workers", type=int, default=4, help="병렬 적재 연결 수")
    ap.add_argument("--truncate", action="store_true", help="적재 전 TRUNCATE")
    ap.add_argument("--no-wipe", action="store_true", help="기본은 적재 전 perf 스키마 전체 삭제. 이 옵션이면 삭제 생략")
    args = ap.parse_args()

    jobs = resolve(args)
    jobs.sort(key=lambda j: -os.path.getsize(j[1]))        # 큰 파일부터 시작해 꼬리 지연 최소화

    # 서버 전역 설정 (root 권한). 실패해도 계속 진행
    g = connect().cursor()
    saved = {}
    for var, val in [("local_infile", 1), ("innodb_flush_log_at_trx_commit", 2), ("sync_binlog", 0)]:
        try:
            g.execute(f"SELECT @@GLOBAL.{var}")
            saved[var] = g.fetchone()[0]
            g.execute(f"SET GLOBAL {var}={val}")
        except Exception as e:
            print(f"  [참고] GLOBAL {var} 설정 생략: {e}")

    if not args.no_wipe:                                   # perf 스키마의 모든 테이블 데이터 삭제
        w = connect(); wc = w.cursor()
        wc.execute("SELECT table_name FROM information_schema.tables "
                   "WHERE table_schema=%s AND table_type='BASE TABLE'", (DB,))
        for (tn,) in wc.fetchall():
            wc.execute(f"TRUNCATE TABLE `{tn}`")
            print(f"  [삭제] {tn}")
        w.commit(); w.close()

    t0 = time.time(); total = 0
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(load_one, n, p, args.truncate): n for n, p in jobs}
            for f in as_completed(futs):
                n = futs[f]
                try:
                    table, rows, sec, warns = f.result()
                    total += rows
                    print(f"  {table:<45s}{rows:>12,d} rows  {sec:7.1f}s"
                          + (f"  (경고 {sum(warns.values())}건)" if warns else ""))
                    for (lvl, code, msg), cnt in warns.most_common(5):
                        print(f"      └ {lvl} {code} x{cnt}: {msg}")
                except Exception as e:
                    print(f"  {n:<45s}실패: {e}")
    finally:
        for var, val in saved.items():                     # 전역 설정 원복
            try:
                g.execute(f"SET GLOBAL {var}={val}")
            except Exception:
                pass
    print(f"\n완료: {total:,} 행, {time.time() - t0:.1f}초")


if __name__ == "__main__":
    main()