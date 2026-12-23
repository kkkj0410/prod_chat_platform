"""§8 DDL 공통 (scenario-tests.md T8-01 ~ T8-06). 근거는 schema.sql뿐입니다."""
from functools import lru_cache

import numpy as np
import pandas as pd

from support import (
    ACTIVE, csv_path, ddl, ids_with_status, iter_chunks, load, message_index, report, violations,
)

# T8-05: schema.sql 코멘트에 적힌 값 집합 (notification.type은 DDL 코멘트가 없어 T6-01에서 검사)
ENUMS = {
    "member": {
        "role": {"USER", "ADMIN"}, "provider": {"APPLE", "KAKAO", "GOOGLE"}, "gender": {"MALE", "FEMALE"},
        "workout_goal": {"WEIGHT_LOSS", "STRENGTH_GAIN", "ENDURANCE", "BODY_CORRECTION", "STRESS_RELIEF",
                         "PERFORMANCE_GOAL", "HEALTH_MAINTENANCE"},
        "workout_style": {"CARDIO", "STRENGTH", "TENSION", "BALANCE", "PERFORMANCE", "PARTNER"},
        "workout_experience": {"JUST_STARTED", "UNDER_ONE_YEAR", "ONE_TO_THREE_YEARS", "FOUR_TO_SIX_YEARS",
                               "OVER_SEVEN_YEARS"},
    },
    "address": {"si_do": {"서울", "부산", "인천", "대구", "대전", "광주", "울산", "세종특별자치시", "경기", "충북", "충남",
                          "전남", "전북특별자치도", "경북", "경남", "강원특별자치도", "제주특별자치도"}},
    "workout_time": {"name": {f"{d}_{t}" for d in ("WEEKDAY", "WEEKEND") for t in ("DAWN", "MORNING", "AFTERNOON", "EVENING")}},
    "term": {"name": {"AGE_OVER_14", "PRIVACY_POLICY", "TERMS_OF_SERVICE", "LOCATION_SERVICE"}},
    "member_image": {"type": {"PROFILE", "WORKOUT"}},
    "fcm_token": {"status": {"ACTIVE", "INVALID", "REVOKED"}, "platform": {"ANDROID", "IOS"}},
    "refresh_token": {"status": {"ACTIVE", "REVOKED", "EXPIRED"}},
    "workout_partner_request": {"status": {"PENDING", "REJECT", "CANCEL", "ACCEPT", "EXPIRE"},
                                "content": {"BURN", "ONE_MORE_SET", "SEAT", "TOGETHER", "CHALLENGE", "LIGHT"}},
    "chat_room": {"type": {"PRIVATE", "OPEN"}},
    "chat_message": {"type": {"TEXT", "WORKOUT_REQUEST", "NOTICE"}},
    "workout_request": {"status": {"PENDING", "ACCEPT", "REJECT", "CANCEL", "COMPLETE", "EXPIRE"}},
    "workout_request_snapshot": {"status": {"PENDING", "ACCEPT", "REJECT", "CANCEL", "COMPLETE", "EXPIRE"}},
    "chat_notice_message": {"type": {"WORKOUT_REQUEST_ACCEPT", "WORKOUT_REQUEST_CANCEL", "WORKOUT_REQUEST_REJECT",
                                     "WORKOUT_REQUEST_EXPIRE", "WORKOUT_REQUEST_COMPLETE"}},
    "review": {"type": {"GOOD", "NORMAL", "BAD"}},
    "review_reminder_log": {"type": {"REVIEW_24H"}},
    "report": {"target_type": {"MEMBER", "CHAT_ROOM"}},
    "report_reason": {"target_type": {"MEMBER", "CHAT_ROOM"}},
    "banner": {"banner_type": {"APP_FEEDBACK"}, "display_status": {"ACTIVE", "INACTIVE"}},
    "app_feedback": {"coupon_status": {"NOT_ELIGIBLE", "PENDING", "ISSUED"}},
    "workout_reward_claim": {"coupon_status": {"PENDING", "ISSUED"},
                             "coupon_type": {"BAEMIN", "NAVER_PAY", "COUPANG", "GS25", "EMART", "STARBUCKS"}},
    "api_stat": {"method": {"GET", "POST", "DELETE", "PATCH"}},
}


def fk_target(table: str, col: str) -> str | None:
    """*_id 컬럼이 가리키는 테이블. 자기 PK·참조 테이블이 없는 컬럼(provider_id, device_id 등)은 None."""
    if not col.endswith("_id") or col == f"{table}_id":
        return None
    if col in ("member_one_id", "member_two_id"):
        return "member"
    name = col[:-3]
    for prefix in ("from_", "to_"):
        name = name.removeprefix(prefix)
    return name if name in ddl() else None


