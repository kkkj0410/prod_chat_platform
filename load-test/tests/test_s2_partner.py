"""§2 파트너 요청 → 파트너 → 채팅방 (scenario-tests.md T2-01 ~ T2-17, T2-11은 생략: 사용자 결정 2026-12-23)"""
from functools import lru_cache

import numpy as np
import pandas as pd

from support import (
    ACTIVE, DAY, NOW, age_at_now, check_ratio, ids_with_status, in_range, load, partner_requests, report, rooms, top_share,
    violations,
)

AGE_GROUPS = ["10대", "20대", "30대", "40대", "50대+"]


@lru_cache(maxsize=None)
def member_profile() -> pd.DataFrame:
    """활성 회원의 좌표·성별·나이대·목적·스타일·경력 (member_id 인덱스)"""
    m = load("member", ("member_id", "gender", "birthday", "workout_goal", "workout_style", "workout_experience"),
             cats=("gender", "workout_goal", "workout_style", "workout_experience"))
    m = m[m["member_id"].isin(ids_with_status(ACTIVE))].set_index("member_id")
    age = age_at_now(pd.to_datetime(m["birthday"], format="%Y-%m-%d"))
    m = m.assign(age_group=np.select([age < 20, age < 30, age < 40, age < 50], [0, 1, 2, 3], 4))
    addr = load("address", ("member_id", "lat", "lng")).drop_duplicates("member_id").set_index("member_id")
    return m.join(addr, how="left")


@lru_cache(maxsize=None)
def random_pairs() -> tuple[np.ndarray, np.ndarray]:
    """무작위 활성 회원 쌍 (요청 수와 같은 개수, 최대 100만, seed 고정)"""
    ids = member_profile().index.to_numpy()
    n = min(len(partner_requests()), 1_000_000)
    rng = np.random.default_rng(20261223)
    a, b = rng.choice(ids, n), rng.choice(ids, n)
    keep = a != b
    return a[keep], b[keep]


def distance_km(p: pd.DataFrame, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    la1, lo1 = np.radians(p.loc[a, "lat"].to_numpy()), np.radians(p.loc[a, "lng"].to_numpy())
    la2, lo2 = np.radians(p.loc[b, "lat"].to_numpy()), np.radians(p.loc[b, "lng"].to_numpy())
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(h))


def request_pairs() -> tuple[np.ndarray, np.ndarray]:
    """프로필이 있는(활성) 회원 사이의 요청 쌍. 비활성 회원 요청은 T1-04 소관이라 제외."""
    pr = partner_requests()
    idx = member_profile().index
    ok = pr["from_member_id"].isin(idx) & pr["to_member_id"].isin(idx)
    return pr.loc[ok, "from_member_id"].to_numpy(), pr.loc[ok, "to_member_id"].to_numpy()


# ── 보내는 쪽과 받는 쪽 ──

def test_T2_01_sender_concentration():
    """발송 상위 10% 회원이 요청의 약 40% (분모: 활성 회원, 0건 포함)"""
    sent = partner_requests()["from_member_id"].value_counts().reindex(ids_with_status(ACTIVE), fill_value=0)
    top = top_share(sent, 0.10)
    fails = check_ratio("T2-01 발송 상위 10% 비중", {"상위 10%": top, "나머지": 100 - top}, {"상위 10%": 40, "나머지": 60})
    assert not fails, "\n".join(fails)


def test_T2_02_receiver_concentration():
    """수신 상위 1%가 30~35%, 상위 10%가 약 60% (분모: 활성 회원, 0건 포함)"""
    recv = partner_requests()["to_member_id"].value_counts().reindex(ids_with_status(ACTIVE), fill_value=0)
    fails = in_range("T2-02 수신 상위 1% 비중(%)", top_share(recv, 0.01), 30, 35)
    top10 = top_share(recv, 0.10)
    fails += check_ratio("T2-02 수신 상위 10% 비중", {"상위 10%": top10, "나머지": 100 - top10},
                         {"상위 10%": 60, "나머지": 40})
    assert not fails, "\n".join(fails)


