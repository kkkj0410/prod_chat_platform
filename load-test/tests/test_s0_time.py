"""§0 전제·시각 규칙 (scenario-tests.md T0-01 ~ T0-12)"""
import numpy as np
import pandas as pd

from support import (
    DAY, HOUR, NOW, NOW_STR, START_STR, TS_FMT, bucket, check_ratio, ddl, histories, iter_chunks, members,
    partner_requests, reviews, rooms, tod_bucket, violations, workout_requests,
)

FUTURE_COLS = {"scheduled_at", "expires_at"}  # NOW 이후 허용 (사용자 결정 2026-12-20)


def accept_pairs() -> pd.DataFrame:
    """ACCEPT 요청의 (one, two) 쌍 → responded_at. 같은 쌍 ACCEPT 중복은 T2-06 소관이라 첫 건만 씀."""
    pr = partner_requests()
    a = pr[pr["status"] == "ACCEPT"]
    return pd.DataFrame({
        "one": np.minimum(a["from_member_id"], a["to_member_id"]).astype("float64"),  # rooms()의 one/two와 같은 타입
        "two": np.maximum(a["from_member_id"], a["to_member_id"]).astype("float64"),
        "responded_at": a["responded_at"],
    }).drop_duplicates(["one", "two"])


def test_T0_01_event_times_within_operation_period():
    """발생 시각은 NOW−90일 이상 NOW 이하 (member.created_at 포함). scheduled_at, expires_at은 NOW 이후 허용."""
    fails = []
    for table, columns in ddl().items():
        dt_cols = [c for c, t, _ in columns if t == "datetime"]
        if not dt_cols:
            continue
        bad_low = dict.fromkeys(dt_cols, 0)
        bad_high = dict.fromkeys(dt_cols, 0)
        for chunk in iter_chunks(table, dt_cols, dtype=dict.fromkeys(dt_cols, "string")):
            for c in dt_cols:  # 'YYYY-MM-DD HH:MM:SS' 고정 형식이라 문자열 비교로 판정
                v = chunk[c].dropna()
                bad_low[c] += int((v < START_STR).sum())
                if c not in FUTURE_COLS:
                    bad_high[c] += int((v > NOW_STR).sum())
        fails += [f"{table}.{c}: NOW−90일 이전 {n:,}건" for c, n in bad_low.items() if n]
        fails += [f"{table}.{c}: NOW 이후 {n:,}건" for c, n in bad_high.items() if n]
    assert not fails, "\n".join(fails)


def test_T0_02_no_soft_delete_except_member_and_image():
    """member 외 모든 테이블 deleted_at NULL 100% (image 제외, T1-26)"""
    fails = []
    for table, columns in ddl().items():
        if table in ("member", "image") or "deleted_at" not in {c for c, _, _ in columns}:
            continue
        n = sum(int(c["deleted_at"].notna().sum())
                for c in iter_chunks(table, ["deleted_at"], dtype={"deleted_at": "string"}))
        if n:
            fails.append(f"{table}.deleted_at NOT NULL {n:,}건")
    assert not fails, "\n".join(fails)


def test_T0_03_child_time_not_before_parent():
    """signup ≤ partner requested ≤ responded = chat_room.created ≤ 메시지·운동요청 시각 ≤ scheduled ≤ completed ≤ review.posted"""
    fails = []
    signup = members().set_index("member_id")["signup_at"]
    pr = partner_requests()
    for side in ("from_member_id", "to_member_id"):
        s = pr[side].map(signup)
        fails += violations(f"signup_at({side}) > 파트너 requested_at", ~(s <= pr["requested_at"]), pr)
    has_resp = pr["responded_at"].notna()
    fails += violations("파트너 requested_at > responded_at",
                        has_resp & (pr["responded_at"] < pr["requested_at"]), pr)

    rm = rooms().merge(accept_pairs(), on=["one", "two"], how="left")
    fails += violations("ACCEPT responded_at > chat_room.created_at",
                        rm["responded_at"] > rm["created_at"], rm)

    room_created = rooms().set_index("chat_room_id")["created_at"]
    bad_msg = 0
    for c in iter_chunks("chat_message", ("chat_message_id", "chat_room_id", "sent_at")):
        bad_msg += int((pd.to_datetime(c["sent_at"], format=TS_FMT) < c["chat_room_id"].map(room_created)).sum())
    if bad_msg:
        fails.append(f"chat_message.sent_at < chat_room.created_at: 위반 {bad_msg:,}건")

    wr = workout_requests()
    fails += violations("workout_request.requested_at < chat_room.created_at",
                        wr["requested_at"] < wr["chat_room_id"].map(room_created), wr)
    fails += violations("workout_request.scheduled_at < requested_at", wr["scheduled_at"] < wr["requested_at"], wr)

    h = histories()
    fails += violations("workout_history.completed_at < scheduled_at", h["completed_at"] < h["scheduled_at"], h)

    rv = reviews()
    completed = h.set_index("workout_history_id")["completed_at"]
    fails += violations("review.posted_at < completed_at", rv["posted_at"] < rv["workout_history_id"].map(completed), rv)
    assert not fails, "\n".join(fails)


