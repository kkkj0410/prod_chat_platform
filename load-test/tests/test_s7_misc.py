"""§7 나머지 테이블 (scenario-tests.md T7-01 ~ T7-23)

판정 기준 (사용자 결정 2026-12-23, 완화 기준):
- '최근일수록 증가' = 최근 45일 일평균 > 앞쪽 45일 일평균 (support.recent_half_growth)
- 'DAU 15~20%' = 일별 DAU 평균이 활성 회원의 15~20%
- dismiss 로그의 '대상 회원' = 활성 회원
"""
import numpy as np
import pandas as pd

from support import (
    spearman,
    ACTIVE, DAY, NOW, WITHDRAWN, check_ratio, histories, ids_with_status, in_range, load, partner_requests,
    ratio_bounds, recent_half_growth, report, room_text_counts, signed_up_ids, violations,
)

REPORT_REASONS = {  # §7 report_reason 목록: (target_type, reason_type) → display_text
    ("MEMBER", "NO_SHOW"): "약속시간 미준수 / 노쇼",
    ("MEMBER", "EXCESSIVE_PERSONAL_INFO_REQUEST"): "과도한 개인 정보를 요구",
    ("MEMBER", "RUDE_OR_SEXUAL_HARASSMENT"): "무례한 발언, 성희롱 등 부적절한 언행",
    ("MEMBER", "FALSE_INFORMATION"): "허위 정보를 기재",
    ("MEMBER", "UNWANTED_BEHAVIOR"): "원치 않는 불쾌한 행동",
    ("MEMBER", "COMMERCIAL_APPROACH"): "영업을 목적으로 접근",
    ("MEMBER", "OTHER"): "기타",
    ("CHAT_ROOM", "RUDE_LANGUAGE"): "불쾌한 언행",
    ("CHAT_ROOM", "THREAT_OR_INTIMIDATION"): "협박 또는 위협적인 내용",
    ("CHAT_ROOM", "PRESSURING_APPOINTMENT"): "약속을 강요하거나 압박",
    ("CHAT_ROOM", "PERSONAL_INFO_REQUEST"): "개인정보를 요구",
    ("CHAT_ROOM", "INAPPROPRIATE_REQUEST"): "부적절한 요청",
    ("CHAT_ROOM", "FRAUD_OR_MONEY_REQUEST"): "사기 또는 금전 요구 의심",
    ("CHAT_ROOM", "OTHER"): "기타",
}


def share_check(name: str, part: int, whole: int, target: float) -> list[str]:
    return check_ratio(name, {"해당": part, "나머지": whole - part}, {"해당": target, "나머지": 100 - target})


def received_requests(ids: pd.Index) -> pd.Series:
    return partner_requests()["to_member_id"].value_counts().reindex(ids, fill_value=0)


def reports() -> pd.DataFrame:
    return load("report", ("report_id", "member_id", "report_reason_id", "target_type", "description"),
                cats=("target_type",))


# ── refresh_token / fcm_token ──

def test_T7_01_refresh_token_devices():
    """가입 완료 회원 평균 2.5행(산출), 기기 수 1개 80 / 2개 18 / 3개 2 (토큰이 있는 회원 기준)"""
    rt = load("refresh_token", ("member_id", "device_id"))
    su = signed_up_ids()
    rt = rt[rt["member_id"].isin(su)]
    report("T7-01 가입 완료 회원당 refresh_token 행 (산출)", f"{len(rt) / max(len(su), 1):.3f} (목표 평균 2.5)")
    dev = rt.groupby("member_id")["device_id"].nunique(dropna=False)
    label = dev.map(lambda k: f"{k}개" if k <= 3 else "4개+")
    fails = check_ratio("T7-01 기기 수", label.value_counts(), {"1개": 80, "2개": 18, "3개": 2})
    assert not fails, "\n".join(fails)


def test_T7_02_refresh_token_status():
    """(회원, 기기)당 ACTIVE 최대 1건, expires_at = created+30일, 만료 지난 ACTIVE 없음(→ EXPIRED)"""
    rt = load("refresh_token", ("refresh_token_id", "member_id", "device_id", "status", "created_at", "expires_at"),
              dates=("created_at", "expires_at"), cats=("status",))
    act = rt[rt["status"] == "ACTIVE"]
    fails = violations("(회원, 기기)당 ACTIVE 2건 이상",
                       act.fillna({"device_id": "(NULL)"}).duplicated(["member_id", "device_id"], keep=False), act)
    fails += violations("expires_at ≠ created+30일", rt["expires_at"] != rt["created_at"] + 30 * DAY, rt)
    fails += violations("만료 지난 ACTIVE", (rt["status"] == "ACTIVE") & (rt["expires_at"] <= NOW), rt)
    assert not fails, "\n".join(fails)


