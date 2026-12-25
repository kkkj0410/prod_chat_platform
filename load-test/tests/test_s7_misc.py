#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§7 나머지 테이블 (scenario-tests.md T7-01 ~ T7-23)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다.

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s7_misc.py
"""
import report
from sql import ACTIVE, NOW, checks, rank_correlation, ratio, top_share, value_ratio, violations

SIGNED_UP = "(m.signup_at IS NOT NULL OR m.deleted_at IS NOT NULL)"          # 가입 완료 = 활성 + 탈퇴


def holders(table, target, members="signed_up", column="member_id"):
    """table에 한 번이라도 나온 회원의 비율. members: signed_up(가입 완료 회원) 또는 active(활성 회원)"""
    condition = SIGNED_UP if members == "signed_up" else "m.signup_at IS NOT NULL AND m.deleted_at IS NULL"
    name = "가입 완료 회원" if members == "signed_up" else "활성 회원"
    return f"""\
WITH counted AS (
    SELECT (SELECT COUNT(*) FROM member m WHERE {condition}) AS total,
           (SELECT COUNT(*) FROM (SELECT DISTINCT {column} AS member_id FROM {table}) t
            JOIN member m ON m.member_id = t.member_id WHERE {condition}) AS having_row
)
SELECT '{table}에 있는 {name}' AS `확인 항목`, '{target}' AS `시나리오`, ROUND(100.0 * having_row / total, 2) AS `실제 %`,
       having_row AS `회원 수`, total AS `전체 {name}` FROM counted"""


def growth(table, value, name):
    """앞쪽 45일과 최근 45일의 일평균 비교 (사용자 결정 2026-12-23)"""
    return f"""\
SELECT IF(recent, '최근 45일', '앞쪽 45일') AS `기간`, IF(recent, '앞쪽보다 많음', '-') AS `시나리오`,
       ROUND(AVG(n), 1) AS `일평균 {name}`, COUNT(*) AS `일수`
FROM (SELECT stat_date >= DATE({NOW}) - INTERVAL 45 DAY AS recent, {value} AS n FROM {table} GROUP BY stat_date) d
GROUP BY recent
ORDER BY recent"""


# ═════════════════════════════ T7-01 ~ T7-05 토큰 ═════════════════════════════

REFRESH_AVERAGE = f"""\
SELECT '가입 완료 회원 한 명의 평균 행 수' AS `확인 항목`, '2.5행' AS `시나리오`,
       ROUND((SELECT COUNT(*) FROM refresh_token t JOIN member m ON m.member_id = t.member_id WHERE {SIGNED_UP})
             / (SELECT COUNT(*) FROM member m WHERE {SIGNED_UP}), 3) AS `실제`"""

# device_id가 NULL이면 기기 1개로 센다
DEVICES = ratio(f"""\
FROM (SELECT COUNT(DISTINCT t.device_id) + MAX(t.device_id IS NULL) AS n
          FROM refresh_token t
          JOIN member m ON m.member_id = t.member_id
          WHERE {SIGNED_UP}
          GROUP BY t.member_id) x""", [
    ("1개", "80%", "n = 1"), ("2개", "18%", "n = 2"), ("3개", "2%", "n = 3"), ("4개 이상", "없어야 함", "n > 3")], first_column="기기 수")

# T7-02와 T7-03을 한 번에 센다
REFRESH_STATUS = checks("FROM refresh_token", [
    ("전체 refresh_token", "-", "COUNT(*)"),
    ("만료 시각이 생성 30일 뒤가 아님 (T7-02)", "0건", violations("expires_at <> created_at + INTERVAL 30 DAY")),
    ("만료 시각이 지났는데 ACTIVE (T7-02)", "0건", violations(f"status = 'ACTIVE' AND expires_at <= {NOW}")),
    ("같은 refresh_token_uid의 초과 행 (T7-03)", "0건", "COUNT(*) - COUNT(DISTINCT refresh_token_uid)"),
])

REFRESH_ACTIVE = checks("""\
FROM (SELECT COUNT(*) AS n FROM refresh_token WHERE status = 'ACTIVE' GROUP BY member_id, device_id) x""", [
    ("ACTIVE가 있는 (회원, 기기)", "-", "COUNT(*)"),
    ("ACTIVE가 2건 이상인 (회원, 기기)", "0건", violations("n > 1"))])

FCM_PLATFORM = value_ratio("fcm_token", "platform", [("ANDROID", "60%", ["ANDROID"]), ("IOS", "40%", ["IOS"])], "플랫폼")
FCM_STATUS = value_ratio("fcm_token", "status", [
    ("ACTIVE", "85%", ["ACTIVE"]), ("INVALID", "10%", ["INVALID"]), ("REVOKED", "5%", ["REVOKED"])], "상태")
FCM_UNIQUE = checks("FROM fcm_token WHERE status = 'ACTIVE'", [
    ("ACTIVE 토큰", "-", "COUNT(*)"),
    ("같은 device_id의 초과 행", "0건", "COUNT(*) - COUNT(DISTINCT device_id)"),
    ("같은 token의 초과 행", "0건", "COUNT(*) - COUNT(DISTINCT token)"),
])


# ═════════════════════════════ T7-06 ~ T7-12, T7-22, T7-23 찜과 신고 ═════════════════════════════

FAVORITE = checks("FROM favorite", [
    ("전체 찜", "-", "COUNT(*)"),
    ("같은 (찜한, 찜받은) 쌍의 초과 행", "0건", "COUNT(*) - COUNT(DISTINCT from_member_id, to_member_id)"),
    ("자기 자신을 찜", "0건", violations("from_member_id = to_member_id")),
])


def popular_share(source, column, name):
    """받은 파트너 요청이 많은 상위 10% 회원의 비중. 기준선과 건수가 같은 회원은 모두 넣고 그 비율을 함께 보여 준다"""
    return f"""\
