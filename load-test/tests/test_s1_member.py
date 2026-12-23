"""§1 member 군 (scenario-tests.md T1-01 ~ T1-27)"""
import numpy as np
import pandas as pd

from support import (
    ACTIVE, INCOMPLETE, WITHDRAWN, age_at_now, check_ratio, ids_with_status, iter_chunks, load,
    member_status, members, report, signed_up_ids, violations,
)

ATTR_COLS = ["signup_at", "gender", "birthday", "height", "weight",
             "workout_goal", "workout_style", "workout_experience", "nickname"]
TERMS = {"AGE_OVER_14", "PRIVACY_POLICY", "TERMS_OF_SERVICE", "LOCATION_SERVICE"}


def per_member_count(member_ids: pd.Index, owner_ids: pd.Series) -> pd.Series:
    """member_ids 각각이 owner_ids에 몇 번 나오는지 (0건 포함)"""
    return owner_ids.value_counts().reindex(member_ids, fill_value=0)


def signed_up_attrs() -> pd.DataFrame:
    m = load("member", ("member_id", "signup_at", "deleted_at", "gender", "birthday", "height", "weight", "provider"),
             cats=("gender", "provider"))
    return m[m["member_id"].isin(signed_up_ids())]


# ── 규모 ──

def test_T1_01_member_status_ratio():
    """member 상태 비율: 활성 62.5 / 미완료 19.2 / 탈퇴 18.3"""
    fails = check_ratio("T1-01 member 상태", members()["status"].value_counts(),
                        {ACTIVE: 62.5, INCOMPLETE: 19.2, WITHDRAWN: 18.3})
    assert not fails, "\n".join(fails)


def test_T1_02_incomplete_member_has_no_attributes():
    """미완료 회원: signup_at·gender·birthday·height·weight·goal·style·experience·nickname 전부 NULL"""
    bad = {c: 0 for c in ATTR_COLS}
    for c in iter_chunks("member", ["deleted_at", *ATTR_COLS], dtype=dict.fromkeys(ATTR_COLS, "string")):
        inc = member_status(c["signup_at"], c["deleted_at"]) == INCOMPLETE
        for col in ATTR_COLS:
            bad[col] += int((inc & c[col].notna()).sum())
    fails = [f"미완료 회원 {col} NOT NULL {n:,}건" for col, n in bad.items() if n]
    assert not fails, "\n".join(fails)


def test_T1_03_incomplete_member_has_no_address():
    """미완료 회원의 address 0건"""
    addr = load("address", ("member_id",))
    fails = violations("미완료 회원 address", addr["member_id"].isin(ids_with_status(INCOMPLETE)), addr)
    assert not fails, "\n".join(fails)


def test_T1_04_activity_members_are_active():
    """파트너 요청·채팅·운동 요청의 회원은 모두 활성 회원"""
    active = ids_with_status(ACTIVE)
    fails = []
    pr = load("workout_partner_request", ("workout_partner_request_id", "from_member_id", "to_member_id"))
    wr = load("workout_request", ("workout_request_id", "from_member_id", "to_member_id"))
    for name, df in (("workout_partner_request", pr), ("workout_request", wr)):
        for side in ("from_member_id", "to_member_id"):
            fails += violations(f"{name}.{side} 비활성", ~df[side].isin(active), df)
    cp = load("chat_participant", ("chat_participant_id", "member_id"))
    fails += violations("chat_participant.member_id 비활성", ~cp["member_id"].isin(active), cp)
    bad_msg = 0
    for c in iter_chunks("chat_message", ("member_id",)):
        s = c["member_id"].dropna()  # NOTICE는 NULL (T3-08)
        bad_msg += int((~s.isin(active)).sum())
    if bad_msg:
        fails.append(f"chat_message.member_id 비활성: 위반 {bad_msg:,}건")
    assert not fails, "\n".join(fails)


# ── 가입 완료 회원 속성 ──

def test_T1_05_gender_ratio():
    """성별 남 80 / 여 20 (가입 완료 회원)"""
    fails = check_ratio("T1-05 성별", signed_up_attrs()["gender"].value_counts(), {"MALE": 80, "FEMALE": 20})
    assert not fails, "\n".join(fails)


def test_T1_06_age_group_ratio():
    """나이대 20대 50.4 / 30대 35.6 / 40대 6.7 / 10대 6.5 / 50대+ 0.8 (birthday 기준, NOW 시점 나이)"""
    bday = pd.to_datetime(signed_up_attrs()["birthday"].dropna(), format="%Y-%m-%d")
    age = age_at_now(bday)
    group = pd.Series(np.select([age < 20, age < 30, age < 40, age < 50], ["10대", "20대", "30대", "40대"], "50대+"))
    fails = check_ratio("T1-06 나이대", group.value_counts(),
                        {"20대": 50.4, "30대": 35.6, "40대": 6.7, "10대": 6.5, "50대+": 0.8})
    assert not fails, "\n".join(fails)