def test_T7_03_refresh_token_uid_unique():
    """refresh_token_uid UNIQUE"""
    rt = load("refresh_token", ("refresh_token_id", "refresh_token_uid"))
    fails = violations("refresh_token_uid 중복", rt["refresh_token_uid"].duplicated(keep=False), rt)
    assert not fails, "\n".join(fails)


def test_T7_04_fcm_token_ratio():
    """가입 완료 회원의 90% 보유, platform ANDROID 60 / IOS 40, status ACTIVE 85 / INVALID 10 / REVOKED 5"""
    fcm = load("fcm_token", ("member_id", "platform", "status"), cats=("platform", "status"))
    su = signed_up_ids()
    fails = share_check("T7-04 fcm 보유 회원", int(su.isin(fcm["member_id"]).sum()), len(su), 90)
    fails += check_ratio("T7-04 platform", fcm["platform"].value_counts(), {"ANDROID": 60, "IOS": 40})
    fails += check_ratio("T7-04 status", fcm["status"].value_counts(), {"ACTIVE": 85, "INVALID": 10, "REVOKED": 5})
    assert not fails, "\n".join(fails)


def test_T7_05_fcm_active_unique():
    """ACTIVE 중 device_id 중복 없음, token 중복 없음"""
    fcm = load("fcm_token", ("fcm_token_id", "device_id", "token", "status"), cats=("status",))
    act = fcm[fcm["status"] == "ACTIVE"]
    fails = violations("ACTIVE device_id 중복", act["device_id"].duplicated(keep=False), act)
    fails += violations("ACTIVE token 중복", act["token"].duplicated(keep=False), act)
    assert not fails, "\n".join(fails)


# ── favorite / report ──

def test_T7_06_favorite():
    """회원의 40%는 0건(분모: 활성 회원), UNIQUE(from, to), from ≠ to"""
    fav = load("favorite", ("favorite_id", "from_member_id", "to_member_id"))
    active = ids_with_status(ACTIVE)
    zero = int((~active.isin(fav["from_member_id"])).sum())
    fails = share_check("T7-06 찜 0건 회원", zero, len(active), 40)
    fails += violations("(from, to) 중복", fav.duplicated(["from_member_id", "to_member_id"], keep=False), fav)
    fails += violations("from = to", fav["from_member_id"] == fav["to_member_id"], fav)
    assert not fails, "\n".join(fails)


