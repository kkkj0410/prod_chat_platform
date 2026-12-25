#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§6 notification (scenario-tests.md T6-01 ~ T6-07)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다.

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s6_notification.py
"""
import report
from sql import NOW, checks, rank_correlation, ratio, value_ratio, violations

TYPES = [("WORKOUT_PARTNER_REQUEST", 26.7), ("WORKOUT_PARTNER_ACCEPT", 18.7), ("WORKOUT_PARTNER_REJECT", 4.0),
         ("WORKOUT_REQUEST", 12.8), ("WORKOUT_REQUEST_ACCEPT", 11.7), ("WORKOUT_REQUEST_REJECT", 12.8),
         ("WORKOUT_COMPLETE", 8.5), ("REVIEW_RECEIVE", 1.3), ("REVIEW_REQUEST", 3.5)]


# ═════════════════════════════ T6-01, T6-02 종류 ═════════════════════════════

TYPE = value_ratio("notification", "type", [(name, f"{percent}%", [name]) for name, percent in TYPES], "알림 종류")


# ═════════════════════════════ T6-03, T6-05 이벤트와 알림 대조 ═════════════════════════════

# (받는 회원, 발생 회원, 시각)을 숫자로 바꿔 모두 더한 값. 행 수와 이 값이 모두 같으면 두 집합의 내용이 같다고 본다.
# 수천만 행을 정렬하지 않고 한 번 읽어 비교하기 위한 방법이라, 다를 때 어느 행이 다른지는 알 수 없다
def row_content(member, actor, at):
    return f"CRC32(CONCAT_WS(',', {member}, {actor}, {at}))"


def content(member, actor, at):
    return f"SUM({row_content(member, actor, at)})"


def compare(events, expected):
    """events: [(알림 종류, 시나리오)], expected: 종류별 (type, n, content)를 구하는 SELECT. 같은 종류가 여러 번 나오면 더한다"""
    names = ", ".join(f"'{name}'" for name, _ in events)
    scenario = " ".join(f"WHEN '{name}' THEN '{text}'" for name, text in events)
    return f"""\
WITH expected AS (
    {expected}
), wanted AS (
    SELECT type, SUM(n) AS n, SUM(content) AS content FROM expected GROUP BY type
), actual AS (
    SELECT type, COUNT(*) AS n, {content('member_id', 'from_member_id', 'sent_at')} AS content
    FROM notification
    WHERE type IN ({names})
    GROUP BY type
)
SELECT w.type AS `알림 종류`, CASE w.type {scenario} END AS `시나리오`,
       CAST(w.n AS SIGNED) AS `이벤트로 계산한 행 수`, COALESCE(a.n, 0) AS `실제 행 수`,
       IF(w.n = COALESCE(a.n, 0) AND w.content <=> a.content, '예', '아니오') AS `받는 회원·발생 회원·시각이 모두 같은가`
