"""§6 notification (scenario-tests.md T6-01 ~ T6-07)

기대 알림은 원본 이벤트에서 만듭니다 (수신자 member_id, 발생 회원 from_member_id, sent_at = 이벤트 시각).
운동 요청 전이 시각은 workout_request_snapshot.snapshot_created_at, 완료 시각은 workout_history.completed_at을 씁니다.
"""
from functools import lru_cache

import numpy as np
import pandas as pd

from support import (
    spearman,
    ACTIVE, DAY, NOW, check_ratio, histories, ids_with_status, iter_chunks, load, partner_requests, report,
    reviews, workout_requests,
)

TYPES = {  # §6 표 순서와 비중
    "WORKOUT_PARTNER_REQUEST": 26.7, "WORKOUT_PARTNER_ACCEPT": 18.7, "WORKOUT_PARTNER_REJECT": 4.0,
    "WORKOUT_REQUEST": 12.8, "WORKOUT_REQUEST_ACCEPT": 11.7, "WORKOUT_REQUEST_REJECT": 12.8,
    "WORKOUT_COMPLETE": 8.5, "REVIEW_RECEIVE": 1.3, "REVIEW_REQUEST": 3.5,
}
COLS = ("member_id", "from_member_id", "type", "is_read", "sent_at", "deleted_at")
FMT = "%Y-%m-%d %H:%M:%S"


def _rows(t: str, member, frm, at) -> pd.DataFrame:
    return pd.DataFrame({"type": t, "member_id": np.asarray(member, np.int64),
                         "from_member_id": np.asarray(frm, np.int64),
                         "sent_at": pd.Series(at).dt.strftime(FMT).to_numpy()})


@lru_cache(maxsize=None)
def expected() -> pd.DataFrame:
    """REVIEW_REQUEST를 뺀 8개 type의 기대 알림 (수신자가 정해진 이벤트)"""
    pr = partner_requests()
    acc, rej = pr[pr["status"] == "ACCEPT"], pr[pr["status"] == "REJECT"]
    parts = [
        _rows("WORKOUT_PARTNER_REQUEST", pr["to_member_id"], pr["from_member_id"], pr["requested_at"]),
        _rows("WORKOUT_PARTNER_ACCEPT", acc["to_member_id"], acc["from_member_id"], acc["responded_at"]),
        _rows("WORKOUT_PARTNER_ACCEPT", acc["from_member_id"], acc["to_member_id"], acc["responded_at"]),
        _rows("WORKOUT_PARTNER_REJECT", rej["from_member_id"], rej["to_member_id"], rej["responded_at"]),
    ]
    wr = workout_requests().set_index("workout_request_id")
    parts.append(_rows("WORKOUT_REQUEST", wr["to_member_id"], wr["from_member_id"], wr["requested_at"]))
    snap = load("workout_request_snapshot", ("workout_request_id", "status", "snapshot_created_at"),
                dates=("snapshot_created_at",), cats=("status",))
    ntype = {"ACCEPT": "WORKOUT_REQUEST_ACCEPT", "REJECT": "WORKOUT_REQUEST_REJECT",
             "CANCEL": "WORKOUT_REQUEST_REJECT", "EXPIRE": "WORKOUT_REQUEST_REJECT"}  # 거절·취소·만료는 REJECT 하나
    s = snap[snap["status"].isin(list(ntype))]
    f, t = s["workout_request_id"].map(wr["from_member_id"]), s["workout_request_id"].map(wr["to_member_id"])
    nt = s["status"].astype(str).map(ntype)
    for a, b in ((t, f), (f, t)):  # 양측
        parts.append(pd.DataFrame({"type": nt.to_numpy(), "member_id": a.to_numpy(np.int64),
                                   "from_member_id": b.to_numpy(np.int64),
                                   "sent_at": s["snapshot_created_at"].dt.strftime(FMT).to_numpy()}))
    h = histories()
    parts += [_rows("WORKOUT_COMPLETE", h["member_one_id"], h["member_two_id"], h["completed_at"]),
              _rows("WORKOUT_COMPLETE", h["member_two_id"], h["member_one_id"], h["completed_at"])]
    rv = reviews()
    parts.append(_rows("REVIEW_RECEIVE", rv["to_member_id"], rv["from_member_id"], rv["posted_at"]))
    return pd.concat(parts, ignore_index=True)