@lru_cache(maxsize=None)
def id_exists(table: str) -> np.ndarray:
    """table PK를 인덱스로 하는 존재 여부 배열"""
    if table == "chat_message":
        return message_index()["type"] > 0
    ids = load(table, (f"{table}_id",))[f"{table}_id"].to_numpy(np.int64)
    out = np.zeros(int(ids.max()) + 1 if len(ids) else 1, bool)
    out[ids] = True
    return out


def test_T8_01_csv_columns_match_ddl():
    """CSV 컬럼 집합 = DDL 컬럼 집합 (가상 컬럼 `_active_check` 제외)"""
    fails = []
    for table, cols in ddl().items():
        header = set(pd.read_csv(csv_path(table), nrows=0).columns)
        want = {c for c, _, _ in cols}
        if header != want:
            fails.append(f"{table}: CSV에만 {sorted(header - want)} / DDL에만 {sorted(want - header)}")
    assert not fails, "\n".join(fails)


def test_T8_02_not_null():
    """NOT NULL 컬럼에 NULL 없음"""
    fails = []
    for table, cols in ddl().items():
        nn = [c for c, _, nullable in cols if not nullable]
        bad = dict.fromkeys(nn, 0)
        for c in iter_chunks(table, nn, dtype="string"):
            for col in nn:
                bad[col] += int(c[col].isna().sum())
        fails += [f"{table}.{col}: NULL {n:,}건" for col, n in bad.items() if n]
    assert not fails, "\n".join(fails)


def test_T8_03_foreign_keys_exist():
    """모든 FK 성격 컬럼(`*_id`)이 참조 테이블에 존재"""
    fails, skipped = [], []
    for table, cols in ddl().items():
        fks = {c: fk_target(table, c) for c, _, _ in cols if c.endswith("_id") and c != f"{table}_id"}
        skipped += [f"{table}.{c}" for c, t in fks.items() if t is None]
        fks = {c: t for c, t in fks.items() if t}
        if not fks:
            continue
        bad = dict.fromkeys(fks, 0)
        for chunk in iter_chunks(table, list(fks)):
            for col, target in fks.items():
                v = chunk[col].dropna().to_numpy(np.int64)
                ex = id_exists(target)
                inside = (v >= 0) & (v < len(ex))
                bad[col] += int((~inside).sum()) + int((~ex[v[inside]]).sum())
        fails += [f"{table}.{col} → {fks[col]}: 없는 id {n:,}건" for col, n in bad.items() if n]
    report("T8-03 참조 테이블이 없어 건너뛴 *_id 컬럼", ", ".join(skipped) or "없음")
    assert not fails, "\n".join(fails)


def test_T8_04_value_ranges():
    """값 범위: height 0~300, weight 0~200, nickname ≤ 10자, review.content ≤ 500자, rating 1~5, score 0~100"""
    fails = []
    for c in iter_chunks("member", ("member_id", "height", "weight", "nickname"), dtype={"nickname": "string"}):
        fails += violations("member.height 0~300 밖", (c["height"] < 0) | (c["height"] > 300), c)
        fails += violations("member.weight 0~200 밖", (c["weight"] < 0) | (c["weight"] > 200), c)
        fails += violations("member.nickname 10자 초과", c["nickname"].str.len().fillna(0) > 10, c)
    rv = load("review", ("review_id", "content", "score"))
    fails += violations("review.content 500자 초과", rv["content"].astype("string").str.len().fillna(0) > 500, rv)
    fails += violations("review.score 0~100 밖", (rv["score"] < 0) | (rv["score"] > 100), rv)
    f = load("app_feedback", ("app_feedback_id", "rating"))
    fails += violations("app_feedback.rating 1~5 밖", (f["rating"] < 1) | (f["rating"] > 5), f)
    assert not fails, "\n".join(fails)


def test_T8_05_enum_values():
    """enum 컬럼 값이 코멘트에 적힌 값 집합 안에 있음"""
    fails = []
    for table, cols in ENUMS.items():
        seen = {col: set() for col in cols}
        for c in iter_chunks(table, list(cols), dtype=dict.fromkeys(cols, "category")):
            for col in cols:
                seen[col] |= set(c[col].dropna().unique())
        fails += [f"{table}.{col}: 허용 밖 값 {sorted(seen[col] - allowed)}"
                  for col, allowed in cols.items() if seen[col] - allowed]
    assert not fails, "\n".join(fails)


def test_T8_06_active_member_provider_unique():
    """활성 회원 중 (provider_id, provider) 중복 없음"""
    m = load("member", ("member_id", "provider", "provider_id"))
    m = m[m["member_id"].isin(ids_with_status(ACTIVE)) & m["provider_id"].notna()]
    fails = violations("활성 회원 (provider_id, provider) 중복", m.duplicated(["provider_id", "provider"], keep=False), m)
    assert not fails, "\n".join(fails)
