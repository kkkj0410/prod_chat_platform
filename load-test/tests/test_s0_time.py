"""§0 전제·시각 규칙 (scenario-tests.md T0-01 ~ T0-12)

읽는 순서: given(어떤 테이블의 어떤 컬럼을) / when(어떻게 가공해서) / then(무엇이어야 하는가)
"""
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from support import (
    DAY, HOUR, NOW, NOW_STR, START_STR, TS_FMT, bucket, check_ratio, ddl, histories, iter_chunks, members,
    partner_requests, reviews, rooms, tod_bucket, workout_requests,
)

NO_LIMIT = np.inf


# ═════════════════════════════ T0-01 ~ T0-02 전체 테이블 ═════════════════════════════

def test_T0_01_event_times_within_operation_period():
    """발생 시각은 NOW−90일 이상 NOW 이하 (member.created_at 포함). scheduled_at, expires_at은 NOW 이후 허용."""
    future_allowed = ["scheduled_at", "expires_at"]     # 사용자 결정 2026-12-20

    # given: 모든 테이블의 datetime 컬럼
    datetime_columns = {table_name: [name for name, type_, _ in columns if type_ == "datetime"]
                        for table_name, columns in ddl().items()}

    # when: 운영 기간을 벗어난 값을 셈
    bad = Counter()
    for table_name, columns in datetime_columns.items():
        for column, values in read_text_columns(table_name, columns):
            bad[f"{table_name}.{column}: NOW−90일 이전"] += (values < START_STR).sum()
            if column not in future_allowed:
                bad[f"{table_name}.{column}: NOW 이후"] += (values > NOW_STR).sum()

    # then
    assert_all_zero(bad)


def test_T0_02_no_soft_delete_except_member_and_image():
    """member 외 모든 테이블 deleted_at NULL 100% (image 제외, T1-26)"""
    # given: member와 image를 뺀, deleted_at 컬럼이 있는 모든 테이블
    table_names = [table_name for table_name, columns in ddl().items()
                   if table_name not in ("member", "image") and "deleted_at" in [name for name, _, _ in columns]]

    # when: deleted_at에 값이 있는 행을 셈
    bad = Counter()
    for table_name in table_names:
        for column, values in read_text_columns(table_name, ["deleted_at"]):
            bad[f"{table_name}.deleted_at NOT NULL"] += len(values)

    # then
    assert_all_zero(bad)


# ═════════════════════════════ T0-03 자식 시각은 부모 시각보다 이르지 않다 ═════════════════════════════
# signup ≤ partner requested ≤ responded ≤ chat_room.created ≤ 메시지·운동 요청 ≤ scheduled ≤ completed ≤ review.posted

def test_T0_03_signup_before_partner_request():
    """member.signup_at ≤ workout_partner_request.requested_at (보낸 회원, 받은 회원 모두)"""
    # given
    request = table("workout_partner_request", "from_member_id", "to_member_id", "requested_at")
    member = table("member", "member_id", "signup_at")

    # when
    signup_at = member.set_index("member_id").signup_at
    request["from_member_signup_at"] = request.from_member_id.map(signup_at)
    request["to_member_signup_at"] = request.to_member_id.map(signup_at)

    # then
    assert_not_null(request, "from_member_signup_at")
    assert_not_null(request, "to_member_signup_at")
    assert_not_earlier(request, "requested_at", than="from_member_signup_at")
    assert_not_earlier(request, "requested_at", than="to_member_signup_at")


def test_T0_03_partner_request_before_response():
    """workout_partner_request.requested_at ≤ responded_at"""
    # given
    request = table("workout_partner_request", "requested_at", "responded_at")

    # then
    assert_not_earlier(request, "responded_at", than="requested_at")


def test_T0_03_accept_before_chat_room():
    """수락한 workout_partner_request.responded_at ≤ chat_room.created_at"""
    # given
    room = chat_room_with_accepted_request()

    # then
    assert_not_earlier(room, "created_at", than="responded_at")


