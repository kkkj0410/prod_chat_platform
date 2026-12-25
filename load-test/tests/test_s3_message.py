#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§3 chat_message, message_read_status (scenario-tests.md T3-01 ~ T3-15)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다.
chat_message를 전부 읽는 쿼리에는 NO_INDEX 힌트를 둔다. 인덱스 순서로 읽으면 메시지를 한 건씩 디스크에서 찾아 매우 느리다

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s3_message.py
"""
import report
from sql import NOW, checks, ratio, value_ratio, violations

SENT = "('TEXT', 'WORKOUT_REQUEST')"          # 사람이 보낸 메시지 (읽음 상태가 생기는 종류)

# 방마다 TEXT 건수와 마지막 메시지 시각 (메시지가 있는 방만)
ROOM_MESSAGES = """\
(SELECT /*+ NO_INDEX(chat_message) */ chat_room_id,
                      COUNT(CASE WHEN type = 'TEXT' THEN 1 END) AS texts, MAX(sent_at) AS last_at
               FROM chat_message
               GROUP BY chat_room_id)"""

# 방마다 운동 요청 수
ROOM_WORKOUT_REQUESTS = """\
(SELECT c.chat_room_id, COUNT(*) AS n
               FROM workout_request q
               JOIN chat_message c ON c.chat_message_id = q.chat_message_id
               GROUP BY c.chat_room_id)"""


# ═════════════════════════════ T3-01 ~ T3-04, T3-15 방 등급 ═════════════════════════════

ROOM_GRADE = ratio(f"""\
FROM (SELECT COALESCE(m.texts, 0) AS texts
          FROM chat_room r
          LEFT JOIN {ROOM_MESSAGES} m ON m.chat_room_id = r.chat_room_id) x""", [
    ("휴면 (TEXT 0~2건)", "30%", "texts <= 2"),
    ("저활성 (3~10건)", "35%", "texts BETWEEN 3 AND 10"),
    ("중활성 (11~40건)", "25%", "texts BETWEEN 11 AND 40"),
    ("고활성 (41~200건)", "9%", "texts BETWEEN 41 AND 200"),
    ("초고활성 (201~2000건)", "1%", "texts BETWEEN 201 AND 2000"),
    ("2000건 초과", "없어야 함", "texts > 2000"),
], first_column="방 등급")

GRADE_WORKOUT_REQUESTS = f"""\
SELECT ELT(grade, '휴면', '저활성', '중활성', '고활성', '초고활성') AS `방 등급`,
       CONCAT(ELT(grade, 0, 0, 1, 3, 10), '~', ELT(grade, 0, 1, 3, 10, 30), '건') AS `시나리오 (방당 운동 요청)`,
       COUNT(*) AS `방 수`, MIN(n) AS `가장 적은 방`, MAX(n) AS `가장 많은 방`,
       {violations('n < ELT(grade, 0, 0, 1, 3, 10) + 0 OR n > ELT(grade, 0, 1, 3, 10, 30) + 0')} AS `범위를 벗어난 방 (0이어야 함)`
FROM (SELECT CASE WHEN COALESCE(m.texts, 0) <= 2 THEN 1 WHEN m.texts <= 10 THEN 2 WHEN m.texts <= 40 THEN 3
                  WHEN m.texts <= 200 THEN 4 ELSE 5 END AS grade,
             COALESCE(w.n, 0) AS n
      FROM chat_room r
      LEFT JOIN {ROOM_MESSAGES} m ON m.chat_room_id = r.chat_room_id
      LEFT JOIN {ROOM_WORKOUT_REQUESTS} w ON w.chat_room_id = r.chat_room_id) x
