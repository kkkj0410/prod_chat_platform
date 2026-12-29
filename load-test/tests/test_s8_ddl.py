#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§8 DDL 공통 (scenario-tests.md T8-02 ~ T8-06)을 로컬 DB에서 조회하고 결과 문서를 만든다. 근거는 schema.sql뿐이다.

T8-01(CSV 머리글과 DDL 비교)은 DB에 적재된 뒤에는 SQL로 확인할 수 없어 넣지 않는다.
모든 테이블에 데이터가 적재되어 있다고 보고 작성한다.

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s8_ddl.py
"""
import report
from sql import ACTIVE, checks, violations


# ═════════════════════════════ T8-02 NOT NULL ═════════════════════════════

# NOT NULL 컬럼에는 DB가 NULL을 받지 않으므로 데이터를 세지 않고 제약이 걸려 있는지만 본다
NOT_NULL = """\
SELECT table_name AS `테이블`, COUNT(CASE WHEN is_nullable = 'NO' THEN 1 END) AS `NOT NULL 컬럼 수`,
       GROUP_CONCAT(CASE WHEN is_nullable = 'YES' THEN column_name END ORDER BY ordinal_position SEPARATOR ', ') AS `NULL을 허용하는 컬럼`
FROM information_schema.columns
WHERE table_schema = DATABASE() AND extra NOT LIKE '%GENERATED%'
  AND table_name NOT LIKE '%tmp%' AND table_name NOT IN ('exclude_member', 'active_member_log')
GROUP BY table_name
ORDER BY table_name"""


# ═════════════════════════════ T8-03 참조 ═════════════════════════════

REFERENCES = {                                                         # 참조되는 테이블: 가리키는 컬럼
    "member": [
        "address.member_id", "member_image.member_id", "workout_time.member_id", "term.member_id",
        "workout_partner_request.from_member_id", "workout_partner_request.to_member_id",
        "workout_partner.member_one_id", "workout_partner.member_two_id", "chat_participant.member_id", "chat_message.member_id",
        "message_read_status.member_id", "workout_request.from_member_id", "workout_request.to_member_id",
        "workout_request_snapshot.from_member_id", "workout_request_snapshot.to_member_id",
        "workout_history.member_one_id", "workout_history.member_two_id", "review.from_member_id", "review.to_member_id",
        "review_tag_count.member_id", "notification.member_id", "notification.from_member_id", "refresh_token.member_id",
        "fcm_token.member_id", "favorite.from_member_id", "favorite.to_member_id", "report.member_id", "member_report.member_id",
        "active_member_stat.member_id", "banner_dismiss_log.member_id", "recommendation_app_feedback_dismiss_log.member_id",
        "app_feedback.member_id", "workout_reward_claim.member_id"],
    "image": ["member_image.image_id", "banner.image_id"],
    "chat_room": ["chat_participant.chat_room_id", "chat_message.chat_room_id", "message_read_status.chat_room_id",
                  "workout_history.chat_room_id", "chat_room_report.chat_room_id"],
    "chat_message": ["message_read_status.chat_message_id", "workout_request.chat_message_id",
                     "workout_request_snapshot.chat_message_id", "chat_notice_message.chat_message_id"],
    "workout_request": ["workout_request_snapshot.workout_request_id", "workout_history.workout_request_id"],
    "workout_history": ["chat_notice_message.workout_history_id", "review.workout_history_id", "review_reminder_log.workout_history_id"],
    "review": ["review_tag_relation.review_id"],
    "review_tag": ["review_tag_relation.review_tag_id", "review_tag_count.review_tag_id"],
    "review_category": ["review_tag.review_category_id"],
    "report": ["member_report.report_id", "chat_room_report.report_id"],
    "report_reason": ["report.report_reason_id"],
    "member_withdraw_reason": ["member.member_withdraw_reason_id"],
    "banner": ["banner_dismiss_log.banner_id"],
}


# id를 한 번씩만 남기는 과정이 오래 걸리는 컬럼. 두 테이블을 한 번씩 읽어(해시 조인) 짝이 없는 행을 센다
COUNT_ROWS = {"chat_participant.member_id", "member_image.image_id"}


def missing(column, target):
    """column이 가리키는 id 중 target에 없는 것. 같은 id를 여러 번 찾지 않도록 id를 먼저 한 번씩만 남긴다"""
    table, name = column.split(".")
    if column in COUNT_ROWS:
        return f"""\
SELECT '{column}' AS `컬럼`, '{target}' AS `참조 테이블`, '0건' AS `시나리오`,
       total.n - matched.n AS `없는 id를 가리키는 행`, total.n AS `확인한 행`
FROM (SELECT /*+ NO_INDEX(x) NO_INDEX(t) */ COUNT(*) AS n FROM {table} x JOIN {target} t ON t.{target}_id = x.{name}) matched
CROSS JOIN (SELECT COUNT({name}) AS n FROM {table}) total"""
    return f"""\
SELECT '{column}' AS `컬럼`, '{target}' AS `참조 테이블`, '0개' AS `시나리오`,
       COUNT(CASE WHEN t.{target}_id IS NULL THEN 1 END) AS `없는 id 수`, COUNT(*) AS `확인한 id 수`
