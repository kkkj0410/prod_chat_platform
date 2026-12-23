"""§4 workout_request → chat_notice_message → workout_history (scenario-tests.md T4-01 ~ T4-14)"""
from functools import lru_cache

import numpy as np
import pandas as pd

from support import (
    DAY, MSG_TYPE, NOW, check_ratio, histories, load, message_index, report, room_arrays, violations,
    workout_requests,
)

VALID_PATHS = {
    ("PENDING",), ("PENDING", "ACCEPT"), ("PENDING", "ACCEPT", "COMPLETE"),
    ("PENDING", "REJECT"), ("PENDING", "CANCEL"), ("PENDING", "EXPIRE"),
}
NOTICE_TYPE = {s: f"WORKOUT_REQUEST_{s}" for s in ("ACCEPT", "COMPLETE", "EXPIRE", "REJECT", "CANCEL")}


@lru_cache(maxsize=None)
def snapshots() -> pd.DataFrame:
    """스냅샷을 요청별 (snapshot_created_at, id) 순으로 정렬"""
    s = load("workout_request_snapshot",
             ("workout_request_snapshot_id", "workout_request_id", "status", "snapshot_created_at"),
             dates=("snapshot_created_at",), cats=("status",))
    return s.sort_values(["workout_request_id", "snapshot_created_at", "workout_request_snapshot_id"])


@lru_cache(maxsize=None)
def notices() -> pd.DataFrame:
    """chat_notice_message + NOTICE 메시지의 방"""
    n = load("chat_notice_message", ("chat_notice_message_id", "chat_message_id", "workout_history_id", "type"),
             cats=("type",))
    mi = message_index()
    mid = n["chat_message_id"].to_numpy()
    ok = (mid > 0) & (mid < len(mi["room"]))
    room = np.full(len(n), -1, np.int64)
    room[ok] = mi["room"][mid[ok]]
    return n.assign(chat_room_id=room)


# ── workout_request ──

def test_T4_01_request_message_one_to_one():
    """workout_request와 WORKOUT_REQUEST 메시지 1:1 (chat_message_id 유일, 타입 일치)"""
    wr, mi = workout_requests(), message_index()
    mid = wr["chat_message_id"].to_numpy()
    ok = (mid > 0) & (mid < len(mi["type"]))
    typ = np.zeros(len(wr), np.int8)
    typ[ok] = mi["type"][mid[ok]]
    fails = violations("chat_message_id 중복", wr["chat_message_id"].duplicated(keep=False), wr)
    fails += violations("메시지 타입 ≠ WORKOUT_REQUEST", pd.Series(typ != MSG_TYPE["WORKOUT_REQUEST"]), wr)
    n_msg = int((mi["type"] == MSG_TYPE["WORKOUT_REQUEST"]).sum())
    if n_msg != wr["chat_message_id"].nunique():
        fails.append(f"WORKOUT_REQUEST 메시지 {n_msg:,}건 ≠ 요청이 가리키는 메시지 {wr['chat_message_id'].nunique():,}건")
    assert not fails, "\n".join(fails)


def test_T4_02_status_ratio():
    """상태 COMPLETE 33 / EXPIRE 22 / REJECT 17 / ACCEPT 13 / CANCEL 11 / PENDING 4"""
    fails = check_ratio("T4-02 운동 요청 상태", workout_requests()["status"].value_counts(),
                        {"COMPLETE": 33, "EXPIRE": 22, "REJECT": 17, "ACCEPT": 13, "CANCEL": 11, "PENDING": 4})
    assert not fails, "\n".join(fails)


def test_T4_03_pending_recent_expire_old():
    """PENDING은 모두 requested_at이 NOW−24h 이내, EXPIRE는 모두 24h 초과"""
    wr = workout_requests()
    age = NOW - wr["requested_at"]
    fails = violations("PENDING인데 24h 초과", (wr["status"] == "PENDING") & (age > DAY), wr)
    fails += violations("EXPIRE인데 24h 이내", (wr["status"] == "EXPIRE") & (age <= DAY), wr)
    assert not fails, "\n".join(fails)


