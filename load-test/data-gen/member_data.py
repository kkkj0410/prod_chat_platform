#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FitBuddy 부하테스트용 합성 데이터 CSV 생성기: 주변 회원 조회 API 전용 (회원 수 기준)
=========================================================================
■ 대상 API: GET /api/v1/members/local/{seed} (docs/api/README.md)
   API가 읽는 7개 테이블만 생성합니다 (사용자 결정 2026-12-23).
     member, address, member_image, image          ← 후보 조회 (삭제 여부, 서울 좌표 범위, PROFILE 사진, 속성 필터)
     workout_partner_request                       ← 후보별 최신 파트너 요청 상태
     chat_room, chat_participant                   ← ACCEPT 요청의 채팅방 id
   그 밖의 테이블(workout_partner, workout_time, term, 채팅 메시지, 운동 요청, 리뷰, 알림, 통계 등)은 만들지 않으며,
   출력 폴더에 이전 실행의 해당 CSV가 남아 있으면 삭제합니다 (load.py가 폴더 안 CSV를 모두 적재하므로).

■ 근거: docs/load-test/scenario.md, docs/load-test/schema.sql (생성기 동작은 시나리오 근거가 아님)
   검증: load-test/script/run_tests.py (생략한 테이블이 필요한 항목은 이번 생성 데이터의 결과가 아님)
   archive/chat_message_data.py 는 import하지 않습니다 (분포 상수 중 시나리오에 없는 값만 참고해 옮김).

■ 생략한 테이블에서 계산되는 값 (원본이 없는 상태로 계산, 사용자 결정 2026-12-23)
   - member.score = 36 (리뷰 없음), chat_room.last_message_at = NULL (메시지 없음)
   - member.member_withdraw_reason_id = NULL (member_withdraw_reason 미생성)

■ 파트너 요청 생성 방식
   1) 응답 유형(수락 35 / 거절 15 / 취소 5 / 무응답 45)을 먼저 뽑음
   2) 요청 시각: 무응답은 시나리오 분포(최근 7일 33 / 8~30일 37 / 31~90일 30) 그대로.
      응답한 요청은 '요청 후 응답 지연'이 NOW를 넘지 않아야 하므로 (요청 일, 지연) 결합분포를 IPF로 맞춰
      요청 시각 분포와 지연 분포(1h 이내 30 / 1~24h 70)를 둘 다 지킴. 시간대(§0)는 기각 샘플링으로 반영
   3) 보내는 회원: 그 시각에 이미 가입한 활성 회원 중 로그정규(σ) 가중치로 선택
   4) 받는 회원: 거리 구간 배수(2km ×8 / 5km ×4 / 10km ×2 / 그 밖 ×1) × 인기도 pop_j 로 읍면동 → 회원을 뽑고,
      나이대·목적·스타일·경력·성별 배수와 '그 시각에 가입했는지'는 기각 샘플링으로 반영
   5) 제약: 수락 이후 그 쌍의 요청 없음, 같은 방향 PENDING 뒤 재요청 없음, 같은 방향 최대 3건, 양방향 동시 PENDING 없음
   6) 파트너 상한 50명: 수락을 응답 시각 순으로 처리해 상한을 넘으면 24시간 지난 요청은 EXPIRE, 최근 24시간 요청은 PENDING
      (보정 없음 → 최종 PENDING이 2%보다 높게 나옴, 사용자 결정 2026-12-23)

■ 부하 테스트 계정 등급 (member_login.py 가 email 로 등급을 읽음)
   활성 회원을 파트너 요청 수(보낸 + 받은) 순으로 heavy 5% / normal 25% / light 70% 로 나눠 email = {tier}{순위}@email.com.
   채팅 메시지를 만들지 않으므로 채팅 수는 점수에 넣지 않음.

■ 실행 예
   python member_data.py                                   # 활성 312.5만 (member 500만)
   python member_data.py --members 100000 --out ./small    # 소규모 검증
