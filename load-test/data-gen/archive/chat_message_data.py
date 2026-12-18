#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FitBuddy 부하테스트용 가짜 데이터 CSV 생성기 (chat_message 기준) [보관]
  ※ 분포·비율 상수의 원본. ../member_data.py 가 이 파일을 import 해 사용하므로 상수 수정은 여기서 한다.
  ※ 출력 기본값 out_dir="../out/data" 는 실행 위치 기준 (load-test/data-gen 에서 실행 시 load-test/out/data).
=========================================================================
■ 크기 조절 노브 (아래 CONFIG 또는 CLI 인자)
   --messages N   : chat_message 목표 건수 (기본 1,000,000). 전체 데이터 크기를 결정.
                    (partner_request / chat_room / workout_request / history / review /
                     notification 등은 이 값에 맞춰 역산됨)
   --members  N   : 가입 완료 활성 회원 수. 회원 도메인 크기를 결정.
                    (address / workout_time / term / image / token / favorite / feedback /
                     reward / DAU 통계 등이 이 값에 비례)
                     기본값 None → 명세 비율(활성 10만 : 메시지 978만)로 --messages에서 자동 산출.
                     직접 지정하면 회원 수와 채팅 규모의 비율이 명세와 어긋나므로 주의.
                     (회원 수 기준 대용량 생성은 member_data.py 사용)
■ 실행 예
   python chat_message_data.py                               # 메시지 100만, 활성 회원 약 1만(자동)
   python chat_message_data.py --messages 5000000 --out ./big