def test_T0_03_chat_room_before_message():
    """chat_room.created_at ≤ chat_message.sent_at"""
    # given
    room = table("chat_room", "chat_room_id", "created_at")
    messages = iter_chunks("chat_message", ["chat_room_id", "sent_at"])     # 수억 건이라 나눠 읽음

    # when
    room_created_at = room.set_index("chat_room_id").created_at
    early_count = 0
    for message in messages:
        sent_at = pd.to_datetime(message.sent_at, format=TS_FMT)
        early_count += (sent_at < message.chat_room_id.map(room_created_at)).sum()

    # then
    assert early_count == 0, f"chat_message.sent_at < chat_room.created_at: 위반 {early_count:,}건"


def test_T0_03_chat_room_before_workout_request():
    """chat_room.created_at ≤ workout_request.requested_at"""
    # given
    request = table("workout_request", "chat_room_id", "requested_at")
    room = table("chat_room", "chat_room_id", "created_at").rename(columns={"created_at": "chat_room_created_at"})

    # when
    request = request.merge(room, on="chat_room_id", how="left")

    # then
    assert_not_earlier(request, "requested_at", than="chat_room_created_at")


def test_T0_03_workout_request_before_schedule():
    """workout_request.requested_at ≤ scheduled_at"""
    # given
    request = table("workout_request", "requested_at", "scheduled_at")

    # then
    assert_not_earlier(request, "scheduled_at", than="requested_at")


def test_T0_03_schedule_before_complete():
    """workout_request.scheduled_at ≤ workout_history.completed_at"""
    # given
    history = table("workout_history", "workout_request_id", "completed_at")
    request = table("workout_request", "workout_request_id", "scheduled_at")

    # when
    history = history.merge(request, on="workout_request_id", how="left")

    # then
    assert_not_earlier(history, "completed_at", than="scheduled_at")


def test_T0_03_complete_before_review():
    """workout_history.completed_at ≤ review.posted_at"""
    # given
    review = table("review", "workout_history_id", "posted_at")
    history = table("workout_history", "workout_history_id", "completed_at")

    # when
    review = review.merge(history, on="workout_history_id", how="left")

    # then
    assert_not_earlier(review, "posted_at", than="completed_at")


# ═════════════════════════════ T0-04 ~ T0-12 컬럼별 규칙 ═════════════════════════════

def test_T0_04_signup_at_distribution():
    """가입 시점: 최근 30일 45 / 31~60일 33 / 61~90일 22"""
    # given
    member = table("member", "signup_at")

    # when
    days_ago = (NOW - member.signup_at) / DAY

    # then
    assert_ratio("T0-04 signup_at", days_ago, [
        # 구간           며칠까지    비율(%)
        ("최근 30일",    30,         45),
        ("31~60일",      60,         33),
        ("61~90일",      NO_LIMIT,   22),
    ])


def test_T0_05_partner_requested_at_distribution():
    """파트너 requested_at: 최근 7일 33 / 8~30일 37 / 31~90일 30"""
    # given
    request = table("workout_partner_request", "requested_at")

    # when
    days_ago = (NOW - request.requested_at) / DAY

    # then
    assert_ratio("T0-05 파트너 requested_at", days_ago, [
        # 구간           며칠까지    비율(%)
        ("최근 7일",     7,          33),
        ("8~30일",       30,         37),
        ("31~90일",      NO_LIMIT,   30),
    ])


def test_T0_06_responded_at_delay_distribution():
    """responded_at: requested 후 ≤1h 30 / 1~24h 40 / 1~7일 30 (응답 있는 건만)"""
    # given
    request = table("workout_partner_request", "requested_at", "responded_at")

    # when
    answered = request[request.responded_at.notna()]
    hours = (answered.responded_at - answered.requested_at) / HOUR

    # then
    assert_ratio("T0-06 responded_at 지연", hours, [
        # 구간           몇 시간까지  비율(%)
        ("≤1h",          1,          30),
        ("1~24h",        24,         40),
        ("1~7일",        NO_LIMIT,   30),
    ])