def test_T4_04_accept_is_future():
    """ACCEPT는 모두 scheduled_at > NOW"""
    wr = workout_requests()
    fails = violations("ACCEPT인데 scheduled_at ≤ NOW", (wr["status"] == "ACCEPT") & (wr["scheduled_at"] <= NOW), wr)
    assert not fails, "\n".join(fails)


def test_T4_05_request_members_are_room_participants():
    """from/to는 해당 방의 두 참여자"""
    wr, ra = workout_requests(), room_arrays()
    room = wr["chat_room_id"].clip(lower=0).to_numpy()
    one, two = ra["one"][room], ra["two"][room]
    a = np.minimum(wr["from_member_id"], wr["to_member_id"]).to_numpy()
    b = np.maximum(wr["from_member_id"], wr["to_member_id"]).to_numpy()
    fails = violations("from/to ≠ 방 참여자 쌍", pd.Series((a != one) | (b != two)), wr)
    assert not fails, "\n".join(fails)


def test_T4_06_location_pool_per_gu():
    """location은 거주 구 기반 장소명, 구당 종류 30~50개 (요청자 from_member의 거주 구로 묶음)"""
    wr = workout_requests()
    addr = load("address", ("member_id", "si_gun_gu"), cats=("si_gun_gu",)).drop_duplicates("member_id")
    gu = wr["from_member_id"].map(addr.set_index("member_id")["si_gun_gu"])
    kinds = wr.assign(gu=gu).groupby("gu", observed=True)["location"].nunique()
    report("T4-06 구당 location 종류", kinds.describe().round(1).to_string())
    bad = kinds[(kinds < 30) | (kinds > 50)]
    assert bad.empty, f"location 종류가 30~50개 밖인 구\n{bad.to_string()}"


# ── snapshot ──

def test_T4_07_snapshot_count_and_first_pending():
    """요청당 스냅샷 평균 약 2.3행(산출), 첫 스냅샷은 PENDING(불변식)"""
    s = snapshots()
    n = s.groupby("workout_request_id").size().reindex(workout_requests()["workout_request_id"], fill_value=0)
    report("T4-07 요청당 스냅샷 평균 (산출)", f"{n.mean():.3f} (목표 약 2.3)")
    first = s.groupby("workout_request_id")["status"].first()
    fails = violations("스냅샷 없는 요청", n == 0, n.rename("스냅샷 수").to_frame())
    fails += violations("첫 스냅샷 ≠ PENDING", first != "PENDING", first.to_frame())
    assert not fails, "\n".join(fails)


def test_T4_08_last_snapshot_matches_status():
    """마지막 스냅샷 status = workout_request.status"""
    last = snapshots().groupby("workout_request_id")["status"].last().astype(str)
    wr = workout_requests().set_index("workout_request_id")["status"].astype(str)
    df = pd.DataFrame({"요청": wr, "마지막 스냅샷": last.reindex(wr.index)})
    fails = violations("마지막 스냅샷 ≠ 요청 상태", df["요청"] != df["마지막 스냅샷"], df)
    assert not fails, "\n".join(fails)


def test_T4_09_valid_transitions():
    """상태 전이가 유효함 (PENDING→ACCEPT→COMPLETE, PENDING→REJECT/CANCEL/EXPIRE만), EXPIRE·CANCEL은 ACCEPT 이전에만"""
    paths = snapshots().groupby("workout_request_id")["status"].agg(lambda s: tuple(s.astype(str)))
    bad = paths[~paths.isin(VALID_PATHS)]
    assert bad.empty, f"유효하지 않은 전이 {len(bad):,}건\n{bad.value_counts().head(10).to_string()}"


# ── chat_notice_message ──

