"""§0 전제·시각 규칙 (scenario-tests.md T0-01 ~ T0-12)

모든 테스트는 given(검사할 데이터) / when(규칙에 어긋난 행을 찾거나 비율을 셈) / then(기대 결과) 순서로 읽습니다.
"""
from collections import Counter

import numpy as np
import pandas as pd

from support import (
    DAY, HOUR, NOW, NOW_STR, START_STR, TS_FMT, bucket, check_ratio, ddl, histories, iter_chunks, members,
    partner_requests, reviews, rooms, tod_bucket, violations, workout_requests,
)

FUTURE_COLS = {"scheduled_at", "expires_at"}  # NOW 이후 허용 (사용자 결정 2026-12-20)


# ── then에서 쓰는 확인 함수 ──

def assert_no_rows(message: str, bad_rows: pd.DataFrame):
    """규칙에 어긋난 행이 하나도 없어야 통과"""
    assert bad_rows.empty, f"{message}: 위반 {len(bad_rows):,}건\n{bad_rows.head().to_string()}"


def assert_all_zero(bad_counts: Counter):
    """항목별 위반 건수가 모두 0이어야 통과"""
    fails = [f"{name} {n:,}건" for name, n in bad_counts.items() if n > 0]
    assert not fails, "\n".join(fails)


def assert_ratio(name: str, counts: pd.Series, expected: dict[str, float]):
    """구간별 비율(%)이 expected와 같아야 통과 (허용 오차 ±2%p, 5% 미만은 목표의 0.7~1.3배)"""
    fails = check_ratio(name, counts, expected)
    assert not fails, "\n".join(fails)


# ── given에서 쓰는 데이터 ──

def rooms_with_accepted_at() -> pd.DataFrame:
    """채팅방마다 두 참여자가 파트너 요청을 수락한 시각(accepted_at)을 붙임. 수락한 요청이 없으면 NULL.

    같은 쌍의 수락이 여러 건이면 첫 건만 씀 (중복 자체는 T2-06이 검사).
    """
    requests = partner_requests()
    accepted = requests[requests["status"] == "ACCEPT"]
    pairs = pd.DataFrame({
        "one": np.minimum(accepted["from_member_id"], accepted["to_member_id"]).astype("float64"),  # rooms()와 같은 타입
        "two": np.maximum(accepted["from_member_id"], accepted["to_member_id"]).astype("float64"),
        "accepted_at": accepted["responded_at"],
    }).drop_duplicates(["one", "two"])
    return rooms().merge(pairs, on=["one", "two"], how="left")


# ── 테스트 ──

def test_T0_01_event_times_within_operation_period():
    """발생 시각은 NOW−90일 이상 NOW 이하 (member.created_at 포함). scheduled_at, expires_at은 NOW 이후 허용."""
    # given: 모든 테이블의 시각 컬럼
    time_columns = {table: [name for name, type_, _ in columns if type_ == "datetime"]
                    for table, columns in ddl().items()}

    # when: 90일 전보다 이르거나 NOW보다 늦은 값을 셈 ('YYYY-MM-DD HH:MM:SS' 형식이라 문자열로 비교)
    bad = Counter()
    for table, columns in time_columns.items():
        if not columns:
            continue
        for chunk in iter_chunks(table, columns, dtype=dict.fromkeys(columns, "string")):
            for column in columns:
                times = chunk[column].dropna()
                bad[f"{table}.{column}: NOW−90일 이전"] += int((times < START_STR).sum())
                if column not in FUTURE_COLS:
                    bad[f"{table}.{column}: NOW 이후"] += int((times > NOW_STR).sum())

    # then: 하나도 없어야 함
    assert_all_zero(bad)


def test_T0_02_no_soft_delete_except_member_and_image():
    """member 외 모든 테이블 deleted_at NULL 100% (image 제외, T1-26)"""
    # given: deleted_at 컬럼이 있는 테이블 중 member와 image를 뺀 나머지
    tables = [table for table, columns in ddl().items()
              if "deleted_at" in [name for name, _, _ in columns] and table not in ("member", "image")]

    # when: deleted_at이 채워진 행을 셈
    bad = Counter()
    for table in tables:
        for chunk in iter_chunks(table, ["deleted_at"], dtype={"deleted_at": "string"}):
            bad[f"{table}.deleted_at NOT NULL"] += int(chunk["deleted_at"].notna().sum())

    # then: 하나도 없어야 함
    assert_all_zero(bad)


