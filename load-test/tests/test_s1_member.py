#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§1 member 군 (scenario-tests.md T1-01 ~ T1-27)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다.
회원 상태: 활성 = 가입 시각 있고 탈퇴 안 함 / 미완료 = 가입 시각 없음 / 탈퇴 = deleted_at 있음. 가입 완료 = 활성 + 탈퇴

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s1_member.py
"""
import math

import report
from sql import checks, ratio, violations

SIGNED_UP = "(signup_at IS NOT NULL OR deleted_at IS NOT NULL)"
INCOMPLETE = "(signup_at IS NULL AND deleted_at IS NULL)"
FROM_SIGNED_UP = f"FROM member WHERE {SIGNED_UP}"


# ═════════════════════════════ T1-01 ~ T1-04 규모 ═════════════════════════════

MEMBER_STATUS = ratio("FROM member", [
    ("활성", "62.5%", "signup_at IS NOT NULL AND deleted_at IS NULL"),
    ("미완료", "19.2%", INCOMPLETE),
    ("탈퇴", "18.3%", "deleted_at IS NOT NULL"),
], first_column="상태")

INCOMPLETE_ATTRIBUTES = checks(f"FROM member WHERE {INCOMPLETE}", [("미완료 회원", "-", "COUNT(*)")] + [
    (f"{column}에 값이 있음", "0건", f"COUNT({column})")
    for column in ("gender", "birthday", "height", "weight", "workout_goal", "workout_style", "workout_experience", "nickname")])

INCOMPLETE_ADDRESS = checks("""\
FROM address a
    LEFT JOIN member m ON m.member_id = a.member_id""", [
    ("전체 주소", "-", "COUNT(*)"),
    ("미완료 회원의 주소", "0건", violations("m.signup_at IS NULL AND m.deleted_at IS NULL")),
])


def not_active(table, column):
    """활성이 아닌 회원(약 188만 명)만 메모리에 올리고 활동 기록과 맞춰 본다. 반대로 기록마다 회원을 찾으면 30초를 넘는다"""
    return f"""\
SELECT STRAIGHT_JOIN
       '{table}.{column}' AS `컬럼`, '0건' AS `시나리오`,
       COUNT(*) AS `활성이 아닌 회원의 행`, COUNT(DISTINCT m.member_id) AS `그 회원 수`
