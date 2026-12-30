#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§2 파트너 요청 → 파트너 → 채팅방 (scenario-tests.md T2-01 ~ T2-17)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다. 인덱스(tests/index.py) 없이도 실행되지만 회원 쌍 검사가 느리다.

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s2_partner.py
"""
import report
from sql import ACTIVE, NOW, checks, top_share, value_ratio, violations


# ═════════════════════════════ T2-01, T2-02 많이 보내고 많이 받는 회원 ═════════════════════════════

ACTIVE_COUNT = f"(SELECT COUNT(*) FROM member WHERE {ACTIVE})"          # 0건인 회원도 포함

SENDER = top_share("workout_partner_request", "from_member_id", [(10, "약 40%")], ACTIVE_COUNT, "보낸 요청")
RECEIVER = top_share("workout_partner_request", "to_member_id", [(1, "30~35%"), (10, "약 60%")], ACTIVE_COUNT, "받은 요청")


# ═════════════════════════════ T2-03, T2-17 요청 쌍과 무작위 쌍 비교 ═════════════════════════════

# 요청은 활성 회원 200명 중 1명이 보낸 요청 전부(약 15만 쌍), 무작위 쌍은 활성 회원 10명 중 1명을 섞어 만든 약 31만 쌍.
# 두 회원의 정보는 NO_INDEX 힌트로 테이블을 한 번 읽어 맞춘다. 회원을 한 명씩 디스크에서 찾으면 30초를 넘는다
PAIRS = f"""\
WITH sample_member AS (
    SELECT member_id FROM member WHERE {ACTIVE} AND member_id % 10 = 0
), pair AS (
    SELECT '요청' AS kind, q.from_member_id AS a, q.to_member_id AS b
    FROM sample_member s
    JOIN workout_partner_request q ON q.from_member_id = s.member_id
    WHERE s.member_id % 200 = 0
    UNION ALL
    SELECT '무작위', x.member_id, y.member_id
    FROM (SELECT member_id, ROW_NUMBER() OVER (ORDER BY MD5(CONCAT('a', member_id))) AS no FROM sample_member) x
    JOIN (SELECT member_id, ROW_NUMBER() OVER (ORDER BY MD5(CONCAT('b', member_id))) AS no FROM sample_member) y ON y.no = x.no
    WHERE x.member_id <> y.member_id
)"""

DISTANCE = PAIRS + """, measured AS (
    SELECT /*+ NO_INDEX(x) NO_INDEX(y) */ p.kind, ST_Distance_Sphere(POINT(x.lng, x.lat), POINT(y.lng, y.lat)) / 1000 AS km
    FROM pair p
    JOIN address x ON x.member_id = p.a
    JOIN address y ON y.member_id = p.b
), counted AS (
    SELECT CASE WHEN km <= 2 THEN 1 WHEN km <= 5 THEN 2 WHEN km <= 10 THEN 3 ELSE 4 END AS no,
           SUM(kind = '요청') / SUM(SUM(kind = '요청')) OVER () AS req,
           SUM(kind = '무작위') / SUM(SUM(kind = '무작위')) OVER () AS rnd
    FROM measured
    GROUP BY no
)
SELECT ELT(no, '2km 이내', '2~5km', '5~10km', '10km 초과') AS `거리`, ELT(no, '×8', '×4', '×2', '×1') AS `시나리오 가중치`,
       ROUND(100 * req, 2) AS `요청 %`, ROUND(100 * rnd, 2) AS `무작위 %`,
       ROUND(req / rnd, 2) AS `배수 (가까울수록 커야 함)`, ROUND(req / rnd / MAX(IF(no = 4, req / rnd, 0)) OVER (), 2) AS `10km 초과를 1로 볼 때`
FROM counted
ORDER BY no"""


def age_band(alias):
    """기준일의 만 나이대: 0 = 10대 이하, 1 = 20대, 2 = 30대, 3 = 40대, 4 = 50대 이상"""
    birthday = f"{alias}.birthday"
    return "(" + " + ".join(f"({birthday} <= '{year}-11-16')" for year in (2006, 1996, 1986, 1976)) + ")"


# T2-03의 성별과 T2-17의 속성을 한 번에 구한다
ATTRIBUTES = PAIRS + f""", compared AS (
    SELECT /*+ NO_INDEX(x) NO_INDEX(y) */ p.kind, x.gender = y.gender AS same_gender,
           ABS({age_band('x')} - {age_band('y')}) AS age_gap,
           x.workout_goal = y.workout_goal AS same_goal,
           x.workout_style = y.workout_style AS same_style,
           x.workout_experience = y.workout_experience AS same_experience
    FROM pair p
    JOIN member x ON x.member_id = p.a
    JOIN member y ON y.member_id = p.b
)
SELECT kind AS `쌍`, ROUND(100 * AVG(same_gender), 2) AS `같은 성별 %`,
       ROUND(100 * AVG(age_gap = 0), 2) AS `같은 나이대 %`, ROUND(100 * AVG(age_gap = 1), 2) AS `인접 나이대 %`,
       ROUND(100 * AVG(same_goal), 2) AS `같은 목적 %`, ROUND(100 * AVG(same_style), 2) AS `같은 스타일 %`,
       ROUND(100 * AVG(same_experience), 2) AS `같은 경력 %`, COUNT(*) AS `쌍 수`