WITH received AS (
    SELECT to_member_id AS member_id, COUNT(*) AS n FROM workout_partner_request GROUP BY to_member_id
), same_count AS (
    SELECT n, SUM(COUNT(*)) OVER (ORDER BY n DESC) / (SELECT COUNT(*) FROM member WHERE {ACTIVE}) AS share
    FROM received
    GROUP BY n
), line AS (
    SELECT n, share FROM same_count WHERE share >= 0.1 ORDER BY share LIMIT 1
)
SELECT '{name}' AS `대상`, CONCAT(line.n, '건 이상') AS `인기 회원 기준 (받은 요청)`,
       ROUND(100 * line.share, 2) AS `인기 회원의 비율 % (무작위면 이 값)`,
       ROUND(100.0 * COUNT(CASE WHEN r.n >= line.n THEN 1 END) / COUNT(*), 2) AS `인기 회원이 차지한 % (더 높아야 함)`, COUNT(*) AS `건수`
FROM {source} x
CROSS JOIN line
LEFT JOIN received r ON r.member_id = x.{column}
GROUP BY line.n, line.share"""


FAVORITE_POPULAR = popular_share("favorite", "to_member_id", "찜")
REPORT_POPULAR = popular_share("member_report", "member_id", "회원 신고")

REPORT_RATE = f"""\
SELECT '활성 회원 수 대비 신고 수' AS `확인 항목`, '약 1%' AS `시나리오`,
       ROUND(100.0 * (SELECT COUNT(*) FROM report) / (SELECT COUNT(*) FROM member WHERE {ACTIVE}), 3) AS `실제 %`,
       (SELECT COUNT(*) FROM report) AS `신고 수`"""
REPORT_TARGET = value_ratio("report", "target_type", [
    ("MEMBER", "70%", ["MEMBER"]), ("CHAT_ROOM", "30%", ["CHAT_ROOM"])], "신고 대상")
REPORT_DESCRIPTION = ratio("FROM report", [
    ("설명 있음", "50%", "description <> ''"), ("설명 없음", "50%", "description IS NULL OR description = ''")], first_column="설명")

# T7-09와 T7-10을 한 번에 센다
REPORT_CHILDREN = checks("""\
FROM report r
    LEFT JOIN (SELECT report_id, COUNT(*) AS n FROM member_report GROUP BY report_id) m ON m.report_id = r.report_id
    LEFT JOIN (SELECT report_id, COUNT(*) AS n FROM chat_room_report GROUP BY report_id) c ON c.report_id = r.report_id
    LEFT JOIN report_reason s ON s.report_reason_id = r.report_reason_id""", [
    ("MEMBER 신고인데 member_report 1건만 있는 것이 아님 (T7-09)", "0건",
     violations("r.target_type = 'MEMBER' AND NOT (m.n <=> 1 AND c.n IS NULL)")),
    ("CHAT_ROOM 신고인데 chat_room_report 1건만 있는 것이 아님 (T7-09)", "0건",
     violations("r.target_type = 'CHAT_ROOM' AND NOT (c.n <=> 1 AND m.n IS NULL)")),
    ("사유의 target_type이 신고와 다름 (T7-10)", "0건", violations("NOT (s.target_type <=> r.target_type)")),
])
ROOM_REPORTER = checks("""\
FROM chat_room_report c
    LEFT JOIN report r ON r.report_id = c.report_id
    LEFT JOIN chat_participant p ON p.chat_room_id = c.chat_room_id AND p.member_id = r.member_id""", [
    ("채팅방 신고", "-", "COUNT(*)"),
    ("신고한 회원이 그 방 참여자가 아님", "0건", violations("p.chat_participant_id IS NULL")),
])

REASONS = {
    "MEMBER": [("NO_SHOW", "약속시간 미준수 / 노쇼"), ("EXCESSIVE_PERSONAL_INFO_REQUEST", "과도한 개인 정보를 요구"),
               ("RUDE_OR_SEXUAL_HARASSMENT", "무례한 발언, 성희롱 등 부적절한 언행"), ("FALSE_INFORMATION", "허위 정보를 기재"),
               ("UNWANTED_BEHAVIOR", "원치 않는 불쾌한 행동"), ("COMMERCIAL_APPROACH", "영업을 목적으로 접근"), ("OTHER", "기타")],
    "CHAT_ROOM": [("RUDE_LANGUAGE", "불쾌한 언행"), ("THREAT_OR_INTIMIDATION", "협박 또는 위협적인 내용"),
                  ("PRESSURING_APPOINTMENT", "약속을 강요하거나 압박"), ("PERSONAL_INFO_REQUEST", "개인정보를 요구"),
                  ("INAPPROPRIATE_REQUEST", "부적절한 요청"), ("FRAUD_OR_MONEY_REQUEST", "사기 또는 금전 요구 의심"), ("OTHER", "기타")],
}
REASON_ROWS = ",\n           ".join(f"ROW('{target}', '{reason}', '{text}')" for target, rows in REASONS.items() for reason, text in rows)
REPORT_REASONS = f"""\
WITH scenario (target_type, reason_type, display_text) AS (
    VALUES {REASON_ROWS}
), merged AS (
    SELECT target_type, reason_type, display_text AS wanted, NULL AS actual FROM scenario
    UNION ALL SELECT target_type, reason_type, NULL, display_text FROM report_reason
)
SELECT target_type AS `신고 대상`, reason_type AS `사유`, MAX(wanted) AS `시나리오 문구`, MAX(actual) AS `실제 문구`,
       CASE WHEN MAX(actual) IS NULL THEN '아니오 (DB에 없음)' WHEN MAX(wanted) IS NULL THEN '아니오 (시나리오에 없음)'
            WHEN MAX(wanted) <> MAX(actual) THEN '아니오 (문구 다름)' WHEN COUNT(actual) > 1 THEN '아니오 (여러 번 있음)' ELSE '예' END AS `같은가`