@lru_cache(maxsize=None)
def actual() -> pd.DataFrame:
    """notification 전체 (type·수신자·발생 회원·sent_at 문자열·is_read·deleted 여부)"""
    parts = []
    for c in iter_chunks("notification", COLS, dtype={"type": "category", "sent_at": "string", "deleted_at": "string"}):
        parts.append(pd.DataFrame({
            "type": c["type"].astype(str).to_numpy(), "member_id": c["member_id"].to_numpy(np.int64),
            "from_member_id": c["from_member_id"].to_numpy(np.int64), "sent_at": c["sent_at"].to_numpy(),
            "is_read": c["is_read"].to_numpy().astype(bool), "deleted": c["deleted_at"].notna().to_numpy(),
        }))
    return pd.concat(parts, ignore_index=True)


def expected_counts() -> dict[str, int]:
    e = expected()["type"].value_counts().to_dict()
    e["REVIEW_REQUEST"] = len(load("review_reminder_log", ("review_reminder_log_id",)))  # 미작성자 1명
    return {t: int(e.get(t, 0)) for t in TYPES}


def test_T6_01_only_nine_types():
    """notification type은 §6의 9개뿐 (채팅 메시지 알림 없음)"""
    vc = actual()["type"].value_counts()
    bad = vc[~vc.index.isin(list(TYPES))]
    assert bad.empty, f"§6에 없는 type\n{bad.to_string()}"


def test_T6_02_type_ratio():
    """type별 비중 26.7 / 18.7 / 4.0 / 12.8 / 11.7 / 12.8 / 8.5 / 1.3 / 3.5"""
    fails = check_ratio("T6-02 notification type", actual()["type"].value_counts(), TYPES)
    assert not fails, "\n".join(fails)


def test_T6_03_rows_per_event():
    """이벤트별 행 수: 파트너 요청 1, 파트너 수락 2, 파트너 거절 1, 운동 요청 1, 운동 요청 수락·거절·취소·만료·완료 2,
    리뷰 받음 1, 리뷰 요청은 미작성자 1. member_id ≠ from_member_id"""
    a = actual()
    act = a["type"].value_counts()
    fails = [f"{t}: 실제 {int(act.get(t, 0)):,}행 ≠ 기대 {n:,}행"
             for t, n in expected_counts().items() if int(act.get(t, 0)) != n]
    if n := int((a["member_id"] == a["from_member_id"]).sum()):
        fails.append(f"member_id = from_member_id: {n:,}행")
    assert not fails, "\n".join(fails)


def test_T6_04_no_partner_cancel_expire_notification():
    """파트너 CANCEL·EXPIRE 요청에는 알림 없음 (파트너 수락·거절 알림의 쌍에 같은 상태 요청이 있어야 함)"""
    pr = partner_requests()
    a = actual()
    fails = []
    for ntype, status in (("WORKOUT_PARTNER_ACCEPT", "ACCEPT"), ("WORKOUT_PARTNER_REJECT", "REJECT")):
        p = pr[pr["status"] == status]
        ok = set(zip(np.minimum(p["from_member_id"], p["to_member_id"]), np.maximum(p["from_member_id"], p["to_member_id"])))
        n = a[a["type"] == ntype]
        pairs = zip(np.minimum(n["member_id"], n["from_member_id"]), np.maximum(n["member_id"], n["from_member_id"]))
        bad = sum(1 for k in pairs if k not in ok)
        if bad:
            fails.append(f"{ntype}: {status} 요청이 없는 쌍의 알림 {bad:,}행 (CANCEL·EXPIRE 알림 의심)")
    assert not fails, "\n".join(fails)


