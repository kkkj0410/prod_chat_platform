#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
테스트 쿼리용 임시 인덱스를 만들고 지운다. 쿼리를 고쳐도 30초를 넘는 경우에만 여기에 추가한다.

- 이름은 모두 TEST_ 로 시작한다. 삭제할 때는 perf 스키마에서 TEST_ 로 시작하는 인덱스를 모두 지운다
- 보통은 script/run_tests.py 가 테스트 전에 만들고 끝나면 지운다

직접 실행 (load-test 폴더에서)
  uv run python tests/index.py create     # 없는 것만 만듦
  uv run python tests/index.py drop
"""
import sys
import time

import db

PREFIX = "TEST_"

# 테이블: {인덱스 이름: 컬럼}
INDEXES = {
    "workout_partner_request": {
        # T0-03 가입 ≤ 요청(보낸 쪽), T2-01 많이 보낸 회원, T2-03·17 표본 회원의 요청,
        # T2-06·07 같은 쌍의 요청 수, T6-04 알림과 같은 결과의 요청
        "TEST_partner_request_pair": "from_member_id, to_member_id, status, requested_at",
        # T0-03 가입 ≤ 요청(받은 쪽), T2-02 많이 받은 회원, T6-07·T7-22 받은 요청 수
        "TEST_partner_request_to_requested": "to_member_id, requested_at",
    },
    # T0-03, T0-08 수락 ↔ 채팅방, T2-15 방 참여자: 방마다 참여자 두 명을 임시 테이블 없이 찾는다
    "chat_participant": {
        "TEST_chat_participant_room_member": "chat_room_id, member_id",
    },
}


def existing(cur):
    """{(테이블, 인덱스 이름)} 중 TEST_ 로 시작하는 것"""
    cur.execute("SELECT DISTINCT table_name, index_name FROM information_schema.statistics "
                "WHERE table_schema = %s AND LEFT(index_name, 5) = %s", (db.SCHEMA, PREFIX))
    return set(cur.fetchall())


def create():
    conn = db.connect()
    with conn.cursor() as cur:
        cur.execute("SET SESSION innodb_ddl_buffer_size = 536870912")     # 기본 1MB로는 정렬이 매우 느림
        done = existing(cur)
        for table, indexes in INDEXES.items():
            missing = {name: columns for name, columns in indexes.items() if (table, name) not in done}
            if not missing:
                continue
            start = time.time()
            cur.execute(f"ALTER TABLE `{table}` " + ", ".join(
                f"ADD INDEX `{name}` ({columns})" for name, columns in missing.items()))
            print(f"  인덱스 생성 {table}: {', '.join(missing)} ({time.time() - start:.0f}초)", flush=True)
    conn.close()


def drop():
    conn = db.connect()
    with conn.cursor() as cur:
        for table, name in sorted(existing(cur)):
            cur.execute(f"ALTER TABLE `{table}` DROP INDEX `{name}`")
            print(f"  인덱스 삭제 {table}: {name}", flush=True)
    conn.close()


if __name__ == "__main__":
    actions = {"create": create, "drop": drop}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        sys.exit("사용법: python tests/index.py create | drop")
    actions[sys.argv[1]]()