def test_T0_03_child_time_not_before_parent():
    """signup ≤ partner requested ≤ responded = chat_room.created ≤ 메시지·운동요청 시각 ≤ scheduled ≤ completed ≤ review.posted"""
    # given: 자식 데이터와, id로 찾을 수 있는 부모의 시각
    partner_request, room = partner_requests(), rooms_with_accepted_at()
    workout_request, history, review = workout_requests(), histories(), reviews()
    signup_at = members().set_index("member_id")["signup_at"]
    room_created_at = rooms().set_index("chat_room_id")["created_at"]
    completed_at = history.set_index("workout_history_id")["completed_at"]

    # when: 자식의 시각이 부모보다 이른 행을 찾음
    fails = []

    # 가입 ≤ 파트너 요청 (보낸 회원, 받은 회원 각각. 가입하지 않은 회원도 위반)
    for side in ("from_member_id", "to_member_id"):
        signed_up_before = partner_request[side].map(signup_at) <= partner_request["requested_at"]
        fails += violations(f"signup_at({side}) > 파트너 requested_at", ~signed_up_before, partner_request)

    # 파트너 요청 ≤ 응답
    fails += violations("파트너 requested_at > responded_at",
                        partner_request["responded_at"] < partner_request["requested_at"], partner_request)

    # 수락 ≤ 채팅방 생성
    fails += violations("ACCEPT responded_at > chat_room.created_at",
                        room["created_at"] < room["accepted_at"], room)

    # 채팅방 생성 ≤ 메시지 (메시지는 수억 건이라 나눠 읽음)
    early_messages = 0
    for message in iter_chunks("chat_message", ("chat_message_id", "chat_room_id", "sent_at")):
        sent_at = pd.to_datetime(message["sent_at"], format=TS_FMT)
        early_messages += int((sent_at < message["chat_room_id"].map(room_created_at)).sum())
    if early_messages > 0:
        fails.append(f"chat_message.sent_at < chat_room.created_at: 위반 {early_messages:,}건")

    # 채팅방 생성 ≤ 운동 요청
    fails += violations("workout_request.requested_at < chat_room.created_at",
                        workout_request["requested_at"] < workout_request["chat_room_id"].map(room_created_at),
                        workout_request)

    # 운동 요청 ≤ 운동 예정
    fails += violations("workout_request.scheduled_at < requested_at",
                        workout_request["scheduled_at"] < workout_request["requested_at"], workout_request)

    # 운동 예정 ≤ 운동 완료
    fails += violations("workout_history.completed_at < scheduled_at",
                        history["completed_at"] < history["scheduled_at"], history)

    # 운동 완료 ≤ 리뷰 작성
    fails += violations("review.posted_at < completed_at",
                        review["posted_at"] < review["workout_history_id"].map(completed_at), review)

    # then: 하나도 없어야 함
    assert not fails, "\n".join(fails)


def test_T0_04_signup_at_distribution():
    """가입 시점: 최근 30일 45 / 31~60일 33 / 61~90일 22"""
    # given: 회원의 가입 시각
    signup_at = members()["signup_at"].dropna()

    # when: 가입한 지 며칠 됐는지로 나눔
    days_ago = (NOW - signup_at) / DAY
    counts = bucket(days_ago, [0, 30, 60, np.inf], ["최근 30일", "31~60일", "61~90일"])

    # then
    assert_ratio("T0-04 signup_at", counts, {"최근 30일": 45, "31~60일": 33, "61~90일": 22})


def test_T0_05_partner_requested_at_distribution():
    """파트너 requested_at: 최근 7일 33 / 8~30일 37 / 31~90일 30"""
    # given: 파트너 요청을 보낸 시각
    requested_at = partner_requests()["requested_at"]

    # when: 요청한 지 며칠 됐는지로 나눔
    days_ago = (NOW - requested_at) / DAY
    counts = bucket(days_ago, [0, 7, 30, np.inf], ["최근 7일", "8~30일", "31~90일"])

    # then
    assert_ratio("T0-05 파트너 requested_at", counts, {"최근 7일": 33, "8~30일": 37, "31~90일": 30})


def test_T0_06_responded_at_delay_distribution():
    """responded_at: requested 후 ≤1h 30 / 1~24h 40 / 1~7일 30 (응답 있는 건만)"""
    # given: 응답이 있는 파트너 요청
    requests = partner_requests()
    answered = requests[requests["responded_at"].notna()]

    # when: 요청부터 응답까지 걸린 시간으로 나눔
    hours = (answered["responded_at"] - answered["requested_at"]) / HOUR
    counts = bucket(hours, [0, 1, 24, np.inf], ["≤1h", "1~24h", "1~7일"])

    # then
    assert_ratio("T0-06 responded_at 지연", counts, {"≤1h": 30, "1~24h": 40, "1~7일": 30})