FROM compared
GROUP BY kind"""


# ═════════════════════════════ T2-04, T2-05 상태 ═════════════════════════════

STATUS = value_ratio("workout_partner_request", "status", [
    ("REJECT", "15%", ["REJECT"]), ("CANCEL", "5%", ["CANCEL"]), ("PENDING", "2%", ["PENDING"]),
    ("ACCEPT + EXPIRE", "78%", ["ACCEPT", "EXPIRE"])], "상태")

STATUS_TIME = checks("FROM (SELECT /*+ NO_INDEX(workout_partner_request) */ status, requested_at FROM workout_partner_request) x", [
    ("24시간이 지났는데 PENDING", "0건", violations(f"status = 'PENDING' AND requested_at < {NOW} - INTERVAL 24 HOUR")),
    ("24시간 이내인데 EXPIRE", "0건", violations(f"status = 'EXPIRE' AND requested_at >= {NOW} - INTERVAL 24 HOUR")),
])


# ═════════════════════════════ T2-06 ~ T2-09 제약 ═════════════════════════════

# T2-06과 T2-07을 한 번에 센다. 쌍이 약 3,000만 개라 확인할 쌍만 남긴다 (모두 임시 테이블에 쌓으면 30초를 크게 넘는다)
REQUESTS_PER_PAIR = checks("""\
FROM (SELECT COUNT(*) AS n, COUNT(CASE WHEN status IN ('PENDING', 'ACCEPT') THEN 1 END) AS open_n
          FROM workout_partner_request
          GROUP BY from_member_id, to_member_id
          HAVING n >= 3 OR open_n > 1) x""", [
    ("PENDING·ACCEPT 요청이 2건 이상인 쌍 (T2-06)", "0건", violations("open_n > 1")),
    ("전체 요청이 3건인 쌍 (T2-07)", "허용", violations("n = 3")),
    ("전체 요청이 4건 이상인 쌍 (T2-07)", "0건", violations("n > 3")),
])

# 회원 번호가 작은 쪽이 보낸 PENDING과 큰 쪽이 보낸 PENDING을 한 번씩 읽어 맞춘다
MUTUAL_PENDING = """\
SELECT /*+ NO_INDEX(a) NO_INDEX(b) */ '서로에게 동시에 PENDING인 쌍' AS `확인 항목`, '0건' AS `시나리오`, COUNT(*) AS `실제`
FROM workout_partner_request a
JOIN workout_partner_request b ON b.from_member_id = a.to_member_id AND b.to_member_id = a.from_member_id
WHERE a.status = 'PENDING' AND b.status = 'PENDING' AND a.from_member_id < a.to_member_id AND b.from_member_id > b.to_member_id"""

CONTENT = value_ratio("workout_partner_request", "content", [
    (value, f"{percent}%", [value]) for value, percent in (
        ("TOGETHER", 25), ("LIGHT", 25), ("BURN", 15), ("ONE_MORE_SET", 15), ("CHALLENGE", 10), ("SWEAT", 10))], "요청 메시지")


# ═════════════════════════════ T2-10 ~ T2-16 파트너와 채팅방 ═════════════════════════════

PARTNER_CAP = checks("""\
FROM (SELECT COUNT(*) AS n
          FROM (SELECT member_one_id AS member_id FROM workout_partner
                UNION ALL SELECT member_two_id FROM workout_partner) p
          GROUP BY member_id) x""", [
    ("파트너가 있는 회원", "-", "COUNT(*)"),
    ("가장 많은 파트너 수", "50명 이하", "MAX(n)"),
    ("파트너가 50명을 넘는 회원", "0명", violations("n > 50")),
])

PARTNER_ROWS = """\
SELECT 'workout_partner 건수' AS `확인 항목`, 'ACCEPT 요청 건수와 같음' AS `시나리오`, COUNT(*) AS `실제` FROM workout_partner
UNION ALL SELECT 'ACCEPT 요청 건수', 'workout_partner 건수와 같음', COUNT(*) FROM workout_partner_request WHERE status = 'ACCEPT'
UNION ALL SELECT 'member_one_id가 member_two_id보다 작지 않음', '0건', COUNT(*) FROM workout_partner WHERE member_one_id >= member_two_id"""

PARTNER_DUPLICATE = checks("FROM workout_partner", [
    ("여러 번 나오는 회원 쌍의 초과 행", "0건", "COUNT(*) - COUNT(DISTINCT member_one_id, member_two_id)")])

ROOM_ROWS = """\
SELECT '채팅방 수' AS `확인 항목`, 'workout_partner 건수와 같음' AS `시나리오`, COUNT(*) AS `실제` FROM chat_room
UNION ALL SELECT 'workout_partner 건수', '채팅방 수와 같음', COUNT(*) FROM workout_partner
UNION ALL SELECT 'PRIVATE이 아닌 방', '0건', COUNT(*) FROM chat_room WHERE type <> 'PRIVATE'"""

ROOM_PAIR = """\
(SELECT chat_room_id, COUNT(*) AS n, MIN(member_id) AS one, MAX(member_id) AS two
          FROM chat_participant
          GROUP BY chat_room_id) p"""

ROOM_PARTICIPANTS = checks(f"FROM {ROOM_PAIR}", [
    ("참여자가 있는 방", "전체 채팅방 수와 같음", "COUNT(*)"),
    ("전체 채팅방 수", "-", "(SELECT COUNT(*) FROM chat_room)"),
    ("참여자가 서로 다른 2명이 아닌 방", "0건", violations("n <> 2 OR one = two")),
])

ROOM_PARTNER = checks(f"""\
FROM {ROOM_PAIR}
    LEFT JOIN (SELECT /*+ NO_MERGE() */ workout_partner_id, member_one_id, member_two_id FROM workout_partner) w
           ON w.member_one_id = p.one AND w.member_two_id = p.two""", [
    ("비교한 방", "-", "COUNT(*)"),
    ("참여자 쌍이 workout_partner에 없는 방", "0건", violations("w.workout_partner_id IS NULL")),
])

ROOM_DUPLICATE = checks(f"""\
FROM (SELECT SQL_BIG_RESULT COUNT(*) AS rooms
          FROM {ROOM_PAIR}
          GROUP BY one, two
          HAVING rooms > 1) x""", [("방이 2개 이상인 회원 쌍", "0건", "COUNT(*)")])

ROOMS_PER_MEMBER = f"""\
SELECT '활성 회원 한 명의 평균 채팅방 수' AS `확인 항목`, '약 7개' AS `시나리오`,
       ROUND((SELECT COUNT(*) FROM chat_participant) / (SELECT COUNT(*) FROM member WHERE {ACTIVE}), 2) AS `실제`"""


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T2-01": [("많이 보낸 회원의 비중 (활성 회원 기준)", [SENDER])],
    "T2-02": [("많이 받은 회원의 비중 (활성 회원 기준)", [RECEIVER])],
    "T2-03": [("거리별 비중 (표본: 요청 약 15만 쌍, 무작위 약 31만 쌍)", [DISTANCE]), ("성별 비중 (요청이 무작위보다 높아야 함)", [ATTRIBUTES])],
    "T2-04": [("요청 상태 (PENDING이 2%보다 높은 것은 감안하기로 한 차이, 사용자 결정 2026-12-23)", [STATUS])],
    "T2-05": [("PENDING·EXPIRE의 요청 시각", [STATUS_TIME])],
    "T2-06": [("같은 (보낸, 받은) 쌍의 요청 수", [REQUESTS_PER_PAIR])],
    "T2-07": [("같은 (보낸, 받은) 쌍의 요청 수", [REQUESTS_PER_PAIR])],
    "T2-08": [("양방향 PENDING", [MUTUAL_PENDING])],
    "T2-09": [("요청 메시지", [CONTENT])],
    "T2-10": [("회원 한 명의 파트너 수", [PARTNER_CAP])],
    "T2-12": [("파트너와 수락한 요청", [PARTNER_ROWS])],
    "T2-13": [("파트너 쌍 중복", [PARTNER_DUPLICATE])],
    "T2-14": [("채팅방 수와 종류", [ROOM_ROWS])],
    "T2-15": [("채팅방 한 개의 참여자 수", [ROOM_PARTICIPANTS]), ("참여자 쌍", [ROOM_PARTNER, ROOM_DUPLICATE])],
    "T2-16": [("평균 채팅방 수", [ROOMS_PER_MEMBER])],
    "T2-17": [("속성이 같은 쌍의 비중 (요청이 무작위보다 높아야 함)", [ATTRIBUTES])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