FROM wanted w
LEFT JOIN actual a ON a.type = w.type"""


def rows(name, source, member, actor, at):
    return f"SELECT '{name}' AS type, COUNT(*) AS n, {content(member, actor, at)} AS content {source}"


# 파트너 요청은 3,000만 건이 넘어 종류마다 따로 읽지 않고 한 번에 센다
PARTNER_EVENTS = compare([
    ("WORKOUT_PARTNER_REQUEST", "요청마다 1건 (받은 회원)"),
    ("WORKOUT_PARTNER_ACCEPT", "수락마다 2건 (양쪽)"),
    ("WORKOUT_PARTNER_REJECT", "거절마다 1건 (신청자)"),
], f"""\
SELECT t.type, CASE t.type WHEN 'WORKOUT_PARTNER_REQUEST' THEN q.requests WHEN 'WORKOUT_PARTNER_ACCEPT' THEN 2 * q.accepts ELSE q.rejects END AS n,
           CASE t.type WHEN 'WORKOUT_PARTNER_REQUEST' THEN q.request_content WHEN 'WORKOUT_PARTNER_ACCEPT' THEN q.accept_content ELSE q.reject_content END AS content
    FROM (SELECT /*+ NO_INDEX(workout_partner_request) */ COUNT(*) AS requests,
                 COUNT(CASE WHEN status = 'ACCEPT' THEN 1 END) AS accepts, COUNT(CASE WHEN status = 'REJECT' THEN 1 END) AS rejects,
                 {content('to_member_id', 'from_member_id', 'requested_at')} AS request_content,
                 SUM(CASE WHEN status = 'ACCEPT' THEN {row_content('to_member_id', 'from_member_id', 'responded_at')}
                                                    + {row_content('from_member_id', 'to_member_id', 'responded_at')} END) AS accept_content,
                 SUM(CASE WHEN status = 'REJECT' THEN {row_content('from_member_id', 'to_member_id', 'responded_at')} END) AS reject_content
          FROM workout_partner_request) q
    CROSS JOIN (VALUES ROW('WORKOUT_PARTNER_REQUEST'), ROW('WORKOUT_PARTNER_ACCEPT'), ROW('WORKOUT_PARTNER_REJECT')) AS t (type)""")

SNAPSHOT = "FROM workout_request_snapshot s JOIN workout_request w ON w.workout_request_id = s.workout_request_id WHERE s.status"
TO_SENDER = ("w.from_member_id", "w.to_member_id", "s.snapshot_created_at")
TO_RECEIVER = ("w.to_member_id", "w.from_member_id", "s.snapshot_created_at")
CLOSED = f"{SNAPSHOT} IN ('REJECT', 'CANCEL', 'EXPIRE')"

WORKOUT_EVENTS = compare([
    ("WORKOUT_REQUEST", "운동 요청마다 1건 (받은 회원)"),
    ("WORKOUT_REQUEST_ACCEPT", "수락마다 2건 (양쪽)"),
    ("WORKOUT_REQUEST_REJECT", "거절·취소·만료마다 2건 (양쪽)"),
    ("WORKOUT_COMPLETE", "완료마다 2건 (양쪽)"),
    ("REVIEW_RECEIVE", "리뷰마다 1건 (받은 회원)"),
], "\n    UNION ALL ".join([
    rows("WORKOUT_REQUEST", "FROM workout_request", "to_member_id", "from_member_id", "requested_at"),
    rows("WORKOUT_REQUEST_ACCEPT", f"{SNAPSHOT} = 'ACCEPT'", *TO_RECEIVER),
    rows("WORKOUT_REQUEST_ACCEPT", f"{SNAPSHOT} = 'ACCEPT'", *TO_SENDER),
    rows("WORKOUT_REQUEST_REJECT", CLOSED, *TO_RECEIVER),
    rows("WORKOUT_REQUEST_REJECT", CLOSED, *TO_SENDER),
    rows("WORKOUT_COMPLETE", "FROM workout_history", "member_one_id", "member_two_id", "completed_at"),
    rows("WORKOUT_COMPLETE", "FROM workout_history", "member_two_id", "member_one_id", "completed_at"),
    rows("REVIEW_RECEIVE", "FROM review", "to_member_id", "from_member_id", "posted_at"),
]))

# REVIEW_REQUEST는 두 회원 중 누가 받는지 미리 정해지지 않아 알림 로그와 (회원 쌍, 시각)으로 맞춘다
REVIEW_REQUEST = checks("""\
FROM notification n
    LEFT JOIN (SELECT h.member_one_id, h.member_two_id, l.sent_at, v.from_member_id AS writer
               FROM review_reminder_log l
               JOIN workout_history h ON h.workout_history_id = l.workout_history_id
               LEFT JOIN review v ON v.workout_history_id = l.workout_history_id) e
           ON e.member_one_id = LEAST(n.member_id, n.from_member_id)
          AND e.member_two_id = GREATEST(n.member_id, n.from_member_id) AND e.sent_at = n.sent_at
    WHERE n.type = 'REVIEW_REQUEST'""", [
    ("REVIEW_REQUEST 알림", "알림 로그 수와 같음", "COUNT(*)"),
    ("알림 로그(review_reminder_log)", "-", "(SELECT COUNT(*) FROM review_reminder_log)"),
    ("같은 회원 쌍·시각의 알림 로그가 없음", "0건", violations("e.sent_at IS NULL")),
    ("리뷰를 쓴 회원에게 보냄", "0건", violations("n.member_id = e.writer")),
])

SELF = checks("FROM notification", [
    ("받는 회원과 발생 회원이 같은 알림", "0건", violations("member_id = from_member_id"))])


# ═════════════════════════════ T6-04 파트너 취소·만료 ═════════════════════════════

NO_CANCEL_EXPIRE = checks("""\
FROM notification n
    WHERE n.type IN ('WORKOUT_PARTNER_ACCEPT', 'WORKOUT_PARTNER_REJECT')""", [
    ("파트너 수락·거절 알림", "-", "COUNT(*)"),
    ("같은 결과의 요청이 없는 쌍의 알림 (취소·만료에 보낸 알림으로 의심)", "0건", violations("""\
