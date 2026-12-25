#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§0 전제·시각 규칙 (scenario-tests.md T0-01 ~ T0-12)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다. 인덱스(tests/index.py) 없이도 실행되지만 T0-03, T0-08이 느리다.

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s0_time.py
"""
import sys
from pathlib import Path

import db
import report

NOW = "TIMESTAMP '2026-11-16 12:00:00'"      # 생성기 --now 기본값
START = "TIMESTAMP '2026-08-18 12:00:00'"    # NOW − 90일


# ═════════════════════════════ 결과표 모양이 같은 SQL의 틀 ═════════════════════════════

def ratio(source, buckets, first_column="구간"):
    """전체 중 조건별 비율. buckets: [(이름, 시나리오, 조건)]. 테이블을 한 번만 읽고 임시 테이블을 쓰지 않는다"""
    counts = ",\n".join(f"           COUNT(CASE WHEN {condition} THEN 1 END) AS c{i}"
                        for i, (_, _, condition) in enumerate(buckets, 1))
    rows = "\nUNION ALL ".join(
        f"SELECT '{label}' AS `{first_column}`, '{target}' AS `시나리오`, "
        f"ROUND(100.0 * c{i} / total, 2) AS `실제 %`, c{i} AS `건수` FROM counted"
        for i, (label, target, _) in enumerate(buckets, 1))
    return f"WITH counted AS (\n    SELECT COUNT(*) AS total,\n{counts}\n    {source}\n)\n{rows}"


def checks(source, items):
    """확인 항목별 건수. items: [(이름, 시나리오, 집계식)]"""
    counts = ",\n           ".join(f"{expression} AS c{i}" for i, (_, _, expression) in enumerate(items, 1))
    rows = "\nUNION ALL ".join(
        f"SELECT '{label}' AS `확인 항목`, '{target}' AS `시나리오`, c{i} AS `실제` FROM counted"
        for i, (label, target, _) in enumerate(items, 1))
    return f"WITH counted AS (\n    SELECT {counts}\n    {source}\n)\n{rows}"


def violations(condition):
    return f"COUNT(CASE WHEN {condition} THEN 1 END)"


# ═════════════════════════════ T0-01 발생 시각은 운영 기간 안 ═════════════════════════════

FUTURE_ALLOWED = ("scheduled_at", "expires_at")     # NOW 이후 허용 (사용자 결정 2026-12-20)

DATETIME_COLUMNS = {
    "notification": ["created_at", "updated_at", "deleted_at", "sent_at"],
    "banner_dismiss_log": ["created_at", "expires_at"],
    "workout_history": ["created_at", "updated_at", "deleted_at", "completed_at"],
    "review_tag_count": ["created_at", "updated_at"],
    "refresh_token": ["created_at", "updated_at", "expires_at"],
    "workout_partner": ["created_at", "updated_at", "deleted_at"],
    "workout_reward_claim": ["created_at", "updated_at"],
    "api_stat": ["created_at", "updated_at"],
    "fcm_token": ["created_at", "updated_at"],
    "member": ["created_at", "updated_at", "deleted_at", "signup_at"],
    "workout_request": ["created_at", "updated_at", "scheduled_at", "requested_at"],
    "chat_notice_message": ["created_at", "updated_at", "deleted_at"],
    "review_tag": ["created_at", "updated_at", "deleted_at"],
    "active_member_stat": ["created_at", "updated_at"],
    "app_feedback": ["created_at", "updated_at"],
    "message_read_status": ["created_at", "updated_at"],
    "report": ["created_at", "updated_at", "deleted_at", "reported_at"],
    "address": ["created_at", "updated_at", "deleted_at"],
    "favorite": ["created_at", "updated_at"],
    "chat_message": ["created_at", "updated_at", "deleted_at", "sent_at"],
    "review": ["created_at", "updated_at", "deleted_at", "posted_at"],
    "workout_time": ["created_at", "updated_at", "deleted_at"],
    "chat_participant": ["created_at", "updated_at", "deleted_at"],
    "review_category": ["created_at", "updated_at", "deleted_at"],
    "workout_partner_request": ["created_at", "updated_at", "requested_at", "responded_at"],
    "recommendation_app_feedback_dismiss_log": ["created_at", "expires_at"],
    "term": ["created_at", "updated_at"],
    "chat_room_report": ["created_at", "updated_at", "deleted_at"],
    "banner": ["created_at", "updated_at"],
    "member_image": ["created_at", "updated_at", "deleted_at"],
    "image": ["created_at", "updated_at", "deleted_at"],
    "review_tag_relation": ["created_at", "updated_at", "deleted_at"],
    "chat_room": ["created_at", "updated_at", "deleted_at", "last_message_at"],
    "member_withdraw_reason": ["created_at", "updated_at", "deleted_at"],
    "review_reminder_log": ["created_at", "updated_at", "sent_at"],
    "report_reason": ["created_at", "updated_at", "deleted_at"],
    "workout_request_snapshot": ["created_at", "updated_at", "snapshot_created_at", "snapshot_updated_at", "scheduled_at", "requested_at"],
    "member_report": ["created_at", "updated_at", "deleted_at"],
}


def period(table, columns):
    counts, rows = [], []
    for i, column in enumerate(columns, 1):
        future = column in FUTURE_ALLOWED
        bad = f"{column} < {START}" if future else f"{column} NOT BETWEEN {START} AND {NOW}"
        counts.append(f"MIN({column}) AS min{i}, MAX({column}) AS max{i}, {violations(bad)} AS bad{i}")
        rows.append(f"SELECT '{table}' AS `테이블`, '{column}' AS `컬럼`, "
                    f"'08-18 12:00 ~{'' if future else ' 11-16 12:00'}' AS `시나리오 (90일)`, "
                    f"min{i} AS `가장 이른 시각`, max{i} AS `가장 늦은 시각`, bad{i} AS `벗어난 건수 (0이어야 함)` FROM counted")
    return ("WITH counted AS (\n    SELECT " + ",\n           ".join(counts) + f"\n    FROM {table}\n)\n"
            + "\nUNION ALL ".join(rows))


def period_queries():
    """컬럼이 많으면 30초를 넘으므로 두 컬럼씩 나눠 조회"""
    return [period(table, columns[i:i + 2])
            for table, columns in DATETIME_COLUMNS.items() for i in range(0, len(columns), 2)]


# ═════════════════════════════ T0-02 삭제 없음 (member, image 제외) ═════════════════════════════

def deleted_queries():
    return [f"SELECT '{table}' AS `테이블`, '0건' AS `시나리오`, COUNT(deleted_at) AS `deleted_at 있음`, "
            f"COUNT(*) AS `전체 행`\nFROM {table}"
            for table, columns in DATETIME_COLUMNS.items()
            if "deleted_at" in columns and table not in ("member", "image")]


# ═════════════════════════════ T0-03 자식 시각은 부모 시각보다 이르지 않다 ═════════════════════════════

def signup_before_request(side, label):
    """회원마다 가장 이른 요청 1건만 가입 시각과 비교한다 (가장 이른 요청이 가입 뒤면 나머지도 뒤)"""
    return f"""\
