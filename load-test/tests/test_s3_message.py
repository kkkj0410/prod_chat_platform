"""§3 chat_message (scenario-tests.md T3-01 ~ T3-15)

메시지 단위 검사는 support.message_index()(chat_message_id 인덱스 배열)를 씁니다. 전체 규모에서 약 3.5GB 메모리 필요
(사용자 결정 2026-12-23).
"""
from functools import lru_cache

import numpy as np
import pandas as pd

from support import (
    DAY, MSG_TYPE, NOW, START_SEC, check_ratio, iter_chunks, load, message_index, report, room_arrays, room_text_counts,
    rooms, to_sec, violations, workout_requests,
)

GRADES = ["휴면", "저활성", "중활성", "고활성", "초고활성"]
TEXT_EDGES = [0, 2, 10, 40, 200, 2000]          # TEXT 건수 구간 (오른쪽 끝 포함)
WR_RANGE = {"휴면": (0, 0), "저활성": (0, 1), "중활성": (1, 3), "고활성": (3, 10), "초고활성": (10, 30)}
NOW_OFF = int(NOW.value // 10**9) - START_SEC
WEEK = 7 * 86400


def room_grade() -> pd.Series:
    """T3-01 TEXT 건수로 정한 방 등급 (2000건 초과는 '등급 밖')"""
    t = room_text_counts()
    g = pd.cut(t, [-1, *TEXT_EDGES[1:]], labels=GRADES)
    return g.cat.add_categories("등급 밖").fillna("등급 밖")


def room_wr_counts() -> pd.Series:
    wr = workout_requests()
    return wr.groupby("chat_room_id").size().reindex(rooms()["chat_room_id"], fill_value=0)


def pair_key(room: np.ndarray, member: np.ndarray) -> np.ndarray:
    """(방, 회원) 쌍 키 = room*2 + (회원이 작은 쪽 참여자인지)"""
    return room.astype(np.int64) * 2 + (member == room_arrays()["one"][room])


# ── 방 등급 ──

def test_T3_01_room_grade_ratio():
    """방별 TEXT 건수 구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)으로 나눈 방 비율 30 / 35 / 25 / 9 / 1"""
    fails = check_ratio("T3-01 방 등급", room_grade().value_counts(),
                        {"휴면": 30, "저활성": 35, "중활성": 25, "고활성": 9, "초고활성": 1})
    assert not fails, "\n".join(fails)


def test_T3_02_workout_requests_per_grade():
    """방 등급별 운동 요청 수가 구간 안: 휴면 0 / 저 0~1 / 중 1~3 / 고 3~10 / 초고 10~30"""
    g, n = room_grade(), room_wr_counts()
    fails = []
    for grade, (lo, hi) in WR_RANGE.items():
        sel = n[g == grade]
        fails += violations(f"{grade} 방 운동 요청 수 {lo}~{hi} 밖", (sel < lo) | (sel > hi),
                            sel.rename("운동 요청 수").to_frame())
    assert not fails, "\n".join(fails)


def test_T3_03_young_room_wr_cap():
    """생성 7일 미만 방은 운동 요청 수가 중활성 상한(3) 이하"""
    r = rooms().set_index("chat_room_id")
    young = r.index[(NOW - r["created_at"]) < 7 * DAY]
    n = room_wr_counts().reindex(young)
    fails = violations("생성 7일 미만 방 운동 요청 > 3", n > 3, n.rename("운동 요청 수").to_frame())
    assert not fails, "\n".join(fails)


def test_T3_04_speaker_ratio():
    """방 안 TEXT 발화자 A:B ≈ 60:40 (전체 TEXT 중 방마다 많이 보낸 쪽이 보낸 비중)"""
    mi = message_index()
    t = mi["type"] == MSG_TYPE["TEXT"]
    k = pair_key(mi["room"][t], mi["sender"][t])
    cnt = np.bincount(k, minlength=2 * len(room_arrays()["one"])).reshape(-1, 2)
    more = int(cnt.max(axis=1).sum())
    fails = check_ratio("T3-04 TEXT 발화자", {"많이 보낸 쪽": more, "적게 보낸 쪽": int(cnt.sum()) - more},
                        {"많이 보낸 쪽": 60, "적게 보낸 쪽": 40})
    assert not fails, "\n".join(fails)


def test_T3_15_activity_time_report():
    """[산출] 휴면·저활성 방(TEXT 10건 이하) 메시지 중 방 생성 후 7일 이내 비중, 중활성 이상 방 중 마지막 메시지가 최근 7일인 비중"""
    mi, ra = message_index(), room_arrays()
    tc = room_text_counts()
    low = np.zeros(len(ra["one"]), bool)
    low[tc.index[tc <= 10]] = True
    has = mi["type"] > 0
    room, sent = mi["room"][has], mi["sent"][has]
    in_low = low[room]
    early = (sent[in_low] - ra["created"][room[in_low]]) <= WEEK
    last = np.full(len(ra["one"]), -1, np.int64)
    np.maximum.at(last, room, sent)
    hi_ids = tc.index[tc > 10].to_numpy()
    recent = last[hi_ids] >= NOW_OFF - WEEK
    report("T3-15 방 등급별 시간 (산출)",
           f"휴면·저활성 방 메시지 중 생성 후 7일 이내: {early.mean() if len(early) else float('nan'):.2%}\n"
           f"중활성 이상 방 중 마지막 메시지가 최근 7일: {recent.mean() if len(recent) else float('nan'):.2%}")


# ── 타입·content ──

def test_T3_05_message_type_ratio():
    """TEXT 89 / WR 5 / NOTICE 6"""
    typ = message_index()["type"]
    counts = {name: int((typ == code).sum()) for name, code in MSG_TYPE.items()}
    counts["기타 type"] = int((typ == 4).sum())
    fails = check_ratio("T3-05 메시지 타입", counts, {"TEXT": 89, "WORKOUT_REQUEST": 5, "NOTICE": 6})
    assert not fails, "\n".join(fails)


def test_T3_06_text_length_ratio():
    """TEXT 길이 1~10 40 / 11~40 40 / 41~200 17 / 201~1000 3"""
    edges, labels = [0, 10, 40, 200, 1000], ["1~10자", "11~40자", "41~200자", "201~1000자"]
    total = pd.Series(0, index=labels + ["0자/NULL", "1000자 초과"], dtype="int64")
    for c in iter_chunks("chat_message", ("type", "content"), dtype={"type": "category", "content": "string"}):
        ln = c.loc[c["type"] == "TEXT", "content"].str.len().fillna(0)
        total[labels] += pd.cut(ln[ln > 0], edges, labels=labels).value_counts().reindex(labels, fill_value=0)
        total["0자/NULL"] += int((ln == 0).sum())
        total["1000자 초과"] += int((ln > 1000).sum())
    fails = check_ratio("T3-06 TEXT 길이", total, {"1~10자": 40, "11~40자": 40, "41~200자": 17, "201~1000자": 3})
    assert not fails, "\n".join(fails)


def test_T3_07_sent_at_equals_created_at():
    """sent_at = created_at"""
    bad = sum(int((c["sent_at"] != c["created_at"]).sum())
              for c in iter_chunks("chat_message", ("sent_at", "created_at"), dtype="string"))
    assert bad == 0, f"sent_at ≠ created_at: 위반 {bad:,}건"


def test_T3_08_notice_has_no_sender():
    """NOTICE의 member_id NULL, 그 외 NOT NULL"""
    mi = message_index()
    has = mi["type"] > 0
    notice = mi["type"] == MSG_TYPE["NOTICE"]
    fails = []
    if n := int((notice & (mi["sender"] != -1)).sum()):
        fails.append(f"NOTICE인데 member_id 있음: {n:,}건")
    if n := int((has & ~notice & (mi["sender"] == -1)).sum()):
        fails.append(f"NOTICE 아닌데 member_id NULL: {n:,}건")
    assert not fails, "\n".join(fails)


def test_T3_09_wr_sender_is_participant():
    """WORKOUT_REQUEST 메시지 발신자는 해당 방 참여자"""
    mi, ra = message_index(), room_arrays()
    w = mi["type"] == MSG_TYPE["WORKOUT_REQUEST"]
    room, snd = mi["room"][w], mi["sender"][w]
    bad = (snd != ra["one"][room]) & (snd != ra["two"][room])
    assert not bad.any(), f"WR 발신자가 방 참여자 아님: {int(bad.sum()):,}건 (chat_message_id 예: {np.flatnonzero(w)[bad][:5].tolist()})"


def test_T3_10_last_message_at():
    """chat_room.last_message_at = 방의 최신 sent_at, 메시지 없으면 NULL"""
    mi, ra = message_index(), room_arrays()
    has = mi["type"] > 0
    last = np.full(len(ra["one"]), np.iinfo(np.int64).min, np.int64)
    np.maximum.at(last, mi["room"][has], mi["sent"][has].astype(np.int64))
    r = load_last_message_at()
    exp = last[r["chat_room_id"].to_numpy()]
    no_msg = exp == np.iinfo(np.int64).min
    act_null = r["last_message_at"].isna().to_numpy()
    act = np.zeros(len(r), np.int64)
    act[~act_null] = to_sec(r.loc[~act_null, "last_message_at"])
    bad = np.where(no_msg, ~act_null, act_null | (act != exp))
    fails = violations("last_message_at ≠ 최신 sent_at (메시지 없으면 NULL)", pd.Series(bad), r)
    assert not fails, "\n".join(fails)


def load_last_message_at() -> pd.DataFrame:
    return load("chat_room", ("chat_room_id", "last_message_at"))


# ── message_read_status ──

@lru_cache(maxsize=None)
def read_status_scan() -> dict:
    """message_read_status 1회 스캔: T3-11 위반 건수 + (방, 회원) 쌍별 안 읽음 수·순서 키"""
    mi, ra = message_index(), room_arrays()
    n_pair = 2 * len(ra["one"])
    unread = np.zeros(n_pair, np.int64)
    min_unread = np.full(n_pair, np.iinfo(np.int64).max, np.int64)
    max_read = np.full(n_pair, -1, np.int64)
    seen = np.zeros(len(mi["type"]), np.uint8)
    bad = {"메시지 없음/NOTICE·기타 타입": 0, "수신자 = 발신자": 0, "수신자가 방 참여자 아님": 0, "chat_room_id ≠ 메시지의 방": 0}
    for c in iter_chunks("message_read_status", ("chat_room_id", "member_id", "chat_message_id", "is_read")):
        mid = c["chat_message_id"].to_numpy(np.int64)
        valid = (mid > 0) & (mid < len(mi["type"]))
        mid_v = np.where(valid, mid, 0)
        typ = np.where(valid, mi["type"][mid_v], 0)
        ok_type = (typ == MSG_TYPE["TEXT"]) | (typ == MSG_TYPE["WORKOUT_REQUEST"])
        mem = c["member_id"].to_numpy(np.int64)
        room = mi["room"][mid_v]
        bad["메시지 없음/NOTICE·기타 타입"] += int((~ok_type).sum())
        bad["수신자 = 발신자"] += int((ok_type & (mem == mi["sender"][mid_v])).sum())
        bad["수신자가 방 참여자 아님"] += int((ok_type & (mem != ra["one"][room]) & (mem != ra["two"][room])).sum())
        bad["chat_room_id ≠ 메시지의 방"] += int((ok_type & (c["chat_room_id"].to_numpy() != room)).sum())
        np.add.at(seen, mid_v[ok_type], 1)
        key = pair_key(room[ok_type], mem[ok_type])
        order = (mi["sent"][mid_v[ok_type]].astype(np.int64) << 32) | mid_v[ok_type]  # (sent_at, id) 순서
        is_read = c["is_read"].to_numpy()[ok_type].astype(bool)
        np.add.at(unread, key[~is_read], 1)
        np.minimum.at(min_unread, key[~is_read], order[~is_read])
        np.maximum.at(max_read, key[is_read], order[is_read])
    tw = (mi["type"] == MSG_TYPE["TEXT"]) | (mi["type"] == MSG_TYPE["WORKOUT_REQUEST"])
    bad["TEXT·WR 메시지 중 읽음 행이 1개가 아님"] = int((tw & (seen != 1)).sum())
    # 상대가 보낸 TEXT+WR 수 (수신자 쪽 쌍 키 = 발신자가 아닌 쪽)
    room, snd = mi["room"][tw], mi["sender"][tw]
    recv_key = room.astype(np.int64) * 2 + (snd != ra["one"][room])
    received = np.bincount(recv_key, minlength=n_pair)[:n_pair]
    return {"bad": bad, "unread": unread, "min_unread": min_unread, "max_read": max_read, "received": received}


def participant_pair_keys() -> np.ndarray:
    cp = load("chat_participant", ("chat_room_id", "member_id"))
    return pair_key(cp["chat_room_id"].to_numpy(), cp["member_id"].to_numpy())


def test_T3_11_read_status_rows():
    """행 = (TEXT+WR 메시지 × 수신자 1명), NOTICE 행 없음, 수신자 ≠ 발신자이고 방 참여자"""
    bad = {k: v for k, v in read_status_scan()["bad"].items() if v}
    assert not bad, "\n".join(f"{k}: {v:,}건" for k, v in bad.items())


def test_T3_12_unread_pair_ratio():
    """안 읽음이 있는 (방, 회원) 쌍 약 15%"""
    keys = participant_pair_keys()
    has = read_status_scan()["unread"][keys] > 0
    fails = check_ratio("T3-12 안 읽음 있는 쌍", {"안 읽음 있음": int(has.sum()), "전부 읽음": int((~has).sum())},
                        {"안 읽음 있음": 15, "전부 읽음": 85})
    assert not fails, "\n".join(fails)


def test_T3_13_unread_only_latest():
    """안 읽음은 해당 쌍의 가장 최근 메시지 U개에만 존재 (안 읽음 뒤에 읽음 없음)"""
    s = read_status_scan()
    bad = (s["unread"] > 0) & (s["max_read"] > s["min_unread"])
    assert not bad.any(), f"안 읽음 뒤에 읽음이 있는 쌍 {int(bad.sum()):,}개 (방 id 예: {(np.flatnonzero(bad) // 2)[:5].tolist()})"


def test_T3_14_unread_count_distribution():
    """안 읽음이 있는 쌍의 U 분포 1~3 60 / 4~20 30 / 21+ 10, U ≤ 상대가 보낸 메시지 수"""
    s = read_status_scan()
    keys = participant_pair_keys()
    u = s["unread"][keys]
    u = u[u > 0]
    counts = pd.cut(pd.Series(u), [0, 3, 20, np.inf], labels=["1~3", "4~20", "21+"]).value_counts()
    fails = check_ratio("T3-14 안 읽음 수 U", counts, {"1~3": 60, "4~20": 30, "21+": 10})
    over = s["unread"] > s["received"]
    if over.any():
        fails.append(f"U > 상대가 보낸 메시지 수: {int(over.sum()):,}쌍")
    assert not fails, "\n".join(fails)