def test_T7_07_favorite_target_popularity_report():
    """[산출] 찜 대상이 인기 회원으로 편중 (받은 요청 수 상위 10% 회원이 받은 찜 비중, 무작위면 10%)"""
    active = ids_with_status(ACTIVE)
    recv = received_requests(active).sort_values(ascending=False)
    top = recv.index[: max(1, len(recv) // 10)]
    fav = load("favorite", ("favorite_id", "from_member_id", "to_member_id"))
    report("T7-07 상위 10% 인기 회원의 찜 비중 (산출)", f"{fav['to_member_id'].isin(top).mean():.2%} (무작위 10%)")


def test_T7_08_report_ratio():
    """활성 회원 대비 약 1%, MEMBER 70 / CHAT_ROOM 30, description 50%"""
    rp = reports()
    rate = len(rp) / max(len(ids_with_status(ACTIVE)), 1) * 100
    lo, hi = ratio_bounds(1)
    fails = in_range("T7-08 활성 회원 대비 신고 수(%)", rate, lo, hi)
    fails += check_ratio("T7-08 target_type", rp["target_type"].value_counts(), {"MEMBER": 70, "CHAT_ROOM": 30})
    has = rp["description"].notna() & (rp["description"].astype("string") != "")
    fails += share_check("T7-08 description 있음", int(has.sum()), len(rp), 50)
    assert not fails, "\n".join(fails)


def test_T7_09_report_children():
    """report ↔ member_report / chat_room_report 1:1, target_type 일치, 채팅방 신고자는 그 방 참여자"""
    rp = reports().set_index("report_id")
    mr = load("member_report", ("member_report_id", "report_id", "member_id"))
    cr = load("chat_room_report", ("chat_room_report_id", "report_id", "chat_room_id"))
    fails = []
    for name, child, tt in (("member_report", mr, "MEMBER"), ("chat_room_report", cr, "CHAT_ROOM")):
        fails += violations(f"{name}.report_id 중복", child["report_id"].duplicated(keep=False), child)
        fails += violations(f"{name}의 report.target_type ≠ {tt}", child["report_id"].map(rp["target_type"]) != tt, child)
    for tt, child in (("MEMBER", mr), ("CHAT_ROOM", cr)):
        need = rp.index[rp["target_type"] == tt]
        if n := int((~need.isin(child["report_id"])).sum()):
            fails.append(f"{tt} 신고 중 자식 행이 없는 report {n:,}건")
    cp = load("chat_participant", ("chat_room_id", "member_id"))
    pairs = set(zip(cp["chat_room_id"], cp["member_id"]))
    reporter = cr["report_id"].map(rp["member_id"])
    bad = pd.Series([(r, m) not in pairs for r, m in zip(cr["chat_room_id"], reporter)], index=cr.index)
    fails += violations("채팅방 신고자가 방 참여자 아님", bad, cr)
    assert not fails, "\n".join(fails)


def test_T7_10_reason_target_type_matches():
    """신고에 쓰인 사유의 target_type = 신고의 target_type"""
    rp = reports()
    rr = load("report_reason", ("report_reason_id", "target_type")).set_index("report_reason_id")["target_type"]
    fails = violations("사유 target_type ≠ 신고 target_type",
                       rp["report_reason_id"].map(rr) != rp["target_type"].astype(str), rp)
    assert not fails, "\n".join(fails)


def test_T7_11_master_reasons():
    """report_reason (target_type, reason_type) 집합과 display_text = §7 목록, member_withdraw_reason 5~8개"""
    rr = load("report_reason", ("target_type", "reason_type", "display_text"))
    actual = {(t, r): d for t, r, d in zip(rr["target_type"], rr["reason_type"], rr["display_text"])}
    fails = []
    if missing := sorted(set(REPORT_REASONS) - set(actual)):
        fails.append(f"report_reason에 없는 사유: {missing}")
    if extra := sorted(set(actual) - set(REPORT_REASONS)):
        fails.append(f"§7 목록에 없는 사유: {extra}")
    if wrong := [(k, actual[k], v) for k, v in REPORT_REASONS.items() if k in actual and actual[k] != v]:
        fails.append(f"display_text 불일치 (실제, 기대): {wrong}")
    n = len(load("member_withdraw_reason", ("member_withdraw_reason_id",)))
    if not 5 <= n <= 8:
        fails.append(f"member_withdraw_reason {n}개 (기대 5~8개)")
    assert not fails, "\n".join(fails)


def test_T7_12_withdraw_reason():
    """탈퇴 회원의 사유 1위 약 35%, 탈퇴 회원만 member_withdraw_reason_id 있음"""
    m = load("member", ("member_id", "member_withdraw_reason_id"))
    withdrawn = m["member_id"].isin(ids_with_status(WITHDRAWN))
    has = m["member_withdraw_reason_id"].notna()
    fails = violations("탈퇴 회원인데 사유 없음", withdrawn & ~has, m)
    fails += violations("탈퇴 회원 아닌데 사유 있음", ~withdrawn & has, m)
    vc = m.loc[withdrawn, "member_withdraw_reason_id"].value_counts()
    fails += share_check("T7-12 탈퇴 사유 1위", int(vc.iloc[0]) if len(vc) else 0, int(withdrawn.sum()), 35)
    assert not fails, "\n".join(fails)


# ── 통계 ──

def test_T7_13_api_stat():
    """엔드포인트 약 60개 × 90일(산출), 상위 5개 약 70%, UNIQUE(stat_date, path, method), 최근일수록 count 증가"""
    s = load("api_stat", ("api_stat_id", "stat_date", "method", "path", "count"))
    ep = s.groupby(["path", "method"])["count"].sum().sort_values(ascending=False)
    report("T7-13 엔드포인트·일수 (산출)", f"엔드포인트 {len(ep)}개 (목표 약 60), 일수 {s['stat_date'].nunique()}일 (목표 90)")
    fails = share_check("T7-13 상위 5개 엔드포인트", int(ep.iloc[:5].sum()), int(ep.sum()), 70)
    fails += violations("(stat_date, path, method) 중복", s.duplicated(["stat_date", "path", "method"], keep=False), s)
    fails += recent_half_growth("T7-13 일별 count 합", s.groupby("stat_date")["count"].sum())
    assert not fails, "\n".join(fails)


def test_T7_14_dau():
    """일별 DAU = 활성 회원의 15~20%(일평균), 최근일수록 증가, UNIQUE(stat_date, member_id)"""
    s = load("active_member_stat", ("active_member_stat_id", "member_id", "stat_date"))
    dau = s.groupby("stat_date").size()
    rate = dau.mean() / max(len(ids_with_status(ACTIVE)), 1) * 100
    fails = in_range("T7-14 일평균 DAU / 활성 회원(%)", rate, 15, 20)
    fails += recent_half_growth("T7-14 일별 DAU", dau)
    fails += violations("(stat_date, member_id) 중복", s.duplicated(["stat_date", "member_id"], keep=False), s)
    assert not fails, "\n".join(fails)


def test_T7_15_power_users():
    """파워 유저 10%가 활동일의 약 50% (active_member_stat에 나온 회원 기준)"""
    days = load("active_member_stat", ("active_member_stat_id", "member_id", "stat_date"))["member_id"].value_counts()
    top = days.iloc[: max(1, int(np.ceil(len(days) * 0.1)))]
    fails = share_check("T7-15 상위 10% 회원의 활동일 비중", int(top.sum()), int(days.sum()), 50)
    assert not fails, "\n".join(fails)


# ── banner / dismiss / app_feedback / reward ──

def test_T7_16_banner():
    """1~3개, APP_FEEDBACK ACTIVE 1개"""
    b = load("banner", ("banner_id", "banner_type", "display_status"))
    fails = [] if 1 <= len(b) <= 3 else [f"banner {len(b)}개 (기대 1~3개)"]
    n = int(((b["banner_type"] == "APP_FEEDBACK") & (b["display_status"] == "ACTIVE")).sum())
    if n != 1:
        fails.append(f"APP_FEEDBACK ACTIVE {n}개 (기대 1개)")
    assert not fails, "\n".join(fails)


def test_T7_17_dismiss_logs():
    """banner_dismiss 대상 회원의 40% / recommendation 30% (대상 회원 = 활성 회원), expires_at = created+7일"""
    active = ids_with_status(ACTIVE)
    fails = []
    for table, target in (("banner_dismiss_log", 40), ("recommendation_app_feedback_dismiss_log", 30)):
        d = load(table, ("member_id", "created_at", "expires_at"), dates=("created_at", "expires_at"))
        fails += share_check(f"T7-17 {table} 회원", int(active.isin(d["member_id"]).sum()), len(active), target)
        fails += violations(f"{table} expires_at ≠ created+7일", d["expires_at"] != d["created_at"] + 7 * DAY, d)
    assert not fails, "\n".join(fails)


def test_T7_18_app_feedback_ratio():
    """가입 완료 회원의 5%, rating 5점 40 / 4 30 / 3 15 / 2 8 / 1 7, coupon NOT_ELIGIBLE 20 / PENDING 30 / ISSUED 50"""
    f = load("app_feedback", ("app_feedback_id", "member_id", "rating", "coupon_status", "phone_number", "is_privacy_agreed"))
    su = signed_up_ids()
    fails = share_check("T7-18 피드백 작성 회원", int(su.isin(f["member_id"]).sum()), len(su), 5)
    fails += check_ratio("T7-18 rating", f["rating"].astype(str).value_counts(),
                         {"5": 40, "4": 30, "3": 15, "2": 8, "1": 7})
    fails += check_ratio("T7-18 coupon_status", f["coupon_status"].value_counts(),
                         {"NOT_ELIGIBLE": 20, "PENDING": 30, "ISSUED": 50})
    assert not fails, "\n".join(fails)


def test_T7_19_not_eligible_has_no_phone():
    """NOT_ELIGIBLE이면 phone_number NULL이고 is_privacy_agreed=false"""
    f = load("app_feedback", ("app_feedback_id", "member_id", "rating", "coupon_status", "phone_number", "is_privacy_agreed"))
    ne = f["coupon_status"] == "NOT_ELIGIBLE"
    fails = violations("NOT_ELIGIBLE인데 phone_number 있음", ne & f["phone_number"].notna(), f)
    fails += violations("NOT_ELIGIBLE인데 is_privacy_agreed=true", ne & (f["is_privacy_agreed"] == 1), f)
    assert not fails, "\n".join(fails)


def test_T7_20_reward_claim():
    """workout_count ∈ {3, 5}, 회원당 최대 2행, 5 행이 있으면 3 행도 있음, 완료 history 수 ≥ workout_count,
    완료 3회 이상 회원의 20%가 신청"""
    c = load("workout_reward_claim", ("workout_reward_claim_id", "member_id", "workout_count", "coupon_type", "coupon_status"))
    h = histories()
    done = pd.concat([h["member_one_id"], h["member_two_id"]]).value_counts()
    fails = violations("workout_count ∉ {3, 5}", ~c["workout_count"].isin([3, 5]), c)
    fails += violations("(회원, workout_count) 중복", c.duplicated(["member_id", "workout_count"], keep=False), c)
    per = c.groupby("member_id")["workout_count"].agg(lambda s: set(s))
    fails += violations("회원당 3행 이상", c.groupby("member_id").size() > 2, per.to_frame())
    fails += violations("5 행만 있고 3 행 없음", per.map(lambda s: 5 in s and 3 not in s), per.to_frame())
    fails += violations("완료 history 수 < workout_count",
                        c["member_id"].map(done).fillna(0) < c["workout_count"], c)
    eligible = done.index[done >= 3]
    fails += share_check("T7-20 자격 회원 중 신청", int(eligible.isin(c["member_id"]).sum()), len(eligible), 20)
    assert not fails, "\n".join(fails)


def test_T7_21_reward_coupon_ratio():
    """coupon_type BAEMIN 30 / NAVER_PAY 25 / STARBUCKS 20 / COUPANG 10 / GS25 10 / EMART 5, status PENDING 25 / ISSUED 75"""
    c = load("workout_reward_claim", ("workout_reward_claim_id", "member_id", "workout_count", "coupon_type", "coupon_status"))
    fails = check_ratio("T7-21 coupon_type", c["coupon_type"].value_counts(),
                        {"BAEMIN": 30, "NAVER_PAY": 25, "STARBUCKS": 20, "COUPANG": 10, "GS25": 10, "EMART": 5})
    fails += check_ratio("T7-21 coupon_status", c["coupon_status"].value_counts(), {"PENDING": 25, "ISSUED": 75})
    assert not fails, "\n".join(fails)


# ── 인기도 공유 / 신고 편중 (산출) ──

def test_T7_22_shared_popularity_report():
    """[산출] 회원별 받은 파트너 요청 수 ↔ 받은 찜 수 ↔ 받은 신고 수의 순위 상관이 양수 (활성 회원)"""
    active = ids_with_status(ACTIVE)
    req = received_requests(active)
    fav = load("favorite", ("favorite_id", "from_member_id", "to_member_id"))["to_member_id"].value_counts().reindex(active, fill_value=0)
    rep = load("member_report", ("member_report_id", "report_id", "member_id"))["member_id"].value_counts().reindex(active, fill_value=0)
    report("T7-22 인기도 순위 상관 (산출)",
           f"요청↔찜 {spearman(req, fav):.3f} / 요청↔신고 {spearman(req, rep):.3f} / "
           f"찜↔신고 {spearman(fav, rep):.3f} (모두 양수 기대)")


def test_T7_23_report_target_skew_report():
    """[산출] member_report 대상 중 받은 요청 수 상위 10% 회원 비중(10%보다 높음 기대),
    chat_room_report 대상 중 초고활성 방(TEXT 201건+) 비중(1%보다 높음 기대)"""
    active = ids_with_status(ACTIVE)
    recv = received_requests(active).sort_values(ascending=False)
    top = recv.index[: max(1, len(recv) // 10)]
    mr = load("member_report", ("member_report_id", "report_id", "member_id"))
    cr = load("chat_room_report", ("chat_room_report_id", "report_id", "chat_room_id"))
    tc = room_text_counts()
    hot = tc.index[tc >= 201]
    report("T7-23 신고 대상 편중 (산출)",
           f"member_report 대상 중 인기 상위 10%: {mr['member_id'].isin(top).mean():.2%} (기준 10%)\n"
           f"chat_room_report 대상 중 초고활성 방: {cr['chat_room_id'].isin(hot).mean():.2%} (기준 1%)")