FROM merged
GROUP BY target_type, reason_type
ORDER BY 1 DESC, MAX(wanted) IS NULL, 2"""
WITHDRAW_REASON_COUNT = """\
SELECT '탈퇴 사유 종류' AS `확인 항목`, '5~8개' AS `시나리오`, COUNT(*) AS `실제` FROM member_withdraw_reason"""

WITHDRAW_REASON = checks("FROM member", [
    ("탈퇴 회원", "-", violations("deleted_at IS NOT NULL")),
    ("탈퇴했는데 사유가 없음", "0건", violations("deleted_at IS NOT NULL AND member_withdraw_reason_id IS NULL")),
    ("탈퇴하지 않았는데 사유가 있음", "0건", violations("deleted_at IS NULL AND member_withdraw_reason_id IS NOT NULL")),
])
WITHDRAW_REASON_SHARE = """\
SELECT ROW_NUMBER() OVER (ORDER BY COUNT(*) DESC) AS `순위`, r.display_text AS `탈퇴 사유`,
       IF(ROW_NUMBER() OVER (ORDER BY COUNT(*) DESC) = 1, '약 35%', '-') AS `시나리오`,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS `실제 %`, COUNT(*) AS `탈퇴 회원`
FROM member m
LEFT JOIN member_withdraw_reason r ON r.member_withdraw_reason_id = m.member_withdraw_reason_id
WHERE m.deleted_at IS NOT NULL
GROUP BY m.member_withdraw_reason_id, r.display_text
ORDER BY 1"""

COUNT_BY_MEMBER = {
    "요청": "SELECT to_member_id, 0, {a}, {b} FROM workout_partner_request GROUP BY to_member_id",
    "찜": "SELECT to_member_id, 0, {a}, {b} FROM favorite GROUP BY to_member_id",
    "신고": "SELECT member_id, 0, {a}, {b} FROM member_report GROUP BY member_id",
}
SHARED_POPULARITY = [
    rank_correlation(f"받은 {one}과 받은 {two}", COUNT_BY_MEMBER[one].format(a="COUNT(*)", b="0") + "\n                UNION ALL\n                "
                     + COUNT_BY_MEMBER[two].format(a="0", b="COUNT(*)"))
    for one, two in (("요청", "찜"), ("요청", "신고"), ("찜", "신고"))]

REPORT_BUSY_ROOM = ratio("""\
FROM (SELECT (SELECT COUNT(*) FROM chat_message m WHERE m.chat_room_id = c.chat_room_id AND m.type = 'TEXT') AS texts
          FROM chat_room_report c) x""", [
    ("초고활성 방 (TEXT 201건 이상)", "1%보다 높음", "texts >= 201"), ("그 외", "-", "texts < 201")], first_column="신고된 방")


# ═════════════════════════════ T7-13 ~ T7-15 통계 ═════════════════════════════

API_STAT = checks("FROM api_stat", [
    ("엔드포인트 수", "약 60개", "COUNT(DISTINCT path, method)"),
    ("일수", "90일", "COUNT(DISTINCT stat_date)"),
    ("같은 (날짜, 경로, 메서드)의 초과 행", "0건", "COUNT(*) - COUNT(DISTINCT stat_date, path, method)"),
])
API_TOP = """\
SELECT '호출이 많은 상위 5개 엔드포인트' AS `확인 항목`, '약 70%' AS `시나리오`,
       CONCAT(ROUND(100.0 * SUM(CASE WHEN no <= 5 THEN n ELSE 0 END) / SUM(n), 2), '%') AS `실제`