GROUP BY grade
ORDER BY grade"""

YOUNG_ROOM = checks(f"""\
FROM chat_room r
    LEFT JOIN {ROOM_WORKOUT_REQUESTS} w ON w.chat_room_id = r.chat_room_id
    WHERE r.created_at > {NOW} - INTERVAL 7 DAY""", [
    ("만든 지 7일이 안 된 방", "-", "COUNT(*)"),
    ("운동 요청이 3건을 넘는 방", "0건", violations("w.n > 3")),
    ("가장 많은 운동 요청 수", "3건 이하", "COALESCE(MAX(w.n), 0)"),
])

SPEAKER = """\
WITH room AS (
    SELECT SUM(n) AS total, MAX(n) AS more
    FROM (SELECT /*+ NO_INDEX(chat_message) */ chat_room_id, COUNT(*) AS n
          FROM chat_message
          WHERE type = 'TEXT'
          GROUP BY chat_room_id, member_id) x
    GROUP BY chat_room_id
)
SELECT '방에서 많이 보낸 쪽' AS `발화자`, '60%' AS `시나리오`, ROUND(100.0 * SUM(more) / SUM(total), 2) AS `실제 %` FROM room
UNION ALL SELECT '적게 보낸 쪽', '40%', ROUND(100.0 * (SUM(total) - SUM(more)) / SUM(total), 2) FROM room"""

QUIET_ROOM_TIME = ratio(f"""\
FROM chat_message c
    JOIN {ROOM_MESSAGES} m ON m.chat_room_id = c.chat_room_id AND m.texts <= 10
    JOIN chat_room r ON r.chat_room_id = c.chat_room_id""", [
    ("방 생성 후 7일 이내", "대부분", "c.sent_at <= r.created_at + INTERVAL 7 DAY"),
    ("7일 이후", "-", "c.sent_at > r.created_at + INTERVAL 7 DAY")], first_column="메시지 시각")

BUSY_ROOM_LAST = ratio(f"FROM {ROOM_MESSAGES} m WHERE texts > 10", [
    ("최근 7일", "몰려 있음", f"last_at >= {NOW} - INTERVAL 7 DAY"),
    ("7일 이전", "-", f"last_at < {NOW} - INTERVAL 7 DAY")], first_column="마지막 메시지")


# ═════════════════════════════ T3-05 ~ T3-10 메시지 ═════════════════════════════

MESSAGE_TYPE = value_ratio("chat_message", "type", [
    ("TEXT", "89%", ["TEXT"]), ("WORKOUT_REQUEST", "5%", ["WORKOUT_REQUEST"]), ("NOTICE", "6%", ["NOTICE"])], "종류")

TEXT_LENGTH = ratio("FROM (SELECT COALESCE(CHAR_LENGTH(content), 0) AS n FROM chat_message WHERE type = 'TEXT') x", [
    ("1~10자", "40%", "n BETWEEN 1 AND 10"), ("11~40자", "40%", "n BETWEEN 11 AND 40"),
    ("41~200자", "17%", "n BETWEEN 41 AND 200"), ("201~1000자", "3%", "n BETWEEN 201 AND 1000"),
    ("0자·NULL·1000자 초과", "없어야 함", "n = 0 OR n > 1000")], first_column="길이")

# T3-07과 T3-08을 한 번에 센다
MESSAGE_COLUMNS = checks("FROM chat_message", [
    ("전체 메시지", "-", "COUNT(*)"),
    ("sent_at이 created_at과 다름 (T3-07)", "0건", violations("sent_at <> created_at")),
    ("NOTICE인데 member_id가 있음 (T3-08)", "0건", violations("type = 'NOTICE' AND member_id IS NOT NULL")),
    ("NOTICE가 아닌데 member_id가 없음 (T3-08)", "0건", violations("type <> 'NOTICE' AND member_id IS NULL")),
])

WORKOUT_REQUEST_SENDER = checks("""\
FROM chat_message c
    LEFT JOIN chat_participant p ON p.chat_room_id = c.chat_room_id AND p.member_id = c.member_id
    WHERE c.type = 'WORKOUT_REQUEST'""", [
    ("WORKOUT_REQUEST 메시지", "-", "COUNT(*)"),
    ("보낸 회원이 방 참여자가 아님", "0건", violations("p.chat_participant_id IS NULL")),
])

LAST_MESSAGE = checks(f"""\
FROM chat_room r
    LEFT JOIN {ROOM_MESSAGES} m ON m.chat_room_id = r.chat_room_id""", [
    ("전체 방", "-", "COUNT(*)"),
    ("메시지가 있는 방", "-", "COUNT(m.chat_room_id)"),
    ("last_message_at이 최신 메시지 시각과 다름 (메시지 없으면 NULL)", "0건", violations("NOT (r.last_message_at <=> m.last_at)")),
])


# ═════════════════════════════ T3-11 ~ T3-14 읽음 상태 ═════════════════════════════

READ_ROWS = checks("""\
FROM message_read_status s
    LEFT JOIN chat_message c ON c.chat_message_id = s.chat_message_id
    LEFT JOIN chat_participant p ON p.chat_room_id = c.chat_room_id AND p.member_id = s.member_id""", [
    ("전체 읽음 상태", "-", "COUNT(*)"),
    ("TEXT·WORKOUT_REQUEST가 아닌 메시지의 읽음 상태", "0건", violations(f"c.type IS NULL OR c.type NOT IN {SENT}")),
    ("받은 회원이 보낸 회원과 같음", "0건", violations("s.member_id = c.member_id")),
    ("받은 회원이 방 참여자가 아님", "0건", violations("p.chat_participant_id IS NULL")),
    ("chat_room_id가 메시지의 방과 다름", "0건", violations("s.chat_room_id <> c.chat_room_id")),
])

READ_PER_MESSAGE = checks(f"""\
FROM chat_message c
    LEFT JOIN (SELECT chat_message_id, COUNT(*) AS n FROM message_read_status GROUP BY chat_message_id) s
           ON s.chat_message_id = c.chat_message_id
    WHERE c.type IN {SENT}""", [
    ("TEXT·WORKOUT_REQUEST 메시지", "-", "COUNT(*)"),
    ("읽음 상태가 정확히 1행이 아닌 메시지", "0건", violations("NOT (s.n <=> 1)")),
])

# (방, 받은 회원) 쌍마다 안 읽은 메시지 수
UNREAD = """\
(SELECT /*+ NO_INDEX(message_read_status) */ chat_room_id, member_id, COUNT(*) AS unread
          FROM message_read_status
          WHERE is_read = 0
          GROUP BY chat_room_id, member_id)"""

UNREAD_PAIR = f"""\
WITH counted AS (
    SELECT (SELECT COUNT(*) FROM chat_participant) AS total,
           (SELECT COUNT(*) FROM {UNREAD} u) AS unread
)
SELECT '안 읽음이 있는 쌍' AS `(방, 회원) 쌍`, '15%' AS `시나리오`, ROUND(100.0 * unread / total, 2) AS `실제 %`, unread AS `건수` FROM counted
UNION ALL SELECT '모두 읽은 쌍', '85%', ROUND(100.0 * (total - unread) / total, 2), total - unread FROM counted"""

# 순서는 (sent_at, chat_message_id). 두 값을 한 숫자로 합쳐 비교한다
UNREAD_LATEST = checks(f"""\
FROM (SELECT /*+ NO_INDEX(s) */
                 MIN(CASE WHEN s.is_read = 0 THEN TIMESTAMPDIFF(SECOND, '2026-01-01', c.sent_at) * 10000000000 + c.chat_message_id END) AS first_unread,
                 MAX(CASE WHEN s.is_read = 1 THEN TIMESTAMPDIFF(SECOND, '2026-01-01', c.sent_at) * 10000000000 + c.chat_message_id END) AS last_read
          FROM message_read_status s
          JOIN chat_message c ON c.chat_message_id = s.chat_message_id
          GROUP BY s.chat_room_id, s.member_id) x""", [
    ("안 읽음이 있는 쌍", "-", "COUNT(first_unread)"),
    ("안 읽음보다 뒤에 읽은 메시지가 있는 쌍", "0건", violations("last_read > first_unread")),
])

UNREAD_COUNT = ratio(f"FROM {UNREAD} u", [
    ("1~3개", "60%", "unread <= 3"), ("4~20개", "30%", "unread BETWEEN 4 AND 20"), ("21개 이상", "10%", "unread >= 21"),
], first_column="안 읽은 수")

UNREAD_LIMIT = checks(f"""\
FROM {UNREAD} u
    LEFT JOIN (SELECT /*+ NO_INDEX(chat_message) */ chat_room_id, COUNT(*) AS n
               FROM chat_message WHERE type IN {SENT}
               GROUP BY chat_room_id) t ON t.chat_room_id = u.chat_room_id
    LEFT JOIN (SELECT /*+ NO_INDEX(chat_message) */ chat_room_id, member_id, COUNT(*) AS n
               FROM chat_message WHERE type IN {SENT}
               GROUP BY chat_room_id, member_id) mine ON mine.chat_room_id = u.chat_room_id AND mine.member_id = u.member_id""", [
    ("안 읽음이 있는 쌍", "-", "COUNT(*)"),
    ("안 읽은 수가 상대가 보낸 메시지 수보다 많은 쌍", "0건", violations("u.unread > COALESCE(t.n, 0) - COALESCE(mine.n, 0)")),
])


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T3-01": [("방 등급", [ROOM_GRADE])],
    "T3-02": [("방 등급별 운동 요청 수", [GRADE_WORKOUT_REQUESTS])],
    "T3-03": [("만든 지 7일이 안 된 방의 운동 요청 수", [YOUNG_ROOM])],
    "T3-04": [("TEXT 발화자 비중", [SPEAKER])],
    "T3-05": [("메시지 종류", [MESSAGE_TYPE])],
    "T3-06": [("TEXT 길이", [TEXT_LENGTH])],
    "T3-07": [("메시지 컬럼", [MESSAGE_COLUMNS])],
    "T3-08": [("메시지 컬럼", [MESSAGE_COLUMNS])],
    "T3-09": [("운동 요청 메시지를 보낸 회원", [WORKOUT_REQUEST_SENDER])],
    "T3-10": [("방의 마지막 메시지 시각", [LAST_MESSAGE])],
    "T3-11": [("읽음 상태 행", [READ_ROWS, READ_PER_MESSAGE])],
    "T3-12": [("안 읽음이 있는 (방, 회원) 쌍", [UNREAD_PAIR])],
    "T3-13": [("안 읽음의 위치", [UNREAD_LATEST])],
    "T3-14": [("안 읽은 메시지 수 (안 읽음이 있는 쌍)", [UNREAD_COUNT]), ("상대가 보낸 메시지 수와 비교", [UNREAD_LIMIT])],
    "T3-15": [("휴면·저활성 방의 메시지 시각", [QUIET_ROOM_TIME]), ("중활성 이상 방의 마지막 메시지", [BUSY_ROOM_LAST])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