NOT EXISTS (SELECT 1 FROM workout_partner_request q
                                  WHERE q.from_member_id = n.member_id AND q.to_member_id = n.from_member_id
                                    AND q.status = SUBSTRING(n.type, 17))
                 AND NOT EXISTS (SELECT 1 FROM workout_partner_request q
                                 WHERE n.type = 'WORKOUT_PARTNER_ACCEPT'
                                   AND q.from_member_id = n.from_member_id AND q.to_member_id = n.member_id AND q.status = 'ACCEPT')""")),
])


# ═════════════════════════════ T6-06, T6-07 읽음과 편중 ═════════════════════════════

READ_RATE = f"""\
SELECT ELT(no, '24시간 이내', '1~7일', '7일 지남') AS `보낸 지`, ELT(no, '40%', '75%', '95%') AS `시나리오 읽음률`,
       ROUND(100.0 * COUNT(CASE WHEN is_read = 1 THEN 1 END) / COUNT(*), 2) AS `실제 %`, COUNT(*) AS `알림 수`
FROM (SELECT is_read, CASE WHEN sent_at >= {NOW} - INTERVAL 24 HOUR THEN 1 WHEN sent_at >= {NOW} - INTERVAL 7 DAY THEN 2 ELSE 3 END AS no
      FROM notification) x
GROUP BY no
ORDER BY no"""

DELETED = ratio("FROM notification", [("삭제됨", "0%", "deleted_at IS NOT NULL"), ("삭제 안 됨", "100%", "deleted_at IS NULL")])

POPULARITY = rank_correlation("받은 알림 수와 받은 파트너 요청 수", """\
SELECT to_member_id, 0, 0, COUNT(*) FROM workout_partner_request GROUP BY to_member_id
                UNION ALL
                SELECT member_id, 0, COUNT(*), 0 FROM notification GROUP BY member_id""")


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T6-01": [("알림 종류", [TYPE])],
    "T6-02": [("알림 종류", [TYPE])],
    "T6-03": [("이벤트와 알림 대조", [PARTNER_EVENTS, WORKOUT_EVENTS]), ("리뷰 요청 알림", [REVIEW_REQUEST]), ("자기 자신에게 온 알림", [SELF])],
    "T6-04": [("파트너 수락·거절 알림", [NO_CANCEL_EXPIRE])],
    "T6-05": [("이벤트와 알림 대조", [PARTNER_EVENTS, WORKOUT_EVENTS]), ("리뷰 요청 알림", [REVIEW_REQUEST])],
    "T6-06": [("읽음률", [READ_RATE]), ("삭제", [DELETED])],
    "T6-07": [("받은 알림 수와 받은 요청 수 (활성 회원)", [POPULARITY])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