FROM member m
JOIN {table} x ON x.{column} = m.member_id
WHERE m.signup_at IS NULL OR m.deleted_at IS NOT NULL"""


ACTIVITY_MEMBERS = [not_active(table, column) for table, column in (
    ("workout_partner_request", "from_member_id"), ("workout_partner_request", "to_member_id"),
    ("workout_request", "from_member_id"), ("workout_request", "to_member_id"),
    ("chat_participant", "member_id"), ("chat_message", "member_id"))]     # NOTICE 메시지는 member_id가 NULL (T3-08)


# ═════════════════════════════ T1-05 ~ T1-13 가입 완료 회원 속성 ═════════════════════════════

GENDER = ratio(FROM_SIGNED_UP, [
    ("MALE", "80%", "gender = 'MALE'"),
    ("FEMALE", "20%", "gender = 'FEMALE'"),
    ("그 외", "없어야 함", "gender IS NULL OR gender NOT IN ('MALE', 'FEMALE')"),
], first_column="성별")

# 생일로 비교: 만 20세 미만 = 2006-11-16 이후에 태어남 (기준일 2026-11-16)
AGE_GROUP = ratio(f"{FROM_SIGNED_UP} AND birthday IS NOT NULL", [
    ("10대", "6.5%", "birthday > '2006-11-16'"),
    ("20대", "50.4%", "birthday > '1996-11-16' AND birthday <= '2006-11-16'"),
    ("30대", "35.6%", "birthday > '1986-11-16' AND birthday <= '1996-11-16'"),
    ("40대", "6.7%", "birthday > '1976-11-16' AND birthday <= '1986-11-16'"),
    ("50대+", "0.8%", "birthday <= '1976-11-16'"),
], first_column="나이대")

PROVIDER = ratio(FROM_SIGNED_UP, [
    ("KAKAO", "72.5%", "provider = 'KAKAO'"),
    ("GOOGLE", "14.6%", "provider = 'GOOGLE'"),
    ("APPLE", "12.9%", "provider = 'APPLE'"),
    ("그 외", "없어야 함", "provider IS NULL OR provider NOT IN ('KAKAO', 'GOOGLE', 'APPLE')"),
], first_column="플랫폼")

HEIGHT_WEIGHT = f"""\
SELECT gender AS `성별`, COUNT(*) AS `회원 수`, ROUND(AVG(height), 1) AS `평균 키`, ROUND(AVG(weight), 1) AS `평균 몸무게`,
       ROUND((AVG(height * weight) - AVG(height) * AVG(weight)) / (STDDEV_POP(height) * STDDEV_POP(weight)), 3) AS `키-몸무게 상관 (0보다 커야 함)`
{FROM_SIGNED_UP}
GROUP BY gender
ORDER BY gender DESC"""

APPLE_PLATFORM = checks(f"""\
FROM fcm_token f
    JOIN member m ON m.member_id = f.member_id
    WHERE m.provider = 'APPLE' AND (m.signup_at IS NOT NULL OR m.deleted_at IS NOT NULL)""", [
    ("APPLE 회원의 fcm_token", "-", "COUNT(*)"),
    ("platform이 IOS가 아님", "0건", violations("f.platform IS NULL OR f.platform <> 'IOS'")),
])

SCORE = checks("""\
FROM member m
    LEFT JOIN (SELECT to_member_id,
                      SUM(CASE type WHEN 'GOOD' THEN 0.2 WHEN 'BAD' THEN -0.3 ELSE 0 END) AS gained
               FROM review
               GROUP BY to_member_id) r ON r.to_member_id = m.member_id""", [
    ("전체 회원", "-", "COUNT(*)"),
    ("리뷰를 받은 회원", "-", "COUNT(r.to_member_id)"),
    ("score가 36 + 리뷰 합계와 다름", "0건", violations("ABS(m.score - 36 - COALESCE(r.gained, 0)) > 0.000001")),
])

REVIEW_TYPE = checks("FROM review", [
    ("전체 리뷰", "-", "COUNT(*)"),
    ("type이 GOOD, NORMAL, BAD가 아님", "0건", violations("type NOT IN ('GOOD', 'NORMAL', 'BAD')")),
])

ROLE = ratio("FROM member", [
    ("USER", "100%", "role = 'USER'"),
    ("ADMIN", "없어야 함", "role = 'ADMIN'"),
    ("그 외", "없어야 함", "role NOT IN ('USER', 'ADMIN')"),
], first_column="역할")

INTRO = ratio(FROM_SIGNED_UP, [
    ("채움", "50%", "intro <> ''"),
    ("비움", "50%", "intro IS NULL OR intro = ''"),
])


# ═════════════════════════════ 회원 한 명당 행 수 ═════════════════════════════

def per_member(rows, members, buckets, first_column):
    """회원 한 명이 가진 행 수의 분포. rows: 행을 고르는 FROM 절, members: 분모가 되는 회원 조건, buckets: [(이름, 시나리오, n 조건)]"""
    return ratio(f"""\