def test_T1_07_provider_ratio():
    """provider KAKAO 72.5 / GOOGLE 14.6 / APPLE 12.9 (가입 완료 회원)"""
    fails = check_ratio("T1-07 provider", signed_up_attrs()["provider"].value_counts(),
                        {"KAKAO": 72.5, "GOOGLE": 14.6, "APPLE": 12.9})
    assert not fails, "\n".join(fails)


def test_T1_08_height_weight_conditional_report():
    """[산출] 키가 성별에 따라 다름(남 평균 > 여 평균), 체중이 키와 양의 상관"""
    m = signed_up_attrs()
    by_gender = m.groupby("gender", observed=True)[["height", "weight"]].mean().round(1)
    corr_all = m["height"].corr(m["weight"])
    corr_g = m.groupby("gender", observed=True).apply(lambda g: g["height"].corr(g["weight"]), include_groups=False)
    report("T1-08 키·체중 (산출)",
           f"성별 평균\n{by_gender.to_string()}\n"
           f"남 평균 키 > 여 평균 키: {by_gender.loc['MALE', 'height'] > by_gender.loc['FEMALE', 'height']}\n"
           f"키-체중 상관 전체 {corr_all:.3f} / 성별 {corr_g.round(3).to_dict()}")


def test_T1_10_apple_member_fcm_platform_is_ios():
    """APPLE 회원의 fcm_token.platform = IOS 100%"""
    m = signed_up_attrs()
    apple = m.loc[m["provider"] == "APPLE", "member_id"]
    fcm = load("fcm_token", ("fcm_token_id", "member_id", "platform"))
    fcm = fcm[fcm["member_id"].isin(apple)]
    fails = violations("APPLE 회원 fcm platform ≠ IOS", fcm["platform"] != "IOS", fcm)
    assert not fails, "\n".join(fails)


def test_T1_11_score_from_received_reviews():
    """member.score = 36 + Σ(받은 리뷰 GOOD +0.2 / NORMAL 0 / BAD −0.3), 리뷰 없으면 36"""
    rv = load("review", ("to_member_id", "type"), cats=("type",))
    delta = rv["type"].map({"GOOD": 0.2, "NORMAL": 0.0, "BAD": -0.3}).astype("float64")
    fails = violations("review.type이 GOOD/NORMAL/BAD 밖", delta.isna(), rv)
    gained = delta.groupby(rv["to_member_id"]).sum()
    m = load("member", ("member_id", "score"))
    expected = 36 + m["member_id"].map(gained).fillna(0.0)
    fails += violations("score ≠ 36 + 리뷰 가산", (m["score"] - expected).abs() > 1e-6,
                        m.assign(expected=expected))
    assert not fails, "\n".join(fails)


def test_T1_12_no_admin():
    """role ADMIN 0건 (전원 USER)"""
    m = load("member", ("member_id", "role"), cats=("role",))
    fails = violations("role ≠ USER", m["role"] != "USER", m)
    assert not fails, "\n".join(fails)


def test_T1_13_intro_fill_ratio():
    """intro 채움 50% (가입 완료 회원 기준)"""
    filled = empty = 0
    for c in iter_chunks("member", ("signup_at", "deleted_at", "intro"), dtype={"intro": "string"}):
        su = member_status(c["signup_at"], c["deleted_at"]).isin([ACTIVE, WITHDRAWN])
        has = c["intro"].notna() & (c["intro"] != "")
        filled += int((su & has).sum())
        empty += int((su & ~has).sum())
    fails = check_ratio("T1-13 intro", {"채움": filled, "비움": empty}, {"채움": 50, "비움": 50})
    assert not fails, "\n".join(fails)


# ── address ──

def test_T1_14_one_address_per_signed_up_member():
    """가입 완료 회원당 address 정확히 1건"""
    cnt = per_member_count(signed_up_ids(), load("address", ("member_id",))["member_id"])
    fails = violations("가입 완료 회원 address ≠ 1건", cnt != 1, cnt.rename("address 수").to_frame())
    assert not fails, "\n".join(fails)


def test_T1_15_si_do_is_seoul():
    """si_do 서울 100%"""
    a = load("address", ("address_id", "si_do"), cats=("si_do",))
    fails = violations("si_do ≠ 서울", a["si_do"] != "서울", a)
    assert not fails, "\n".join(fails)


