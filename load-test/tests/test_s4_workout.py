#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§4 workout_request → chat_notice_message → workout_history (scenario-tests.md T4-01 ~ T4-14)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다.

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s4_workout.py
"""
import report
from sql import NOW, checks, value_ratio, violations


# ═════════════════════════════ T4-01 ~ T4-06 workout_request ═════════════════════════════

REQUEST_MESSAGE = checks("""\
FROM workout_request w
    LEFT JOIN chat_message c ON c.chat_message_id = w.chat_message_id""", [
    ("운동 요청", "WORKOUT_REQUEST 메시지 수와 같음", "COUNT(*)"),
    ("WORKOUT_REQUEST 메시지", "운동 요청 수와 같음", "(SELECT COUNT(*) FROM chat_message WHERE type = 'WORKOUT_REQUEST')"),
    ("여러 요청이 함께 쓰는 메시지의 초과 행", "0건", "COUNT(*) - COUNT(DISTINCT w.chat_message_id)"),
    ("메시지가 없거나 종류가 WORKOUT_REQUEST가 아님", "0건", violations("c.type IS NULL OR c.type <> 'WORKOUT_REQUEST'")),
])

STATUS = value_ratio("workout_request", "status", [
    (status, f"{percent}%", [status]) for status, percent in (
        ("COMPLETE", 33), ("EXPIRE", 22), ("REJECT", 17), ("ACCEPT", 13), ("CANCEL", 11), ("PENDING", 4))], "상태")

# T4-03과 T4-04를 한 번에 센다
STATUS_TIME = checks("FROM workout_request", [
    ("24시간이 지났는데 PENDING (T4-03)", "0건", violations(f"status = 'PENDING' AND requested_at < {NOW} - INTERVAL 24 HOUR")),
    ("24시간 이내인데 EXPIRE (T4-03)", "0건", violations(f"status = 'EXPIRE' AND requested_at >= {NOW} - INTERVAL 24 HOUR")),
    ("예정 시각이 지났는데 ACCEPT (T4-04)", "0건", violations(f"status = 'ACCEPT' AND scheduled_at <= {NOW}")),
])

REQUEST_MEMBERS = checks("""\
FROM workout_request w
    LEFT JOIN chat_message c ON c.chat_message_id = w.chat_message_id
    LEFT JOIN chat_participant f ON f.chat_room_id = c.chat_room_id AND f.member_id = w.from_member_id
    LEFT JOIN chat_participant t ON t.chat_room_id = c.chat_room_id AND t.member_id = w.to_member_id""", [
    ("운동 요청", "-", "COUNT(*)"),
    ("보낸 회원과 받은 회원이 그 방의 두 참여자가 아님", "0건",
     violations("f.chat_participant_id IS NULL OR t.chat_participant_id IS NULL OR w.from_member_id = w.to_member_id")),
])

LOCATION = """\
SELECT a.si_gun_gu AS `요청자의 거주 구`, '30~50개' AS `시나리오`, COUNT(DISTINCT w.location) AS `장소 종류`, COUNT(*) AS `운동 요청`
FROM workout_request w
JOIN address a ON a.member_id = w.from_member_id
GROUP BY a.si_gun_gu
ORDER BY 3, 1"""


# ═════════════════════════════ T4-07 ~ T4-09 workout_request_snapshot ═════════════════════════════

# 요청마다 스냅샷 상태를 시간 순서로 이어 붙인 것
PATHS = """\
(SELECT workout_request_id, COUNT(*) AS n,
                      GROUP_CONCAT(status ORDER BY snapshot_created_at, workout_request_snapshot_id SEPARATOR ' → ') AS path
               FROM workout_request_snapshot
               GROUP BY workout_request_id)"""

SNAPSHOT_AVERAGE = """\
SELECT '요청 한 건의 평균 스냅샷 수' AS `확인 항목`, '약 2.3행' AS `시나리오`,
       ROUND((SELECT COUNT(*) FROM workout_request_snapshot) / (SELECT COUNT(*) FROM workout_request), 3) AS `실제`"""

SNAPSHOT_ENDS = checks(f"""\
FROM workout_request w
    LEFT JOIN {PATHS} s ON s.workout_request_id = w.workout_request_id""", [
    ("운동 요청", "-", "COUNT(*)"),
    ("스냅샷이 없는 요청 (T4-07)", "0건", violations("s.path IS NULL")),
    ("첫 스냅샷이 PENDING이 아님 (T4-07)", "0건", violations("SUBSTRING_INDEX(s.path, ' → ', 1) <> 'PENDING'")),
    ("마지막 스냅샷이 요청의 현재 상태와 다름 (T4-08)", "0건", violations("SUBSTRING_INDEX(s.path, ' → ', -1) <> w.status")),
])

TRANSITIONS = f"""\
SELECT path AS `상태 변화`,
       IF(path IN ('PENDING', 'PENDING → ACCEPT', 'PENDING → ACCEPT → COMPLETE', 'PENDING → REJECT', 'PENDING → CANCEL', 'PENDING → EXPIRE'),
          '허용', '없어야 함') AS `시나리오`,
       COUNT(*) AS `요청 수`