FROM (SELECT COALESCE(c.n, 0) AS n
          FROM member m
          LEFT JOIN (SELECT member_id, COUNT(*) AS n {rows} GROUP BY member_id) c ON c.member_id = m.member_id
          WHERE {members}) x""", buckets, first_column)


M_SIGNED_UP = "m.signup_at IS NOT NULL OR m.deleted_at IS NOT NULL"
M_INCOMPLETE = "m.signup_at IS NULL AND m.deleted_at IS NULL"


# ═════════════════════════════ T1-14 ~ T1-18 address ═════════════════════════════

ADDRESS_COUNT = per_member("FROM address", M_SIGNED_UP, [
    ("0건", "없어야 함", "n = 0"), ("1건", "100%", "n = 1"), ("2건 이상", "없어야 함", "n >= 2")], "주소 수")

SI_DO = ratio("FROM address", [
    ("서울", "100%", "si_do = '서울'"), ("그 외", "없어야 함", "si_do IS NULL OR si_do <> '서울'")], first_column="시/도")

GU = """\
SELECT ROW_NUMBER() OVER (ORDER BY si_gun_gu) AS `번호 (25까지)`, si_gun_gu AS `구`, '4%' AS `시나리오`,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS `실제 %`, COUNT(*) AS `건수`
FROM address
GROUP BY si_gun_gu
ORDER BY si_gun_gu"""

# 8개 방향으로 잰 너비 중 가장 큰 값. 실제 최대 거리는 이보다 최대 2% 클 수 있다.
# 평면 좌표(x, y)를 먼저 계산해 두고 방향별 상수를 숫자로 넣어야 30초 안에 끝난다 (좌표 변환 오차 약 0.2m)
DIRECTIONS = [f"x * {math.cos(math.radians(d)):.6f} + y * {math.sin(math.radians(d)):.6f}" for d in range(0, 176, 22)]
DONG_WIDTH = """\
SELECT si_gun_gu AS `구`, eup_myeon_dong AS `읍면동`, members AS `회원 수`, '100m 이내' AS `시나리오`, ROUND(meters, 1) AS `너비(m)`,
       COUNT(*) OVER () AS `전체 읍면동 수`,
       COUNT(CASE WHEN meters > 100 THEN 1 END) OVER () AS `100m 넘는 읍면동 (0이어야 함)`
FROM (SELECT si_gun_gu, eup_myeon_dong, COUNT(*) AS members,
             GREATEST(""" + ",\n                      ".join(f"MAX({d}) - MIN({d})" for d in DIRECTIONS) + """) AS meters
      FROM (SELECT /*+ NO_MERGE() */ si_gun_gu, eup_myeon_dong,
                   6371000 * RADIANS(lng - 127) * COS(RADIANS(lat)) AS x,
                   6371000 * RADIANS(lat) AS y
            FROM address) point_m
      GROUP BY si_gun_gu, eup_myeon_dong) width
ORDER BY meters DESC
LIMIT 5"""

DONG_KINDS = """\
SELECT si_gun_gu AS `구`, '10~25개' AS `시나리오`, COUNT(DISTINCT eup_myeon_dong) AS `읍면동 종류`
FROM address
GROUP BY si_gun_gu
ORDER BY 3, 1"""


# ═════════════════════════════ T1-19, T1-20 workout_time ═════════════════════════════

SLOTS_PER_MEMBER = "FROM (SELECT member_id, COUNT(*) AS n FROM workout_time GROUP BY member_id) x"

SLOT_COUNT = ratio(SLOTS_PER_MEMBER, [
    ("1개", "15%", "n = 1"), ("2개", "25%", "n = 2"), ("3개", "25%", "n = 3"), ("4개", "20%", "n = 4"),
    ("5~6개", "15%", "n BETWEEN 5 AND 6"), ("7개 이상", "없어야 함", "n >= 7")], first_column="슬롯 수")

SLOT_AVERAGE = f"""\
SELECT COUNT(*) AS `회원 수`, '약 3.0개' AS `시나리오`, ROUND(AVG(n), 3) AS `인당 평균 슬롯`
{SLOTS_PER_MEMBER}"""

SLOT_DUPLICATE = """\
SELECT '같은 회원의 중복 슬롯' AS `확인 항목`, '0건' AS `시나리오`, COUNT(*) AS `실제`
FROM (SELECT 1 FROM workout_time GROUP BY member_id, name HAVING COUNT(*) > 1) x"""

SLOT_NAMES = [("WEEKDAY_DAWN", 4.9), ("WEEKDAY_MORNING", 8.6), ("WEEKDAY_AFTERNOON", 13.3), ("WEEKDAY_EVENING", 22.7),
              ("WEEKEND_DAWN", 4.1), ("WEEKEND_MORNING", 13.5), ("WEEKEND_AFTERNOON", 20.3), ("WEEKEND_EVENING", 12.6)]
SLOT_NAME = ratio("FROM workout_time", [(name, f"{percent}%", f"name = '{name}'") for name, percent in SLOT_NAMES] + [
    ("그 외", "없어야 함", f"name NOT IN ({', '.join(repr(name) for name, _ in SLOT_NAMES)})")], first_column="슬롯")


# ═════════════════════════════ T1-21, T1-22 term ═════════════════════════════

TERMS = "('AGE_OVER_14', 'PRIVACY_POLICY', 'TERMS_OF_SERVICE', 'LOCATION_SERVICE')"


def member_terms(members, buckets):
    return ratio(f"""\