def test_T1_16_gu_uniform():
    """서울 25개 구 균등: 각 구 4%"""
    counts = load("address", ("si_gun_gu",), cats=("si_gun_gu",))["si_gun_gu"].value_counts()
    fails = [] if len(counts) == 25 else [f"구 종류 {len(counts)}개 (기대 25개)"]
    fails += check_ratio("T1-16 구 비율", counts, dict.fromkeys(counts.index, 4.0))
    assert not fails, "\n".join(fails)


def _cross(o: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _max_pairwise_m(lat: np.ndarray, lng: np.ndarray) -> float:
    """점들 사이 최대 거리(m). 로컬 평면 투영 → 볼록 껍질 → 껍질 꼭짓점 쌍 거리 (100m 규모라 평면 근사로 충분)."""
    lat0 = np.radians(lat.mean())
    pts = np.unique(np.c_[np.radians(lng) * np.cos(lat0), np.radians(lat)] * 6_371_000, axis=0)
    if len(pts) < 2:
        return 0.0
    hull = []
    for seq in (pts, pts[::-1]):  # Andrew monotone chain (lower + upper)
        part = []
        for p in seq:
            while len(part) >= 2 and _cross(part[-2], part[-1], p) <= 0:
                part.pop()
            part.append(p)
        hull += part[:-1]
    h = np.array(hull) if len(hull) >= 2 else pts
    return float(np.sqrt(((h[:, None, :] - h[None, :, :]) ** 2).sum(-1)).max())


def test_T1_17_same_dong_coordinates_within_100m():
    """같은 (si_gun_gu, eup_myeon_dong) 회원의 좌표는 서로 100m 이내 (그룹 안 최대 쌍 거리 ≤ 100m)"""
    a = load("address", ("si_gun_gu", "eup_myeon_dong", "lat", "lng"), cats=("si_gun_gu", "eup_myeon_dong"))
    rows = []
    for (gu, dong), g in a.groupby(["si_gun_gu", "eup_myeon_dong"], observed=True):
        d = _max_pairwise_m(g["lat"].to_numpy(), g["lng"].to_numpy())
        if d > 100:
            rows.append(f"{gu} {dong}: 최대 {d:,.1f}m ({len(g):,}명)")
    assert not rows, f"100m 초과 읍면동 {len(rows)}개\n" + "\n".join(rows[:20])


def test_T1_18_dong_kinds_per_gu():
    """구당 읍면동 종류 10~25개"""
    a = load("address", ("si_gun_gu", "eup_myeon_dong"), cats=("si_gun_gu", "eup_myeon_dong"))
    kinds = a.groupby("si_gun_gu", observed=True)["eup_myeon_dong"].nunique()
    bad = kinds[(kinds < 10) | (kinds > 25)]
    assert bad.empty, f"읍면동 종류가 10~25개 밖인 구\n{bad.to_string()}"


# ── workout_time ──

def test_T1_19_slots_per_member():
    """인당 슬롯 수 1개 15 / 2개 25 / 3개 25 / 4개 20 / 5~6개 15, 평균 약 3.0 (분모: workout_time이 있는 회원)"""
    n = load("workout_time", ("member_id",))["member_id"].value_counts()
    label = pd.Series(np.select([n <= 4, n <= 6], [n.astype(str) + "개", "5~6개"], "7개+"), index=n.index)
    report("T1-19 인당 평균 슬롯 (산출)", f"{n.mean():.3f} (목표 약 3.0), 회원 {len(n):,}명")
    fails = check_ratio("T1-19 인당 슬롯 수", label.value_counts(),
                        {"1개": 15, "2개": 25, "3개": 25, "4개": 20, "5~6개": 15})
    assert not fails, "\n".join(fails)


def test_T1_20_slot_unique_and_ratio():
    """회원당 슬롯 중복 없음 (비복원), name 비율 = 실측 슬롯 비율"""
    wt = load("workout_time", ("member_id", "name"), cats=("name",))
    fails = violations("회원당 슬롯 중복", wt.duplicated(["member_id", "name"]), wt)
    fails += check_ratio("T1-20 슬롯 name", wt["name"].value_counts(), {
        "WEEKDAY_DAWN": 4.9, "WEEKDAY_MORNING": 8.6, "WEEKDAY_AFTERNOON": 13.3, "WEEKDAY_EVENING": 22.7,
        "WEEKEND_DAWN": 4.1, "WEEKEND_MORNING": 13.5, "WEEKEND_AFTERNOON": 20.3, "WEEKEND_EVENING": 12.6,
    })
    assert not fails, "\n".join(fails)


# ── term ──

def test_T1_21_signed_up_member_agreed_all_terms():
    """가입 완료 회원: 4개 약관 모두 is_agreed=true"""
    t = load("term", ("member_id", "name", "is_agreed"), cats=("name",))
    su = signed_up_ids()
    t = t[t["member_id"].isin(su)]
    agreed = t[t["is_agreed"] == 1].groupby("member_id")["name"].apply(lambda s: frozenset(s.astype(str)))
    rows = t.groupby("member_id").size().reindex(su, fill_value=0)
    ok = agreed.reindex(su).map(lambda s: s == TERMS if isinstance(s, frozenset) else False)
    fails = violations("가입 완료 회원 4개 약관 동의 아님", ~ok, rows.rename("term 행 수").to_frame())
    fails += violations("가입 완료 회원 term 행 수 ≠ 4", rows != 4, rows.rename("term 행 수").to_frame())
    assert not fails, "\n".join(fails)


def test_T1_22_incomplete_member_terms():
    """미완료 회원: 40%가 AGE_OVER_14 1건만, 나머지 60%는 0건"""
    t = load("term", ("member_id", "name"), cats=("name",))
    inc = ids_with_status(INCOMPLETE)
    t = t[t["member_id"].isin(inc)]
    names = t.groupby("member_id")["name"].apply(lambda s: tuple(sorted(s.astype(str)))).reindex(inc)
    label = names.map(lambda v: "0건" if not isinstance(v, tuple) else ("AGE_OVER_14만" if v == ("AGE_OVER_14",) else f"기타 {v}"))
    fails = check_ratio("T1-22 미완료 회원 term", label.value_counts(), {"AGE_OVER_14만": 40, "0건": 60})
    assert not fails, "\n".join(fails)


# ── member_image / image ──

def test_T1_23_profile_image():
    """PROFILE: 가입 완료 회원의 85%가 1장, seq NULL"""
    mi = load("member_image", ("member_image_id", "member_id", "type", "seq"), cats=("type",))
    prof = mi[mi["type"] == "PROFILE"]
    fails = violations("PROFILE seq NOT NULL", prof["seq"].notna(), prof)
    n = per_member_count(signed_up_ids(), prof["member_id"])
    label = n.map(lambda k: f"{k}장" if k <= 1 else "2장+")
    fails += check_ratio("T1-23 PROFILE 장수", label.value_counts(), {"1장": 85, "0장": 15})
    assert not fails, "\n".join(fails)


def test_T1_24_workout_images():
    """WORKOUT 장수 0장 45 / 1장 25 / 2장 15 / 3장 15 (가입 완료 회원), seq 100·200·300"""
    mi = load("member_image", ("member_image_id", "member_id", "type", "seq"), cats=("type",))
    w = mi[mi["type"] == "WORKOUT"].sort_values(["member_id", "seq"])
    expected_seq = (w.groupby("member_id").cumcount() + 1) * 100  # 회원별 100, 200, 300 순서
    fails = violations("WORKOUT seq가 회원별 100·200·300 순서 아님", ~(w["seq"] == expected_seq), w)
    n = per_member_count(signed_up_ids(), w["member_id"])
    label = n.map(lambda k: f"{k}장" if k <= 3 else "4장+")
    fails += check_ratio("T1-24 WORKOUT 장수", label.value_counts(), {"0장": 45, "1장": 25, "2장": 15, "3장": 15})
    assert not fails, "\n".join(fails)


def test_T1_25_image_member_image_one_to_one():
    """image와 member_image 1:1"""
    mi = load("member_image", ("member_image_id", "image_id"))
    img = pd.Index(load("image", ("image_id",))["image_id"])
    fails = violations("member_image.image_id 중복", mi["image_id"].duplicated(keep=False), mi)
    fails += violations("member_image.image_id가 image에 없음", ~mi["image_id"].isin(img), mi)
    orphan = img.difference(pd.Index(mi["image_id"]))
    if len(orphan):
        fails.append(f"member_image가 없는 image {len(orphan):,}건 (예: {list(orphan[:5])})")
    assert not fails, "\n".join(fails)


def test_T1_26_image_deleted_ratio():
    """image.deleted_at 5%"""
    deleted = sum(int(c["deleted_at"].notna().sum()) for c in iter_chunks("image", ("deleted_at",), dtype={"deleted_at": "string"}))
    total = len(load("image", ("image_id",)))
    fails = check_ratio("T1-26 image.deleted_at", {"삭제": deleted, "유지": total - deleted}, {"삭제": 5, "유지": 95})
    assert not fails, "\n".join(fails)


def test_T1_27_image_url_length():
    """image.url 길이 100~200자"""
    bad, sample = 0, []
    for c in iter_chunks("image", ("image_id", "url"), dtype={"url": "string"}):
        ln = c["url"].fillna("").str.len()
        m = (ln < 100) | (ln > 200)
        bad += int(m.sum())
        sample += c.loc[m, "image_id"].head(5 - len(sample)).tolist() if len(sample) < 5 else []
    assert bad == 0, f"url 길이 100~200자 밖: 위반 {bad:,}건 (image_id 예: {sample})"