def test_T0_07_expired_partner_request_has_no_responded_at():
    """EXPIRE 상태면 responded_at NULL"""
    # given
    request = table("workout_partner_request", "status", "responded_at")

    # when
    expired = request[request.status == "EXPIRE"]

    # then
    assert_all_null(expired, "responded_at")


def test_T0_08_chat_room_created_at_equals_accept_responded_at():
    """chat_room.created_at = 대응 ACCEPT 요청의 responded_at (대응은 참여자 쌍으로 찾음)"""
    # given
    room = chat_room_with_accepted_request()

    # then
    assert_same(room, "created_at", "responded_at")


def test_T0_09_scheduled_at_delay_distribution():
    """scheduled_at: requested 후 ≤6h 20 / 6~24h 30 / 1~3일 35 / 3~7일 15"""
    # given
    request = table("workout_request", "requested_at", "scheduled_at")

    # when
    hours = (request.scheduled_at - request.requested_at) / HOUR

    # then
    assert_ratio("T0-09 scheduled_at 지연", hours, [
        # 구간           몇 시간까지  비율(%)
        ("≤6h",          6,          20),
        ("6~24h",        24,         30),
        ("1~3일",        72,         35),
        ("3~7일",        NO_LIMIT,   15),
    ])


def test_T0_10_completed_at_delay_distribution():
    """completed_at: scheduled 후 ≤1h 40 / 1~6h 40 / 6~24h 20"""
    # given
    history = table("workout_history", "workout_request_id", "completed_at")
    request = table("workout_request", "workout_request_id", "scheduled_at")

    # when
    history = history.merge(request, on="workout_request_id", how="left")
    hours = (history.completed_at - history.scheduled_at) / HOUR

    # then
    assert_ratio("T0-10 completed_at 지연", hours, [
        # 구간           몇 시간까지  비율(%)
        ("≤1h",          1,          40),
        ("1~6h",         6,          40),
        ("6~24h",        NO_LIMIT,   20),
    ])


def test_T0_11_review_posted_at_delay_distribution():
    """review.posted_at: completed 후 ≤24h 60 / 24~72h 25 / 3~14일 15 (NOW로 잘린 건 제외)"""
    # given
    review = table("review", "workout_history_id", "posted_at")
    history = table("workout_history", "workout_history_id", "completed_at")

    # when: 완료한 지 14일이 안 된 운동은 늦은 리뷰가 아직 없어 비율이 치우치므로 제외
    review = review.merge(history, on="workout_history_id", how="left")
    review = review[review.completed_at <= NOW - 14 * DAY]
    hours = (review.posted_at - review.completed_at) / HOUR

    # then
    assert_ratio("T0-11 review.posted_at 지연", hours, [
        # 구간           몇 시간까지  비율(%)
        ("≤24h",         24,         60),
        ("24~72h",       72,         25),
        ("3~14일",       NO_LIMIT,   15),
    ])


@pytest.mark.parametrize("table_name, column", [
    ("member",                  "signup_at"),
    ("workout_partner_request", "requested_at"),
    ("workout_request",         "requested_at"),
])
def test_T0_12_time_of_day_distribution(table_name, column):
    """부모 없이 정해지는 시각의 시간대: 평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15"""
    # given
    times = table(table_name, column)[column].dropna()

    # when
    time_of_day = tod_bucket(times)

    # then
    assert_label_ratio(f"T0-12 {table_name}.{column}", time_of_day, {
        "평일 18~24시": 40,
        "평일 9~18시": 20,
        "주말 12~24시": 25,
        "기타": 15,
    })


# ═════════════════════════════ given 도우미 ═════════════════════════════

TABLES = {
    "member": members,
    "workout_partner_request": partner_requests,
    "chat_room": rooms,
    "workout_request": workout_requests,     # chat_room_id는 DB에 없는 컬럼. chat_message_id로 chat_message에서 찾아 붙인 값
    "workout_history": histories,
    "review": reviews,
}