■ 출력: <out>/*.csv (헤더 포함, NULL = \\N) + <out>/load_data.sql + <out>/generation_log.txt
=========================================================================
"""
import argparse
import os
import re
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.normpath(os.path.join(HERE, "..", "out", "data"))
SCHEMA = os.path.normpath(os.path.join(HERE, "..", "..", "docs", "load-test", "schema.sql"))

# =====================================================================
# 시나리오 값 (scenario.md 절 번호)
# =====================================================================
DEFAULT_ACTIVE = 3_125_000                       # [규모 예외] 활성 312.5만 → member 500만
STATUS_SHARE = (.625, .192, .183)                # §1 활성 / 미완료 / 탈퇴
D_DAYS = 90                                      # §0 운영 기간
SIGNUP_WIN, SIGNUP_P = [(0, 30), (30, 60), (60, 90)], [.45, .33, .22]          # §0 signup_at (일)
TOD_TARGET = np.array([.40, .20, .25, .15])      # §0 시간대: 평일 18~24 / 평일 9~18 / 주말 12~24 / 기타
GENDER_MALE_P = .80                              # §1
AGE_P = [.065, .504, .356, .067, .008]           # §1 10대 / 20대 / 30대 / 40대 / 50대+
AGE_LO, AGE_HI = np.array([14, 20, 30, 40, 50]), np.array([19, 29, 39, 49, 60])
PROV, PROV_P = ["KAKAO", "GOOGLE", "APPLE"], [.725, .146, .129]                   # §1
INTRO_P = .50                                    # §1
DONG_K = (10, 25)                                # §1 구당 읍면동 10~25개 (Zipf)
JITTER_M = 45                                    # §1 같은 읍면동 좌표는 서로 100m 이내 → 중심에서 반경 45m
PROFILE_P = .85                                  # §1 PROFILE 1장
WORKOUT_P = [.45, .25, .15, .15]                 # §1 WORKOUT 0~3장
IMAGE_DELETED_P = .05                            # §1 image.deleted_at
URL_LEN = (100, 200)                             # §7 image.url
REQ_PER_ACTIVE = 10                              # §2 활성 10만 ↔ 요청 100만
RESP_P = [.35, .15, .05, .45]                    # §2 수락 / 거절 / 취소 / 무응답
REQ_WIN, REQ_P = [(0, 7), (7, 30), (30, 90)], [.33, .37, .30]                    # §0 파트너 requested_at (일)
DELAY_P = (.30, .70)                             # §0 responded_at: ≤1h / 1~24h
PARTNER_EXPIRE_H = 24                           # §0 만료 정책: 응답 없는 파트너 요청은 24시간 뒤 EXPIRE
BAND_KM, BAND_MULT = [2, 5, 10], [8, 4, 2, 1]    # §2 거리 배수
AFF = dict(age_same=2.0, age_adj=1.5, goal=1.5, style=1.3, exp=1.2, gender=2.0)  # §2
POP_ZIPF_S = 0.8                                 # §2 수신 Zipf(s≈0.8) + 상한 clamp
CONTENT, CONTENT_P = ["TOGETHER", "LIGHT", "BURN", "ONE_MORE_SET", "CHALLENGE", "SWEAT"], [.25, .25, .15, .15, .10, .10]
PARTNER_CAP = 50                                 # §0
TIER_RATIO = [("heavy", .05), ("normal", .25), ("light", .70)]

# ── 시나리오에 값이 없어 정한 생성 파라미터 (테스트 대상 아님 또는 테스트 결과로 조정) ──
SEND_SIGMA = 0.8                 # 발송 가중치 로그정규 σ (시나리오 σ=1 → 가입 시각 제약으로 쏠림이 커져 낮춤, T2-01로 조정)
POP_CLAMP_Q = 0.0002             # 인기도 상한: 상위 0.02% 회원의 값으로 자름 (T2-02로 조정)
DONG_ZIPF_S = 1.0
DONG_SPREAD_KM = 2.2             # 구 중심에서 읍면동 중심까지 최대 거리
HEIGHT = {0: (174.0, 6.0), 1: (161.5, 5.5)}      # 남, 여 (평균, 표준편차) cm
BMI = {0: (24.0, 3.0), 1: (21.0, 2.5)}
GOALS = ["WEIGHT_LOSS", "STRENGTH_GAIN", "ENDURANCE", "BODY_CORRECTION", "STRESS_RELIEF", "PERFORMANCE_GOAL",
         "HEALTH_MAINTENANCE"]
GOAL_P = [.30, .25, .08, .08, .08, .06, .15]
STYLES = ["CARDIO", "STRENGTH", "TENSION", "BALANCE", "PERFORMANCE", "PARTNER"]
STYLE_M = np.array([[.35, .10, .10, .25, .05, .15], [.03, .45, .30, .07, .07, .08], [.40, .05, .05, .15, .25, .10],
                    [.10, .15, .25, .35, .05, .10], [.20, .10, .15, .20, .05, .30], [.10, .20, .10, .15, .35, .10],
                    [.20, .10, .10, .35, .05, .20]])
EXPS = ["JUST_STARTED", "UNDER_ONE_YEAR", "ONE_TO_THREE_YEARS", "FOUR_TO_SIX_YEARS", "OVER_SEVEN_YEARS"]
EXP_P = [.20, .25, .27, .15, .13]
GU = [("강남구", 37.5172, 127.0473), ("강동구", 37.5301, 127.1238), ("강북구", 37.6396, 127.0257),
      ("강서구", 37.5509, 126.8495), ("관악구", 37.4784, 126.9516), ("광진구", 37.5385, 127.0824),
      ("구로구", 37.4954, 126.8874), ("금천구", 37.4519, 126.8955), ("노원구", 37.6542, 127.0568),
      ("도봉구", 37.6688, 127.0471), ("동대문구", 37.5744, 127.0396), ("동작구", 37.5124, 126.9393),
      ("마포구", 37.5663, 126.9019), ("서대문구", 37.5791, 126.9368), ("서초구", 37.4837, 127.0324),
      ("성동구", 37.5634, 127.0369), ("성북구", 37.5894, 127.0167), ("송파구", 37.5145, 127.1059),
      ("양천구", 37.5169, 126.8664), ("영등포구", 37.5264, 126.8962), ("용산구", 37.5324, 126.9906),
      ("은평구", 37.6027, 126.9291), ("종로구", 37.5735, 126.9790), ("중구", 37.5641, 126.9979),
      ("중랑구", 37.6063, 127.0926)]
INTROS = ["같이 운동하실 분 찾아요", "주 3회 헬스장 다녀요", "러닝 메이트 구합니다", "초보지만 열심히 해요", "퇴근 후 운동해요"]
PASSWORD = "$2a$10$xhq5hVbNIBakzVhy3/rkZOXuCz57cABh6hMYUfoiwusdtfq5qLOl."
OUT_TABLES = ["member", "address", "image", "member_image", "workout_partner_request", "chat_room", "chat_participant"]
CHUNK_ROWS = 2_000_000
DAY, HOUR = 86400, 3600

# 실행 시 설정
NOW = START = 0
rng: np.random.Generator = np.random.default_rng(0)
WRITTEN: list[tuple[str, list[str], int]] = []


class Tee:
    def __init__(self, *s): self.s = s
    def write(self, x):
        for f in self.s: f.write(x); f.flush()          # 파일로 넘겨도 진행 로그가 바로 보이게
    def flush(self):
        for f in self.s: f.flush()


# =====================================================================
# 공용
# =====================================================================
def dt_col(sec: np.ndarray) -> pd.Series:
    """epoch 초 → datetime (음수는 NULL)"""
    s = pd.Series(np.asarray(sec, dtype=np.int64).astype("datetime64[s]"))
    return s.mask(np.asarray(sec) < 0)


def write_table(name: str, n: int, build) -> None:
    """build(lo, hi) -> DataFrame 을 CHUNK_ROWS 행씩 이어 씀"""
    path = os.path.join(OUT, f"{name}.csv")
    cols: list[str] = []
    for i, lo in enumerate(range(0, max(n, 1), CHUNK_ROWS)):
        df = build(lo, min(lo + CHUNK_ROWS, n))
        df.to_csv(path, mode="w" if i == 0 else "a", header=(i == 0), index=False, na_rep="\\N",
                  date_format="%Y-%m-%d %H:%M:%S", lineterminator="\n", encoding="utf-8")
        cols = list(df.columns)
    WRITTEN.append((name, cols, n))
    print(f"  {name:<30s}{n:>14,d}")


def tod_bucket(ts: np.ndarray) -> np.ndarray:
    day = ts // DAY
    wd = (day + 3) % 7                                   # 1970-01-01 = 목요일, 월=0
    h = (ts % DAY) // HOUR
    we = wd >= 5
    return np.select([~we & (h >= 18), ~we & (h >= 9) & (h < 18), we & (h >= 12)], [0, 1, 2], 3)


NATURAL = np.array([30, 45, 24, 69]) / 168               # 일주일 중 각 시간대 시간 비중
TOD_ACC = (TOD_TARGET / NATURAL) / (TOD_TARGET / NATURAL).max()


def sample_times(age_lo: np.ndarray, age_hi: np.ndarray) -> np.ndarray:
    """나이(NOW − 시각, 초)가 [lo, hi] 안이고 §0 시간대 분포를 따르는 시각 (기각 샘플링)"""
    lo = np.asarray(age_lo, np.float64)
    hi = np.asarray(age_hi, np.float64)
    out = np.empty(len(lo), np.int64)
    todo = np.arange(len(lo))
    while todo.size:
        t = (NOW - rng.uniform(lo[todo], hi[todo])).astype(np.int64)
        ok = rng.random(todo.size) < TOD_ACC[tod_bucket(t)]
        out[todo[ok]] = t[ok]
        todo = todo[~ok]
    return out


def window_ages(n: int, wins, probs) -> tuple[np.ndarray, np.ndarray]:
    w = rng.choice(len(wins), n, p=probs)
    lo = np.array([a for a, _ in wins], np.float64)[w] * DAY
    hi = np.array([b for _, b in wins], np.float64)[w] * DAY
    return lo, hi


def categorical_rows(cum: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """행마다 다른 누적분포 cum[row]에서 한 번씩 뽑기 (cum: K×M, 마지막 열 1)"""
    K, M = cum.shape
    flat = (cum + np.arange(K)[:, None]).ravel()
    u = rows + rng.random(len(rows)) * (1 - 1e-12)
    return np.searchsorted(flat, u, side="right") - rows * M


# =====================================================================
# member 군
# =====================================================================
def build_members(n_active: int) -> dict:
    n_total = int(round(n_active / STATUS_SHARE[0]))
    n_inc = int(round(n_total * STATUS_SHARE[1]))
    n_wd = n_total - n_active - n_inc
    status = rng.permutation(np.r_[np.zeros(n_active, np.int8), np.ones(n_inc, np.int8), np.full(n_wd, 2, np.int8)])
    signed = status != 1

    signup = np.full(n_total, -1, np.int64)
    lo, hi = window_ages(int(signed.sum()), SIGNUP_WIN, SIGNUP_P)
    signup[signed] = sample_times(lo, hi)
    created = np.where(signed, np.maximum(signup - rng.integers(60, 1800, n_total), START),
                       NOW - rng.integers(0, D_DAYS * DAY, n_total))
    order = np.argsort(created, kind="stable")            # member_id는 created_at 순
    status, signed, signup, created = status[order], signed[order], signup[order], created[order]
    deleted = np.where(status == 2, signup + (rng.random(n_total) * (NOW - signup)).astype(np.int64), -1)

    gender = (rng.random(n_total) >= GENDER_MALE_P).astype(np.int8)          # 0 남 / 1 여
    ag = rng.choice(5, n_total, p=AGE_P)
    age = rng.integers(AGE_LO[ag], AGE_HI[ag] + 1)
    now_d = pd.Timestamp(NOW, unit="s")
    anchor = pd.to_datetime(pd.DataFrame({"year": now_d.year - age, "month": now_d.month, "day": now_d.day}))
    birthday = (anchor - pd.to_timedelta(rng.integers(0, 365, n_total), unit="D")).to_numpy()
    h_mu = np.where(gender == 0, HEIGHT[0][0], HEIGHT[1][0]); h_sd = np.where(gender == 0, HEIGHT[0][1], HEIGHT[1][1])
    height = np.clip(np.rint(rng.normal(h_mu, h_sd)), 140, 205).astype(np.int64)
    b_mu = np.where(gender == 0, BMI[0][0], BMI[1][0]); b_sd = np.where(gender == 0, BMI[0][1], BMI[1][1])
    weight = np.clip(np.rint(np.clip(rng.normal(b_mu, b_sd), 16, 40) * (height / 100) ** 2), 35, 160).astype(np.int64)
    goal = rng.choice(len(GOALS), n_total, p=GOAL_P)
    style = categorical_rows(np.cumsum(STYLE_M / STYLE_M.sum(1, keepdims=True), 1), goal)
    exp = rng.choice(len(EXPS), n_total, p=EXP_P)
    prov = rng.choice(3, n_total, p=PROV_P)
    intro = signed & (rng.random(n_total) < INTRO_P)
    print(f"  member 전체 {n_total:,} = 활성 {n_active:,} / 미완료 {n_inc:,} / 탈퇴 {n_wd:,}")
    return dict(n=n_total, status=status, signed=signed, signup=signup, created=created, deleted=deleted,
                gender=gender, ag=ag, birthday=birthday, height=height, weight=weight, goal=goal, style=style,
                exp=exp, prov=prov, intro=intro)


def build_addresses(M: dict) -> dict:
    """가입 완료 회원당 1건. 읍면동 중심 좌표 + 반경 45m 지터"""
    idx = np.flatnonzero(M["signed"])
    n = len(idx)
    gu = rng.integers(0, len(GU), n)
    k_per_gu = rng.integers(DONG_K[0], DONG_K[1] + 1, len(GU))
    dong_gu = np.repeat(np.arange(len(GU)), k_per_gu)
    dong_no = np.concatenate([np.arange(k) for k in k_per_gu])
    r = DONG_SPREAD_KM * np.sqrt(rng.random(len(dong_gu))); th = rng.uniform(0, 2 * np.pi, len(dong_gu))
    glat = np.array([g[1] for g in GU])[dong_gu]; glng = np.array([g[2] for g in GU])[dong_gu]
    dlat = glat + r * np.sin(th) / 111.32
    dlng = glng + r * np.cos(th) / (111.32 * np.cos(np.radians(glat)))
    start = np.r_[0, np.cumsum(k_per_gu)[:-1]]
    dong = np.empty(n, np.int64)
    for g in range(len(GU)):
        sel = np.flatnonzero(gu == g)
        K = k_per_gu[g]
        w = 1 / np.arange(1, K + 1) ** DONG_ZIPF_S
        dong[sel] = start[g] + rng.choice(K, len(sel), p=w / w.sum())
    rr = JITTER_M * np.sqrt(rng.random(n)); tt = rng.uniform(0, 2 * np.pi, n)
    lat = dlat[dong] + rr * np.sin(tt) / 111_320
    lng = dlng[dong] + rr * np.cos(tt) / (111_320 * np.cos(np.radians(dlat[dong])))
    member_dong = np.full(M["n"], -1, np.int64)
    member_dong[idx] = dong
    return dict(idx=idx, dong=dong, lat=lat, lng=lng, dong_gu=dong_gu, dong_no=dong_no, dlat=dlat, dlng=dlng,
                member_dong=member_dong)


def emit_member_group(M: dict, A: dict) -> None:
    gname = np.array([g[0] for g in GU], dtype=object)
    dname = np.array([f"{GU[g][0][:-1]}{k + 1}동" for g, k in zip(A["dong_gu"], A["dong_no"])], dtype=object)
    n = len(A["idx"])
    road = rng.integers(1, 300, n); no = rng.integers(1, 200, n)

    def addr(lo, hi):
        mi = A["idx"][lo:hi]; d = A["dong"][lo:hi]
        g = gname[A["dong_gu"][d]]
        return pd.DataFrame(dict(
            address_id=np.arange(lo + 1, hi + 1), member_id=mi + 1, created_at=dt_col(M["signup"][mi]),
            updated_at=dt_col(M["signup"][mi]), deleted_at=None, si_do="서울", si_gun_gu=g, eup_myeon_dong=dname[d],
            lat=A["lat"][lo:hi].round(6), lng=A["lng"][lo:hi].round(6),
            full_address=[f"서울 {a} {b} 테스트로{r}길 {k}" for a, b, r, k in
                          zip(g.tolist(), dname[d].tolist(), road[lo:hi].tolist(), no[lo:hi].tolist())]))
    write_table("address", n, addr)

    # image / member_image (1:1, id 같음). 가입 완료 회원: PROFILE 85% 1장, WORKOUT 0~3장
    s = np.flatnonzero(M["signed"])
    prof = s[rng.random(len(s)) < PROFILE_P]
    wk_n = rng.choice(4, len(s), p=WORKOUT_P)
    wk_m = np.repeat(s, wk_n)
    wk_seq = (np.arange(len(wk_m)) - np.repeat(np.cumsum(wk_n) - wk_n, wk_n) + 1) * 100
    mem = np.r_[prof, wk_m]
    is_prof = np.r_[np.ones(len(prof), bool), np.zeros(len(wk_m), bool)]
    seq = np.r_[np.full(len(prof), -1), wk_seq]
    o = np.lexsort((seq, mem))                                     # 회원별로 묶어 id 부여
    mem, is_prof, seq = mem[o], is_prof[o], seq[o]
    ni = len(mem)
    cr = np.minimum(M["signup"][mem] + rng.integers(60, 3600, ni), NOW)
    dele = np.full(ni, -1, np.int64)
    n_del = int(round(ni * IMAGE_DELETED_P))
    cand = np.flatnonzero(~is_prof)                               # 삭제는 WORKOUT 사진에서 (부족하면 PROFILE까지)
    if len(cand) < n_del:
        cand = np.arange(ni)
    pick = rng.choice(cand, n_del, replace=False)
    dele[pick] = cr[pick] + (rng.random(n_del) * (NOW - cr[pick])).astype(np.int64)
    base = "https://cdn.fitbuddy-test.com/images/"
    pool = "".join(rng.choice(list("0123456789abcdef"), 8000))

    def mi_df(lo, hi):
        sq = seq[lo:hi]
        return pd.DataFrame(dict(
            member_image_id=np.arange(lo + 1, hi + 1), member_id=mem[lo:hi] + 1, image_id=np.arange(lo + 1, hi + 1),
            created_at=dt_col(cr[lo:hi]), updated_at=dt_col(cr[lo:hi]), deleted_at=None,
            seq=pd.Series(sq, dtype="Int64").where(sq >= 0, pd.NA),
            type=np.where(is_prof[lo:hi], "PROFILE", "WORKOUT")))

    def img_df(lo, hi):
        L = rng.integers(URL_LEN[0], URL_LEN[1] + 1, hi - lo) - len(base) - 4
        st = rng.integers(0, 8000 - 200, hi - lo)
        return pd.DataFrame(dict(
            image_id=np.arange(lo + 1, hi + 1), created_at=dt_col(cr[lo:hi]), updated_at=dt_col(cr[lo:hi]),
            deleted_at=dt_col(dele[lo:hi]),
            url=[base + pool[a:a + b] + ".jpg" for a, b in zip(st.tolist(), L.tolist())]))
    write_table("member_image", ni, mi_df)
    write_table("image", ni, img_df)


# =====================================================================
# 파트너 요청
# =====================================================================
def request_times(n: int, resp: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """요청 시각과 응답 지연(초, 무응답은 -1). 응답한 요청은 (요청 일, 지연 시간) 결합분포를 IPF로 맞춤"""
    t = np.empty(n, np.int64)
    delay = np.full(n, -1, np.int64)
    none = resp == 3
    lo, hi = window_ages(int(none.sum()), REQ_WIN, REQ_P)
    t[none] = sample_times(lo, hi)

    days = np.arange(D_DAYS)
    tk = np.where(days < 7, REQ_P[0] / 7, np.where(days < 30, REQ_P[1] / 23, REQ_P[2] / 60))
    hours = np.arange(24)
    tj = np.where(hours == 0, DELAY_P[0], DELAY_P[1] / 23)
    F = np.clip(((days[:, None] + 1) * 24 - (hours[None, :] + 0.5)) / 24, 0, 1)   # 일 k 안에서 지연 j가 가능한 비율
    u, v = np.ones(D_DAYS), np.ones(len(hours))
    for _ in range(2000):
        u = tk / (F @ v)
        v = tj / (F.T @ u)
    P = (F * u[:, None] * v[None, :]).ravel()
    P /= P.sum()
    resp_idx = np.flatnonzero(~none)
    cell = rng.choice(len(P), len(resp_idx), p=P)
    k, j = cell // len(hours), cell % len(hours)
    d = np.where(j == 0, rng.integers(60, HOUR, len(j)), j * HOUR + rng.integers(0, HOUR, len(j)))
    t[resp_idx] = sample_times(np.maximum(k * DAY, d), (k + 1) * DAY)
    delay[resp_idx] = d
    return t, delay


def pick_receivers(snd: np.ndarray, t: np.ndarray, M: dict, A: dict, act: np.ndarray, pop: np.ndarray) -> np.ndarray:
    """거리 배수 × pop 제안분포 + (나이·목적·스타일·경력·성별 배수, 가입 시각) 기각. 실패하면 -1"""
    mdong = A["member_dong"][act]
    D = len(A["dlat"])
    pop_d = np.bincount(mdong, weights=pop, minlength=D)
    la, lo = np.radians(A["dlat"]), np.radians(A["dlng"])
    h = np.sin((la[:, None] - la[None, :]) / 2) ** 2 + np.cos(la[:, None]) * np.cos(la[None, :]) * \
        np.sin((lo[:, None] - lo[None, :]) / 2) ** 2
    dist = 2 * 6371 * np.arcsin(np.sqrt(h))
    mult = np.array(BAND_MULT, float)[np.searchsorted(BAND_KM, dist, side="right")]
    W = mult * pop_d[None, :]
    cum = np.cumsum(W / W.sum(1, keepdims=True), 1)
    cum[:, -1] = 1.0
    o = np.argsort(mdong, kind="stable")                   # 읍면동별로 정렬한 활성 회원
    pc = np.cumsum(pop[o])
    dstart = np.r_[0.0, pc][np.searchsorted(mdong[o], np.arange(D))]
    ag, gl, st, ex, gd = (M[c][act] for c in ("ag", "goal", "style", "exp", "gender"))
    signup = M["signup"][act]
    fmax = AFF["age_same"] * AFF["goal"] * AFF["style"] * AFF["exp"] * AFF["gender"]

    out = np.full(len(snd), -1, np.int64)
    todo = np.arange(len(snd))
    for _ in range(500):
        if not todo.size:
            break
        s = snd[todo]
        e = categorical_rows(cum, mdong[s])
        u = dstart[e] + rng.random(todo.size) * pop_d[e]
        r = o[np.minimum(np.searchsorted(pc, u, side="right"), len(pc) - 1)]
        gap = np.abs(ag[s] - ag[r])
        f = np.where(gap == 0, AFF["age_same"], np.where(gap == 1, AFF["age_adj"], 1.0)) \
            * np.where(gl[s] == gl[r], AFF["goal"], 1.0) * np.where(st[s] == st[r], AFF["style"], 1.0) \
            * np.where(ex[s] == ex[r], AFF["exp"], 1.0) * np.where(gd[s] == gd[r], AFF["gender"], 1.0)
        ok = (r != s) & (signup[r] <= t[todo]) & (rng.random(todo.size) < f / fmax)
        out[todo[ok]] = r[ok]
        todo = todo[~ok]
    return out


def group_start(keys_sorted: np.ndarray) -> np.ndarray:
    """정렬된 키 배열에서 각 원소가 속한 그룹의 시작 위치"""
    new = np.r_[True, keys_sorted[1:] != keys_sorted[:-1]]
    return np.maximum.accumulate(np.where(new, np.arange(len(keys_sorted)), 0))


def build_requests(M: dict, A: dict) -> dict:
    act = np.flatnonzero(M["status"] == 0)
    n_act = len(act)
    R = REQ_PER_ACTIVE * n_act
    resp = rng.choice(4, R, p=RESP_P).astype(np.int8)                  # 0 수락 1 거절 2 취소 3 무응답
    t, delay = request_times(R, resp)

    # 보내는 회원: 그 시각까지 가입한 활성 회원 중 로그정규 가중치
    sw = rng.lognormal(0, SEND_SIGMA, n_act)
    so = np.argsort(M["signup"][act], kind="stable")
    s_sorted = M["signup"][act][so]
    cw = np.cumsum(sw[so])
    n_el = np.searchsorted(s_sorted, t, side="right")
    keep = n_el > 0
    u = rng.random(R) * cw[np.maximum(n_el, 1) - 1]
    snd = so[np.minimum(np.searchsorted(cw, u, side="right"), n_act - 1)]

    # 받는 회원: 인기도 pop_j = Zipf(순위 비율)^-s, 상위 POP_CLAMP_Q 값으로 자름
    rank = rng.permutation(n_act) + 1
    pop = np.minimum((rank / n_act) ** -POP_ZIPF_S, POP_CLAMP_Q ** -POP_ZIPF_S)
    rcv = np.full(R, -1, np.int64)
    for lo in range(0, R, 4_000_000):
        sl = slice(lo, min(lo + 4_000_000, R))
        rcv[sl] = pick_receivers(snd[sl], t[sl], M, A, act, pop)
    keep &= rcv >= 0
    print(f"  요청 후보 {R:,} / 가입 시각·수신자 조건으로 제외 {int((~keep).sum()):,}")
    snd, rcv, t, delay, resp = snd[keep], rcv[keep], t[keep], delay[keep], resp[keep]
    pending = (resp == 3) & (NOW - t <= PARTNER_EXPIRE_H * HOUR)

    # 제약 1: 수락 이후 같은 쌍(양방향) 요청 없음
    pair = np.minimum(snd, rcv).astype(np.int64) * n_act + np.maximum(snd, rcv)
    o = np.lexsort((t, pair))
    gs = group_start(pair[o])
    acc_t = np.where(resp[o] == 0, t[o], np.iinfo(np.int64).max)
    first_acc = np.minimum.reduceat(acc_t, np.unique(gs))[np.searchsorted(np.unique(gs), gs)]
    drop = np.zeros(len(t), bool)
    drop[o[t[o] > first_acc]] = True
    # 제약 2·3: 같은 방향 PENDING 뒤 재요청 없음, 같은 방향 최대 3건
    dkey = snd.astype(np.int64) * n_act + rcv
    o = np.lexsort((t, dkey))
    o = o[~drop[o]]
    gs = group_start(dkey[o])
    pos = np.arange(len(o)) - gs
    pend_t = np.where(pending[o], t[o], np.iinfo(np.int64).max)
    ug = np.unique(gs)
    first_pend = np.minimum.reduceat(pend_t, ug)[np.searchsorted(ug, gs)]
    drop[o[(t[o] > first_pend) | (pos >= 3)]] = True
    n_pair_drop = int(drop.sum())
    keep = ~drop
    snd, rcv, t, delay, resp, pending = snd[keep], rcv[keep], t[keep], delay[keep], resp[keep], pending[keep]

    # 파트너 상한 50명: 응답 시각 순으로 수락 처리
    status = np.where(resp == 1, 1, np.where(resp == 2, 2, np.where(pending, 0, 4))).astype(np.int8)  # 0 P 1 R 2 C 3 A 4 E
    acc = np.flatnonzero(resp == 0)
    acc = acc[np.argsort(t[acc] + delay[acc], kind="stable")]
    deg = [0] * n_act
    ok_acc = np.zeros(len(acc), bool)
    for i, (a, b) in enumerate(zip(snd[acc].tolist(), rcv[acc].tolist())):
        if deg[a] < PARTNER_CAP and deg[b] < PARTNER_CAP:
            deg[a] += 1; deg[b] += 1
            ok_acc[i] = True
    status[acc[ok_acc]] = 3
    over = acc[~ok_acc]
    recent = NOW - t[over] <= PARTNER_EXPIRE_H * HOUR
    status[over] = np.where(recent, 0, 4)
    delay[over] = -1
    delay[(status == 0) | (status == 4)] = -1                           # 응답 시각은 수락·거절·취소만
    # 제약 4: 양방향 동시 PENDING 없음 (늦은 쪽 제거)
    p = np.flatnonzero(status == 0)
    pk = pd.DataFrame({"i": p, "a": snd[p], "b": rcv[p], "t": t[p]})
    both = pk.merge(pk, left_on=["a", "b"], right_on=["b", "a"], suffixes=("", "_r"))
    drop2 = both.loc[both["t"] > both["t_r"], "i"].to_numpy()
    drop2 = np.union1d(drop2, both.loc[(both["t"] == both["t_r"]) & (both["a"] > both["b"]), "i"].to_numpy())
    keep = np.ones(len(t), bool); keep[drop2] = False
    print(f"  제약으로 제거: 쌍 제약 {n_pair_drop:,}건 / 양방향 PENDING {len(drop2):,}건 | "
          f"상한 초과 수락 {len(over):,}건 (24시간 이내 → PENDING {int(recent.sum()):,})")
    snd, rcv, t, delay, status = snd[keep], rcv[keep], t[keep], delay[keep], status[keep]

    o = np.argsort(t, kind="stable")                                   # id는 요청 시각 순
    snd, rcv, t, delay, status = snd[o], rcv[o], t[o], delay[o], status[o]
    content = rng.choice(len(CONTENT), len(t), p=CONTENT_P)
    return dict(act=act, snd=act[snd], rcv=act[rcv], t=t, delay=delay, status=status, content=content)


def emit_requests(P: dict) -> None:
    names = np.array(["PENDING", "REJECT", "CANCEL", "ACCEPT", "EXPIRE"], dtype=object)
    cont = np.array(CONTENT, dtype=object)
    n = len(P["t"])
    responded = np.where(P["delay"] >= 0, P["t"] + P["delay"], -1)
    updated = np.where(responded >= 0, responded, np.where(P["status"] == 4, P["t"] + PARTNER_EXPIRE_H * HOUR, P["t"]))

    def df(lo, hi):
        return pd.DataFrame(dict(
            workout_partner_request_id=np.arange(lo + 1, hi + 1), from_member_id=P["snd"][lo:hi] + 1,
            to_member_id=P["rcv"][lo:hi] + 1, created_at=dt_col(P["t"][lo:hi]), updated_at=dt_col(updated[lo:hi]),
            status=names[P["status"][lo:hi]], requested_at=dt_col(P["t"][lo:hi]), content=cont[P["content"][lo:hi]],
            responded_at=dt_col(responded[lo:hi])))
    write_table("workout_partner_request", n, df)

    acc = np.flatnonzero(P["status"] == 3)
    acc = acc[np.argsort(responded[acc], kind="stable")]
    nr = len(acc)
    one = np.minimum(P["snd"][acc], P["rcv"][acc]) + 1
    two = np.maximum(P["snd"][acc], P["rcv"][acc]) + 1
    cr = responded[acc]

    def room(lo, hi):
        return pd.DataFrame(dict(chat_room_id=np.arange(lo + 1, hi + 1), created_at=dt_col(cr[lo:hi]),
                                 updated_at=dt_col(cr[lo:hi]), deleted_at=None, type="PRIVATE", last_message_at=None))
    write_table("chat_room", nr, room)
    rid = np.repeat(np.arange(1, nr + 1), 2)
    mem = np.column_stack([one, two]).ravel()
    pcr = np.repeat(cr, 2)

    def part(lo, hi):
        return pd.DataFrame(dict(chat_participant_id=np.arange(lo + 1, hi + 1), chat_room_id=rid[lo:hi],
                                 member_id=mem[lo:hi], created_at=dt_col(pcr[lo:hi]), updated_at=dt_col(pcr[lo:hi]),
                                 deleted_at=None))
    write_table("chat_participant", 2 * nr, part)


# =====================================================================
# member (등급 email 포함, 마지막에 씀)
# =====================================================================
def emit_member(M: dict, P: dict) -> None:
    n = M["n"]
    act = P["act"]
    activity = np.bincount(P["snd"], minlength=n) + np.bincount(P["rcv"], minlength=n)
    order = act[np.lexsort((rng.random(len(act)), -activity[act]))]   # 활동 많은 순 (동점은 무작위)
    tier = np.empty(n, dtype=object)
    seq = np.zeros(n, np.int64)
    pos = 0
    for i, (name, share) in enumerate(TIER_RATIO):
        cnt = len(order) - pos if i == len(TIER_RATIO) - 1 else int(round(len(order) * share))
        sel = order[pos:pos + cnt]
        tier[sel] = name
        seq[sel] = np.arange(1, cnt + 1)
        pos += cnt
    mid = np.arange(1, n + 1)
    email = np.array([f"user{i}@fitbuddy-test.com" for i in mid.tolist()], dtype=object)
    email[act] = [f"{tier[i]}{seq[i]}@email.com" for i in act.tolist()]
    s = M["signed"]
    upd = np.maximum.reduce([M["created"], M["signup"], M["deleted"]])

    def df(lo, hi):
        sg = s[lo:hi]
        def opt(vals):  # 미완료 회원은 속성 NULL
            return pd.Series(vals).where(sg, None)
        return pd.DataFrame(dict(
            member_id=mid[lo:hi], member_withdraw_reason_id=None, created_at=dt_col(M["created"][lo:hi]),
            updated_at=dt_col(upd[lo:hi]), deleted_at=dt_col(M["deleted"][lo:hi]), email=email[lo:hi],
            password=PASSWORD, role="USER", provider=np.array(PROV, dtype=object)[M["prov"][lo:hi]],
            provider_id=[f"{PROV[p].lower()}_{i:09d}" for p, i in zip(M["prov"][lo:hi].tolist(), mid[lo:hi].tolist())],
            signup_at=dt_col(M["signup"][lo:hi]),
            nickname=opt([f"버디{i}" for i in mid[lo:hi].tolist()]),
            intro=pd.Series(np.array(INTROS, dtype=object)[rng.integers(0, len(INTROS), hi - lo)]).where(M["intro"][lo:hi], None),
            gender=opt(np.where(M["gender"][lo:hi] == 0, "MALE", "FEMALE")),
            birthday=pd.Series(pd.to_datetime(M["birthday"][lo:hi]).strftime("%Y-%m-%d")).where(sg, None),
            height=pd.Series(M["height"][lo:hi], dtype="Int64").where(sg, pd.NA),
            weight=pd.Series(M["weight"][lo:hi], dtype="Int64").where(sg, pd.NA),
            workout_goal=opt(np.array(GOALS, dtype=object)[M["goal"][lo:hi]]),
            workout_style=opt(np.array(STYLES, dtype=object)[M["style"][lo:hi]]),
            workout_experience=opt(np.array(EXPS, dtype=object)[M["exp"][lo:hi]]),
            score=36.0))
    write_table("member", n, df)
    print("  등급: " + ", ".join(f"{name} {int((tier == name).sum()):,}" for name, _ in TIER_RATIO))


def write_load_sql() -> None:
    lines = ["-- 적재 스크립트 (mysql --local-infile=1 로 접속)", "SET FOREIGN_KEY_CHECKS=0; SET UNIQUE_CHECKS=0; SET autocommit=0;", ""]
    path = os.path.abspath(OUT).replace("\\", "/")
    for name, cols, _ in WRITTEN:
        cl = ", ".join(f"`{c}`" for c in cols)
        lines.append(f"LOAD DATA LOCAL INFILE '{path}/{name}.csv' INTO TABLE `{name}` CHARACTER SET utf8mb4 "
                     f"FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '\"' ESCAPED BY '\\\\' LINES TERMINATED BY '\\n' IGNORE 1 LINES ({cl});")
        lines.append("COMMIT;")
    lines.append("SET FOREIGN_KEY_CHECKS=1; SET UNIQUE_CHECKS=1;")
    open(os.path.join(OUT, "load_data.sql"), "w", encoding="utf-8").write("\n".join(lines))


def remove_stale_csv() -> None:
    """DDL 테이블 중 생성하지 않는 테이블의 이전 CSV 삭제 (load.py가 폴더 안 CSV를 모두 적재하므로)"""
    tables = re.findall(r"CREATE TABLE `([^`]+)`", open(SCHEMA, encoding="utf-8").read())
    for t in tables:
        p = os.path.join(OUT, f"{t}.csv")
        if t not in OUT_TABLES and os.path.exists(p):
            os.remove(p)
            print(f"  [삭제] 이전 {t}.csv (생성하지 않는 테이블)")


def report(M: dict, P: dict) -> None:
    st = pd.Series(P["status"]).map({0: "PENDING", 1: "REJECT", 2: "CANCEL", 3: "ACCEPT", 4: "EXPIRE"})
    act = P["act"]
    recv = np.sort(np.bincount(P["rcv"], minlength=M["n"])[act])[::-1]
    sent = np.sort(np.bincount(P["snd"], minlength=M["n"])[act])[::-1]
    n = len(act)
    print("\n=== 검증 지표 (참고, 확인은 script/run_tests.py) ===")
    print("  파트너 요청 상태: " + " / ".join(f"{k} {v:.1%}" for k, v in st.value_counts(normalize=True).items()))
    print(f"  발송 상위 10% {sent[:n // 10].sum() / sent.sum():.1%} (목표 약 40%)")
    print(f"  수신 상위 1% {recv[:max(1, n // 100)].sum() / recv.sum():.1%} (목표 30~35%) / 상위 10% {recv[:n // 10].sum() / recv.sum():.1%} (목표 약 60%) / 최대 {recv[0]:,}건")
    rooms = int((P["status"] == 3).sum())
    print(f"  채팅방 {rooms:,} / 활성 회원당 평균 방 {2 * rooms / n:.2f}")


# =====================================================================
# main
# =====================================================================
def main():
    global NOW, START, rng, OUT
    ap = argparse.ArgumentParser(description="FitBuddy 부하테스트 CSV 생성기 (주변 회원 조회 API 전용)")
    ap.add_argument("--members", type=int, default=DEFAULT_ACTIVE, help="가입 완료 활성 회원 수 (member 전체 = ÷0.625)")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--now", default="2026-11-16 12:00:00", help="기준 시각 NOW (tests/test_s0_time.py의 NOW과 같아야 함)")
    a = ap.parse_args()
    OUT = a.out
    NOW = int(pd.Timestamp(a.now).value // 10**9)
    START = NOW - D_DAYS * DAY
    rng = np.random.default_rng(a.seed)
    os.makedirs(OUT, exist_ok=True)
    log_f = open(os.path.join(OUT, "generation_log.txt"), "w", encoding="utf-8")
    sys.stdout = Tee(sys.__stdout__, log_f)
    t0 = time.time()
    print(f"▶ 활성 회원={a.members:,} / NOW={a.now} / seed={a.seed} / 출력={os.path.abspath(OUT)}")
    remove_stale_csv()
    print("▶ member 군")
    M = build_members(a.members)
    A = build_addresses(M)
    emit_member_group(M, A)
    print(f"▶ 파트너 요청 ({time.time() - t0:.0f}초)")
    P = build_requests(M, A)
    emit_requests(P)
    print(f"▶ member ({time.time() - t0:.0f}초)")
    emit_member(M, P)
    write_load_sql()
    report(M, P)
    print(f"\n완료: 테이블 {len(WRITTEN)}개, 총 {sum(w[2] for w in WRITTEN):,} 행, {time.time() - t0:.1f}초")
    sys.stdout = sys.__stdout__
    log_f.close()


OUT = DEFAULT_OUT

if __name__ == "__main__":
    main()