FROM (SELECT COALESCE(t.total, 0) AS total, COALESCE(t.agreed_kinds, 0) AS agreed_kinds, COALESCE(t.age_over_14, 0) AS age_over_14
          FROM member m
          LEFT JOIN (SELECT member_id, COUNT(*) AS total,
                            COUNT(DISTINCT CASE WHEN is_agreed = 1 AND name IN {TERMS} THEN name END) AS agreed_kinds,
                            COUNT(CASE WHEN name = 'AGE_OVER_14' THEN 1 END) AS age_over_14
                     FROM term
                     GROUP BY member_id) t ON t.member_id = m.member_id
          WHERE {members}) x""", buckets, first_column="회원의 약관")


SIGNED_UP_TERMS = member_terms(M_SIGNED_UP, [
    ("4개 약관 모두 동의", "100%", "total = 4 AND agreed_kinds = 4"),
    ("약관 행이 없음", "없어야 함", "total = 0"),
    ("그 외", "없어야 함", "total > 0 AND NOT (total = 4 AND agreed_kinds = 4)")])

INCOMPLETE_TERMS = member_terms(M_INCOMPLETE, [
    ("AGE_OVER_14 1건만", "40%", "total = 1 AND age_over_14 = 1"),
    ("0건", "60%", "total = 0"),
    ("그 외", "없어야 함", "total > 0 AND NOT (total = 1 AND age_over_14 = 1)")])


# ═════════════════════════════ T1-23 ~ T1-27 member_image, image ═════════════════════════════

PROFILE_COUNT = per_member("FROM member_image WHERE type = 'PROFILE'", M_SIGNED_UP, [
    ("0장", "15%", "n = 0"), ("1장", "85%", "n = 1"), ("2장 이상", "없어야 함", "n >= 2")], "사진 수")

PROFILE_SEQ = checks("FROM member_image WHERE type = 'PROFILE'", [
    ("PROFILE 사진", "-", "COUNT(*)"), ("seq에 값이 있음", "0건", "COUNT(seq)")])

WORKOUT_COUNT = per_member("FROM member_image WHERE type = 'WORKOUT'", M_SIGNED_UP, [
    ("0장", "45%", "n = 0"), ("1장", "25%", "n = 1"), ("2장", "15%", "n = 2"), ("3장", "15%", "n = 3"),
    ("4장 이상", "없어야 함", "n >= 4")], "사진 수")

WORKOUT_SEQ = """\
SELECT seqs AS `회원의 seq 조합`, '100부터 100씩' AS `시나리오`, COUNT(*) AS `회원 수`
FROM (SELECT GROUP_CONCAT(COALESCE(seq, 'NULL') ORDER BY seq) AS seqs
      FROM member_image
      WHERE type = 'WORKOUT'
      GROUP BY member_id) x