def test_T0_04_signup_at_distribution():
    """가입 시점: 최근 30일 45 / 31~60일 33 / 61~90일 22"""
    s = members()["signup_at"].dropna()
    counts = bucket((NOW - s) / DAY, [0, 30, 60, np.inf], ["최근 30일", "31~60일", "61~90일"])
    fails = check_ratio("T0-04 signup_at", counts, {"최근 30일": 45, "31~60일": 33, "61~90일": 22})
    assert not fails, "\n".join(fails)


def test_T0_05_partner_requested_at_distribution():
    """파트너 requested_at: 최근 7일 33 / 8~30일 37 / 31~90일 30"""
    r = partner_requests()["requested_at"]
    counts = bucket((NOW - r) / DAY, [0, 7, 30, np.inf], ["최근 7일", "8~30일", "31~90일"])
    fails = check_ratio("T0-05 파트너 requested_at", counts, {"최근 7일": 33, "8~30일": 37, "31~90일": 30})
    assert not fails, "\n".join(fails)


def test_T0_06_responded_at_delay_distribution():
    """responded_at: requested 후 ≤1h 30 / 1~24h 40 / 1~7일 30 (응답 있는 건만)"""
    pr = partner_requests()
    pr = pr[pr["responded_at"].notna()]
    counts = bucket((pr["responded_at"] - pr["requested_at"]) / HOUR, [0, 1, 24, np.inf], ["≤1h", "1~24h", "1~7일"])
    fails = check_ratio("T0-06 responded_at 지연", counts, {"≤1h": 30, "1~24h": 40, "1~7일": 30})
    assert not fails, "\n".join(fails)


def test_T0_07_expired_partner_request_has_no_responded_at():
    """EXPIRE 상태면 responded_at NULL"""
    pr = partner_requests()
    fails = violations("EXPIRE인데 responded_at 있음", (pr["status"] == "EXPIRE") & pr["responded_at"].notna(), pr)
    assert not fails, "\n".join(fails)


def test_T0_08_chat_room_created_at_equals_accept_responded_at():
    """chat_room.created_at = 대응 ACCEPT 요청의 responded_at (대응은 참여자 쌍으로 찾음)"""
    rm = rooms().merge(accept_pairs(), on=["one", "two"], how="left")
    fails = violations("chat_room.created_at ≠ ACCEPT responded_at (대응 요청 없음 포함)",
                       ~(rm["created_at"] == rm["responded_at"]), rm)
    assert not fails, "\n".join(fails)


def test_T0_09_scheduled_at_delay_distribution():
    """scheduled_at: requested 후 ≤6h 20 / 6~24h 30 / 1~3일 35 / 3~7일 15"""
    wr = workout_requests()
    counts = bucket((wr["scheduled_at"] - wr["requested_at"]) / HOUR, [0, 6, 24, 72, np.inf],
                    ["≤6h", "6~24h", "1~3일", "3~7일"])
    fails = check_ratio("T0-09 scheduled_at 지연", counts, {"≤6h": 20, "6~24h": 30, "1~3일": 35, "3~7일": 15})
    assert not fails, "\n".join(fails)


def test_T0_10_completed_at_delay_distribution():
    """completed_at: scheduled 후 ≤1h 40 / 1~6h 40 / 6~24h 20"""
    h = histories()
    counts = bucket((h["completed_at"] - h["scheduled_at"]) / HOUR, [0, 1, 6, np.inf], ["≤1h", "1~6h", "6~24h"])
    fails = check_ratio("T0-10 completed_at 지연", counts, {"≤1h": 40, "1~6h": 40, "6~24h": 20})
    assert not fails, "\n".join(fails)


def test_T0_11_review_posted_at_delay_distribution():
    """review.posted_at: completed 후 ≤24h 60 / 24~72h 25 / 3~14일 15 (NOW로 잘린 건 제외)

    'NOW로 잘린 건 제외': 14일 지연까지 모두 NOW 이전에 들어가는 history(completed_at ≤ NOW−14일)의 리뷰만 셈.
    """
    rv = reviews()
    completed = histories().set_index("workout_history_id")["completed_at"]
    rv = rv.assign(completed_at=rv["workout_history_id"].map(completed))
    rv = rv[rv["completed_at"] <= NOW - 14 * DAY]
    counts = bucket((rv["posted_at"] - rv["completed_at"]) / HOUR, [0, 24, 72, np.inf], ["≤24h", "24~72h", "3~14일"])
    fails = check_ratio("T0-11 review.posted_at 지연", counts, {"≤24h": 60, "24~72h": 25, "3~14일": 15})
    assert not fails, "\n".join(fails)


def test_T0_12_time_of_day_distribution():
    """부모 없이 정해지는 시각(member.signup_at, 파트너 requested_at, 운동 요청 requested_at)의 시간대:
    평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15. 각 시각을 따로 판정."""
    target = {"평일 18~24시": 40, "평일 9~18시": 20, "주말 12~24시": 25, "기타": 15}
    sources = {
        "member.signup_at": members()["signup_at"].dropna(),
        "workout_partner_request.requested_at": partner_requests()["requested_at"],
        "workout_request.requested_at": workout_requests()["requested_at"],
    }
    fails = []
    for name, ts in sources.items():
        fails += check_ratio(f"T0-12 {name}", tod_bucket(ts).value_counts(), target)
    assert not fails, "\n".join(fails)