def test_T6_05_sent_at_is_event_time():
    """sent_at = 원본 이벤트 시각 (수신자·발생 회원·type·sent_at이 기대 알림과 행 단위로 일치)"""
    key = ["type", "member_id", "from_member_id", "sent_at"]
    a = actual()
    exp = expected().groupby(key).size().rename("기대")
    act = a[a["type"] != "REVIEW_REQUEST"].groupby(key).size().rename("실제")
    diff = pd.concat([exp, act], axis=1).fillna(0)
    bad = diff[diff["기대"] != diff["실제"]]
    fails = [f"기대 알림과 다른 (type, 수신자, 발생 회원, sent_at) {len(bad):,}개\n{bad.head(10).to_string()}"] if len(bad) else []

    # REVIEW_REQUEST: history의 두 회원 사이, sent_at = 알림 로그 sent_at, 수신자는 결국 리뷰를 쓴 회원이 아님
    log = load("review_reminder_log", ("workout_history_id", "sent_at"), dates=("sent_at",))
    h = histories().set_index("workout_history_id")
    writer = reviews().set_index("workout_history_id")["from_member_id"]
    e = pd.DataFrame({"one": log["workout_history_id"].map(h["member_one_id"]).to_numpy(),
                      "two": log["workout_history_id"].map(h["member_two_id"]).to_numpy(),
                      "writer": log["workout_history_id"].map(writer).to_numpy(),
                      "sent_at": log["sent_at"].dt.strftime(FMT).to_numpy()})
    r = a[a["type"] == "REVIEW_REQUEST"]
    r = pd.DataFrame({"one": np.minimum(r["member_id"], r["from_member_id"]),
                      "two": np.maximum(r["member_id"], r["from_member_id"]),
                      "member_id": r["member_id"], "sent_at": r["sent_at"]})
    m = r.merge(e, on=["one", "two", "sent_at"], how="left", indicator=True)
    if n := int((m["_merge"] == "left_only").sum()):
        fails.append(f"REVIEW_REQUEST: 대응 알림 로그(쌍·sent_at)가 없는 행 {n:,}개")
    if n := int((m["member_id"] == m["writer"]).sum()):
        fails.append(f"REVIEW_REQUEST: 리뷰를 쓴 회원에게 보낸 행 {n:,}개 (미작성자에게 보내야 함)")
    assert not fails, "\n".join(fails)


def test_T6_06_read_rate_and_no_delete():
    """읽음률: sent_at이 24시간 이내 40 / 1~7일 75 / 7일+ 95, deleted_at 0%"""
    a = actual()
    age = (NOW - pd.to_datetime(a["sent_at"], format=FMT)) / DAY
    fails = []
    for name, sel, tgt in (("24시간 이내", age <= 1, 40), ("1~7일", (age > 1) & (age <= 7), 75), ("7일+", age > 7, 95)):
        r = a.loc[sel, "is_read"]
        fails += check_ratio(f"T6-06 읽음률 {name}", {"읽음": int(r.sum()), "안 읽음": int((~r).sum())},
                             {"읽음": tgt, "안 읽음": 100 - tgt})
    if n := int(a["deleted"].sum()):
        fails.append(f"deleted_at NOT NULL {n:,}행")
    assert not fails, "\n".join(fails)


def test_T6_07_notification_follows_popularity_report():
    """[산출] 회원별 받은 알림 수와 받은 파트너 요청 수의 순위 상관이 양수 (활성 회원)"""
    active = ids_with_status(ACTIVE)
    notif = actual()["member_id"].value_counts().reindex(active, fill_value=0)
    req = partner_requests()["to_member_id"].value_counts().reindex(active, fill_value=0)
    rho = spearman(notif, req)
    report("T6-07 받은 알림 수 ↔ 받은 요청 수 순위 상관 (산출)", f"{rho:.3f} (양수 기대)")