FROM {PATHS} s
GROUP BY path
ORDER BY 2 DESC, 3 DESC
LIMIT 30"""


# ═════════════════════════════ T4-10 ~ T4-12 chat_notice_message ═════════════════════════════

# (방, 종류)마다 상태 변화 수에서 notice 수를 뺀 값이 0이어야 한다. 첫 스냅샷(PENDING)은 상태 변화가 아니다
NOTICE_PER_TRANSITION = checks("""\
FROM (SELECT SUM(diff) AS diff
          FROM (SELECT c.chat_room_id, CONCAT('WORKOUT_REQUEST_', s.status) AS type, 1 AS diff
                FROM (SELECT workout_request_id, status,
                             ROW_NUMBER() OVER (PARTITION BY workout_request_id
                                                ORDER BY snapshot_created_at, workout_request_snapshot_id) AS no
                      FROM workout_request_snapshot) s
                JOIN workout_request w ON w.workout_request_id = s.workout_request_id
                JOIN chat_message c ON c.chat_message_id = w.chat_message_id
                WHERE s.no > 1
                UNION ALL
                SELECT c.chat_room_id, n.type, -1
                FROM chat_notice_message n
                LEFT JOIN chat_message c ON c.chat_message_id = n.chat_message_id) d
          GROUP BY chat_room_id, type) x""", [
    ("비교한 (방, 종류)", "-", "COUNT(*)"),
    ("상태 변화 수와 notice 수가 다른 (방, 종류)", "0건", violations("diff <> 0")),
])

NOTICE_AVERAGE = """\
SELECT '운동 요청 100건당 notice' AS `확인 항목`, '약 129행' AS `시나리오`,
       ROUND(100 * (SELECT COUNT(*) FROM chat_notice_message) / (SELECT COUNT(*) FROM workout_request), 1) AS `실제`"""

NOTICE_TYPE = value_ratio("chat_notice_message", "type", [
    (status, f"{percent}%", [f"WORKOUT_REQUEST_{status}"]) for status, percent in (
        ("ACCEPT", 35.7), ("COMPLETE", 25.6), ("EXPIRE", 17.1), ("REJECT", 13.2), ("CANCEL", 8.5))], "notice 종류")

NOTICE_HISTORY = checks("""\
FROM chat_notice_message n
    LEFT JOIN chat_message c ON c.chat_message_id = n.chat_message_id
    LEFT JOIN workout_history h ON h.workout_history_id = n.workout_history_id""", [
    ("COMPLETE인데 workout_history_id가 없음", "0건", violations("n.type = 'WORKOUT_REQUEST_COMPLETE' AND n.workout_history_id IS NULL")),
    ("COMPLETE가 아닌데 workout_history_id가 있음", "0건",
     violations("n.type <> 'WORKOUT_REQUEST_COMPLETE' AND n.workout_history_id IS NOT NULL")),
    ("notice의 방이 workout_history의 방과 다름", "0건",
     violations("n.workout_history_id IS NOT NULL AND NOT (h.chat_room_id <=> c.chat_room_id)")),
])


# ═════════════════════════════ T4-13, T4-14 workout_history ═════════════════════════════

# T4-13과 T4-14를 한 번에 센다
HISTORY = checks("""\
FROM workout_history h
    LEFT JOIN workout_request w ON w.workout_request_id = h.workout_request_id
    LEFT JOIN chat_message c ON c.chat_message_id = w.chat_message_id""", [
    ("workout_history", "COMPLETE 요청 수와 같음", "COUNT(*)"),
    ("COMPLETE 요청", "workout_history 수와 같음", "(SELECT COUNT(*) FROM workout_request WHERE status = 'COMPLETE')"),
    ("같은 요청을 가리키는 초과 행 (T4-13)", "0건", "COUNT(*) - COUNT(DISTINCT h.workout_request_id)"),
    ("COMPLETE가 아닌 요청을 가리킴 (T4-13)", "0건", violations("w.status IS NULL OR w.status <> 'COMPLETE'")),
    ("member_one_id가 member_two_id보다 작지 않음 (T4-14)", "0건", violations("h.member_one_id >= h.member_two_id")),
    ("chat_room_id가 요청의 방과 다름 (T4-14)", "0건", violations("NOT (h.chat_room_id <=> c.chat_room_id)")),
])


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T4-01": [("운동 요청과 메시지", [REQUEST_MESSAGE])],
    "T4-02": [("운동 요청 상태", [STATUS])],
    "T4-03": [("상태와 시각", [STATUS_TIME])],
    "T4-04": [("상태와 시각", [STATUS_TIME])],
    "T4-05": [("운동 요청의 두 회원", [REQUEST_MEMBERS])],
    "T4-06": [("구별 장소 종류", [LOCATION])],
    "T4-07": [("평균 스냅샷 수", [SNAPSHOT_AVERAGE]), ("첫 스냅샷과 마지막 스냅샷", [SNAPSHOT_ENDS])],
    "T4-08": [("첫 스냅샷과 마지막 스냅샷", [SNAPSHOT_ENDS])],
    "T4-09": [("상태 변화", [TRANSITIONS])],
    "T4-10": [("상태 변화와 notice", [NOTICE_PER_TRANSITION]), ("요청 100건당 notice", [NOTICE_AVERAGE])],
    "T4-11": [("notice 종류", [NOTICE_TYPE])],
    "T4-12": [("notice와 workout_history", [NOTICE_HISTORY])],
    "T4-13": [("workout_history", [HISTORY])],
    "T4-14": [("workout_history", [HISTORY])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