FROM (SELECT SUM(count) AS n, ROW_NUMBER() OVER (ORDER BY SUM(count) DESC) AS no FROM api_stat GROUP BY path, method) x"""
API_GROWTH = growth("api_stat", "SUM(count)", "호출 수")

DAU = f"""\
SELECT '일평균 활동 회원 ÷ 활성 회원' AS `확인 항목`, '15~20%' AS `시나리오`,
       CONCAT(ROUND(100.0 * COUNT(*) / COUNT(DISTINCT stat_date) / (SELECT COUNT(*) FROM member WHERE {ACTIVE}), 2), '%') AS `실제`
FROM active_member_stat
UNION ALL SELECT '같은 (날짜, 회원)의 초과 행', '0건', COUNT(*) - COUNT(DISTINCT stat_date, member_id) FROM active_member_stat"""
DAU_GROWTH = growth("active_member_stat", "COUNT(*)", "활동 회원")
POWER_USER = top_share("active_member_stat", "member_id", [(10, "약 50%")], "SUM(members) OVER ()", "차지한 활동일")


# ═════════════════════════════ T7-16 ~ T7-21 배너, 피드백, 보상 ═════════════════════════════

BANNER = """\
SELECT '배너 수' AS `확인 항목`, '1~3개' AS `시나리오`, COUNT(*) AS `실제` FROM banner
UNION ALL SELECT 'ACTIVE인 APP_FEEDBACK 배너', '1개', COUNT(*) FROM banner WHERE banner_type = 'APP_FEEDBACK' AND display_status = 'ACTIVE'"""

DISMISS_LOGS = [("banner_dismiss_log", "40%"), ("recommendation_app_feedback_dismiss_log", "30%")]
DISMISS_EXPIRES = "\nUNION ALL ".join(
    f"SELECT '{table}' AS `테이블`, '0건' AS `시나리오`, "
    f"{violations('expires_at <> created_at + INTERVAL 7 DAY')} AS `만료 시각이 생성 7일 뒤가 아님`, COUNT(*) AS `전체 행` FROM {table}"
    for table, _ in DISMISS_LOGS)

RATING = ratio("FROM app_feedback", [
    (f"{score}점", f"{percent}%", f"rating = {score}") for score, percent in ((5, 40), (4, 30), (3, 15), (2, 8), (1, 7))] + [
    ("그 외", "없어야 함", "rating NOT BETWEEN 1 AND 5")], first_column="평점")
FEEDBACK_COUPON = value_ratio("app_feedback", "coupon_status", [
    ("NOT_ELIGIBLE", "20%", ["NOT_ELIGIBLE"]), ("PENDING", "30%", ["PENDING"]), ("ISSUED", "50%", ["ISSUED"])], "쿠폰 상태")
NOT_ELIGIBLE = checks("FROM app_feedback WHERE coupon_status = 'NOT_ELIGIBLE'", [
    ("NOT_ELIGIBLE 피드백", "-", "COUNT(*)"),
    ("전화번호가 있음", "0건", violations("phone_number IS NOT NULL")),
    ("개인정보 동의가 true", "0건", violations("is_privacy_agreed = 1")),
])

# 회원마다 완료한 운동 수 (파트너 무관)
DONE = """\
(SELECT member_id, COUNT(*) AS n
               FROM (SELECT member_one_id AS member_id FROM workout_history
                     UNION ALL SELECT member_two_id FROM workout_history) h
               GROUP BY member_id)"""
REWARD_MEMBER = checks(f"""\
FROM (SELECT member_id, COUNT(*) AS n, COUNT(DISTINCT workout_count) AS kinds, MIN(workout_count) AS low, MAX(workout_count) AS high,
                 COUNT(CASE WHEN workout_count NOT IN (3, 5) THEN 1 END) AS other
          FROM workout_reward_claim
          GROUP BY member_id) c
    LEFT JOIN {DONE} d ON d.member_id = c.member_id""", [
    ("신청한 회원", "-", "COUNT(*)"),
    ("workout_count가 3·5가 아닌 신청이 있음", "0명", violations("other > 0")),
    ("신청이 3건 이상", "0명", violations("c.n > 2")),
    ("같은 workout_count를 두 번 신청", "0명", violations("c.n > kinds")),
    ("5회 신청만 있고 3회 신청이 없음", "0명", violations("low = 5")),
    ("완료한 운동 수보다 큰 workout_count로 신청", "0명", violations("COALESCE(d.n, 0) < high")),
])
REWARD_RATE = ratio(f"""\
FROM {DONE} d
    LEFT JOIN (SELECT DISTINCT member_id FROM workout_reward_claim) c ON c.member_id = d.member_id
    WHERE d.n >= 3""", [
    ("신청함", "20%", "c.member_id IS NOT NULL"), ("신청 안 함", "80%", "c.member_id IS NULL")], first_column="완료 3회 이상 회원")
REWARD_TYPE = value_ratio("workout_reward_claim", "coupon_type", [
    (name, f"{percent}%", [name]) for name, percent in (
        ("BAEMIN", 30), ("NAVER_PAY", 25), ("STARBUCKS", 20), ("COUPANG", 10), ("GS25", 10), ("EMART", 5))], "쿠폰 종류")
REWARD_STATUS = value_ratio("workout_reward_claim", "coupon_status", [
    ("PENDING", "25%", ["PENDING"]), ("ISSUED", "75%", ["ISSUED"])], "쿠폰 상태")


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T7-01": [("평균 행 수", [REFRESH_AVERAGE]), ("기기 수 (토큰이 있는 가입 완료 회원)", [DEVICES])],
    "T7-02": [("만료 시각과 중복", [REFRESH_STATUS]), ("(회원, 기기)별 ACTIVE", [REFRESH_ACTIVE])],
    "T7-03": [("만료 시각과 중복", [REFRESH_STATUS])],
    "T7-04": [("보유 회원", [holders("fcm_token", "90%")]), ("플랫폼", [FCM_PLATFORM]), ("상태", [FCM_STATUS])],
    "T7-05": [("ACTIVE 토큰의 중복", [FCM_UNIQUE])],
    "T7-06": [("찜한 회원 (0건인 회원이 40%면 60%)", [holders("favorite", "60%", "active", "from_member_id")]), ("찜 제약", [FAVORITE])],
    "T7-07": [("인기 회원이 받은 찜", [FAVORITE_POPULAR])],
    "T7-08": [("신고 수", [REPORT_RATE]), ("신고 대상", [REPORT_TARGET]), ("설명", [REPORT_DESCRIPTION])],
    "T7-09": [("신고와 대상 행", [REPORT_CHILDREN]), ("채팅방 신고자", [ROOM_REPORTER])],
    "T7-10": [("신고와 대상 행", [REPORT_CHILDREN])],
    "T7-11": [("신고 사유 목록", [REPORT_REASONS]), ("탈퇴 사유 종류", [WITHDRAW_REASON_COUNT])],
    "T7-12": [("탈퇴 사유 유무 (사유가 없는 것은 감안하기로 한 차이, 사용자 결정 2026-12-23)", [WITHDRAW_REASON]),
              ("탈퇴 사유별 비중", [WITHDRAW_REASON_SHARE])],
    "T7-13": [("엔드포인트와 일수", [API_STAT]), ("상위 엔드포인트", [API_TOP]), ("호출 수 추세", [API_GROWTH])],
    "T7-14": [("일별 활동 회원", [DAU]), ("활동 회원 추세", [DAU_GROWTH])],
    "T7-15": [("활동일이 많은 회원의 비중", [POWER_USER])],
    "T7-16": [("배너", [BANNER])],
    "T7-17": [("닫은 회원", [holders(table, target, "active") for table, target in DISMISS_LOGS]), ("만료 시각", [DISMISS_EXPIRES])],
    "T7-18": [("작성 회원", [holders("app_feedback", "5%")]), ("평점", [RATING]), ("쿠폰 상태", [FEEDBACK_COUPON])],
    "T7-19": [("NOT_ELIGIBLE 피드백", [NOT_ELIGIBLE])],
    "T7-20": [("회원별 신청", [REWARD_MEMBER]), ("신청률", [REWARD_RATE])],
    "T7-21": [("쿠폰 종류", [REWARD_TYPE]), ("쿠폰 상태", [REWARD_STATUS])],
    "T7-22": [("인기도 순위 상관 (활성 회원)", SHARED_POPULARITY)],
    "T7-23": [("신고된 회원", [REPORT_POPULAR]), ("신고된 채팅방", [REPORT_BUSY_ROOM])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