def test_T0_07_expired_partner_request_has_no_responded_at():
    """EXPIRE 상태면 responded_at NULL"""
    # given: 파트너 요청
    requests = partner_requests()

    # when: 만료됐는데 응답 시각이 있는 요청을 찾음
    bad = requests[(requests["status"] == "EXPIRE") & requests["responded_at"].notna()]

    # then: 하나도 없어야 함
    assert_no_rows("EXPIRE인데 responded_at 있음", bad)


def test_T0_08_chat_room_created_at_equals_accept_responded_at():
    """chat_room.created_at = 대응 ACCEPT 요청의 responded_at (대응은 참여자 쌍으로 찾음)"""
    # given: 채팅방과, 두 참여자가 파트너 요청을 수락한 시각
    room = rooms_with_accepted_at()

    # when: 생성 시각이 수락 시각과 다른 채팅방을 찾음 (수락한 요청이 없는 채팅방도 포함)
    same = room["created_at"] == room["accepted_at"]
    bad = room[~same]

    # then: 하나도 없어야 함
    assert_no_rows("chat_room.created_at ≠ ACCEPT responded_at (대응 요청 없음 포함)", bad)


def test_T0_09_scheduled_at_delay_distribution():
    """scheduled_at: requested 후 ≤6h 20 / 6~24h 30 / 1~3일 35 / 3~7일 15"""
    # given: 운동 요청
    requests = workout_requests()

    # when: 요청부터 운동 예정까지의 시간으로 나눔
    hours = (requests["scheduled_at"] - requests["requested_at"]) / HOUR
    counts = bucket(hours, [0, 6, 24, 72, np.inf], ["≤6h", "6~24h", "1~3일", "3~7일"])

    # then
    assert_ratio("T0-09 scheduled_at 지연", counts, {"≤6h": 20, "6~24h": 30, "1~3일": 35, "3~7일": 15})


def test_T0_10_completed_at_delay_distribution():
    """completed_at: scheduled 후 ≤1h 40 / 1~6h 40 / 6~24h 20"""
    # given: 완료한 운동
    history = histories()

    # when: 운동 예정부터 완료까지 걸린 시간으로 나눔
    hours = (history["completed_at"] - history["scheduled_at"]) / HOUR
    counts = bucket(hours, [0, 1, 6, np.inf], ["≤1h", "1~6h", "6~24h"])

    # then
    assert_ratio("T0-10 completed_at 지연", counts, {"≤1h": 40, "1~6h": 40, "6~24h": 20})


def test_T0_11_review_posted_at_delay_distribution():
    """review.posted_at: completed 후 ≤24h 60 / 24~72h 25 / 3~14일 15 (NOW로 잘린 건 제외)"""
    # given: 완료한 지 14일이 지난 운동의 리뷰 (14일이 안 됐으면 늦은 리뷰가 아직 없어 비율이 치우치므로 제외)
    completed_at = histories().set_index("workout_history_id")["completed_at"]
    review = reviews()
    review = review.assign(completed_at=review["workout_history_id"].map(completed_at))
    review = review[review["completed_at"] <= NOW - 14 * DAY]

    # when: 운동 완료부터 리뷰 작성까지 걸린 시간으로 나눔
    hours = (review["posted_at"] - review["completed_at"]) / HOUR
    counts = bucket(hours, [0, 24, 72, np.inf], ["≤24h", "24~72h", "3~14일"])

    # then
    assert_ratio("T0-11 review.posted_at 지연", counts, {"≤24h": 60, "24~72h": 25, "3~14일": 15})


def test_T0_12_time_of_day_distribution():
    """부모 없이 정해지는 시각(member.signup_at, 파트너 requested_at, 운동 요청 requested_at)의 시간대:
    평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15. 각 시각을 따로 판정."""
    # given: 부모 없이 정해지는 세 가지 시각
    times = {
        "member.signup_at": members()["signup_at"].dropna(),
        "workout_partner_request.requested_at": partner_requests()["requested_at"],
        "workout_request.requested_at": workout_requests()["requested_at"],
    }

    # when: 시각마다 따로 시간대로 나눠 비율을 비교함
    expected = {"평일 18~24시": 40, "평일 9~18시": 20, "주말 12~24시": 25, "기타": 15}
    fails = []
    for name, time in times.items():
        fails += check_ratio(f"T0-12 {name}", tod_bucket(time).value_counts(), expected)

    # then: 세 가지 모두 맞아야 함
    assert not fails, "\n".join(fails)