def test_T2_03_distance_and_gender_weight():
    """거리 구간별 '요청 비중 ÷ 무작위 쌍 비중'이 가까운 구간일수록 큼(값은 8:4:2:1과 함께 리포트),
    같은 성별 비중이 무작위 대비 높음"""
    p = member_profile()
    edges, labels = [0, 2, 5, 10, np.inf], ["2km 이내", "2~5km", "5~10km", "10km 초과"]
    (fa, ta), (ra, rb) = request_pairs(), random_pairs()
    req = pd.cut(pd.Series(distance_km(p, fa, ta)), edges, labels=labels, include_lowest=True).value_counts(normalize=True)
    rnd = pd.cut(pd.Series(distance_km(p, ra, rb)), edges, labels=labels, include_lowest=True).value_counts(normalize=True)
    lift = (req / rnd).reindex(labels)
    norm = lift / lift.iloc[-1]
    same_req = float(np.mean(p.loc[fa, "gender"].to_numpy() == p.loc[ta, "gender"].to_numpy()))
    same_rnd = float(np.mean(p.loc[ra, "gender"].to_numpy() == p.loc[rb, "gender"].to_numpy()))
    report("T2-03 거리·성별 배수 (산출)",
           "\n".join(f"{k}: 요청 {req[k]:.2%} / 무작위 {rnd[k]:.2%} / 배수 {lift[k]:.2f} (10km 초과=1 기준 {norm[k]:.2f})"
                     for k in labels)
           + f"\n시나리오 배수 8:4:2:1\n같은 성별: 요청 {same_req:.2%} / 무작위 {same_rnd:.2%}")
    fails = []
    if lift.isna().any() or not all(lift.iloc[i] > lift.iloc[i + 1] for i in range(len(labels) - 1)):
        fails.append(f"거리 구간 배수가 가까울수록 크지 않음: {lift.round(3).to_dict()}")
    if not same_req > same_rnd:
        fails.append(f"같은 성별 비중이 무작위보다 높지 않음: 요청 {same_req:.2%} ≤ 무작위 {same_rnd:.2%}")
    assert not fails, "\n".join(fails)


def test_T2_17_attribute_affinity_report():
    """[산출] 요청 쌍에서 같은 나이대·인접 나이대·같은 목적·같은 스타일·같은 경력 비중이 무작위 쌍 대비 높음"""
    p = member_profile()
    lines = []
    for name, (a, b) in {"요청": request_pairs(), "무작위": random_pairs()}.items():
        pa, pb = p.loc[a], p.loc[b]
        gap = np.abs(pa["age_group"].to_numpy() - pb["age_group"].to_numpy())
        shares = {
            "같은 나이대": np.mean(gap == 0), "인접 나이대": np.mean(gap == 1),
            "같은 목적": np.mean(pa["workout_goal"].to_numpy() == pb["workout_goal"].to_numpy()),
            "같은 스타일": np.mean(pa["workout_style"].to_numpy() == pb["workout_style"].to_numpy()),
            "같은 경력": np.mean(pa["workout_experience"].to_numpy() == pb["workout_experience"].to_numpy()),
        }
        lines.append(f"{name}: " + " / ".join(f"{k} {v:.2%}" for k, v in shares.items()))
    report("T2-17 속성 친화도 (산출)", "\n".join(lines))


# ── 상태 ──

def test_T2_04_status_ratio():
    """REJECT 15 / CANCEL 5 / PENDING 15, ACCEPT+EXPIRE 합계 65 (ACCEPT·EXPIRE 개별 비율은 검사하지 않음)"""
    st = partner_requests()["status"].astype(str).replace({"ACCEPT": "ACCEPT+EXPIRE", "EXPIRE": "ACCEPT+EXPIRE"})
    fails = check_ratio("T2-04 파트너 요청 상태", st.value_counts(),
                        {"REJECT": 15, "CANCEL": 5, "PENDING": 15, "ACCEPT+EXPIRE": 65})
    assert not fails, "\n".join(fails)


def test_T2_05_pending_recent_expire_old():
    """PENDING은 모두 requested_at이 NOW−7일 이내, EXPIRE는 모두 7일 초과"""
    pr = partner_requests()
    age = NOW - pr["requested_at"]
    fails = violations("PENDING인데 7일 초과", (pr["status"] == "PENDING") & (age > 7 * DAY), pr)
    fails += violations("EXPIRE인데 7일 이내", (pr["status"] == "EXPIRE") & (age <= 7 * DAY), pr)
    assert not fails, "\n".join(fails)


# ── 제약 ──

def test_T2_06_one_active_request_per_pair():
    """같은 쌍(from, to)에 PENDING·ACCEPT 활성 요청 최대 1건"""
    pr = partner_requests()
    act = pr[pr["status"].isin(["PENDING", "ACCEPT"])]
    n = act.groupby(["from_member_id", "to_member_id"]).size()
    bad = n[n > 1]
    assert bad.empty, f"활성 요청 2건 이상인 쌍 {len(bad):,}개\n{bad.head().to_string()}"


def test_T2_07_max_three_requests_per_pair():
    """같은 쌍의 재요청 최대 2회 → 쌍당 요청 최대 3건"""
    n = partner_requests().groupby(["from_member_id", "to_member_id"]).size()
    bad = n[n > 3]
    assert bad.empty, f"요청 4건 이상인 쌍 {len(bad):,}개\n{bad.head().to_string()}"