■ 의존성: python>=3.9, numpy, pandas>=1.5
■ 출력: <out>/*.csv (헤더 포함, NULL = \\N, 불리언 = 0/1) + <out>/load_data.sql
=========================================================================
"""
import argparse
import os
import time
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

# =====================================================================
# 1. CONFIG
# =====================================================================
C = SimpleNamespace(
    target_msgs=1_000_000,   # chat_message 목표 건수
    active_members=None,     # None → target_msgs / MSG_PER_ACTIVE_MEMBER (명세 비율 유지)
    out_dir="../out/data",
    seed=42,
    now="2026-11-16 12:00:00",  # 기준 시각 NOW (고정)
    d_days=90,                  # 운영 기간 D
)
MSG_PER_ACTIVE_MEMBER = 97.8    # 명세: 활성 10만 ↔ 메시지 약 978만

# =====================================================================
# 2. 명세 비율 상수 (여기만 고치면 분포가 바뀜)
# =====================================================================
DAY, HOUR = 86400, 3600
BIG = 10 ** 9

TOD = dict(wd_eve=.40, wd_day=.20, we=.25, other=.15)          # 시간대 분포

SIGNUP_EDGES = [(0, 30*DAY), (30*DAY, 60*DAY), (60*DAY, 90*DAY)]
SIGNUP_MASS = [.45, .33, .22]

# 회원 속성
GENDER_MALE_P = .80
AGE_P = [.065, .504, .356, .067, .008]                         # 10대,20대,30대,40대,50+
AGE_LO, AGE_HI = np.array([14, 20, 30, 40, 50]), np.array([19, 29, 39, 49, 60])
PROV = ["KAKAO", "GOOGLE", "APPLE"]; PROV_P = [.725, .146, .129]
GOALS = ["WEIGHT_LOSS", "STRENGTH_GAIN", "ENDURANCE", "BODY_CORRECTION",
         "STRESS_RELIEF", "PERFORMANCE_GOAL", "HEALTH_MAINTENANCE"]
GOAL_P = [.30, .25, .08, .08, .08, .06, .15]                    # ★실분포로 교체 권장
STYLES = ["CARDIO", "STRENGTH", "TENSION", "BALANCE", "PERFORMANCE", "PARTNER"]
STYLE_M = np.array([                                            # ★371명 교차표로 교체 권장
    [.35, .10, .10, .25, .05, .15],
    [.03, .45, .30, .07, .07, .08],
    [.40, .05, .05, .15, .25, .10],
    [.10, .15, .25, .35, .05, .10],
    [.20, .10, .15, .20, .05, .30],
    [.10, .20, .10, .15, .35, .10],
    [.20, .10, .10, .35, .05, .20]])
EXPS = ["JUST_STARTED", "UNDER_ONE_YEAR", "ONE_TO_THREE_YEARS", "FOUR_TO_SIX_YEARS", "OVER_SEVEN_YEARS"]
EXP_P = [.20, .25, .27, .15, .13]
POP_ZIPF_S, POP_CLAMP = 0.8, 300.0                               # 인기도 Zipf, 평균 대비 상한
SEND_SIGMA = 1.0                                                 # 발송 가중치 로그정규 σ
INTRO_P = .50

# 서울 25개 구 (이름, 위도, 경도, 실측 가중치 ★placeholder → 실측 182명 분포로 교체)
GU = [("강남구", 37.5172, 127.0473, 7.0), ("강동구", 37.5301, 127.1238, 4.5), ("강북구", 37.6396, 127.0257, 2.5),
      ("강서구", 37.5509, 126.8495, 4.5), ("관악구", 37.4784, 126.9516, 5.0), ("광진구", 37.5385, 127.0824, 4.0),
      ("구로구", 37.4954, 126.8874, 3.5), ("금천구", 37.4519, 126.8955, 2.5), ("노원구", 37.6542, 127.0568, 4.5),
      ("도봉구", 37.6688, 127.0471, 2.5), ("동대문구", 37.5744, 127.0396, 3.5), ("동작구", 37.5124, 126.9393, 4.0),
      ("마포구", 37.5663, 126.9019, 5.0), ("서대문구", 37.5791, 126.9368, 3.5), ("서초구", 37.4837, 127.0324, 8.4),
      ("성동구", 37.5634, 127.0369, 3.5), ("성북구", 37.5894, 127.0167, 3.5), ("송파구", 37.5145, 127.1059, 6.0),
      ("양천구", 37.5169, 126.8664, 3.5), ("영등포구", 37.5264, 126.8962, 4.5), ("용산구", 37.5324, 126.9906, 3.0),
      ("은평구", 37.6027, 126.9291, 3.5), ("종로구", 37.5735, 126.9790, 2.5), ("중구", 37.5641, 126.9979, 2.0),
      ("중랑구", 37.6063, 127.0926, 3.0)]
GU_REAL_MIX = .70                                                # 실측 70% + 균등 30%
BAND_KM, BAND_MULT = [3, 6, 10], [8, 4, 2, 1]                    # 거리 구간/배수
AFF = dict(age_same=2.0, age_adj=1.5, goal=1.5, style=1.3, exp=1.2, gender=2.0)

SLOTS = ["WEEKDAY_DAWN", "WEEKDAY_MORNING", "WEEKDAY_AFTERNOON", "WEEKDAY_EVENING",
         "WEEKEND_DAWN", "WEEKEND_MORNING", "WEEKEND_AFTERNOON", "WEEKEND_EVENING"]
SLOT_W = [.08, .10, .10, .25, .05, .12, .15, .15]                # ★실측 8개 슬롯 비율로 교체
SLOT_CNT_P = [.15, .25, .25, .20, .075, .075]                    # 1~6개

# 파트너 요청
PR_EDGES = [(0, 7*DAY), (7*DAY, 30*DAY), (30*DAY, 90*DAY)]; PR_MASS = [.33, .37, .30]
PR_RESP_EDGES = [(60, HOUR), (HOUR, DAY), (DAY, 7*DAY)]; PR_RESP_MASS = [.30, .40, .30]
PR_P_ACCEPT, PR_P_REJECT, PR_P_CANCEL = .35, .15, .05            # 나머지 45% = 무응답
PR_CONTENT = ["TOGETHER", "LIGHT", "BURN", "ONE_MORE_SET", "CHALLENGE", "SEAT"]
PR_CONTENT_P = [.25, .25, .15, .15, .10, .10]
PR_RETRY_P = .10                                                 # 거절/취소/만료 후 재요청 확률
PARTNER_CAP = 50
PR_ST = ["PENDING", "REJECT", "CANCEL", "ACCEPT", "EXPIRE"]      # 코드 0..4

# 채팅방 등급
TIER_P = [.30, .35, .25, .09, .01]
TEXT_LO, TEXT_HI = np.array([0, 3, 11, 41, 201]), np.array([2, 10, 40, 200, 2000])
WR_LO, WR_HI = np.array([0, 0, 1, 3, 10]), np.array([0, 1, 3, 10, 30])
TEXT_LEN_EDGES = [(1, 10), (11, 40), (41, 200), (201, 1000)]; TEXT_LEN_P = [.40, .40, .17, .03]
UNREAD_PAIR_P = .15
UNREAD_BUCKETS = (.60, .30, .10)                                 # 1~3 / 4~20 / 21+

# 운동 요청
WR_EDGES = [(0, DAY), (DAY, 7*DAY), (7*DAY, 30*DAY), (30*DAY, 90*DAY)]
WR_MASS = [.154, .30, .32, .226]                                 # 최근24h 15.4% → PENDING 약 4%
WR_RECENT_TARGET = .154                                           # 최근 24h 요청 비중(=PENDING 4% / 무응답 26%)
WR_UNANS = .26                                                   # PENDING+EXPIRE
WR_PATH_OF_ANS = 46/74                                           # (COMPLETE+ACCEPT)/응답
WR_REJ_OF_ANS = 17/74
WR_ACCEPT_IN_PATH = .28                                          # 수락경로 중 ACCEPT(미래 scheduled) 비중
SCHED_EDGES = [(0, 6*HOUR), (6*HOUR, DAY), (DAY, 3*DAY), (3*DAY, 7*DAY)]; SCHED_MASS = [.20, .30, .35, .15]
COMP_EDGES = [(0, HOUR), (HOUR, 6*HOUR), (6*HOUR, DAY)]; COMP_MASS = [.40, .40, .20]
WR_ST = ["PENDING", "ACCEPT", "REJECT", "CANCEL", "COMPLETE", "EXPIRE"]   # 코드 0..5
NOTICE_TYPES = ["WORKOUT_REQUEST_ACCEPT", "WORKOUT_REQUEST_COMPLETE", "WORKOUT_REQUEST_EXPIRE",
                "WORKOUT_REQUEST_REJECT", "WORKOUT_REQUEST_CANCEL"]
NOTICE_TEXT = ["운동 요청이 수락되었어요.", "운동이 완료되었어요.", "운동 요청이 만료되었어요.",
               "운동 요청이 거절되었어요.", "운동 요청이 취소되었어요."]
LOC_KINDS = ["체육관", "헬스장", "공원", "피트니스", "센터"]

# 리뷰
REVIEW_RATE = .30                                                 # 전체 history 대비 실효 작성률(명세: 리뷰 4.8만 / history 15.9만)
REV_EDGES = [(0, DAY), (DAY, 3*DAY), (3*DAY, 14*DAY)]; REV_MASS = [.60, .25, .15]
REV_TYPE_P = [.75, .18, .07]                                     # GOOD, NORMAL, BAD
REV_PRIVATE_P, REV_CONTENT_P = .15, .60
TAG_CNT_P = [.15, .20, .25, .20, .12, .08]
TAG_CNT_P_BAD = [.30, .25, .20, .12, .08, .05]
REVIEW_CATS = [  # (카테고리, [(태그, 긍정여부)])
    ("운동 태도", [("열정적이에요", 1), ("끝까지 함께해요", 1), ("집중해서 운동해요", 1), ("운동에 집중하지 않아요", 0), ("중간에 포기해요", 0)]),
    ("매너", [("매너가 좋아요", 1), ("배려심이 깊어요", 1), ("존중해줘요", 1), ("말투가 불편해요", 0), ("매너가 아쉬워요", 0)]),
    ("시간 약속", [("약속을 잘 지켜요", 1), ("시간 약속이 철저해요", 1), ("지각했어요", 0), ("연락 없이 늦었어요", 0), ("약속을 어겼어요", 0)]),
    ("운동 실력", [("운동 자세가 좋아요", 1), ("운동을 잘 알려줘요", 1), ("같이 하면 동기부여돼요", 1), ("자세 지적이 과해요", 0)]),
    ("소통", [("대화가 즐거워요", 1), ("응답이 빨라요", 1), ("소통이 잘 돼요", 1), ("답장이 느려요", 0), ("소통이 어려워요", 0)]),
]

# 알림
NOTI_READ = [(DAY, .40), (7*DAY, .75), (10**12, .95)]
NOTI_TXT = {
    "WORKOUT_PARTNER_REQUEST": ("운동 파트너 요청", "새로운 운동 파트너 요청이 도착했어요."),
    "WORKOUT_PARTNER_ACCEPT": ("운동 파트너 수락", "운동 파트너 요청이 수락되었어요."),
    "WORKOUT_PARTNER_REJECT": ("운동 파트너 거절", "운동 파트너 요청이 거절되었어요."),
    "WORKOUT_REQUEST": ("운동 요청", "새로운 운동 요청이 도착했어요."),
    "WORKOUT_REQUEST_ACCEPT": ("운동 요청 수락", "운동 요청이 수락되었어요."),
    "WORKOUT_REQUEST_REJECT": ("운동 요청 종료", "운동 요청이 거절·취소·만료되었어요."),
    "WORKOUT_COMPLETE": ("운동 완료", "운동이 완료되었어요. 후기를 남겨보세요."),
    "REVIEW_RECEIVE": ("후기 도착", "새로운 후기가 도착했어요."),
    "REVIEW_REQUEST": ("후기 작성 요청", "함께한 운동 후기를 남겨주세요."),
}

# 저볼륨 테이블
DEVICE_P = [.80, .18, .02]; RT_EXTRA_POISSON = 1.05; RT_TTL_DAYS = 30
FCM_RATE, FCM_PLATFORM_ANDROID = .90, .60; FCM_STATUS_P = [.85, .10, .05]
FAV_ZERO_P, FAV_MEAN_NONZERO, FAV_SIGMA = .40, 5.0, 1.0
REPORT_PER_ACTIVE = .01; REPORT_MEMBER_P = .70
WITHDRAW_P = [.35, .20, .15, .12, .10, .08]
API_ENDPOINTS, API_ZIPF_S, API_CALLS_PER_DAU = 60, 1.4, 40
DAU_FRAC = (.15, .20); POWER_USER_P, POWER_USER_W = .10, 9.0
DISMISS_BANNER_P, DISMISS_REC_P, DISMISS_TTL_DAYS = .40, .30, 7
FEEDBACK_RATE = .05; FB_RATING_P = [.07, .08, .15, .30, .40]
FB_COUPON = ["NOT_ELIGIBLE", "PENDING", "ISSUED"]; FB_COUPON_P = [.20, .30, .50]
REWARD_ELIGIBLE_MIN, REWARD_RATE = 3, .20                         # 임계값은 앱 정책값으로 교체
COUPONS = ["BAEMIN", "NAVER_PAY", "STARBUCKS", "COUPANG", "GS25", "EMART"]
COUPON_P = [.30, .25, .20, .10, .10, .05]
CALIB_TOL, CALIB_MAX_ITER = .01, 8

# 부하테스트 등급 (활동량 순위 기준)
TIER_HEAVY_P, TIER_NORMAL_P = .05, .25        # 나머지 70% = light
W_PARTNER, W_CHAT = 5, 1                      # 파트너 요청 : 채팅 = 5 : 1

# =====================================================================
# 3. 공용 헬퍼
# =====================================================================
rng = np.random.default_rng(42)
NOW_TS = START_TS = 0
WD_PMF, WE_P = (0, 0), 0
TABLES = []
M = None


def init_time():
    global NOW_TS, START_TS, WD_PMF, WE_P
    NOW_TS = int(np.datetime64(C.now.replace(" ", "T"), "s").astype("int64"))
    START_TS = NOW_TS - C.d_days * DAY
    o = TOD["other"]
    wd_o, we_o = o * 45 / 69, o * 24 / 69          # 평일 0~9시(5일×9h) : 주말 0~12시(2일×12h)
    wd_tot = TOD["wd_eve"] + TOD["wd_day"] + wd_o
    WD_PMF = (TOD["wd_eve"] / wd_tot, TOD["wd_day"] / wd_tot)
    WE_P = TOD["we"] / (TOD["we"] + we_o)


def dtm(a):
    a = np.asarray(a)
    f = a.astype("float64")
    f[a < 0] = np.nan
    return pd.to_datetime(f, unit="s")


def nint(a, null_mask):
    return pd.arrays.IntegerArray(np.asarray(a, dtype="int64"), np.asarray(null_mask, dtype=bool))


def dstr(days):
    return pd.to_datetime(np.asarray(days), unit="D").strftime("%Y-%m-%d")


def lab(labels, p, n):
    p = np.asarray(p, float)
    return np.array(labels, dtype=object)[rng.choice(len(labels), n, p=p / p.sum())]


def zipf_w(k, s=1.0):
    w = np.arange(1, k + 1, dtype=float) ** -s
    return w / w.sum()


def mix(n, edges, masses):
    """구간 혼합 분포에서 균등 샘플(초, float)"""
    p = np.asarray(masses, float); p /= p.sum()
    b = rng.choice(len(edges), n, p=p)
    lo = np.array([e[0] for e in edges], float); hi = np.array([e[1] for e in edges], float)
    return lo[b] + rng.random(n) * (hi[b] - lo[b])


def sample_age(edges, masses, max_age):
    """구간 질량을 유지하되 max_age(부모 이후 제약)를 넘는 구간은 비례 절단하여 샘플"""
    max_age = np.asarray(max_age, float); n = len(max_age)
    lo = np.array([e[0] for e in edges], float); hi = np.array([e[1] for e in edges], float)
    feas = np.clip((np.minimum(max_age[:, None], hi[None, :]) - lo[None, :]) / (hi - lo)[None, :], 0, 1)
    w = feas * np.asarray(masses, float)[None, :]
    tot = w.sum(1)
    bad = tot <= 0
    w[bad, 0] = 1; tot[bad] = 1
    cum = np.cumsum(w, 1) / tot[:, None]
    b = np.minimum((rng.random(n)[:, None] > cum).sum(1), len(edges) - 1)
    top = np.minimum(max_age, hi[b])
    return lo[b] + rng.random(n) * np.maximum(top - lo[b], 0)


def shape_tod(ts, floor, ceil):
    """날짜는 유지하고 시각만 시간대 분포로 재추출. [floor, ceil]로 보정."""
    ts = np.asarray(ts, dtype=np.int64); n = len(ts)
    floor = np.broadcast_to(np.asarray(floor, dtype=np.int64), (n,)).copy()
    ceil = np.broadcast_to(np.asarray(ceil, dtype=np.int64), (n,)).copy()
    day = ts // DAY
    wk = ((day + 3) % 7) >= 5                       # 1970-01-01 = 목요일
    c, h = rng.random(n), rng.random(n)
    sec = np.zeros(n, dtype=np.int64)
    pe, pd_ = WD_PMF
    m = ~wk & (c < pe); sec[m] = 18 * HOUR + h[m] * 6 * HOUR
    m = ~wk & (c >= pe) & (c < pe + pd_); sec[m] = 9 * HOUR + h[m] * 9 * HOUR
    m = ~wk & (c >= pe + pd_); sec[m] = h[m] * 9 * HOUR
    m = wk & (c < WE_P); sec[m] = 12 * HOUR + h[m] * 12 * HOUR
    m = wk & (c >= WE_P); sec[m] = h[m] * 12 * HOUR
    out = day * DAY + sec
    ceil = np.maximum(ceil, floor)
    o = out > ceil; out[o] -= DAY
    o = out > ceil; out[o] = ceil[o] - (rng.random(o.sum()) * HOUR).astype(np.int64)
    u = out < floor
    span = np.minimum(HOUR, ceil - floor)
    out[u] = floor[u] + (rng.random(u.sum()) * span[u]).astype(np.int64)
    return out


def loguni(lo, hi):
    lo = np.asarray(lo, float); hi = np.asarray(hi, float)
    a, b = lo + 1, hi + 2
    x = np.exp(rng.random(len(lo)) * (np.log(b) - np.log(a)) + np.log(a))
    return np.minimum(np.floor(x) - 1, hi).astype(np.int64)


def fast_uuid(n):
    a = rng.integers(0, 2**62, n, dtype=np.int64); b = rng.integers(0, 2**62, n, dtype=np.int64)
    out = []
    for x, y in zip(a.tolist(), b.tolist()):
        s = f"{x:016x}{y:016x}"
        out.append(f"{s[:8]}-{s[8:12]}-{s[12:16]}-{s[16:20]}-{s[20:]}")
    return np.array(out, dtype=object)


_SYL = list("가나다라마바사아자차카타파하오늘운동같이해요좋아네그럼시간어디서내일저녁헬스장근처만나봐요수고했어고마워") + [" "] * 9
_POOL = None


def make_text(lengths):
    global _POOL
    if _POOL is None:
        _POOL = "".join(rng.choice(_SYL, 40000))
    lengths = np.asarray(lengths, dtype=np.int64)
    st = rng.integers(0, len(_POOL) - 1100, len(lengths))
    return np.array([_POOL[s:s + l].strip() or "ㅇㅇ" for s, l in zip(st.tolist(), lengths.tolist())], dtype=object)


def text_lengths(n, edges, p):
    b = rng.choice(len(edges), n, p=np.asarray(p) / np.sum(p))
    lo = np.array([e[0] for e in edges]); hi = np.array([e[1] for e in edges])
    return lo[b] + (rng.random(n) * (hi[b] - lo[b] + 1)).astype(np.int64)


def write(name, df):
    path = os.path.join(C.out_dir, f"{name}.csv")
    df.to_csv(path, index=False, na_rep="\\N", date_format="%Y-%m-%d %H:%M:%S",
              lineterminator="\n", encoding="utf-8")
    TABLES.append((name, list(df.columns), len(df)))
    print(f"  {name:<45s}{len(df):>12,d}")


# =====================================================================
# 4. 회원 군
# =====================================================================
def build_members():
    global M
    NA = C.active
    NI, NW = int(round(NA * 19.2 / 62.5)), int(round(NA * 18.3 / 62.5))
    N = NA + NI + NW
    status = np.repeat(np.array([0, 1, 2]), [NA, NI, NW]); rng.shuffle(status)   # 0 활성 1 미완료 2 탈퇴
    mid = np.arange(1, N + 1)
    full = status != 1

    age = sample_age(SIGNUP_EDGES, SIGNUP_MASS, np.full(N, float(C.d_days * DAY)))
    signup = shape_tod((NOW_TS - age).astype(np.int64), START_TS, NOW_TS)
    created = np.where(full, signup - rng.integers(60, 1800, N),
                       START_TS + (rng.random(N) * (NOW_TS - START_TS)).astype(np.int64))

    male = rng.random(N) < GENDER_MALE_P
    agrp = rng.choice(5, N, p=AGE_P)
    yrs = AGE_LO[agrp] + (rng.random(N) * (AGE_HI[agrp] - AGE_LO[agrp] + 1)).astype(int)
    bday = NOW_TS // DAY - (yrs * 365.25 + rng.random(N) * 365).astype(int)
    height = np.where(male, rng.normal(174, 6, N), rng.normal(161, 5, N)).clip(140, 200).round()
    bmi = np.where(male, rng.normal(23.5, 3, N), rng.normal(21.0, 2.5, N)).clip(15, 38)
    weight = (bmi * (height / 100) ** 2).round().clip(35, 150)
    goal = rng.choice(7, N, p=GOAL_P)
    style = np.minimum((rng.random(N)[:, None] > np.cumsum(STYLE_M, 1)[goal]).sum(1), 5)
    exp = rng.choice(5, N, p=EXP_P)
    prov = rng.choice(3, N, p=PROV_P)
    pid = np.char.add(np.array(["K", "G", "A"])[prov], rng.integers(10**11, 10**12, N).astype(str))
    wid = rng.choice(len(WITHDRAW_P), N, p=WITHDRAW_P) + 1
    deleted = np.where(status == 2, signup + (rng.random(N) * np.maximum(NOW_TS - signup, 1)).astype(np.int64), -1)
    intro = np.where(full, 1, 0)

    role = np.full(N, "USER", dtype=object)
    act_ids = np.flatnonzero(status == 0)
    # n_admin = max(1, int(NA * 0.0003))
    # role[rng.choice(act_ids, n_admin, replace=False)] = "ADMIN"

    a = act_ids
    M = SimpleNamespace(N=N, NA=NA, status=status, mid=mid, a=a, aid=mid[a],
                        F=dict(mid=mid, status=status, full=full, signup=signup, created=created, male=male,
                               agrp=agrp, bday=bday, height=height, weight=weight, goal=goal, style=style,
                               exp=exp, prov=prov, pid=pid, wid=wid, deleted=deleted, intro=intro, role=role))
    M.signup = signup[a]; M.male = male[a]; M.age = agrp[a]; M.goal = goal[a]; M.style = style[a]; M.exp = exp[a]
    M.prov = prov[a]; M.created = created[a]

    # 인기도(Zipf+clamp) / 발송 가중치(로그정규)
    w = rng.permutation(np.arange(1, NA + 1)).astype(float) ** -POP_ZIPF_S
    M.pop = np.minimum(w, POP_CLAMP * w.mean())
    sw = rng.lognormal(0, SEND_SIGMA, NA)
    M.send_p = sw / sw.sum()
    M.power = rng.random(NA) < POWER_USER_P

    # 구 / 좌표
    real = np.array([g[3] for g in GU]); real = real / real.sum()
    gp = GU_REAL_MIX * real + (1 - GU_REAL_MIX) / len(GU)
    M.gu = rng.choice(len(GU), NA, p=gp)
    glat = np.array([g[1] for g in GU]); glng = np.array([g[2] for g in GU])
    sig = rng.uniform(1.5, 2.0, NA)
    M.lat = (glat[M.gu] + rng.normal(0, 1, NA) * sig / 111.0).clip(37.43, 37.70)
    M.lng = (glng[M.gu] + rng.normal(0, 1, NA) * sig / 88.0).clip(126.76, 127.19)

    # 거리 구간 행렬
    dy = (glat[:, None] - glat[None, :]) * 111.0; dx = (glng[:, None] - glng[None, :]) * 88.0
    dist = np.sqrt(dx ** 2 + dy ** 2)
    M.band = np.select([dist < BAND_KM[0], dist < BAND_KM[1], dist < BAND_KM[2]], BAND_MULT[:3], BAND_MULT[3]).astype(float)

    # [시간 우선 샘플링용 구조] 요청 시각 t 를 먼저 뽑고, t 이전에 가입한 회원만 후보로 삼는다.
    M.send_w = sw
    so = np.argsort(M.signup, kind="stable")
    M.s_ord, M.s_sig = so, M.signup[so]
    M.s_cum0 = np.r_[0.0, np.cumsum(sw[so])]
    M.t_floor = int(M.s_sig[min(NA - 1, max(30, int(NA * .005)))])      # 이 시각 이전엔 후보가 너무 적음
    key = M.gu.astype(np.int64) * BIG + (M.signup - START_TS)
    go = np.argsort(key, kind="stable")
    M.g_ord, M.g_key = go, key[go]
    M.g_cum0 = np.r_[0.0, np.cumsum(M.pop[go])]
    M.g_first = np.searchsorted(M.g_key, np.arange(25, dtype=np.int64) * BIG, "left")


def sample_senders(req):
    """t 이전 가입 회원 중 발송 가중치 비례로 선택"""
    k = np.maximum(np.searchsorted(M.s_sig, req, "right"), 1)
    u = rng.random(len(req)) * M.s_cum0[k]
    pos = np.clip(np.searchsorted(M.s_cum0, u, "right") - 1, 0, k - 1)
    return M.s_ord[pos]


def _recipients_chunk(sidx, req):
    n = len(sidx); rel = req - START_TS
    E = np.empty((n, 25), np.int64)
    for g in range(25):
        E[:, g] = np.searchsorted(M.g_key, g * BIG + rel, "right")
    MASS = M.g_cum0[E] - M.g_cum0[M.g_first][None, :]          # t 시점 구별 후보 인기도 합
    fmax = AFF["age_same"] * AFF["goal"] * AFF["style"] * AFF["exp"] * AFF["gender"]
    out = np.full(n, -1, dtype=np.int64)
    todo = np.arange(n)
    for _ in range(40):
        if len(todo) == 0:
            break
        w = M.band[M.gu[sidx[todo]]] * MASS[todo]               # 거리구간 배수 × 후보 인기도
        tot = w.sum(1); alive = tot > 0
        todo, w, tot = todo[alive], w[alive], tot[alive]
        if len(todo) == 0:
            break
        s = sidx[todo]
        cum = np.cumsum(w, 1) / tot[:, None]
        tg = np.minimum((rng.random(len(todo))[:, None] > cum).sum(1), 24)
        u = M.g_cum0[M.g_first[tg]] + rng.random(len(todo)) * MASS[todo, tg]
        pos = np.clip(np.searchsorted(M.g_cum0, u, side="right") - 1, M.g_first[tg], E[todo, tg] - 1)
        cand = M.g_ord[pos]
        d = np.abs(M.age[s] - M.age[cand])
        f = np.where(d == 0, AFF["age_same"], np.where(d == 1, AFF["age_adj"], 1.0))
        f = f * np.where(M.goal[s] == M.goal[cand], AFF["goal"], 1.0) * np.where(M.style[s] == M.style[cand], AFF["style"], 1.0)
        f = f * np.where(M.exp[s] == M.exp[cand], AFF["exp"], 1.0) * np.where(M.male[s] == M.male[cand], AFF["gender"], 1.0)
        ok = (cand != s) & (rng.random(len(todo)) < f / fmax)  # 목적·스타일·경력·나이대·성별 친화도(rejection)
        out[todo[ok]] = cand[ok]
        todo = todo[~ok]
    return out


def sample_recipients(sidx, req, chunk=150_000):
    out = np.full(len(sidx), -1, dtype=np.int64)
    for lo in range(0, len(sidx), chunk):
        out[lo:lo + chunk] = _recipients_chunk(sidx[lo:lo + chunk], req[lo:lo + chunk])
    return out


# =====================================================================
# 5. 파트너 요청 → 파트너 → 채팅방
# =====================================================================
def partner_outcome(req):
    n = len(req); age = NOW_TS - req
    u = rng.random(n)
    st = np.zeros(n, np.int8)
    st[u < PR_P_ACCEPT] = 3
    st[(u >= PR_P_ACCEPT) & (u < PR_P_ACCEPT + PR_P_REJECT)] = 1
    st[(u >= PR_P_ACCEPT + PR_P_REJECT) & (u < PR_P_ACCEPT + PR_P_REJECT + PR_P_CANCEL)] = 2
    nor = u >= PR_P_ACCEPT + PR_P_REJECT + PR_P_CANCEL
    st[nor & (age < 7 * DAY)] = 0                       # 무응답: 7일 이내 PENDING
    st[nor & (age >= 7 * DAY)] = 4                      # 7일 이상 EXPIRE
    resp = np.full(n, -1, np.int64)
    ans = np.isin(st, (1, 2, 3))
    r = req + mix(n, PR_RESP_EDGES, PR_RESP_MASS)
    r = np.where(r > NOW_TS, req + rng.random(n) * age, r)
    resp[ans] = r[ans].astype(np.int64)
    return st, resp


def build_partner(n_target):
    NA = M.NA
    S, R, Q, keys, have = [], [], [], np.empty(0, np.int64), 0
    for _ in range(12):
        need = n_target - have
        if need <= 0:
            break
        m = int(need * 1.25) + 20
        age = sample_age(PR_EDGES, PR_MASS, np.full(m, float(NOW_TS - M.t_floor)))
        q = shape_tod(NOW_TS - age.astype(np.int64), M.t_floor, NOW_TS)    # 시각을 먼저 확정
        s = sample_senders(q)
        r = sample_recipients(s, q)
        v = r >= 0; s, r, q = s[v], r[v], q[v]
        k = np.minimum(s, r).astype(np.int64) * NA + np.maximum(s, r)       # 반대방향 동시 요청 금지 → 비방향 키
        _, f = np.unique(k, return_index=True); f.sort()
        s, r, q, k = s[f], r[f], q[f], k[f]
        ok = ~np.isin(k, keys); s, r, q, k = s[ok], r[ok], q[ok], k[ok]
        S.append(s); R.append(r); Q.append(q); keys = np.concatenate([keys, k]); have += len(s)
    if have < n_target:
        print(f"  [경고] 유니크 (from,to) 쌍 부족: {have}/{n_target} → 회원 수를 늘리세요")
    s = np.concatenate(S)[:n_target]; r = np.concatenate(R)[:n_target]; req = np.concatenate(Q)[:n_target]
    st, resp = partner_outcome(req)

    # 재요청(거절/취소/만료 뒤 같은 방향, 쌍당 +1회)
    cand = np.flatnonzero(np.isin(st, (1, 2, 4)))
    cand = cand[rng.random(len(cand)) < PR_RETRY_P]
    end = np.where(resp[cand] >= 0, resp[cand], req[cand] + 7 * DAY)
    nreq = end + rng.integers(HOUR, 3 * DAY, len(cand))
    keep = nreq < NOW_TS - HOUR
    cand, end, nreq = cand[keep], end[keep], nreq[keep]
    nreq = shape_tod(nreq, end + 60, NOW_TS)
    nst, nresp = partner_outcome(nreq)
    s = np.concatenate([s, s[cand]]); r = np.concatenate([r, r[cand]])
    req = np.concatenate([req, nreq]); st = np.concatenate([st, nst]); resp = np.concatenate([resp, nresp])

    # 회원당 활성 파트너 상한 50 → 초과 수락은 PENDING/EXPIRE 로 되돌림
    acc = np.flatnonzero(st == 3)
    ordr = acc[np.argsort(resp[acc], kind="stable")]
    k = len(ordr)
    mem = np.concatenate([s[ordr], r[ordr]]); rowi = np.concatenate([np.arange(k)] * 2); tt = np.concatenate([resp[ordr]] * 2)
    o = np.lexsort((tt, mem)); ms = mem[o]
    gstart = np.r_[0, np.flatnonzero(ms[1:] != ms[:-1]) + 1]
    gcnt = np.diff(np.r_[gstart, len(ms)])
    rank = np.arange(len(ms)) - np.repeat(gstart, gcnt) + 1
    bad = ordr[np.unique(rowi[o][rank > PARTNER_CAP])]
    st[bad] = np.where(NOW_TS - req[bad] < 7 * DAY, 0, 4); resp[bad] = -1

    o = np.argsort(req, kind="stable")
    return dict(s=s[o], r=r[o], req=req[o], st=st[o], resp=resp[o])


# =====================================================================
# 6. 운동 요청 (채팅방 안에서 생성)
# =====================================================================
def wr_outcome(req):
    n = len(req); age = (NOW_TS - req).astype(float)
    st = np.zeros(n, np.int8)
    un = rng.random(n) < WR_UNANS
    st[un & (age < DAY)] = 0
    st[un & (age >= DAY)] = 5                           # 무응답: 24h 안이면 PENDING, 지나면 EXPIRE
    ans = ~un
    pr = rng.random(n)
    path = ans & (pr < WR_PATH_OF_ANS)
    rej = ans & (pr >= WR_PATH_OF_ANS) & (pr < WR_PATH_OF_ANS + WR_REJ_OF_ANS)
    can = ans & (pr >= WR_PATH_OF_ANS + WR_REJ_OF_ANS)
    st[rej] = 2; st[can] = 3
    f7 = max((path & (age < 7 * DAY)).sum() / max(path.sum(), 1), 1e-9)
    p_acc = min(.95, WR_ACCEPT_IN_PATH / f7)
    acc = path & (((age < 7 * DAY) & (rng.random(n) < p_acc)) | (age < 2 * HOUR))
    comp = path & ~acc
    st[acc] = 1; st[comp] = 4

    d = mix(n, SCHED_EDGES, SCHED_MASS)
    cdel = mix(n, COMP_EDGES, COMP_MASS)
    lim = np.maximum(age - 600, 60)
    tot = d + cdel
    fac = np.where(tot > lim, lim / tot * (0.5 + 0.5 * rng.random(n)), 1.0)
    d_eff = np.where(acc, np.maximum(d, age + 1800), np.where(comp, d * fac, d))
    c_eff = np.where(comp, cdel * fac, 0.0)
    sched = (req + d_eff).astype(np.int64)
    floor = np.where(acc, NOW_TS + 600, req + 600)
    ceil = np.where(comp, NOW_TS - c_eff.astype(np.int64), req + 8 * DAY)
    ceil = np.where(acc, np.maximum(req + 8 * DAY, NOW_TS + 4000), ceil)
    sched = shape_tod(sched, floor, ceil)
    comp_at = np.where(comp, sched + c_eff.astype(np.int64), -1)

    base = np.maximum(np.minimum(np.minimum(age, DAY), sched - req), 60)
    acc_at = np.where(path, req + (base * rng.random(n) ** 2).astype(np.int64), -1)
    base2 = np.maximum(np.minimum(age, DAY), 60)
    resp = np.where(rej | can, req + (base2 * rng.random(n) ** 2).astype(np.int64), -1)
    exp_at = np.where(st == 5, req + DAY, -1)
    upd = np.select([st == 0, st == 1, st == 4, st == 5], [req, acc_at, comp_at, exp_at], resp)
    clip = lambda x: np.where(x >= 0, np.minimum(x, NOW_TS), x)
    return dict(st=st, sched=sched, acc_at=clip(acc_at), resp=clip(resp), comp_at=clip(comp_at),
                exp_at=clip(exp_at), upd=clip(upd))


def build_wr(ro, wcnt):
    R = len(ro.a)
    room = np.repeat(np.arange(R), wcnt); n = len(room)
    coin = rng.random(n) < .5
    frm = np.where(coin, ro.a[room], ro.b[room]); to = np.where(coin, ro.b[room], ro.a[room])
    cr = ro.created[room]
    age = np.maximum(sample_age(WR_EDGES, WR_MASS, np.maximum(NOW_TS - cr - 60, 1)), 300)
    req = shape_tod((NOW_TS - age).astype(np.int64), cr, NOW_TS - 300)
    W = wr_outcome(req)
    W.update(room=room, frm=frm, to=to, req=req)
    # 장소: 요청자 거주 구 기반 풀(구당 40개) Zipf
    p = rng.choice(40, n, p=zipf_w(40, 1.0))
    short = np.array([g[0][:-1] for g in GU])[M.gu[frm]]
    W["loc"] = np.char.add(np.char.add(short, np.array(LOC_KINDS)[p % 5]), (p // 5 + 1).astype(str)).astype(object)
    o = np.argsort(req, kind="stable")
    W = {k: v[o] for k, v in W.items()}
    st = W["st"]
    # 알림 메시지 이벤트(전이 1건당 1행)
    ev = []
    def add(mask, ty, tt):
        i = np.flatnonzero(mask); ev.append((i, np.full(len(i), ty), tt[i]))
    add((st == 1) | (st == 4), 0, W["acc_at"]); add(st == 4, 1, W["comp_at"]); add(st == 5, 2, W["exp_at"])
    add(st == 2, 3, W["resp"]); add(st == 3, 4, W["resp"])
    ei = np.concatenate([e[0] for e in ev]); ety = np.concatenate([e[1] for e in ev]); et = np.concatenate([e[2] for e in ev])
    eo = np.argsort(et, kind="stable")
    W["ev_wr"], W["ev_ty"], W["ev_t"] = ei[eo], ety[eo], et[eo]
    return W


def plan(n_req):
    pr = build_partner(n_req)
    acc = np.flatnonzero(pr["st"] == 3)
    acc = acc[np.argsort(pr["resp"][acc], kind="stable")]
    ro = SimpleNamespace(a=pr["s"][acc], b=pr["r"][acc], created=pr["resp"][acc], pr_row=acc)
    R = len(acc)
    tier = rng.choice(5, R, p=TIER_P)
    tier[((NOW_TS - ro.created) < 7 * DAY) & (tier >= 3)] = 2        # 7일 미만 방은 고활성↑ 불가
    tcnt = loguni(TEXT_LO[tier], TEXT_HI[tier])
    wcnt = loguni(WR_LO[tier], WR_HI[tier])
    W = build_wr(ro, wcnt)
    total = int(tcnt.sum()) + len(W["req"]) + len(W["ev_wr"])
    return SimpleNamespace(pr=pr, ro=ro, tier=tier, tcnt=tcnt, W=W, total=total, n_req=n_req)


def make_plan():
    tgt = C.target_msgs
    n_req = int(tgt / (22.0 * PR_P_ACCEPT))
    P = None
    for it in range(CALIB_MAX_ITER):
        P = plan(n_req)
        err = (P.total - tgt) / tgt
        share = float(np.mean(NOW_TS - P.W["req"] < DAY))
        print(f"  [보정 {it + 1}] partner_request≈{len(P.pr['s']):,} rooms={len(P.ro.a):,} messages={P.total:,} ({err:+.2%}) / WR 24h내 {share:.1%}")
        if (abs(err) < CALIB_TOL and abs(share - WR_RECENT_TARGET) < .03) or it == CALIB_MAX_ITER - 1:
            break
        n_req = max(100, int(n_req * tgt / P.total))
        m0 = float(np.clip(WR_MASS[0] * (WR_RECENT_TARGET / max(share, 1e-3)) ** .8, .005, .6))   # 최근 24h 비중 자동 보정
        rest = np.array(WR_MASS[1:]) / np.sum(WR_MASS[1:]) * (1 - m0)
        WR_MASS[:] = [m0] + rest.tolist()
    # 남은 오차는 TEXT 건수로 정확히 맞춤
    diff = tgt - P.total
    t = P.tcnt
    if diff > 0:
        w = np.where(P.tier >= 2, t, 0).astype(float)
        if w.sum() == 0: w = t + 1.0
        t += np.bincount(rng.choice(len(t), diff, p=w / w.sum()), minlength=len(t))
    elif diff < 0:
        left = -diff
        for _ in range(50):
            if left <= 0 or t.sum() == 0: break
            c = np.minimum(np.bincount(rng.choice(len(t), left, p=t / t.sum()), minlength=len(t)), t)
            t -= c; left -= int(c.sum())
    P.total = int(t.sum()) + len(P.W["req"]) + len(P.W["ev_wr"])
    return P


# =====================================================================
# 7. 출력: 회원 군 / 마스터 / 저볼륨
# =====================================================================
def emit_masters():
    now = np.full(1, NOW_TS - C.d_days * DAY)
    cat = pd.DataFrame(dict(review_category_id=np.arange(1, len(REVIEW_CATS) + 1), created_at=dtm(np.repeat(now, len(REVIEW_CATS))),
                            updated_at=dtm(np.repeat(now, len(REVIEW_CATS))), deleted_at=None,
                            display_text=[c[0] for c in REVIEW_CATS], seq=np.arange(1, len(REVIEW_CATS) + 1) * 100))
    write("review_category", cat)
    rows = []
    for ci, (_, tags) in enumerate(REVIEW_CATS, 1):
        for ti, (txt, pos) in enumerate(tags, 1):
            rows.append((ci, txt, ti * 100, pos))
    M.tag_cat = np.array([r[0] for r in rows]); M.tag_pos = np.array([r[3] for r in rows], bool)
    nt = len(rows)
    write("review_tag", pd.DataFrame(dict(review_tag_id=np.arange(1, nt + 1), review_category_id=M.tag_cat,
                                          created_at=dtm(np.full(nt, now[0])), updated_at=dtm(np.full(nt, now[0])),
                                          deleted_at=None, display_text=[r[1] for r in rows], seq=[r[2] for r in rows])))
    reasons = [("MEMBER", "ABUSE", "욕설/비하 발언"), ("MEMBER", "INAPPROPRIATE_PHOTO", "부적절한 사진"),
               ("MEMBER", "SPAM_AD", "스팸/광고"), ("MEMBER", "OFFENSIVE", "불쾌한 언행"), ("MEMBER", "ETC", "기타"),
               ("CHAT_ROOM", "FLOODING", "도배/스팸 메시지"), ("CHAT_ROOM", "SEXUAL", "음란/선정적 메시지"),
               ("CHAT_ROOM", "HARASSMENT", "협박/괴롭힘")]
    M.rr_type = np.array([r[0] for r in reasons])
    write("report_reason", pd.DataFrame(dict(report_reason_id=np.arange(1, 9), created_at=dtm(np.full(8, now[0])),
                                             updated_at=dtm(np.full(8, now[0])), deleted_at=None,
                                             target_type=M.rr_type, reason_type=[r[1] for r in reasons],
                                             display_text=[r[2] for r in reasons], seq=np.arange(1, 9) * 100)))
    wr = [("NO_PARTNER", "마음에 드는 파트너가 없어요"), ("LOW_USAGE", "앱을 잘 사용하지 않아요"), ("PRIVACY", "개인정보가 걱정돼요"),
          ("BAD_EXPERIENCE", "불쾌한 경험을 했어요"), ("APP_ISSUE", "앱 오류가 잦아요"), ("ETC", "기타")]
    n = len(wr)
    write("member_withdraw_reason", pd.DataFrame(dict(member_withdraw_reason_id=np.arange(1, n + 1), created_at=dtm(np.full(n, now[0])),
                                                      updated_at=dtm(np.full(n, now[0])), deleted_at=None,
                                                      reason_type=[w[0] for w in wr], display_text=[w[1] for w in wr],
                                                      seq=np.arange(1, n + 1) * 100)))

def emit_member_group():
    F, NA = M.F, M.NA
    a = M.a
    # address
    rng_d = np.random.default_rng(C.seed + 7)
    dong = np.empty(NA, dtype=object)
    for g in range(len(GU)):
        idx = np.flatnonzero(M.gu == g)
        K = int(rng_d.integers(10, 26))
        k = rng.choice(K, len(idx), p=zipf_w(K, 1.0))
        dong[idx] = [f"{GU[g][0][:-1]}{x + 1}동" for x in k.tolist()]
    gname = np.array([g[0] for g in GU], dtype=object)[M.gu]
    road = rng.integers(1, 300, NA); no = rng.integers(1, 200, NA)
    full_addr = np.array([f"서울 {g} {d} 테스트로{r}길 {n}" for g, d, r, n in zip(gname.tolist(), dong.tolist(), road.tolist(), no.tolist())], dtype=object)
    write("address", pd.DataFrame(dict(address_id=np.arange(1, NA + 1), member_id=M.aid, created_at=dtm(M.signup), updated_at=dtm(M.signup),
                                       deleted_at=None, si_do="서울", si_gun_gu=gname, eup_myeon_dong=dong,
                                       lat=M.lat.round(6), lng=M.lng.round(6), full_address=full_addr)))
    # workout_time
    ks = rng.choice(6, NA, p=SLOT_CNT_P) + 1
    key = np.log(np.array(SLOT_W))[None, :] + rng.gumbel(size=(NA, 8))
    order = np.argsort(-key, 1)
    slots = order[np.arange(8)[None, :] < ks[:, None]]
    mrow = np.repeat(np.arange(NA), ks)
    n = len(slots)
    write("workout_time", pd.DataFrame(dict(workout_time_id=np.arange(1, n + 1), member_id=M.aid[mrow],
                                            created_at=dtm(M.signup[mrow]), updated_at=dtm(M.signup[mrow]), deleted_at=None,
                                            name=np.array(SLOTS, dtype=object)[slots])))
    # term
    names = ["AGE_OVER_14", "PRIVACY_POLICY", "TERMS_OF_SERVICE", "LOCATION_SERVICE"]
    full_idx = np.flatnonzero(F["full"] & (F["status"] != 1))
    inc_idx = np.flatnonzero(F["status"] == 1)
    inc_idx = inc_idx[rng.random(len(inc_idx)) < .40]
    mem = np.concatenate([np.repeat(full_idx, 4), inc_idx])
    nm = np.concatenate([np.tile(names, len(full_idx)), np.full(len(inc_idx), "AGE_OVER_14")]).astype(object)
    cr = np.where(F["signup"][mem] >= 0, F["signup"][mem], F["created"][mem])
    write("term", pd.DataFrame(dict(term_id=np.arange(1, len(mem) + 1), member_id=F["mid"][mem], created_at=dtm(cr), updated_at=dtm(cr),
                                    name=nm, is_agreed=1)))
    # image / member_image  (인덱스는 모두 F 배열 기준)
    img_full_idx = np.flatnonzero(F["full"])        # 가입 완료 = 활성 + 탈퇴
    act_idx = np.flatnonzero(F["status"] == 0)      # 운동 사진은 활성 회원만

    prof = img_full_idx                              # 가입 완료 전원 프로필 1장
    wk_n = rng.choice(4, len(act_idx), p=[.45, .25, .15, .15])
    wk_m = np.repeat(act_idx, wk_n)
    wk_seq = (np.arange(len(wk_m)) - np.repeat(np.cumsum(wk_n) - wk_n, wk_n) + 1) * 100
    im_mem = np.concatenate([prof, wk_m])
    im_type = np.concatenate([np.full(len(prof), "PROFILE", dtype=object), np.full(len(wk_m), "WORKOUT", dtype=object)])
    im_seq = np.concatenate([np.full(len(prof), -1), wk_seq])
    ni = len(im_mem)
    cr = np.minimum(F["signup"][im_mem] + rng.integers(60, 3600, ni), NOW_TS)
    dele = np.where(rng.random(ni) < .05, cr + (rng.random(ni) * np.maximum(NOW_TS - cr, 1)).astype(np.int64), -1)
    dele[:len(prof)] = -1                            # 프로필 이미지는 삭제 안 함
    iid = np.arange(1, ni + 1)
    write("member_image", pd.DataFrame(dict(member_image_id=iid, member_id=F["mid"][im_mem], image_id=iid, created_at=dtm(cr), updated_at=dtm(cr),
                                            deleted_at=dtm(dele), seq=nint(np.maximum(im_seq, 0), im_seq < 0), type=im_type)))
    M.n_member_images = ni
    base = "https://cdn.fitbuddy-test.com/images/"
    pool = "".join(rng.choice(list("0123456789abcdef"), 5000))
    def urls(n):
        L = rng.integers(100, 201, n) - len(base)
        st = rng.integers(0, 4000, n)
        return np.array([base + pool[s:s + l] + ".jpg" for s, l in zip(st.tolist(), (L - 4).tolist())], dtype=object)
    nb = 2
    allcr = np.concatenate([cr, np.full(nb, START_TS)]); alld = np.concatenate([dele, np.full(nb, -1)])
    write("image", pd.DataFrame(dict(image_id=np.arange(1, ni + nb + 1), created_at=dtm(allcr), updated_at=dtm(allcr),
                                     deleted_at=dtm(alld), url=urls(ni + nb))))
    # banner (이미지는 member_image 뒤 id)
    write("banner", pd.DataFrame(dict(banner_id=[1, 2], image_id=[ni + 1, ni + 2], created_by="admin", updated_by="admin",
                                      created_at=dtm(np.full(2, START_TS)), updated_at=dtm(np.full(2, START_TS)),
                                      banner_type="APP_FEEDBACK", display_status=["ACTIVE", "INACTIVE"])))
# def emit_member_group():
#     F, NA = M.F, M.NA
#     a = M.a
#     # address
#     rng_d = np.random.default_rng(C.seed + 7)
#     dong = np.empty(NA, dtype=object)
#     for g in range(len(GU)):
#         idx = np.flatnonzero(M.gu == g)
#         K = int(rng_d.integers(10, 26))
#         k = rng.choice(K, len(idx), p=zipf_w(K, 1.0))
#         dong[idx] = [f"{GU[g][0][:-1]}{x + 1}동" for x in k.tolist()]
#     gname = np.array([g[0] for g in GU], dtype=object)[M.gu]
#     road = rng.integers(1, 300, NA); no = rng.integers(1, 200, NA)
#     full_addr = np.array([f"서울 {g} {d} 테스트로{r}길 {n}" for g, d, r, n in zip(gname.tolist(), dong.tolist(), road.tolist(), no.tolist())], dtype=object)
#     write("address", pd.DataFrame(dict(address_id=np.arange(1, NA + 1), member_id=M.aid, created_at=dtm(M.signup), updated_at=dtm(M.signup),
#                                        deleted_at=None, si_do="서울", si_gun_gu=gname, eup_myeon_dong=dong,
#                                        lat=M.lat.round(6), lng=M.lng.round(6), full_address=full_addr)))
#     # workout_time
#     ks = rng.choice(6, NA, p=SLOT_CNT_P) + 1
#     key = np.log(np.array(SLOT_W))[None, :] + rng.gumbel(size=(NA, 8))
#     order = np.argsort(-key, 1)
#     slots = order[np.arange(8)[None, :] < ks[:, None]]
#     mrow = np.repeat(np.arange(NA), ks)
#     n = len(slots)
#     write("workout_time", pd.DataFrame(dict(workout_time_id=np.arange(1, n + 1), member_id=M.aid[mrow],
#                                             created_at=dtm(M.signup[mrow]), updated_at=dtm(M.signup[mrow]), deleted_at=None,
#                                             name=np.array(SLOTS, dtype=object)[slots])))
#     # term
#     names = ["AGE_OVER_14", "PRIVACY_POLICY", "TERMS_OF_SERVICE", "LOCATION_SERVICE"]
#     full_idx = np.flatnonzero(F["full"] & (F["status"] != 1))
#     inc_idx = np.flatnonzero(F["status"] == 1)
#     inc_idx = inc_idx[rng.random(len(inc_idx)) < .40]
#     mem = np.concatenate([np.repeat(full_idx, 4), inc_idx])
#     nm = np.concatenate([np.tile(names, len(full_idx)), np.full(len(inc_idx), "AGE_OVER_14")]).astype(object)
#     cr = np.where(F["signup"][mem] >= 0, F["signup"][mem], F["created"][mem])
#     write("term", pd.DataFrame(dict(term_id=np.arange(1, len(mem) + 1), member_id=F["mid"][mem], created_at=dtm(cr), updated_at=dtm(cr),
#                                     name=nm, is_agreed=1)))
#     # image / member_image
#     prof = np.flatnonzero(rng.random(NA) < .85)
#     wk_n = rng.choice(4, NA, p=[.45, .25, .15, .15])
#     wk_m = np.repeat(np.arange(NA), wk_n)
#     wk_seq = (np.arange(len(wk_m)) - np.repeat(np.cumsum(wk_n) - wk_n, wk_n) + 1) * 100
#     im_mem = np.concatenate([prof, wk_m]); im_type = np.concatenate([np.full(len(prof), "PROFILE", dtype=object), np.full(len(wk_m), "WORKOUT", dtype=object)])
#     im_seq = np.concatenate([np.full(len(prof), -1), wk_seq])
#     ni = len(im_mem)
#     cr = M.signup[im_mem] + rng.integers(60, 3600, ni)
#     dele = np.where(rng.random(ni) < .05, cr + (rng.random(ni) * np.maximum(NOW_TS - cr, 1)).astype(np.int64), -1)
#     iid = np.arange(1, ni + 1)
#     write("member_image", pd.DataFrame(dict(member_image_id=iid, member_id=M.aid[im_mem], image_id=iid, created_at=dtm(cr), updated_at=dtm(cr),
#                                             deleted_at=dtm(dele), seq=nint(np.maximum(im_seq, 0), im_seq < 0), type=im_type)))
#     M.n_member_images = ni
#     base = "https://cdn.fitbuddy-test.com/images/"
#     pool = "".join(rng.choice(list("0123456789abcdef"), 5000))
#     def urls(n):
#         L = rng.integers(100, 201, n) - len(base)
#         st = rng.integers(0, 4000, n)
#         return np.array([base + pool[s:s + l] + ".jpg" for s, l in zip(st.tolist(), (L - 4).tolist())], dtype=object)
#     nb = 2
#     allcr = np.concatenate([cr, np.full(nb, START_TS)]); alld = np.concatenate([dele, np.full(nb, -1)])
#     write("image", pd.DataFrame(dict(image_id=np.arange(1, ni + nb + 1), created_at=dtm(allcr), updated_at=dtm(allcr),
#                                      deleted_at=dtm(alld), url=urls(ni + nb))))
#     # banner (이미지는 member_image 뒤 id)
#     write("banner", pd.DataFrame(dict(banner_id=[1, 2], image_id=[ni + 1, ni + 2], created_by="admin", updated_by="admin",
#                                       created_at=dtm(np.full(2, START_TS)), updated_at=dtm(np.full(2, START_TS)),
#                                       banner_type="APP_FEEDBACK", display_status=["ACTIVE", "INACTIVE"])))


# =====================================================================
# 8. 채팅 군 출력 + 리뷰/알림/통계
# =====================================================================
def emit_chat_and_rest(P):
    aid = M.aid
    pr, ro, W = P.pr, P.ro, P.W
    R, nW = len(ro.a), len(W["req"])
    NA = M.NA

    # ---- partner_request ----
    n = len(pr["s"])
    upd = np.where(pr["resp"] >= 0, pr["resp"], np.where(pr["st"] == 4, pr["req"] + 7 * DAY, pr["req"]))
    write("workout_partner_request", pd.DataFrame(dict(
        workout_partner_request_id=np.arange(1, n + 1), from_member_id=aid[pr["s"]], to_member_id=aid[pr["r"]],
        created_at=dtm(pr["req"]), updated_at=dtm(upd), status=np.array(PR_ST, dtype=object)[pr["st"]],
        requested_at=dtm(pr["req"]), content=lab(PR_CONTENT, PR_CONTENT_P, n), responded_at=dtm(pr["resp"]))))
    # ---- workout_partner / chat_room / chat_participant (ACCEPT 1:1) ----
    ida, idb = aid[ro.a], aid[ro.b]
    write("workout_partner", pd.DataFrame(dict(workout_partner_id=np.arange(1, R + 1), member_one_id=np.minimum(ida, idb),
                                               member_two_id=np.maximum(ida, idb), created_at=dtm(ro.created),
                                               updated_at=dtm(ro.created), deleted_at=None)))
    rid = np.arange(1, R + 1)

    # ---- 메시지 생성 ----
    tcnt = P.tcnt; tier = P.tier
    rm = np.repeat(np.arange(R), tcnt); nT = len(rm)
    cr = ro.created[rm]; age = NOW_TS - cr
    low = tier[rm] <= 1
    win = np.where(low, np.minimum(age, 7 * DAY), age)
    u = rng.random(nT); u = np.where(low, u, np.sqrt(u))
    t_text = shape_tod(cr + (u * win).astype(np.int64), cr, NOW_TS)
    pa = np.clip(rng.normal(.6, .15, R), .1, .9)[rm]
    snd_text = np.where(rng.random(nT) < pa, ro.a[rm], ro.b[rm])
    c_text = make_text(text_lengths(nT, TEXT_LEN_EDGES, TEXT_LEN_P))

    c_wr = np.array(["운동 같이 해요!", "이 시간에 운동 어때요?", "함께 운동해요"], dtype=object)[rng.integers(0, 3, nW)]
    nN = len(W["ev_wr"])
    c_nt = np.array(NOTICE_TEXT, dtype=object)[W["ev_ty"]]

    m_type = np.concatenate([np.zeros(nT, np.int8), np.ones(nW, np.int8), np.full(nN, 2, np.int8)])
    m_room = np.concatenate([rm, W["room"], W["room"][W["ev_wr"]]])
    m_snd = np.concatenate([snd_text, W["frm"], np.full(nN, -1)])
    m_t = np.concatenate([t_text, W["req"], np.minimum(W["ev_t"], NOW_TS)])
    m_c = np.concatenate([c_text, c_wr, c_nt])
    order = np.argsort(m_t, kind="stable")
    new_id = np.empty(len(order), np.int64); new_id[order] = np.arange(1, len(order) + 1)
    nM = len(order)
    TN = np.array(["TEXT", "WORKOUT_REQUEST", "NOTICE"], dtype=object)
    snd_id = np.where(m_snd >= 0, aid[np.maximum(m_snd, 0)], -1)
    # 입력은 이미 시간순으로 정렬해서 쓴다
    so = order
    write("chat_message", pd.DataFrame(dict(
        chat_message_id=np.arange(1, nM + 1), member_id=nint(snd_id[so], snd_id[so] < 0), chat_room_id=rid[m_room[so]],
        created_at=dtm(m_t[so]), updated_at=dtm(m_t[so]), deleted_at=None, type=TN[m_type[so]], content=m_c[so], sent_at=dtm(m_t[so]))))


    # ---- chat_room / participant ----
    last = np.full(R, -1, np.int64); np.maximum.at(last, m_room, m_t)
    write("chat_room", pd.DataFrame(dict(chat_room_id=rid, created_at=dtm(ro.created), updated_at=dtm(np.where(last >= 0, last, ro.created)),
                                         deleted_at=None, type="PRIVATE", last_message_at=dtm(last))))
    pm = np.stack([ida, idb], 1).reshape(-1)
    write("chat_participant", pd.DataFrame(dict(chat_participant_id=np.arange(1, 2 * R + 1), chat_room_id=np.repeat(rid, 2),
                                                member_id=pm, created_at=dtm(np.repeat(ro.created, 2)),
                                                updated_at=dtm(np.repeat(ro.created, 2)), deleted_at=None)))

    # ---- message_read_status (TEXT + WR) ----
    sel = np.flatnonzero(m_type != 2)
    r_room, r_snd, r_t, r_id = m_room[sel], m_snd[sel], m_t[sel], new_id[sel]
    rec = np.where(r_snd == ro.a[r_room], ro.b[r_room], ro.a[r_room])
    key = r_room * 2 + (rec == ro.b[r_room]).astype(np.int64)
    o = np.lexsort((-r_t, key)); ks = key[o]
    gst = np.r_[0, np.flatnonzero(ks[1:] != ks[:-1]) + 1]
    gc = np.diff(np.r_[gst, len(ks)])
    rank = np.arange(len(ks)) - np.repeat(gst, gc) + 1
    G = len(gst)
    wgt = np.where(NOW_TS - r_t[o][gst] < 7 * DAY, 1.5, .5)
    pp = np.minimum(1.0, UNREAD_PAIR_P * 2 * R / wgt.sum() * wgt)
    selg = rng.random(G) < pp
    b_ = rng.random(G)
    big = np.exp(rng.uniform(np.log(21), np.log(61), G)).astype(int)
    U = np.where(b_ < UNREAD_BUCKETS[0], rng.integers(1, 4, G), np.where(b_ < UNREAD_BUCKETS[0] + UNREAD_BUCKETS[1], rng.integers(4, 21, G), big))
    U = np.where(selg, np.minimum(U, gc), 0)
    unread = np.empty(len(ks), bool); unread[o] = rank <= np.repeat(U, gc)
    oo = np.argsort(r_id, kind="stable")
    nR = len(sel)
    rd_upd = np.where(unread, r_t, np.minimum(r_t + rng.integers(1, HOUR, nR), NOW_TS))
    write("message_read_status", pd.DataFrame(dict(
        message_read_status_id=np.arange(1, nR + 1), chat_room_id=rid[r_room[oo]], member_id=aid[rec[oo]], chat_message_id=r_id[oo],
        created_at=dtm(r_t[oo]), updated_at=dtm(rd_upd[oo]), is_read=(~unread[oo]).astype(int))))
    unread_pairs = len(np.unique(key[o][unread[o]])) if unread.any() else 0

    # ---- workout_request / snapshot / notice / history ----
    wid = np.arange(1, nW + 1)
    wr_msg_id = new_id[nT + np.arange(nW)]
    st = W["st"]
    hist_idx = np.flatnonzero(st == 4)
    hist_idx = hist_idx[np.argsort(W["comp_at"][hist_idx], kind="stable")]
    nH = len(hist_idx)
    hist_of = np.full(nW, -1, np.int64); hist_of[hist_idx] = np.arange(1, nH + 1)
    write("workout_request", pd.DataFrame(dict(
        workout_request_id=wid, chat_message_id=wr_msg_id, from_member_id=aid[W["frm"]], to_member_id=aid[W["to"]],
        created_at=dtm(W["req"]), updated_at=dtm(W["upd"]), status=np.array(WR_ST, dtype=object)[st], location=W["loc"],
        scheduled_at=dtm(W["sched"]), requested_at=dtm(W["req"]))))
    # snapshot: PENDING 1건 + 전이마다 1건
    sn_i = [np.arange(nW)]; sn_s = [np.zeros(nW, np.int8)]; sn_t = [W["req"]]
    for mask, code, tt in [((st == 1) | (st == 4), 1, W["acc_at"]), (st == 4, 4, W["comp_at"]), (st == 5, 5, W["exp_at"]),
                           (st == 2, 2, W["resp"]), (st == 3, 3, W["resp"])]:
        i = np.flatnonzero(mask); sn_i.append(i); sn_s.append(np.full(len(i), code, np.int8)); sn_t.append(tt[i])
    si = np.concatenate(sn_i); ss = np.concatenate(sn_s); stt = np.concatenate(sn_t)
    so2 = np.lexsort((si, stt)); si, ss, stt = si[so2], ss[so2], stt[so2]
    write("workout_request_snapshot", pd.DataFrame(dict(
        workout_request_snapshot_id=np.arange(1, len(si) + 1), workout_request_id=wid[si], chat_message_id=wr_msg_id[si],
        from_member_id=aid[W["frm"][si]], to_member_id=aid[W["to"][si]], created_at=dtm(W["req"][si]), updated_at=dtm(stt),
        snapshot_created_at=dtm(stt), snapshot_updated_at=dtm(stt), status=np.array(WR_ST, dtype=object)[ss],
        location=W["loc"][si], scheduled_at=dtm(W["sched"][si]), requested_at=dtm(W["req"][si]))))
    ev_wr, ev_ty, ev_t = W["ev_wr"], W["ev_ty"], np.minimum(W["ev_t"], NOW_TS)
    hid = np.where(ev_ty == 1, hist_of[ev_wr], -1)
    write("chat_notice_message", pd.DataFrame(dict(
        chat_notice_message_id=np.arange(1, nN + 1), chat_message_id=new_id[nT + nW + np.arange(nN)],
        workout_history_id=nint(np.maximum(hid, 0), hid < 0), created_at=dtm(ev_t), updated_at=dtm(ev_t), deleted_at=None,
        type=np.array(NOTICE_TYPES, dtype=object)[ev_ty])))

    h_wr = hist_idx
    h_a, h_b = aid[W["frm"][h_wr]], aid[W["to"][h_wr]]
    h_comp = W["comp_at"][h_wr]
    write("workout_history", pd.DataFrame(dict(
        workout_history_id=np.arange(1, nH + 1), chat_room_id=rid[W["room"][h_wr]], workout_request_id=wid[h_wr],
        member_one_id=np.minimum(h_a, h_b), member_two_id=np.maximum(h_a, h_b), created_at=dtm(h_comp), updated_at=dtm(h_comp),
        deleted_at=None, completed_at=dtm(h_comp))))

    # ---- review 계열 ----
    post = h_comp + mix(nH, REV_EDGES, REV_MASS).astype(np.int64)
    feas = post <= NOW_TS                                              # 아직 작성 가능 시점이 안 지난 history 제외
    will = rng.random(nH) < min(1.0, REVIEW_RATE / max(feas.mean(), 1e-9))   # 전체 대비 실효 작성률 ≈ REVIEW_RATE
    has = will & feas
    hi = np.flatnonzero(has); nV = len(hi)
    coin = rng.random(nV) < .5
    frm_idx = np.where(coin, W["frm"][h_wr[hi]], W["to"][h_wr[hi]]); to_idx = np.where(coin, W["to"][h_wr[hi]], W["frm"][h_wr[hi]])
    rt = rng.choice(3, nV, p=REV_TYPE_P)                              # 0 GOOD 1 NORMAL 2 BAD
    sc = np.select([rt == 0, rt == 1], [rng.integers(80, 101, nV), rng.integers(40, 71, nV)], rng.integers(0, 31, nV))
    has_c = rng.random(nV) < REV_CONTENT_P
    cl = text_lengths(nV, [(10, 50), (50, 200), (200, 500)], [.6, .3, .1])
    rc = make_text(cl); rc = np.where(has_c, rc, None)
    rp = post[hi]
    write("review", pd.DataFrame(dict(
        review_id=np.arange(1, nV + 1), from_member_id=aid[frm_idx], to_member_id=aid[to_idx], workout_history_id=hi + 1,
        created_at=dtm(rp), updated_at=dtm(rp), deleted_at=None, is_private=(rng.random(nV) < REV_PRIVATE_P).astype(int),
        type=np.array(["GOOD", "NORMAL", "BAD"], dtype=object)[rt], score=sc.astype(float), content=rc, posted_at=dtm(rp))))
    # review_tag_relation
    nt = len(M.tag_pos)
    pos_pool = (rt == 0) | ((rt == 1) & (rng.random(nV) < .6))
    pool_mask = np.where(pos_pool[:, None], M.tag_pos[None, :], ~M.tag_pos[None, :])
    rank_in_pool = np.where(M.tag_pos, np.cumsum(M.tag_pos), np.cumsum(~M.tag_pos))
    lw = -np.log(rank_in_pool.astype(float))                          # Zipf s=1
    keyg = np.where(pool_mask, lw[None, :] + rng.gumbel(size=(nV, nt)), -np.inf)
    kcnt = np.where(rt == 2, rng.choice(6, nV, p=TAG_CNT_P_BAD), rng.choice(6, nV, p=TAG_CNT_P))
    kcnt = np.minimum(kcnt, pool_mask.sum(1))
    top = np.argsort(-keyg, 1)
    take = np.arange(nt)[None, :] < kcnt[:, None]
    tag_rows = top[take]; rev_rows = np.repeat(np.arange(nV), kcnt)
    ntr = len(tag_rows)
    write("review_tag_relation", pd.DataFrame(dict(review_tag_relation_id=np.arange(1, ntr + 1), review_id=rev_rows + 1,
                                                   review_tag_id=tag_rows + 1, created_at=dtm(rp[rev_rows]),
                                                   updated_at=dtm(rp[rev_rows]), deleted_at=None)))
    # review_tag_count
    df = pd.DataFrame(dict(m=aid[to_idx][rev_rows], t=tag_rows + 1, ts=rp[rev_rows]))
    g = df.groupby(["m", "t"]).agg(count=("ts", "size"), c=("ts", "min"), u=("ts", "max")).reset_index()
    write("review_tag_count", pd.DataFrame(dict(review_tag_count_id=np.arange(1, len(g) + 1), member_id=g["m"], review_tag_id=g["t"],
                                                created_at=dtm(g["c"].values), updated_at=dtm(g["u"].values), count=g["count"])))
    # review_reminder_log: completed+24h 시점에 리뷰가 없는 history
    post_h = np.full(nH, -1, np.int64); post_h[hi] = rp
    early = (post_h >= 0) & (post_h <= h_comp + DAY)
    li = np.flatnonzero(~early & (h_comp + DAY <= NOW_TS)); nL = len(li)
    sent = h_comp[li] + DAY
    write("review_reminder_log", pd.DataFrame(dict(review_reminder_log_id=np.arange(1, nL + 1), workout_history_id=li + 1,
                                                   created_at=dtm(sent), updated_at=dtm(sent), type="REVIEW_24H", sent_at=dtm(sent))))
    # 회원 score
    delta = np.zeros(NA); np.add.at(delta, to_idx, np.array([.2, 0., -.3])[rt])
    M.score_active = 36 + delta

    # ---- notification ----
    N_ = []   # (to_idx, from_idx, type, t)
    N_.append((pr["r"], pr["s"], "WORKOUT_PARTNER_REQUEST", pr["req"]))
    a_ = np.flatnonzero(pr["st"] == 3)
    N_.append((pr["s"][a_], pr["r"][a_], "WORKOUT_PARTNER_ACCEPT", pr["resp"][a_]))
    N_.append((pr["r"][a_], pr["s"][a_], "WORKOUT_PARTNER_ACCEPT", pr["resp"][a_]))
    j_ = np.flatnonzero(pr["st"] == 1)
    N_.append((pr["s"][j_], pr["r"][j_], "WORKOUT_PARTNER_REJECT", pr["resp"][j_]))
    N_.append((W["to"], W["frm"], "WORKOUT_REQUEST", W["req"]))
    for tys, name in [((0,), "WORKOUT_REQUEST_ACCEPT"), ((2, 3, 4), "WORKOUT_REQUEST_REJECT"), ((1,), "WORKOUT_COMPLETE")]:
        e = np.flatnonzero(np.isin(ev_ty, tys)); w = ev_wr[e]
        N_.append((W["frm"][w], W["to"][w], name, ev_t[e])); N_.append((W["to"][w], W["frm"][w], name, ev_t[e]))
    N_.append((to_idx, frm_idx, "REVIEW_RECEIVE", rp))
    ra = W["frm"][h_wr[li]]; rb = W["to"][h_wr[li]]
    pick_a = rng.random(nL) < .5
    rec_ = np.where(pick_a, ra, rb); frm_ = np.where(pick_a, rb, ra)
    late_idx = np.full(nH, -1); late_idx[hi] = np.arange(nV)          # 24h 이후 늦게 달린 리뷰 → 미작성자 = 작성자의 상대
    lv = late_idx[li]; isl = lv >= 0
    if isl.any():
        author = frm_idx[lv[isl]]
        rec_[isl] = np.where(author == ra[isl], rb[isl], ra[isl]); frm_[isl] = author
    N_.append((rec_, frm_, "REVIEW_REQUEST", sent))
    to_a = np.concatenate([x[0] for x in N_]); fr_a = np.concatenate([x[1] for x in N_])
    ty_a = np.concatenate([np.full(len(x[0]), x[2], dtype=object) for x in N_]); t_a = np.minimum(np.concatenate([x[3] for x in N_]), NOW_TS)
    o = np.argsort(t_a, kind="stable"); to_a, fr_a, ty_a, t_a = to_a[o], fr_a[o], ty_a[o], t_a[o]
    nn = len(o)
    ag = NOW_TS - t_a
    pread = np.select([ag < NOTI_READ[0][0], ag < NOTI_READ[1][0]], [NOTI_READ[0][1], NOTI_READ[1][1]], NOTI_READ[2][1])
    rd = rng.random(nn) < pread
    nupd = np.where(rd, np.minimum(t_a + (rng.random(nn) * np.minimum(ag, 3 * DAY)).astype(np.int64), NOW_TS), t_a)
    s_ty = pd.Series(ty_a)
    title = s_ty.map({k: v[0] for k, v in NOTI_TXT.items()}); body = s_ty.map({k: v[1] for k, v in NOTI_TXT.items()})
    content = ('{"title":"' + title + '","body":"' + body + '","fromMemberId":' + pd.Series(aid[fr_a]).astype(str) + '}').values
    write("notification", pd.DataFrame(dict(
        notification_id=np.arange(1, nn + 1), member_id=aid[to_a], from_member_id=aid[fr_a], created_at=dtm(t_a), updated_at=dtm(nupd),
        deleted_at=None, type=ty_a, is_read=rd.astype(int), content=content, sent_at=dtm(t_a))))

    # ---- 활동 이벤트 → DAU ----
    ev_m = np.concatenate([snd_text, W["frm"], pr["s"], pr["r"][pr["resp"] >= 0], frm_idx])
    ev_tt = np.concatenate([t_text, W["req"], pr["req"], pr["resp"][pr["resp"] >= 0], rp])

    n_room = W["room"][W["ev_wr"]]
    chat_m = np.concatenate([snd_text, W["frm"], ro.a[n_room], ro.b[n_room]])

    return dict(P=P, ev_m=ev_m, ev_t=ev_tt, hist_m1=np.minimum(h_a, h_b), hist_m2=np.maximum(h_a, h_b), hist_comp=h_comp,
                R=R, nT=nT, nW=nW, nN=nN, nM=nM, nH=nH, nV=nV, nR=nR, unread_pairs=unread_pairs,
                rooms=dict(rid=rid, tcnt=tcnt), type_cnt=(nT, nW, nN),
                chat_m=chat_m)


def emit_rest(X):
    P = X["P"]; aid, NA = M.aid, M.NA
    D = C.d_days
    # refresh_token / fcm_token
    ndev = rng.choice(3, NA, p=DEVICE_P) + 1
    dm = np.repeat(np.arange(NA), ndev); nd = len(dm)
    dev_id = fast_uuid(nd)
    rows = 1 + rng.poisson(RT_EXTRA_POISSON, nd)
    rd = np.repeat(np.arange(nd), rows); T = len(rd)
    lo = M.signup[dm][rd]
    t = lo + (rng.random(T) * (NOW_TS - lo)).astype(np.int64)
    o = np.lexsort((t, rd)); rd, t = rd[o], t[o]
    lastr = np.r_[rd[1:] != rd[:-1], True]
    stt = np.where(lastr, np.where(t + RT_TTL_DAYS * DAY < NOW_TS, "EXPIRED", "ACTIVE"), "REVOKED")
    upd = np.where(lastr, t, np.r_[t[1:], 0])
    write("refresh_token", pd.DataFrame(dict(refresh_token_id=np.arange(1, T + 1), refresh_token_uid=fast_uuid(T), member_id=aid[dm[rd]],
                                             created_at=dtm(t), updated_at=dtm(upd), status=stt, expires_at=dtm(t + RT_TTL_DAYS * DAY),
                                             device_id=dev_id[rd])))
    has_fcm = rng.random(NA) < FCM_RATE
    p_ios = (1 - FCM_PLATFORM_ANDROID - (M.prov == 2).mean()) / max(1 - (M.prov == 2).mean(), 1e-9)
    plat = np.where((M.prov == 2) | (rng.random(NA) < p_ios), "IOS", "ANDROID")
    fd = np.flatnonzero(has_fcm[dm]); nf = len(fd)
    tok = np.char.add(np.char.add(fast_uuid(nf).astype(str), fast_uuid(nf).astype(str)), fast_uuid(nf).astype(str))
    ct = M.signup[dm[fd]] + (rng.random(nf) * (NOW_TS - M.signup[dm[fd]])).astype(np.int64)
    write("fcm_token", pd.DataFrame(dict(fcm_token_id=np.arange(1, nf + 1), member_id=aid[dm[fd]], created_at=dtm(ct), updated_at=dtm(ct),
                                         device_id=dev_id[fd], token=tok.astype(object), status=lab(["ACTIVE", "INVALID", "REVOKED"], FCM_STATUS_P, nf),
                                         platform=plat[dm[fd]])))
    # favorite
    cnt = np.where(rng.random(NA) < FAV_ZERO_P, 0, np.round(rng.lognormal(np.log(FAV_MEAN_NONZERO) - FAV_SIGMA ** 2 / 2, FAV_SIGMA, NA))).astype(np.int64)
    fa = np.repeat(np.arange(NA), cnt)
    fb = rng.choice(NA, len(fa), p=M.pop / M.pop.sum())
    ok = fa != fb; fa, fb = fa[ok], fb[ok]
    _, ui = np.unique(fa.astype(np.int64) * NA + fb, return_index=True); ui.sort(); fa, fb = fa[ui], fb[ui]
    lo = np.maximum(M.signup[fa], M.signup[fb]); ft = lo + (rng.random(len(fa)) * (NOW_TS - lo)).astype(np.int64)
    ft = shape_tod(ft, lo, NOW_TS); o = np.argsort(ft)
    write("favorite", pd.DataFrame(dict(favorite_id=np.arange(1, len(fa) + 1), from_member_id=aid[fa[o]], to_member_id=aid[fb[o]],
                                        created_at=dtm(ft[o]), updated_at=dtm(ft[o]))))
    # report
    nr = max(10, int(NA * REPORT_PER_ACTIVE))
    is_m = rng.random(nr) < REPORT_MEMBER_P
    nm_, nc_ = int(is_m.sum()), int((~is_m).sum())
    rooms_n = X["R"]
    rep_m = np.empty(nr, np.int64); rep_t = np.empty(nr, np.int64)
    tgt_m = rng.choice(NA, nm_, p=M.pop / M.pop.sum()); rep_m[is_m] = (tgt_m + 1 + rng.integers(0, NA - 1, nm_)) % NA   # 신고자≠대상
    rw = P.tcnt + 1.0
    troom = rng.choice(rooms_n, nc_, p=rw / rw.sum())
    rep_m[~is_m] = np.where(rng.random(nc_) < .5, P.ro.a[troom], P.ro.b[troom])
    rep_t[is_m] = M.signup[rep_m[is_m]] + (rng.random(nm_) * (NOW_TS - M.signup[rep_m[is_m]])).astype(np.int64)
    rep_t[~is_m] = P.ro.created[troom] + (rng.random(nc_) * (NOW_TS - P.ro.created[troom])).astype(np.int64)
    o = np.argsort(rep_t); inv = np.empty(nr, np.int64); inv[o] = np.arange(nr)
    reason = np.where(is_m, rng.integers(1, 6, nr), rng.integers(6, 9, nr))
    desc = np.where(rng.random(nr) < .5, make_text(text_lengths(nr, [(10, 60), (60, 300)], [.7, .3])), None)
    rep_t_s = rep_t[o]
    write("report", pd.DataFrame(dict(report_id=np.arange(1, nr + 1), member_id=aid[rep_m[o]], report_reason_id=reason[o],
                                      created_at=dtm(rep_t_s), updated_at=dtm(rep_t_s), deleted_at=None,
                                      target_type=np.where(is_m[o], "MEMBER", "CHAT_ROOM"), description=desc[o], reported_at=dtm(rep_t_s))))
    rid_sorted = np.arange(1, nr + 1)
    mm = np.flatnonzero(is_m[o]); cc = np.flatnonzero(~is_m[o])
    tm_idx = np.empty(nr, np.int64); tm_idx[is_m] = tgt_m
    tc_idx = np.empty(nr, np.int64); tc_idx[~is_m] = troom
    write("member_report", pd.DataFrame(dict(member_report_id=np.arange(1, len(mm) + 1), report_id=rid_sorted[mm], member_id=aid[tm_idx[o][mm]],
                                             created_at=dtm(rep_t_s[mm]), updated_at=dtm(rep_t_s[mm]), deleted_at=None)))
    write("chat_room_report", pd.DataFrame(dict(chat_room_report_id=np.arange(1, len(cc) + 1), report_id=rid_sorted[cc],
                                                chat_room_id=tc_idx[o][cc] + 1, created_at=dtm(rep_t_s[cc]),
                                                updated_at=dtm(rep_t_s[cc]), deleted_at=None)))
    # active_member_stat (DAU)
    d0 = NOW_TS // DAY - (D - 1)
    di = ev_d = X["ev_t"] // DAY - d0
    okd = (di >= 0) & (di < D)
    pk = np.unique(di[okd].astype(np.int64) * NA + X["ev_m"][okd])
    ev_day, ev_mem = pk // NA, pk % NA
    sday = M.signup // DAY - d0
    rows_m, rows_d, dau = [], [], np.zeros(D)
    pw = np.where(M.power, POWER_USER_W, 1.0); lw = np.log(pw)
    for d in range(D):
        elig = np.flatnonzero(sday <= d)
        if len(elig) == 0: continue
        e = ev_mem[ev_day == d]
        frac = DAU_FRAC[0] + (DAU_FRAC[1] - DAU_FRAC[0]) * d / max(D - 1, 1)
        target = int(round(frac * len(elig)))
        flag = np.zeros(NA, bool); flag[e] = True
        extra = target - len(e)
        if extra > 0:
            cand = elig[~flag[elig]]
            if extra < len(cand):
                kk = lw[cand] + rng.gumbel(size=len(cand))
                cand = cand[np.argpartition(-kk, extra)[:extra]]
            e = np.concatenate([e, cand])
        rows_m.append(e); rows_d.append(np.full(len(e), d)); dau[d] = len(e)
    am = np.concatenate(rows_m); ad = np.concatenate(rows_d)
    cts = np.minimum((d0 + ad + 1) * DAY + 300, NOW_TS)
    write("active_member_stat", pd.DataFrame(dict(active_member_stat_id=np.arange(1, len(am) + 1), member_id=aid[am],
                                                  created_at=dtm(cts), updated_at=dtm(cts), stat_date=dstr(d0 + ad))))
    # api_stat
    res = ["members", "workout-partners", "workout-partner-requests", "chat-rooms", "chat-messages", "workout-requests", "workout-histories",
           "reviews", "review-tags", "notifications", "favorites", "reports", "images", "addresses", "fcm-tokens", "banners",
           "app-feedbacks", "terms", "auth", "rewards"]
    eps = []
    for i, r in enumerate(res):
        eps += [("GET", f"/api/v1/{r}"), ("GET", f"/api/v1/{r}/{{id}}"), (["POST", "PATCH", "DELETE"][i % 3], f"/api/v1/{r}")]
    eps = eps[:API_ENDPOINTS]
    ew = zipf_w(len(eps), API_ZIPF_S)[rng.permutation(len(eps))]
    days = np.repeat(np.arange(D), len(eps)); ei = np.tile(np.arange(len(eps)), D)
    grow = .5 + .5 * days / max(D - 1, 1)
    cntv = np.maximum(1, np.round(dau[days] * API_CALLS_PER_DAU * ew[ei] * grow * rng.lognormal(0, .1, len(days)))).astype(np.int64)
    sdate = dstr(d0 + days); ca = np.minimum((d0 + days + 1) * DAY + 600, NOW_TS)
    write("api_stat", pd.DataFrame(dict(api_stat_id=np.arange(1, len(days) + 1), created_at=dtm(ca), updated_at=dtm(ca), stat_date=sdate,
                                        method=np.array([e[0] for e in eps], dtype=object)[ei], path=np.array([e[1] for e in eps], dtype=object)[ei],
                                        count=cntv)))
    # dismiss logs
    for name, p, idcol in [("banner_dismiss_log", DISMISS_BANNER_P, True), ("recommendation_app_feedback_dismiss_log", DISMISS_REC_P, False)]:
        s = np.flatnonzero(rng.random(NA) < p); n = len(s)
        c = M.signup[s] + (rng.random(n) * (NOW_TS - M.signup[s])).astype(np.int64); c = shape_tod(c, M.signup[s], NOW_TS)
        d = {f"{name}_id": np.arange(1, n + 1), "member_id": aid[s]}
        if idcol: d["banner_id"] = 1
        d.update(created_at=dtm(c)); d["expires_at"] = dtm(c + DISMISS_TTL_DAYS * DAY)
        write(name, pd.DataFrame(d))

    # app_feedback
    s = np.flatnonzero(rng.random(NA) < FEEDBACK_RATE); n = len(s)
    c = M.signup[s] + (rng.random(n) * (NOW_TS - M.signup[s])).astype(np.int64)
    cs = lab(FB_COUPON, FB_COUPON_P, n); ne = cs == "NOT_ELIGIBLE"
    phone = np.array([f"010-{a:04d}-{b:04d}" for a, b in zip(rng.integers(0, 10000, n).tolist(), rng.integers(0, 10000, n).tolist())], dtype=object)
    write("app_feedback", pd.DataFrame(dict(
        app_feedback_id=np.arange(1, n + 1), member_id=aid[s], created_by=[f"member:{x}" for x in aid[s]], updated_by=[f"member:{x}" for x in aid[s]],
        created_at=dtm(c), updated_at=dtm(c), coupon_status=cs, rating=rng.choice([1, 2, 3, 4, 5], n, p=FB_RATING_P),
        pain_point=make_text(text_lengths(n, [(10, 100), (100, 300)], [.8, .2])),
        improvement=np.where(rng.random(n) < .6, make_text(text_lengths(n, [(10, 100), (100, 300)], [.8, .2])), None),
        is_privacy_agreed=(~ne).astype(int), phone_number=np.where(ne, None, phone))))
    # workout_reward_claim
    allm = np.concatenate([X["hist_m1"], X["hist_m2"]]); allt = np.concatenate([X["hist_comp"], X["hist_comp"]])
    dfc = pd.DataFrame(dict(m=allm, t=allt)).groupby("m").agg(n=("t", "size"), last=("t", "max")).reset_index()
    dfc = dfc[dfc["n"] >= REWARD_ELIGIBLE_MIN]
    dfc = dfc[rng.random(len(dfc)) < REWARD_RATE]; n = len(dfc)
    c = dfc["last"].values + (rng.random(n) * np.maximum(NOW_TS - dfc["last"].values, 1)).astype(np.int64)
    phone = np.array([f"010-{a:04d}-{b:04d}" for a, b in zip(rng.integers(0, 10000, n).tolist(), rng.integers(0, 10000, n).tolist())], dtype=object)
    write("workout_reward_claim", pd.DataFrame(dict(
        workout_reward_claim_id=np.arange(1, n + 1), member_id=dfc["m"].values, created_by=[f"member:{x}" for x in dfc["m"].values],
        updated_by=[f"member:{x}" for x in dfc["m"].values], created_at=dtm(c), updated_at=dtm(c), phone_number=phone,
        workout_count=dfc["n"].values, is_privacy_agreed=1, coupon_status=lab(["PENDING", "ISSUED"], [.25, .75], n),
        coupon_type=lab(COUPONS, COUPON_P, n))))

def assign_load_tier(X):
    """파트너 요청 수 + 채팅 수(1:5, 정규화 가중합) 순위로 heavy/normal/light 부여.
    활성 회원 이메일을 heavy1.. / normal1.. / light1.. 로 만들고 프로파일 CSV도 출력."""
    P, NA = X["P"], M.NA
    pr_cnt = np.bincount(P.pr["s"], minlength=NA).astype(float)     # 파트너 요청 보낸 수
    if "chat_cnt" in X:                                             # member_data.py: TEXT 행 없이 건수만 전달
        ch_cnt = X["chat_cnt"].astype(float)
    else:
        ch_cnt = np.bincount(X["chat_m"], minlength=NA).astype(float)   # chat_message 기준 (NOTICE 포함)

    wsum = W_PARTNER + W_CHAT
    act = (W_PARTNER * pr_cnt / max(pr_cnt.sum(), 1) + W_CHAT * ch_cnt / max(ch_cnt.sum(), 1)) / wsum
    act = act + rng.random(NA) * 1e-12                              # 동률 깨기
    order = np.argsort(-act)                                        # 활동 많은 순

    nh, nn = int(NA * TIER_HEAVY_P), int(NA * TIER_NORMAL_P)
    tier = np.empty(NA, dtype=object)
    seq = np.zeros(NA, dtype=np.int64)
    for name, lo, hi in [("heavy", 0, nh), ("normal", nh, nh + nn), ("light", nh + nn, NA)]:
        idx = order[lo:hi]
        tier[idx] = name
        seq[idx] = np.arange(1, len(idx) + 1)                       # 등급 내 활동량 순위 1..n

    M.tier = tier
    M.email_active = np.array([f"{t}{s}@email.com" for t, s in zip(tier.tolist(), seq.tolist())], dtype=object)

    # 방 정보 (hot spot 풀 추출용)
    both = np.r_[P.ro.a, P.ro.b]
    room_cnt = np.bincount(both, minlength=NA)
    max_tier = np.full(NA, -1, dtype=np.int64)
    np.maximum.at(max_tier, both, np.r_[P.tier, P.tier])            # 0휴면 1저 2중 3고 4초고, -1 방 없음

    # 검증 로그
    print("\n=== 부하테스트 등급 ===")
    for t in ("heavy", "normal", "light"):
        m = tier == t
        print(f"  {t:<7s} 인원 {m.mean():.0%} | 파트너요청 기여 {pr_cnt[m].sum()/max(pr_cnt.sum(),1):.1%}"
              f" | 채팅 기여 {ch_cnt[m].sum()/max(ch_cnt.sum(),1):.1%} | 채팅 0건 {np.mean(ch_cnt[m] == 0):.1%}")

    write("load_member_profile", pd.DataFrame(dict(
        member_id=M.aid, email=M.email_active, tier=tier, seq=seq,
        pr_cnt=pr_cnt.astype(int), ch_cnt=ch_cnt.astype(int),
        room_count=room_cnt, max_room_tier=max_tier, popularity=M.pop.round(6))))

def emit_member():
    F = M.F; N = M.N
    score = np.full(N, 36.0); score[M.a] = M.score_active
    full = F["full"]; st = F["status"]
    email = np.array([f"user{i}@fitbuddy-test.com" for i in F["mid"].tolist()], dtype=object)
    email[M.a] = M.email_active          # 활성 회원만 heavy1 / normal1 / light1 로 덮어쓰기
    def nul(a): return np.where(full, a, None)
    write("member", pd.DataFrame(dict(
        member_id=F["mid"], member_withdraw_reason_id=nint(F["wid"], st != 2), created_at=dtm(F["created"]),
        updated_at=dtm(np.where(st == 2, F["deleted"], np.where(full, F["signup"], F["created"]))), deleted_at=dtm(F["deleted"]),
        email=email,
        password="$2a$10$xhq5hVbNIBakzVhy3/rkZOXuCz57cABh6hMYUfoiwusdtfq5qLOl.", role=F["role"],
        provider=np.array(PROV, dtype=object)[F["prov"]], provider_id=F["pid"], signup_at=dtm(np.where(full, F["signup"], -1)),
        nickname=nul(np.array([f"버디{i}" for i in F["mid"].tolist()], dtype=object)),
        intro=np.where(F["intro"] == 1, "함께 운동할 파트너를 찾고 있어요. 편하게 연락 주세요!", None),
        gender=nul(np.where(F["male"], "MALE", "FEMALE").astype(object)), birthday=nul(np.array(dstr(F["bday"]), dtype=object)),
        height=nint(F["height"], ~full), weight=nint(F["weight"], ~full),
        workout_goal=nul(np.array(GOALS, dtype=object)[F["goal"]]), workout_style=nul(np.array(STYLES, dtype=object)[F["style"]]),
        workout_experience=nul(np.array(EXPS, dtype=object)[F["exp"]]), score=score.round(1))))


# =====================================================================
# 9. 적재 SQL / 검증 / main
# =====================================================================
LOAD_ORDER = ["review_category", "review_tag", "report_reason", "member_withdraw_reason", "image", "banner", "member", "address",
              "workout_time", "term", "member_image", "workout_partner_request", "workout_partner", "chat_room", "chat_participant",
              "chat_message", "message_read_status", "workout_request", "workout_request_snapshot", "workout_history",
              "chat_notice_message", "review", "review_tag_relation", "review_tag_count", "review_reminder_log", "notification",
              "refresh_token", "fcm_token", "favorite", "report", "member_report", "chat_room_report", "active_member_stat", "api_stat",
              "banner_dismiss_log", "recommendation_app_feedback_dismiss_log", "app_feedback", "workout_reward_claim"]



def write_load_sql():
    cols = {n: c for n, c, _ in TABLES}
    path = os.path.abspath(C.out_dir)
    lines = ["-- 적재 스크립트 (mysql --local-infile=1 로 접속)", "SET FOREIGN_KEY_CHECKS=0; SET UNIQUE_CHECKS=0; SET autocommit=0;",
             "-- ※ member.member_withdraw_reason_id 가 NOT NULL 이면 NULL 허용으로 바꾸거나 FK를 제거하세요.",
             "-- ※ _active_check 는 가상(생성) 컬럼이므로 CSV에서 제외했습니다.", ""]
    for n in LOAD_ORDER:
        if n not in cols: continue
        cl = ", ".join(f"`{c}`" for c in cols[n])
        lines.append(f"LOAD DATA LOCAL INFILE '{path}/{n}.csv' INTO TABLE `{n}` CHARACTER SET utf8mb4 "
                     f"FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '\"' ESCAPED BY '\\\\' LINES TERMINATED BY '\\n' IGNORE 1 LINES ({cl});")
        lines.append("COMMIT;")
    lines.append("SET FOREIGN_KEY_CHECKS=1; SET UNIQUE_CHECKS=1;")
    open(os.path.join(C.out_dir, "load_data.sql"), "w", encoding="utf-8").write("\n".join(lines))


def report(P, X):
    pr, W = P.pr, P.W
    n = len(pr["req"]); age = NOW_TS - pr["req"]
    print("\n=== 검증 지표 (목표값은 명세 기준) ===")
    print(f"chat_message           : {X['nM']:,} (TEXT {X['nT']/X['nM']:.1%} / WR {X['nW']/X['nM']:.1%} / NOTICE {X['nN']/X['nM']:.1%}; 명세 89/5/6)")
    print(f"활성 회원 / chat_room  : {M.NA:,} / {X['R']:,}  (회원당 평균 방 {2*X['R']/M.NA:.1f}, 명세 7)")
    print("partner 상태           : " + ", ".join(f"{PR_ST[i]} {np.mean(pr['st']==i):.1%}" for i in range(5)) + "  (명세 ACCEPT 35 / PENDING 15 / EXPIRE 30)")
    print(f"partner 최근7일/30일    : {np.mean(age<7*DAY):.1%} / {np.mean(age<30*DAY):.1%}  (명세 33% / 70%)")
    st = W["st"]
    print("workout_request 상태   : " + ", ".join(f"{WR_ST[i]} {np.mean(st==i):.1%}" for i in (4, 5, 2, 1, 3, 0)) + "  (명세 33/22/17/13/11/4)")
    print(f"workout_request 24h내   : {np.mean(NOW_TS-W['req']<DAY):.1%}  (목표 15.4%)")
    rc = np.bincount(pr["r"], minlength=M.NA); rs = np.sort(rc)[::-1]
    print(f"파트너 수신 편중        : 상위1% {rs[:max(1,M.NA//100)].sum()/rs.sum():.1%} / 상위10% {rs[:max(1,M.NA//10)].sum()/rs.sum():.1%} / 최대 {rs[0]:,}건  (명세 30~35% / 약 60%)")
    print(f"안 읽음 (방,회원) 쌍    : {X['unread_pairs']:,} / {2*X['R']:,} = {X['unread_pairs']/(2*X['R']):.1%}  (명세 15%)")
    print(f"workout_history/review : {X['nH']:,} / {X['nV']:,} ({X['nV']/max(X['nH'],1):.1%}, 명세 약 30%)")


def main():
    global rng
    ap = argparse.ArgumentParser(description="FitBuddy 부하테스트 CSV 생성기")
    ap.add_argument("--messages", type=int, default=C.target_msgs, help="chat_message 목표 건수")
    ap.add_argument("--members", type=int, default=C.active_members, help="가입 완료 활성 회원 수(미지정 시 자동)")
    ap.add_argument("--out", default=C.out_dir); ap.add_argument("--seed", type=int, default=C.seed)
    ap.add_argument("--now", default=C.now)
    a = ap.parse_args()
    C.target_msgs, C.active_members, C.out_dir, C.seed, C.now = a.messages, a.members, a.out, a.seed, a.now
    C.active = int(C.active_members or max(1000, round(C.target_msgs / MSG_PER_ACTIVE_MEMBER)))
    rng = np.random.default_rng(C.seed)
    os.makedirs(C.out_dir, exist_ok=True)

    log_f = open(os.path.join(C.out_dir, "generation_log.txt"), "w", encoding="utf-8")
    sys.stdout = Tee(sys.__stdout__, log_f)

    init_time()
    t0 = time.time()
    print(f"▶ 목표 chat_message={C.target_msgs:,} / 활성 회원={C.active:,} / 출력={os.path.abspath(C.out_dir)}")
    build_members()
    print("▶ 채팅 도메인 크기 보정 (partner_request → chat_room → 메시지)")
    P = make_plan()
    print("▶ CSV 작성")
    emit_masters()
    emit_member_group()
    X = emit_chat_and_rest(P)
    emit_rest(X)
    assign_load_tier(X)
    emit_member()
    write_load_sql()
    report(P, X)
    print(f"\n완료: 테이블 {len(TABLES)}개, 총 {sum(t[2] for t in TABLES):,} 행, {time.time()-t0:.1f}초")
    sys.stdout = sys.__stdout__
    log_f.close()

class Tee:
    """print 출력을 화면과 파일에 동시에 기록"""
    def __init__(self, *streams):
        self.streams = streams
    def write(self, s):
        for st in self.streams:
            st.write(s)
    def flush(self):
        for st in self.streams:
            st.flush()

if __name__ == "__main__":
    main()