def table(name: str, *columns: str) -> pd.DataFrame:
    """SELECT columns FROM name"""
    return TABLES[name]()[list(columns)]


def chat_room_with_accepted_request() -> pd.DataFrame:
    """chat_room(created_at) + 두 참여자 사이의 ACCEPT 파트너 요청(responded_at). 수락한 요청이 없으면 responded_at은 NULL.

    같은 쌍의 ACCEPT가 여러 건이면 첫 건만 씀 (중복 자체는 T2-06이 검사).
    """
    room = table("chat_room", "chat_room_id", "created_at", "one", "two")      # one < two: chat_participant의 두 member_id
    request = table("workout_partner_request", "from_member_id", "to_member_id", "status", "responded_at")

    accepted = request[request.status == "ACCEPT"]
    accepted = pd.DataFrame({
        "one": np.minimum(accepted.from_member_id, accepted.to_member_id).astype("float64"),     # room과 같은 타입
        "two": np.maximum(accepted.from_member_id, accepted.to_member_id).astype("float64"),
        "responded_at": accepted.responded_at,
    }).drop_duplicates(["one", "two"])
    return room.merge(accepted, on=["one", "two"], how="left")


def read_text_columns(table_name: str, columns: list[str]):
    """테이블을 나눠 읽으며 (컬럼 이름, NULL을 뺀 문자열 값들)을 하나씩 돌려줌. 시각은 'YYYY-MM-DD HH:MM:SS'라 문자열로 비교 가능"""
    if not columns:
        return
    for chunk in iter_chunks(table_name, columns, dtype=dict.fromkeys(columns, "string")):
        for column in columns:
            yield column, chunk[column].dropna()


# ═════════════════════════════ then 도우미 ═════════════════════════════

def assert_no_rows(message: str, bad: pd.DataFrame):
    assert bad.empty, f"{message}: 위반 {len(bad):,}건\n{bad.head().to_string()}"


def assert_not_earlier(rows: pd.DataFrame, column: str, *, than: str):
    """column이 than보다 이른 행이 없어야 함 (같은 시각은 통과, NULL은 비교하지 않음)"""
    assert_no_rows(f"{column} < {than}", rows[rows[column] < rows[than]])


def assert_same(rows: pd.DataFrame, column: str, other: str):
    """두 컬럼이 다른 행이 없어야 함 (NULL이 있으면 다른 것으로 봄)"""
    assert_no_rows(f"{column} ≠ {other}", rows[~(rows[column] == rows[other])])


def assert_all_null(rows: pd.DataFrame, column: str):
    assert_no_rows(f"{column}이 NULL이 아님", rows[rows[column].notna()])


def assert_not_null(rows: pd.DataFrame, column: str):
    assert_no_rows(f"{column}이 NULL", rows[rows[column].isna()])


def assert_all_zero(bad: Counter):
    """항목별 위반 건수가 모두 0이어야 함"""
    fails = [f"{name} {count:,}건" for name, count in bad.items() if count > 0]
    assert not fails, "\n".join(fails)


def assert_ratio(title: str, values: pd.Series, ranges: list[tuple[str, float, float]]):
    """값을 (구간 이름, 어디까지, 비율%)로 나눠 비율이 맞아야 함. 첫 구간은 0부터, 끝 값은 그 구간에 포함"""
    labels = [label for label, _, _ in ranges]
    edges = [0] + [end for _, end, _ in ranges]
    fails = check_ratio(title, bucket(values, edges, labels), {label: percent for label, _, percent in ranges})
    assert not fails, "\n".join(fails)


def assert_label_ratio(title: str, labels: pd.Series, expected: dict[str, float]):
    """이름별 비율(%)이 맞아야 함. 허용 오차는 support.ratio_bounds (목표 5% 이상은 ±2%p)"""
    fails = check_ratio(title, labels.value_counts(), expected)
    assert not fails, "\n".join(fails)