WITH first_request AS (
    SELECT {side}_member_id AS member_id, MIN(requested_at) AS requested_at
    FROM workout_partner_request
    GROUP BY {side}_member_id
)
SELECT /*+ NO_INDEX(m PRIMARY) */
       '{label}' AS `회원`, '0건' AS `시나리오`,
       {violations('f.requested_at < m.signup_at')} AS `가입보다 먼저 요청`,
       {violations('m.signup_at IS NULL')} AS `가입 시각이 없는데 요청`,
       COUNT(*) AS `비교한 회원`
FROM first_request f
LEFT JOIN member m ON m.member_id = f.member_id"""


# T0-03과 T0-08이 함께 쓴다. 방과 수락한 요청은 컬럼으로 연결되지 않아 참여자 두 명의 쌍으로 대응
ROOM_AND_ACCEPT = checks("""\
FROM (SELECT chat_room_id, MIN(member_id) AS one, MAX(member_id) AS two
          FROM chat_participant
          GROUP BY chat_room_id) p
    JOIN chat_room r ON r.chat_room_id = p.chat_room_id
    LEFT JOIN workout_partner_request a
           ON a.status = 'ACCEPT'
          AND LEAST(a.from_member_id, a.to_member_id) = p.one
          AND GREATEST(a.from_member_id, a.to_member_id) = p.two""", [
    ("비교한 채팅방", "-", "COUNT(*)"),
    ("수락보다 먼저 만든 방", "0건", violations("r.created_at < a.responded_at")),
    ("방 생성 시각과 수락 시각이 다름", "0건", violations("r.created_at <> a.responded_at")),
    ("방은 있는데 수락한 요청이 없음", "0건", violations("a.responded_at IS NULL")),
])

REQUEST_BEFORE_RESPONSE = checks("FROM workout_partner_request", [
    ("비교한 요청 (응답 있음)", "-", "COUNT(responded_at)"),
    ("요청보다 먼저 응답", "0건", violations("responded_at < requested_at")),
])

# 채팅방 인덱스 순서로 읽으면 메시지를 한 건씩 디스크에서 찾아 231초까지 걸리므로 테이블을 한 번에 훑는다
ROOM_BEFORE_MESSAGE = checks("""\
FROM (SELECT /*+ NO_INDEX(chat_message) */ chat_room_id, MIN(sent_at) AS sent_at
          FROM chat_message
          GROUP BY chat_room_id) m
    LEFT JOIN chat_room r ON r.chat_room_id = m.chat_room_id""", [
    ("비교한 채팅방 (첫 메시지 기준)", "-", "COUNT(*)"),
    ("방보다 먼저 보낸 메시지가 있는 방", "0건", violations("m.sent_at < r.created_at")),
    ("메시지의 채팅방이 없음", "0건", violations("r.chat_room_id IS NULL")),
])

ROOM_BEFORE_WORKOUT_REQUEST = checks("""\
FROM workout_request w
    LEFT JOIN chat_message m ON m.chat_message_id = w.chat_message_id
    LEFT JOIN chat_room r ON r.chat_room_id = m.chat_room_id""", [
    ("비교한 운동 요청", "-", "COUNT(*)"),
    ("방보다 먼저 한 운동 요청", "0건", violations("w.requested_at < r.created_at")),
    ("운동 요청의 채팅방이 없음", "0건", violations("r.chat_room_id IS NULL")),
])

WORKOUT_REQUEST_BEFORE_SCHEDULE = checks("FROM workout_request", [
    ("비교한 운동 요청", "-", "COUNT(*)"),
    ("요청보다 이른 운동 예정 시각", "0건", violations("scheduled_at < requested_at")),
])

SCHEDULE_BEFORE_COMPLETE = checks("""\
FROM workout_history h
    LEFT JOIN workout_request w ON w.workout_request_id = h.workout_request_id""", [
    ("비교한 운동 완료", "-", "COUNT(*)"),
    ("예정보다 먼저 완료", "0건", violations("h.completed_at < w.scheduled_at")),
    ("완료의 운동 요청이 없음", "0건", violations("w.workout_request_id IS NULL")),
])

COMPLETE_BEFORE_REVIEW = checks("""\
FROM review v
    LEFT JOIN workout_history h ON h.workout_history_id = v.workout_history_id""", [
    ("비교한 리뷰", "-", "COUNT(*)"),
    ("완료보다 먼저 쓴 리뷰", "0건", violations("v.posted_at < h.completed_at")),
    ("리뷰의 운동 완료가 없음", "0건", violations("h.workout_history_id IS NULL")),
])


# ═════════════════════════════ T0-04 ~ T0-12 컬럼별 규칙 ═════════════════════════════

def age(source, column, buckets):
    """NOW부터 며칠 전인지의 분포. buckets: [(이름, 시나리오, 며칠 전까지)]

    구간마다 양쪽 경계를 비교하면 30초를 넘어, 누적 건수를 한 번씩만 세고 빼서 구간 건수를 구한다
    """
    names = ["after_now"] + [f"within_{days}" for _, _, days in buckets]
    counts = [f"COUNT(CASE WHEN {column} > {NOW} THEN 1 END) AS after_now"] + [
        f"COUNT(CASE WHEN {column} >= {NOW} - INTERVAL {days} DAY THEN 1 END) AS within_{days}" for _, _, days in buckets]
    parts = [("기준 시각 이후", "없어야 함", "after_now")]
    parts += [(label, target, f"{now} - {before}") for (label, target, _), before, now in zip(buckets, names, names[1:])]
    parts += [(f"{buckets[-1][2]}일 초과", "없어야 함", f"total - {names[-1]}")]
    rows = "\nUNION ALL ".join(
        f"SELECT '{label}' AS `구간`, '{target}' AS `시나리오`, "
        f"ROUND(100.0 * ({count}) / total, 2) AS `실제 %`, {count} AS `건수` FROM counted"
        for label, target, count in parts)
    return "WITH counted AS (\n    SELECT COUNT(*) AS total,\n           " + ",\n           ".join(counts) + \
        f"\n    {source}\n)\n{rows}"


SIGNUP_AGE = age("FROM member WHERE signup_at IS NOT NULL", "signup_at", [
    ("최근 30일", "45%", 30), ("31~60일", "33%", 60), ("61~90일", "22%", 90)])

PARTNER_REQUEST_AGE = age("FROM workout_partner_request", "requested_at", [
    ("최근 7일", "33%", 7), ("8~30일", "37%", 30), ("31~90일", "30%", 90)])


def delay(source, start, end, buckets):
    """start부터 end까지 걸린 시간의 분포. buckets: [(이름, 시나리오, 몇 시간까지)]"""
    seconds = f"TIMESTAMPDIFF(SECOND, {start}, {end})"
    conditions, low = [("부모보다 이름", "없어야 함", f"{end} < {start}")], None
    for label, target, hours in buckets:
        lower = f"{end} >= {start}" if low is None else f"{seconds} > {low} * 3600"
        conditions.append((label, target, f"{lower} AND {seconds} <= {hours} * 3600"))
        low = hours
    return ratio(source, conditions + [(f"{low}시간 초과", "없어야 함", f"{seconds} > {low} * 3600")])


RESPONSE_DELAY = delay("FROM workout_partner_request WHERE responded_at IS NOT NULL", "requested_at", "responded_at", [
    ("1시간 이내", "30%", 1), ("1~24시간", "40%", 24), ("1~7일", "30%", 168)])

# 문자열 그대로 묶으면 정렬 규칙(대소문자·악센트 무시) 비교 때문에 30초를 넘어 바이너리로 묶는다
RESPONSE_BY_STATUS = """\
SELECT ANY_VALUE(status) AS `status`,
       COUNT(*) AS `전체`,
       COUNT(responded_at) AS `응답 있음`,
       COUNT(*) - COUNT(responded_at) AS `응답 없음(NULL)`