FROM (SELECT DISTINCT {name} AS id FROM {table} WHERE {name} IS NOT NULL) x
LEFT JOIN {target} t ON t.{target}_id = x.id"""


# ═════════════════════════════ T8-04 값 범위 ═════════════════════════════

MEMBER_RANGE = checks("FROM member", [
    ("키 범위", "0~300", "CONCAT(MIN(height), '~', MAX(height))"),
    ("몸무게 범위", "0~200", "CONCAT(MIN(weight), '~', MAX(weight))"),
    ("가장 긴 닉네임", "10자 이하", "MAX(CHAR_LENGTH(nickname))"),
    ("회원 점수 범위", "0~100", "CONCAT(MIN(score), '~', MAX(score))"),
])
REVIEW_RANGE = checks("FROM review", [
    ("가장 긴 리뷰 내용", "500자 이하", "MAX(CHAR_LENGTH(content))"),
    ("리뷰 점수 범위", "0~100", "CONCAT(MIN(score), '~', MAX(score))"),
])
RATING_RANGE = checks("FROM app_feedback", [("앱 피드백 평점 범위", "1~5", "CONCAT(MIN(rating), '~', MAX(rating))")])


# ═════════════════════════════ T8-05 정해진 값 ═════════════════════════════

WORKOUT_STATUS = "PENDING ACCEPT REJECT CANCEL COMPLETE EXPIRE"
ENUMS = {                                                              # schema.sql 코멘트에 적힌 값
    "member": {"role": "USER ADMIN", "provider": "APPLE KAKAO GOOGLE", "gender": "MALE FEMALE",
               "workout_goal": "WEIGHT_LOSS STRENGTH_GAIN ENDURANCE BODY_CORRECTION STRESS_RELIEF PERFORMANCE_GOAL HEALTH_MAINTENANCE",
               "workout_style": "CARDIO STRENGTH TENSION BALANCE PERFORMANCE PARTNER",
               "workout_experience": "JUST_STARTED UNDER_ONE_YEAR ONE_TO_THREE_YEARS FOUR_TO_SIX_YEARS OVER_SEVEN_YEARS"},
    "address": {"si_do": "서울 부산 인천 대구 대전 광주 울산 세종특별자치시 경기 충북 충남 전남 전북특별자치도 경북 경남 강원특별자치도 제주특별자치도"},
    "workout_time": {"name": " ".join(f"{day}_{time}" for day in ("WEEKDAY", "WEEKEND") for time in ("DAWN", "MORNING", "AFTERNOON", "EVENING"))},
    "term": {"name": "AGE_OVER_14 PRIVACY_POLICY TERMS_OF_SERVICE LOCATION_SERVICE"},
    "member_image": {"type": "PROFILE WORKOUT"},
    "fcm_token": {"status": "ACTIVE INVALID REVOKED", "platform": "ANDROID IOS"},
    "refresh_token": {"status": "ACTIVE REVOKED EXPIRED"},
    "workout_partner_request": {"status": "PENDING REJECT CANCEL ACCEPT EXPIRE", "content": "BURN ONE_MORE_SET SWEAT TOGETHER CHALLENGE LIGHT"},
    "chat_room": {"type": "PRIVATE OPEN"},
    "chat_message": {"type": "TEXT WORKOUT_REQUEST NOTICE"},
    "workout_request": {"status": WORKOUT_STATUS},
    "workout_request_snapshot": {"status": WORKOUT_STATUS},
    "chat_notice_message": {"type": " ".join(f"WORKOUT_REQUEST_{s}" for s in ("ACCEPT", "CANCEL", "REJECT", "EXPIRE", "COMPLETE"))},
    "review": {"type": "GOOD NORMAL BAD"},
    "review_reminder_log": {"type": "REVIEW_24H"},
    "report": {"target_type": "MEMBER CHAT_ROOM"},
    "report_reason": {"target_type": "MEMBER CHAT_ROOM"},
    "banner": {"banner_type": "APP_FEEDBACK", "display_status": "ACTIVE INACTIVE"},
    "app_feedback": {"coupon_status": "NOT_ELIGIBLE PENDING ISSUED"},
    "workout_reward_claim": {"coupon_status": "PENDING ISSUED", "coupon_type": "BAEMIN NAVER_PAY COUPANG GS25 EMART STARBUCKS"},
    "api_stat": {"method": "GET POST DELETE PATCH"},
}


def values(table, column, allowed):
    names = ", ".join(f"'{value}'" for value in allowed.split())
    return f"""\
SELECT '{table}.{column}' AS `컬럼`, value AS `값`, IF(value IS NULL OR value IN ({names}), '예', '아니오') AS `DDL에 있는 값인가`, n AS `건수`
FROM (SELECT /*+ NO_INDEX({table}) */ ANY_VALUE({column}) AS value, COUNT(*) AS n FROM {table} GROUP BY CAST({column} AS BINARY)) x
ORDER BY n DESC
LIMIT 30"""


# ═════════════════════════════ T8-06 로그인 계정 ═════════════════════════════

PROVIDER = checks(f"FROM member WHERE {ACTIVE} AND provider_id IS NOT NULL", [
    ("활성 회원", "-", "COUNT(*)"),
    ("같은 (provider, provider_id)의 초과 행", "0건", "COUNT(*) - COUNT(DISTINCT provider, provider_id)"),
])


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T8-02": [("NOT NULL 제약", [NOT_NULL])],
    "T8-03": [(f"{target}을(를) 가리키는 컬럼", [missing(column, target) for column in columns]) for target, columns in REFERENCES.items()],
    "T8-04": [("값 범위", [MEMBER_RANGE, REVIEW_RANGE, RATING_RANGE])],
    "T8-05": [(table, [values(table, column, allowed) for column, allowed in columns.items()]) for table, columns in ENUMS.items()],
    "T8-06": [("활성 회원의 로그인 계정", [PROVIDER])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