GROUP BY seqs
ORDER BY COUNT(*) DESC
LIMIT 20"""

IMAGE_ROWS = """\
SELECT 'image 행 수' AS `확인 항목`, 'member_image와 같음' AS `시나리오`, COUNT(*) AS `실제` FROM image
UNION ALL SELECT 'member_image 행 수', 'image와 같음', COUNT(*) FROM member_image"""

IMAGE_DUPLICATE = checks("FROM member_image", [
    ("여러 번 쓰인 image_id", "0건", "COUNT(*) - COUNT(DISTINCT image_id)")])

IMAGE_MISSING = checks("""\
FROM member_image mi
    LEFT JOIN image i ON i.image_id = mi.image_id""", [
    ("image에 없는 image_id", "0건", violations("i.image_id IS NULL"))])

IMAGE_DELETED = ratio("FROM image", [("삭제", "5%", "deleted_at IS NOT NULL"), ("유지", "95%", "deleted_at IS NULL")])

URL_LENGTH = checks("FROM image", [
    ("가장 짧은 url", "100자 이상", "MIN(CHAR_LENGTH(url))"),
    ("가장 긴 url", "200자 이하", "MAX(CHAR_LENGTH(url))"),
    ("100~200자를 벗어난 url", "0건", violations("url IS NULL OR CHAR_LENGTH(url) NOT BETWEEN 100 AND 200")),
])


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T1-01": [("회원 상태", [MEMBER_STATUS])],
    "T1-02": [("미완료 회원에 값이 들어 있는 컬럼", [INCOMPLETE_ATTRIBUTES])],
    "T1-03": [("미완료 회원의 주소", [INCOMPLETE_ADDRESS])],
    "T1-04": [("활성이 아닌 회원의 활동 기록", ACTIVITY_MEMBERS)],
    "T1-05": [("성별 (가입 완료 회원)", [GENDER])],
    "T1-06": [("나이대 (가입 완료 회원, 기준 시각의 만 나이)", [AGE_GROUP])],
    "T1-07": [("가입 플랫폼 (가입 완료 회원)", [PROVIDER])],
    "T1-08": [("성별 키·몸무게 (남자 평균 키가 더 커야 함)", [HEIGHT_WEIGHT])],
    "T1-10": [("APPLE 회원의 기기 종류", [APPLE_PLATFORM])],
    "T1-11": [("회원 점수", [SCORE]), ("리뷰 종류", [REVIEW_TYPE])],
    "T1-12": [("회원 역할", [ROLE])],
    "T1-13": [("자기소개 (가입 완료 회원)", [INTRO])],
    "T1-14": [("가입 완료 회원 한 명의 주소 수", [ADDRESS_COUNT])],
    "T1-15": [("시/도", [SI_DO])],
    "T1-16": [("구별 비율", [GU])],
    "T1-17": [("같은 읍면동 회원이 퍼진 너비 (가장 넓은 5곳, 실제 최대 거리는 최대 2% 클 수 있음)", [DONG_WIDTH])],
    "T1-18": [("구별 읍면동 종류", [DONG_KINDS])],
    "T1-19": [("회원 한 명의 슬롯 수 (슬롯이 있는 회원)", [SLOT_COUNT]), ("평균 슬롯 수", [SLOT_AVERAGE])],
    "T1-20": [("중복 슬롯", [SLOT_DUPLICATE]), ("슬롯별 비율", [SLOT_NAME])],
    "T1-21": [("가입 완료 회원의 약관 동의", [SIGNED_UP_TERMS])],
    "T1-22": [("미완료 회원의 약관", [INCOMPLETE_TERMS])],
    "T1-23": [("가입 완료 회원 한 명의 PROFILE 사진 수", [PROFILE_COUNT]), ("PROFILE 사진의 seq", [PROFILE_SEQ])],
    "T1-24": [("가입 완료 회원 한 명의 WORKOUT 사진 수", [WORKOUT_COUNT]), ("회원별 seq 조합", [WORKOUT_SEQ])],
    "T1-25": [("image와 member_image 행 수", [IMAGE_ROWS]), ("image와 member_image 짝", [IMAGE_DUPLICATE, IMAGE_MISSING])],
    "T1-26": [("삭제된 image", [IMAGE_DELETED])],
    "T1-27": [("image.url 길이", [URL_LENGTH])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