def test_T2_08_no_mutual_pending():
    """반대 방향 동시 PENDING 없음"""
    pr = partner_requests()
    pend = pr.loc[pr["status"] == "PENDING", ["from_member_id", "to_member_id"]].drop_duplicates()
    rev = pend.rename(columns={"from_member_id": "to_member_id", "to_member_id": "from_member_id"})
    both = pend.merge(rev, on=["from_member_id", "to_member_id"])
    assert both.empty, f"양방향 PENDING 쌍 {len(both) // 2:,}개\n{both.head().to_string()}"


def test_T2_09_content_ratio():
    """content 비율 TOGETHER 25 / LIGHT 25 / BURN 15 / ONE_MORE_SET 15 / CHALLENGE 10 / SEAT 10"""
    fails = check_ratio("T2-09 content", partner_requests()["content"].value_counts(),
                        {"TOGETHER": 25, "LIGHT": 25, "BURN": 15, "ONE_MORE_SET": 15, "CHALLENGE": 10, "SEAT": 10})
    assert not fails, "\n".join(fails)


def test_T2_10_partner_cap():
    """회원당 활성 파트너(workout_partner) ≤ 50"""
    wp = load("workout_partner", ("member_one_id", "member_two_id"))
    n = pd.concat([wp["member_one_id"], wp["member_two_id"]]).value_counts()
    bad = n[n > 50]
    report("T2-10 회원당 파트너 수 최대", f"{int(n.max()) if len(n) else 0}명")
    assert bad.empty, f"파트너 50명 초과 회원 {len(bad):,}명\n{bad.head().to_string()}"


# ── 파생 ──

def test_T2_12_partner_from_accept():
    """workout_partner 건수 = ACCEPT 요청 건수, member_one_id < member_two_id"""
    wp = load("workout_partner", ("workout_partner_id", "member_one_id", "member_two_id"))
    n_acc = int((partner_requests()["status"] == "ACCEPT").sum())
    fails = [] if len(wp) == n_acc else [f"workout_partner {len(wp):,}건 ≠ ACCEPT {n_acc:,}건"]
    fails += violations("member_one_id ≥ member_two_id", wp["member_one_id"] >= wp["member_two_id"], wp)
    assert not fails, "\n".join(fails)


def test_T2_13_partner_pair_unique():
    """workout_partner (one, two) 중복 없음"""
    wp = load("workout_partner", ("workout_partner_id", "member_one_id", "member_two_id"))
    fails = violations("(one, two) 중복", wp.duplicated(["member_one_id", "member_two_id"], keep=False), wp)
    assert not fails, "\n".join(fails)


def test_T2_14_room_per_partner():
    """chat_room 건수 = workout_partner 건수, type PRIVATE 100%"""
    wp = load("workout_partner", ("workout_partner_id",))
    room = load("chat_room", ("chat_room_id", "type"), cats=("type",))
    fails = [] if len(room) == len(wp) else [f"chat_room {len(room):,}개 ≠ workout_partner {len(wp):,}건"]
    fails += violations("chat_room.type ≠ PRIVATE", room["type"] != "PRIVATE", room)
    assert not fails, "\n".join(fails)


def test_T2_15_two_participants_match_partner():
    """chat_participant 방당 정확히 2행, 두 회원이 workout_partner 쌍과 일치"""
    cp = load("chat_participant", ("chat_room_id", "member_id"))
    n = cp.groupby("chat_room_id").size().reindex(rooms()["chat_room_id"], fill_value=0)
    fails = violations("방 참여자 ≠ 2명", n != 2, n.rename("참여자 수").to_frame())
    wp = load("workout_partner", ("member_one_id", "member_two_id")).astype("float64")
    r = rooms().dropna(subset=["one", "two"])
    m = r.merge(wp, left_on=["one", "two"], right_on=["member_one_id", "member_two_id"], how="left", indicator=True)
    fails += violations("방 참여자 쌍이 workout_partner에 없음", m["_merge"] == "left_only", m)
    fails += violations("한 파트너 쌍에 방 2개 이상", r.duplicated(["one", "two"], keep=False), r)
    assert not fails, "\n".join(fails)


def test_T2_16_rooms_per_active_member_report():
    """[산출] 활성 회원당 평균 방 수 약 7"""
    cp = load("chat_participant", ("chat_room_id", "member_id"))
    n_active = len(ids_with_status(ACTIVE))
    report("T2-16 활성 회원당 평균 방 수 (산출)", f"{len(cp) / n_active:.2f} (목표 약 7)")