FROM workout_partner_request
GROUP BY CAST(status AS BINARY)
ORDER BY CAST(status AS BINARY)"""

EXPIRED_RESPONSE = checks("FROM workout_partner_request WHERE status = 'EXPIRE'", [
    ("EXPIRE 요청", "-", "COUNT(*)"),
    ("응답 시각이 있는 EXPIRE", "0건", "COUNT(responded_at)"),
])

SCHEDULE_DELAY = delay("FROM workout_request", "requested_at", "scheduled_at", [
    ("6시간 이내", "20%", 6), ("6~24시간", "30%", 24), ("1~3일", "35%", 72), ("3~7일", "15%", 168)])

COMPLETE_DELAY = delay("""\
FROM workout_history h
    JOIN workout_request w ON w.workout_request_id = h.workout_request_id""", "w.scheduled_at", "h.completed_at", [
    ("1시간 이내", "40%", 1), ("1~6시간", "40%", 6), ("6~24시간", "20%", 24)])

# 완료한 지 14일이 안 된 운동은 늦은 리뷰가 아직 없어 비율이 치우치므로 제외
REVIEW_DELAY = delay(f"""\
FROM review v
    JOIN workout_history h ON h.workout_history_id = v.workout_history_id
    WHERE h.completed_at <= {NOW} - INTERVAL 14 DAY""", "h.completed_at", "v.posted_at", [
    ("24시간 이내", "60%", 24), ("24~72시간", "25%", 72), ("3~14일", "15%", 336)])


def time_of_day(table, column):
    weekend, hour = f"WEEKDAY({column}) >= 5", f"HOUR({column})"
    return ratio(f"FROM {table} WHERE {column} IS NOT NULL", [
        ("평일 18~24시", "40%", f"NOT {weekend} AND {hour} >= 18"),
        ("평일 9~18시", "20%", f"NOT {weekend} AND {hour} BETWEEN 9 AND 17"),
        ("주말 12~24시", "25%", f"{weekend} AND {hour} >= 12"),
        ("기타", "15%", f"{hour} < IF({weekend}, 12, 9)"),
    ], first_column="시간대")


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T0-01": [("발생 시각의 범위", period_queries())],
    "T0-02": [("deleted_at에 값이 있는 행", deleted_queries())],
    "T0-03": [
        ("가입 ≤ 파트너 요청", [signup_before_request("from", "보낸 회원"), signup_before_request("to", "받은 회원")]),
        ("파트너 요청 ≤ 응답", [REQUEST_BEFORE_RESPONSE]),
        ("수락 ≤ 채팅방 생성", [ROOM_AND_ACCEPT]),
        ("채팅방 생성 ≤ 메시지", [ROOM_BEFORE_MESSAGE]),
        ("채팅방 생성 ≤ 운동 요청", [ROOM_BEFORE_WORKOUT_REQUEST]),
        ("운동 요청 ≤ 운동 예정", [WORKOUT_REQUEST_BEFORE_SCHEDULE]),
        ("운동 예정 ≤ 완료", [SCHEDULE_BEFORE_COMPLETE]),
        ("완료 ≤ 리뷰", [COMPLETE_BEFORE_REVIEW]),
    ],
    "T0-04": [("가입한 지 며칠 됐나", [SIGNUP_AGE])],
    "T0-05": [("요청한 지 며칠 됐나", [PARTNER_REQUEST_AGE])],
    "T0-06": [("응답까지 걸린 시간 (응답이 있는 요청만)", [RESPONSE_DELAY]),
              ("상태별로 응답 시각이 있는지", [RESPONSE_BY_STATUS])],
    "T0-07": [("EXPIRE 요청의 응답 시각", [EXPIRED_RESPONSE])],
    "T0-08": [("채팅방 생성 시각 = 수락 시각 (참여자 두 명의 쌍으로 대응)", [ROOM_AND_ACCEPT])],
    "T0-09": [("요청부터 운동 예정까지", [SCHEDULE_DELAY])],
    "T0-10": [("운동 예정부터 완료까지", [COMPLETE_DELAY])],
    "T0-11": [("완료부터 리뷰까지 (완료한 지 14일 지난 것만)", [REVIEW_DELAY])],
    "T0-12": [("회원 가입 시각", [time_of_day("member", "signup_at")]),
              ("파트너 요청 시각", [time_of_day("workout_partner_request", "requested_at")]),
              ("운동 요청 시각", [time_of_day("workout_request", "requested_at")])],
}


if __name__ == "__main__":
    query_file, ok = db.run(Path(__file__).stem, QUERIES)
    report.make(query_file)
    if not ok:
        sys.exit("실패한 쿼리가 있습니다. 결과 문서의 '조회 실패'를 확인하세요.")