def transitions() -> pd.DataFrame:
    """첫 스냅샷(PENDING)을 뺀 상태 전이 + 요청의 방"""
    s = snapshots()
    t = s[s.groupby("workout_request_id").cumcount() > 0]
    room = workout_requests().set_index("workout_request_id")["chat_room_id"]
    return pd.DataFrame({"chat_room_id": t["workout_request_id"].map(room).to_numpy(),
                         "type": t["status"].astype(str).map(NOTICE_TYPE).fillna("전이 아님").to_numpy()})


def test_T4_10_notice_per_transition():
    """상태 전이 1건당 notice 1행(불변식: 방·type별 건수 일치), 요청 100건당 약 129행(산출)"""
    n = notices()
    exp = transitions().groupby(["chat_room_id", "type"]).size()
    act = n.assign(type=n["type"].astype(str)).groupby(["chat_room_id", "type"]).size()
    diff = pd.concat([exp.rename("전이"), act.rename("notice")], axis=1).fillna(0)
    bad = diff[diff["전이"] != diff["notice"]]
    report("T4-10 요청 100건당 notice (산출)", f"{len(n) / max(len(workout_requests()), 1) * 100:.1f}행 (목표 약 129)")
    assert bad.empty, f"(방, type)별 전이 수 ≠ notice 수: {len(bad):,}개\n{bad.head(10).to_string()}"


def test_T4_11_notice_type_ratio():
    """type 비율 ACCEPT 35.7 / COMPLETE 25.6 / EXPIRE 17.1 / REJECT 13.2 / CANCEL 8.5"""
    target = {NOTICE_TYPE["ACCEPT"]: 35.7, NOTICE_TYPE["COMPLETE"]: 25.6, NOTICE_TYPE["EXPIRE"]: 17.1,
              NOTICE_TYPE["REJECT"]: 13.2, NOTICE_TYPE["CANCEL"]: 8.5}
    fails = check_ratio("T4-11 notice type", notices()["type"].value_counts(), target)
    assert not fails, "\n".join(fails)


def test_T4_12_only_complete_has_history():
    """COMPLETE만 workout_history_id NOT NULL, 그 history와 같은 방"""
    n = notices()
    comp = n["type"] == NOTICE_TYPE["COMPLETE"]
    fails = violations("COMPLETE인데 workout_history_id NULL", comp & n["workout_history_id"].isna(), n)
    fails += violations("COMPLETE 아닌데 workout_history_id 있음", ~comp & n["workout_history_id"].notna(), n)
    h_room = histories().set_index("workout_history_id")["chat_room_id"]
    c = n[comp & n["workout_history_id"].notna()]
    fails += violations("notice의 방 ≠ history의 방", c["workout_history_id"].map(h_room) != c["chat_room_id"], c)
    assert not fails, "\n".join(fails)


# ── workout_history ──

def test_T4_13_history_per_complete():
    """history 건수 = COMPLETE 요청 건수, 1:1"""
    h, wr = histories(), workout_requests()
    complete = set(wr.loc[wr["status"] == "COMPLETE", "workout_request_id"])
    fails = violations("workout_request_id 중복", h["workout_request_id"].duplicated(keep=False), h)
    fails += violations("COMPLETE가 아닌 요청을 가리킴", ~h["workout_request_id"].isin(complete), h)
    missing = len(complete - set(h["workout_request_id"]))
    if missing:
        fails.append(f"history가 없는 COMPLETE 요청 {missing:,}건")
    assert not fails, "\n".join(fails)


def test_T4_14_history_members_and_room():
    """member_one_id < member_two_id, chat_room_id가 요청의 방과 일치"""
    h = histories()
    room = workout_requests().set_index("workout_request_id")["chat_room_id"]
    fails = violations("member_one_id ≥ member_two_id", h["member_one_id"] >= h["member_two_id"], h)
    fails += violations("chat_room_id ≠ 요청의 방", h["workout_request_id"].map(room) != h["chat_room_id"], h)
    assert not fails, "\n".join(fails)
