#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FitBuddy 부하테스트용 가짜 데이터 CSV 생성기 (회원 수 기준)
=========================================================================
■ 크기 기준: --members N (가입 완료 활성 회원 수, 기본 3,125,000)
   - member 전체 = 활성 + 가입 미완료 + 탈퇴 (62.5 : 19.2 : 18.3) = 활성 × 1.6 → 기본 500만.
   - 회원 도메인(address / workout_time / term / image / token / favorite / feedback / DAU 통계 등)은 활성 회원 수에 비례.
   - 채팅 도메인은 명세 비율(활성 10만 ↔ 메시지 978만)로 '가상' 메시지 규모(활성 × 97.8)를 잡고,
     archive/chat_message_data.py 와 같은 로직으로 partner_request → chat_room → workout_request → history → review 를 역산.
   - 분포·비율 상수와 회원/마스터/저볼륨 테이블 생성 로직은 archive/chat_message_data.py 를 import 해 그대로 사용한다.
     (시나리오 수정은 archive/chat_message_data.py 상수만 고치면 양쪽에 반영됨)

■ 생성 제외 데이터 (기본값 member 500만 기준, 단일 테이블 20GB 초과 또는 그에 종속된 데이터)
   ┌────────────────────────────────┬──────────────────────────┬─────────────────────────────────────────┐
   │ 대상                            │ 500만 기준 예상 규모     │ 처리                                    │
   ├────────────────────────────────┼──────────────────────────┼─────────────────────────────────────────┤
   │ chat_message 의 TEXT 타입       │ 약 2.6억 행 / 약 52GB    │ 행 생성 안 함. WORKOUT_REQUEST / NOTICE │
   │                                │                          │ 타입은 생성(workout_request·            │
   │                                │                          │ chat_notice_message 의 NOT NULL FK)     │
   │ message_read_status 의 TEXT분   │ 약 2.6억 행 / 약 17GB    │ 참조할 TEXT 메시지가 없어 제외.         │
   │                                │                          │ WORKOUT_REQUEST 메시지분만 생성         │
   │ notification (테이블 전체)      │ 약 1.4억 행 / 약 31GB    │ 생성 안 함. 실행 시 출력 폴더의 이전    │
   │                                │                          │ notification.csv 삭제(ID 불일치 방지)   │
   └────────────────────────────────┴──────────────────────────┴─────────────────────────────────────────┘
   - TEXT 메시지는 방별 '건수'만 계산해 방 등급, chat_room.last_message_at, 부하 등급(heavy/normal/light) 산정에 사용.
   - active_member_stat(DAU) 활동 이벤트에서 TEXT 발송 활동이 빠짐 (파트너 요청·운동 요청·리뷰 활동 + 가중 랜덤으로 채움).
   - 실행 로그(generation_log.txt)에 제외 항목의 실제 예상 행 수·용량이 출력된다.
   - 위 표의 수치는 --members 100000 실행 결과를 선형 외삽한 값.

   - 참고: 명세 밀도에서는 인기 회원이 파트너 상한(50명)에 걸려 partner ACCEPT 비율이 약 25%로 명세(35%)보다 낮게 나온다.

■ 리소스 (기본값 500만 기준, 100K 실행 외삽): 출력 CSV 합계 약 34GB (최대 파일 workout_request_snapshot 약 5.5GB),
   기존 out/data 를 덮어쓰므로 디스크 여유 = 34GB - 기존 out/data 용량 이상 필요. 메모리 사용량은 전체 규모 미검증.
■ 실행 예
   python member_data.py                                   # 활성 312.5만 (member 500만)
   python member_data.py --members 100000 --out ./small    # 소규모 검증
■ 출력: <out>/*.csv (헤더 포함, NULL = \\N, 불리언 = 0/1) + <out>/load_data.sql + <out>/generation_log.txt
=========================================================================
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "archive"))   # 분포 원본은 archive 에 보관
import chat_message_data as cd
from chat_message_data import (DAY, HOUR, PR_ST, PR_CONTENT, PR_CONTENT_P, WR_ST, NOTICE_TYPES, NOTICE_TEXT,
                               UNREAD_BUCKETS)

# =====================================================================
# CONFIG
# =====================================================================
DEFAULT_ACTIVE = 3_125_000          # member 전체 500만 = 활성 312.5만 + 미완료 96만 + 탈퇴 91.5만
CALIB_SAMPLE_MSGS = 2_000_000       # 크기 보정은 이 규모(가상 메시지)로 축소 실행 후 비례 확대
FULL_CALIB_PASSES, FULL_CALIB_TOL = 3, .05   # 전체 규모 재보정 최대 횟수 / 허용 오차
CHUNK_ROWS = 2_000_000              # 대용량 테이블 CSV 분할 쓰기 단위
EXCLUDED_TABLES = ["notification"]  # 테이블 전체 제외 (위 docstring 참조)
BYTES_PER_ROW = dict(chat_message=215, message_read_status=69, notification=235)   # 기존 출력 실측, 제외 용량 추정용


# =====================================================================
# 공용
# =====================================================================
def write_big(name, n, build, chunk=CHUNK_ROWS):
    """build(slice) -> DataFrame 을 chunk 행씩 이어 쓴다 (cd.write 와 같은 CSV 포맷)."""
    path = os.path.join(cd.C.out_dir, f"{name}.csv")
    cols = []
    for i, lo in enumerate(range(0, max(n, 1), chunk)):
        df = build(slice(lo, min(lo + chunk, n)))
        df.to_csv(path, mode="w" if i == 0 else "a", header=(i == 0), index=False, na_rep="\\N",
                  date_format="%Y-%m-%d %H:%M:%S", lineterminator="\n", encoding="utf-8")
        cols = list(df.columns)
    cd.TABLES.append((name, cols, n))
    print(f"  {name:<45s}{n:>12,d}")


def gb(rows, name):
    return rows * BYTES_PER_ROW[name] / 1024 ** 3


# =====================================================================
# 채팅 도메인 크기 역산
# =====================================================================
def calibrate():
    """가상 메시지 목표(활성 × 97.8)에 맞는 파트너 요청 수를 축소 규모에서 보정한 뒤 전체 규모로 1회 생성."""
    tgt = cd.C.target_msgs
    k = max(1, tgt // CALIB_SAMPLE_MSGS)
    st = tgt / k
    n_req = int(st / (22.0 * cd.PR_P_ACCEPT))
    P = None
    for it in range(cd.CALIB_MAX_ITER):
        P = cd.plan(n_req)
        err = (P.total - st) / st
        share = float(np.mean(cd.NOW_TS - P.W["req"] < DAY))
        print(f"  [보정 {it + 1}] 1/{k} 규모 partner_request≈{len(P.pr['s']):,} rooms={len(P.ro.a):,} "
              f"가상 메시지={P.total:,} ({err:+.2%}) / WR 24h내 {share:.1%}")
        if (abs(err) < cd.CALIB_TOL and abs(share - cd.WR_RECENT_TARGET) < .03) or it == cd.CALIB_MAX_ITER - 1:
            break
        n_req = max(100, int(n_req * st / P.total))
        m0 = float(np.clip(cd.WR_MASS[0] * (cd.WR_RECENT_TARGET / max(share, 1e-3)) ** .8, .005, .6))
        rest = np.array(cd.WR_MASS[1:]) / np.sum(cd.WR_MASS[1:]) * (1 - m0)
        cd.WR_MASS[:] = [m0] + rest.tolist()
    if k == 1:
        return P
    # 전체 규모에서는 밀도가 높아 파트너 상한(50명)에 걸리는 수락이 늘어나므로 오차가 크면 재보정
    n_full = int(n_req * tgt / P.total)
    for it in range(FULL_CALIB_PASSES):
        P = None
        P = cd.plan(n_full)
        err = (P.total - tgt) / tgt
        print(f"  [전체 규모 {it + 1}] partner_request≈{len(P.pr['s']):,} rooms={len(P.ro.a):,} "
              f"가상 메시지={P.total:,} ({err:+.2%})")
        if abs(err) < FULL_CALIB_TOL:
            break
        n_full = int(n_full * tgt / P.total)
    return P


# =====================================================================
# 채팅 도메인 출력 (TEXT 메시지 / notification 제외)
# =====================================================================
def emit_chat(P):
    M, rng, NOW = cd.M, cd.rng, cd.NOW_TS
    aid, NA = M.aid, M.NA
    dtm, nint = cd.dtm, cd.nint
    pr, ro, W = P.pr, P.ro, P.W
    R, nW, nN = len(ro.a), len(W["req"]), len(W["ev_wr"])
    ids = lambda s: np.arange(s.start + 1, s.stop + 1)

    # ---- workout_partner_request ----
    n = len(pr["s"])
    upd = np.where(pr["resp"] >= 0, pr["resp"], np.where(pr["st"] == 4, pr["req"] + 7 * DAY, pr["req"]))
    cont = rng.choice(len(PR_CONTENT), n, p=np.asarray(PR_CONTENT_P) / np.sum(PR_CONTENT_P))
    PRS, PRC = np.array(PR_ST, dtype=object), np.array(PR_CONTENT, dtype=object)
    write_big("workout_partner_request", n, lambda s: pd.DataFrame(dict(
        workout_partner_request_id=ids(s), from_member_id=aid[pr["s"][s]], to_member_id=aid[pr["r"][s]],
        created_at=dtm(pr["req"][s]), updated_at=dtm(upd[s]), status=PRS[pr["st"][s]],
        requested_at=dtm(pr["req"][s]), content=PRC[cont[s]], responded_at=dtm(pr["resp"][s]))))

    # ---- workout_partner (ACCEPT 1:1) ----
    ida, idb = aid[ro.a], aid[ro.b]
    one, two = np.minimum(ida, idb), np.maximum(ida, idb)
    write_big("workout_partner", R, lambda s: pd.DataFrame(dict(
        workout_partner_id=ids(s), member_one_id=one[s], member_two_id=two[s],
        created_at=dtm(ro.created[s]), updated_at=dtm(ro.created[s]), deleted_at=None)))
    rid = np.arange(1, R + 1)

    # ---- chat_message: WORKOUT_REQUEST + NOTICE 만 (TEXT 제외) ----
    nM = nW + nN
    m_type = np.r_[np.ones(nW, np.int8), np.full(nN, 2, np.int8)]
    m_room = np.r_[W["room"], W["room"][W["ev_wr"]]]
    m_snd = np.r_[W["frm"], np.full(nN, -1)]
    m_t = np.r_[W["req"], np.minimum(W["ev_t"], NOW)]
    CONTENTS = np.array(["운동 같이 해요!", "이 시간에 운동 어때요?", "함께 운동해요"] + NOTICE_TEXT, dtype=object)
    m_c = np.r_[rng.integers(0, 3, nW), 3 + W["ev_ty"]]
    order = np.argsort(m_t, kind="stable")
    new_id = np.empty(nM, np.int64); new_id[order] = np.arange(1, nM + 1)
    o_room, o_t, o_type, o_c = m_room[order], m_t[order], m_type[order], m_c[order]
    o_snd = np.where(m_snd[order] >= 0, aid[np.maximum(m_snd[order], 0)], -1)
    TN = np.array(["TEXT", "WORKOUT_REQUEST", "NOTICE"], dtype=object)
    write_big("chat_message", nM, lambda s: pd.DataFrame(dict(
        chat_message_id=ids(s), member_id=nint(o_snd[s], o_snd[s] < 0), chat_room_id=rid[o_room[s]],
        created_at=dtm(o_t[s]), updated_at=dtm(o_t[s]), deleted_at=None, type=TN[o_type[s]],
        content=CONTENTS[o_c[s]], sent_at=dtm(o_t[s]))))
    del o_room, o_t, o_type, o_c, o_snd, order

    # ---- chat_room / chat_participant ----
    # TEXT 의 마지막 발송 시각은 행을 만들지 않고 해석적으로 추출 (chat_message_data 와 같은 분포):
    #   저활성(등급 0~1) t = cr + u·min(age,7일), 그 외 t = cr + √u·age  → n개 중 최댓값 u_max = U^(1/n), √ 이면 U^(1/2n)
    tcnt, tier = P.tcnt, P.tier
    age = NOW - ro.created
    low = tier <= 1
    win = np.where(low, np.minimum(age, 7 * DAY), age)
    um = rng.random(R) ** (1.0 / (np.where(low, 1.0, 2.0) * np.maximum(tcnt, 1)))
    t_last = cd.shape_tod(ro.created + (um * win).astype(np.int64), ro.created, NOW)
    last = np.where(tcnt > 0, t_last, -1).astype(np.int64)
    np.maximum.at(last, m_room, m_t)
    lupd = np.where(last >= 0, last, ro.created)
    write_big("chat_room", R, lambda s: pd.DataFrame(dict(
        chat_room_id=rid[s], created_at=dtm(ro.created[s]), updated_at=dtm(lupd[s]),
        deleted_at=None, type="PRIVATE", last_message_at=dtm(last[s]))))
    del um, t_last, last, lupd, win, age
    pm = np.stack([ida, idb], 1).reshape(-1); prid = np.repeat(rid, 2); pcr = np.repeat(ro.created, 2)
    write_big("chat_participant", 2 * R, lambda s: pd.DataFrame(dict(
        chat_participant_id=ids(s), chat_room_id=prid[s], member_id=pm[s],
        created_at=dtm(pcr[s]), updated_at=dtm(pcr[s]), deleted_at=None)))
    del pm, prid, pcr

    # ---- message_read_status: WORKOUT_REQUEST 메시지분만 ----
    r_room, r_t, rec = W["room"], W["req"], W["to"]
    r_id = new_id[:nW]
    key = r_room.astype(np.int64) * 2 + (rec == ro.b[r_room]).astype(np.int64)
    unread = np.zeros(nW, bool)
    if nW:
        o = np.lexsort((-r_t, key)); ks = key[o]
        gst = np.r_[0, np.flatnonzero(ks[1:] != ks[:-1]) + 1]
        gc = np.diff(np.r_[gst, nW])
        rank = np.arange(nW) - np.repeat(gst, gc) + 1
        G = len(gst)
        wgt = np.where(NOW - r_t[o][gst] < 7 * DAY, 1.5, .5)
        pp = np.minimum(1.0, cd.UNREAD_PAIR_P * 2 * R / wgt.sum() * wgt)
        selg = rng.random(G) < pp
        b_ = rng.random(G)
        big = np.exp(rng.uniform(np.log(21), np.log(61), G)).astype(int)
        U = np.where(b_ < UNREAD_BUCKETS[0], rng.integers(1, 4, G),
                     np.where(b_ < UNREAD_BUCKETS[0] + UNREAD_BUCKETS[1], rng.integers(4, 21, G), big))
        U = np.where(selg, np.minimum(U, gc), 0)
        unread[o] = rank <= np.repeat(U, gc)
    unread_pairs = len(np.unique(key[unread]))
    oo = np.argsort(r_id, kind="stable")
    rd_upd = np.where(unread, r_t, np.minimum(r_t + rng.integers(1, HOUR, nW), NOW))
    write_big("message_read_status", nW, lambda s: pd.DataFrame(dict(
        message_read_status_id=ids(s), chat_room_id=rid[r_room[oo[s]]], member_id=aid[rec[oo[s]]],
        chat_message_id=r_id[oo[s]], created_at=dtm(r_t[oo[s]]), updated_at=dtm(rd_upd[oo[s]]),
        is_read=(~unread[oo[s]]).astype(int))))
    del key, unread, oo, rd_upd

    # ---- workout_request / snapshot / notice / history ----
    wid = np.arange(1, nW + 1)
    wr_msg_id = new_id[:nW]
    st = W["st"]
    hist_idx = np.flatnonzero(st == 4)
    hist_idx = hist_idx[np.argsort(W["comp_at"][hist_idx], kind="stable")]
    nH = len(hist_idx)
    hist_of = np.full(nW, -1, np.int64); hist_of[hist_idx] = np.arange(1, nH + 1)
    WRS = np.array(WR_ST, dtype=object)
    write_big("workout_request", nW, lambda s: pd.DataFrame(dict(
        workout_request_id=wid[s], chat_message_id=wr_msg_id[s], from_member_id=aid[W["frm"][s]],
        to_member_id=aid[W["to"][s]], created_at=dtm(W["req"][s]), updated_at=dtm(W["upd"][s]), status=WRS[st[s]],
        location=W["loc"][s], scheduled_at=dtm(W["sched"][s]), requested_at=dtm(W["req"][s]))))
    sn_i = [np.arange(nW)]; sn_s = [np.zeros(nW, np.int8)]; sn_t = [W["req"]]
    for mask, code, tt in [((st == 1) | (st == 4), 1, W["acc_at"]), (st == 4, 4, W["comp_at"]), (st == 5, 5, W["exp_at"]),
                           (st == 2, 2, W["resp"]), (st == 3, 3, W["resp"])]:
        i = np.flatnonzero(mask); sn_i.append(i); sn_s.append(np.full(len(i), code, np.int8)); sn_t.append(tt[i])
    si = np.concatenate(sn_i); ss = np.concatenate(sn_s); stt = np.concatenate(sn_t)
    so2 = np.lexsort((si, stt)); si, ss, stt = si[so2], ss[so2], stt[so2]
    del sn_i, sn_s, sn_t, so2
    write_big("workout_request_snapshot", len(si), lambda s: pd.DataFrame(dict(
        workout_request_snapshot_id=ids(s), workout_request_id=wid[si[s]], chat_message_id=wr_msg_id[si[s]],
        from_member_id=aid[W["frm"][si[s]]], to_member_id=aid[W["to"][si[s]]], created_at=dtm(W["req"][si[s]]),
        updated_at=dtm(stt[s]), snapshot_created_at=dtm(stt[s]), snapshot_updated_at=dtm(stt[s]), status=WRS[ss[s]],
        location=W["loc"][si[s]], scheduled_at=dtm(W["sched"][si[s]]), requested_at=dtm(W["req"][si[s]]))))
    del si, ss, stt
    ev_wr, ev_ty, ev_t = W["ev_wr"], W["ev_ty"], np.minimum(W["ev_t"], NOW)
    hid = np.where(ev_ty == 1, hist_of[ev_wr], -1)
    notice_msg_id = new_id[nW:]
    NT = np.array(NOTICE_TYPES, dtype=object)
    write_big("chat_notice_message", nN, lambda s: pd.DataFrame(dict(
        chat_notice_message_id=ids(s), chat_message_id=notice_msg_id[s],
        workout_history_id=nint(np.maximum(hid[s], 0), hid[s] < 0), created_at=dtm(ev_t[s]), updated_at=dtm(ev_t[s]),
        deleted_at=None, type=NT[ev_ty[s]])))

    h_wr = hist_idx
    h_a, h_b = aid[W["frm"][h_wr]], aid[W["to"][h_wr]]
    h_comp = W["comp_at"][h_wr]
    cd.write("workout_history", pd.DataFrame(dict(
        workout_history_id=np.arange(1, nH + 1), chat_room_id=rid[W["room"][h_wr]], workout_request_id=wid[h_wr],
        member_one_id=np.minimum(h_a, h_b), member_two_id=np.maximum(h_a, h_b), created_at=dtm(h_comp), updated_at=dtm(h_comp),
        deleted_at=None, completed_at=dtm(h_comp))))

    # ---- review 계열 (chat_message_data.emit_chat_and_rest 와 동일) ----
    post = h_comp + cd.mix(nH, cd.REV_EDGES, cd.REV_MASS).astype(np.int64)
    feas = post <= NOW
    will = rng.random(nH) < min(1.0, cd.REVIEW_RATE / max(feas.mean() if nH else 1.0, 1e-9))
    hi = np.flatnonzero(will & feas); nV = len(hi)
    coin = rng.random(nV) < .5
    frm_idx = np.where(coin, W["frm"][h_wr[hi]], W["to"][h_wr[hi]]); to_idx = np.where(coin, W["to"][h_wr[hi]], W["frm"][h_wr[hi]])
    rt = rng.choice(3, nV, p=cd.REV_TYPE_P)
    sc = np.select([rt == 0, rt == 1], [rng.integers(80, 101, nV), rng.integers(40, 71, nV)], rng.integers(0, 31, nV))
    has_c = rng.random(nV) < cd.REV_CONTENT_P
    rc = cd.make_text(cd.text_lengths(nV, [(10, 50), (50, 200), (200, 500)], [.6, .3, .1])); rc = np.where(has_c, rc, None)
    rp = post[hi]
    cd.write("review", pd.DataFrame(dict(
        review_id=np.arange(1, nV + 1), from_member_id=aid[frm_idx], to_member_id=aid[to_idx], workout_history_id=hi + 1,
        created_at=dtm(rp), updated_at=dtm(rp), deleted_at=None, is_private=(rng.random(nV) < cd.REV_PRIVATE_P).astype(int),
        type=np.array(["GOOD", "NORMAL", "BAD"], dtype=object)[rt], score=sc.astype(float), content=rc, posted_at=dtm(rp))))
    nt = len(M.tag_pos)
    pos_pool = (rt == 0) | ((rt == 1) & (rng.random(nV) < .6))
    pool_mask = np.where(pos_pool[:, None], M.tag_pos[None, :], ~M.tag_pos[None, :])
    rank_in_pool = np.where(M.tag_pos, np.cumsum(M.tag_pos), np.cumsum(~M.tag_pos))
    lw = -np.log(rank_in_pool.astype(float))
    keyg = np.where(pool_mask, lw[None, :] + rng.gumbel(size=(nV, nt)), -np.inf)
    kcnt = np.where(rt == 2, rng.choice(6, nV, p=cd.TAG_CNT_P_BAD), rng.choice(6, nV, p=cd.TAG_CNT_P))
    kcnt = np.minimum(kcnt, pool_mask.sum(1))
    top = np.argsort(-keyg, 1)
    take = np.arange(nt)[None, :] < kcnt[:, None]
    tag_rows = top[take]; rev_rows = np.repeat(np.arange(nV), kcnt)
    del keyg, top, take, pool_mask
    ntr = len(tag_rows)
    cd.write("review_tag_relation", pd.DataFrame(dict(review_tag_relation_id=np.arange(1, ntr + 1), review_id=rev_rows + 1,
                                                      review_tag_id=tag_rows + 1, created_at=dtm(rp[rev_rows]),
                                                      updated_at=dtm(rp[rev_rows]), deleted_at=None)))
    df = pd.DataFrame(dict(m=aid[to_idx][rev_rows], t=tag_rows + 1, ts=rp[rev_rows]))
    g = df.groupby(["m", "t"]).agg(count=("ts", "size"), c=("ts", "min"), u=("ts", "max")).reset_index()
    cd.write("review_tag_count", pd.DataFrame(dict(review_tag_count_id=np.arange(1, len(g) + 1), member_id=g["m"], review_tag_id=g["t"],
                                                   created_at=dtm(g["c"].values), updated_at=dtm(g["u"].values), count=g["count"])))
    post_h = np.full(nH, -1, np.int64); post_h[hi] = rp
    early = (post_h >= 0) & (post_h <= h_comp + DAY)
    li = np.flatnonzero(~early & (h_comp + DAY <= NOW)); nL = len(li)
    sent = h_comp[li] + DAY
    cd.write("review_reminder_log", pd.DataFrame(dict(review_reminder_log_id=np.arange(1, nL + 1), workout_history_id=li + 1,
                                                      created_at=dtm(sent), updated_at=dtm(sent), type="REVIEW_24H", sent_at=dtm(sent))))
    delta = np.zeros(NA); np.add.at(delta, to_idx, np.array([.2, 0., -.3])[rt])
    M.score_active = 36 + delta

    # ---- 제외 데이터 규모 (notification 은 chat_message_data 의 생성 규칙대로 행 수만 계산) ----
    n_text = int(tcnt.sum())
    n_noti = n + 2 * int((pr["st"] == 3).sum()) + int((pr["st"] == 1).sum()) + nW + 2 * nN + nV + nL

    # ---- 부하 등급용 회원별 채팅 수 (TEXT 는 방별 건수를 발신 성향 pa 로 이항 분할) ----
    pa = np.clip(rng.normal(.6, .15, R), .1, .9)
    ta = rng.binomial(tcnt, pa)
    n_room = W["room"][ev_wr]
    chat_cnt = (np.bincount(ro.a, weights=ta, minlength=NA) + np.bincount(ro.b, weights=tcnt - ta, minlength=NA)
                + np.bincount(W["frm"], minlength=NA)
                + np.bincount(ro.a[n_room], minlength=NA) + np.bincount(ro.b[n_room], minlength=NA))

    # ---- 검증 지표 (W 해제 전에 계산) ----
    age_pr = NOW - pr["req"]
    rc_ = np.sort(np.bincount(pr["r"], minlength=NA))[::-1]
    lines = [
        f"활성 회원 / chat_room  : {NA:,} / {R:,}  (회원당 평균 방 {2 * R / NA:.1f})",
        f"가상 메시지(TEXT 포함)  : {n_text + nM:,} (목표 {cd.C.target_msgs:,}; TEXT {n_text / max(n_text + nM, 1):.1%} / WR {nW / max(n_text + nM, 1):.1%} / NOTICE {nN / max(n_text + nM, 1):.1%}; 명세 89/5/6)",
        "partner 상태           : " + ", ".join(f"{PR_ST[i]} {np.mean(pr['st'] == i):.1%}" for i in range(5)) + "  (명세 ACCEPT 35 / PENDING 15 / EXPIRE 30)",
        f"partner 최근7일/30일    : {np.mean(age_pr < 7 * DAY):.1%} / {np.mean(age_pr < 30 * DAY):.1%}  (명세 33% / 70%)",
        "workout_request 상태   : " + ", ".join(f"{WR_ST[i]} {np.mean(st == i):.1%}" for i in (4, 5, 2, 1, 3, 0)) + "  (명세 33/22/17/13/11/4)",
        f"workout_request 24h내   : {np.mean(NOW - W['req'] < DAY):.1%}  (목표 15.4%)",
        f"파트너 수신 편중        : 상위1% {rc_[:max(1, NA // 100)].sum() / max(rc_.sum(), 1):.1%} / 상위10% {rc_[:max(1, NA // 10)].sum() / max(rc_.sum(), 1):.1%} / 최대 {rc_[0]:,}건  (명세 30~35% / 약 60%)",
        f"안 읽음 (방,회원) 쌍    : {unread_pairs:,} / {2 * R:,} = {unread_pairs / max(2 * R, 1):.1%}  (명세 15%, WR 메시지 기준)",
        f"workout_history/review : {nH:,} / {nV:,} ({nV / max(nH, 1):.1%}, 명세 약 30%)",
        "",
        "=== 생성 제외 데이터 (이번 실행 기준 예상 규모) ===",
        f"chat_message TEXT        : {n_text:>13,} 행 / 약 {gb(n_text, 'chat_message'):.1f}GB",
        f"message_read_status TEXT : {n_text:>13,} 행 / 약 {gb(n_text, 'message_read_status'):.1f}GB",
        f"notification (전체)      : {n_noti:>13,} 행 / 약 {gb(n_noti, 'notification'):.1f}GB",
    ]

    # ---- DAU 활동 이벤트 (TEXT 발송 제외) ----
    ok = pr["resp"] >= 0
    ev_m = np.concatenate([W["frm"], pr["s"], pr["r"][ok], frm_idx])
    ev_tt = np.concatenate([W["req"], pr["req"], pr["resp"][ok], rp])

    return dict(P=P, ev_m=ev_m, ev_t=ev_tt, hist_m1=np.minimum(h_a, h_b), hist_m2=np.maximum(h_a, h_b), hist_comp=h_comp,
                R=R, chat_cnt=chat_cnt, report=lines)


# =====================================================================
# main
# =====================================================================
def main():
    ap = argparse.ArgumentParser(description="FitBuddy 부하테스트 CSV 생성기 (회원 수 기준)")
    ap.add_argument("--members", type=int, default=DEFAULT_ACTIVE, help="가입 완료 활성 회원 수 (member 전체 = ×1.6)")
    ap.add_argument("--out", default=cd.C.out_dir)
    ap.add_argument("--seed", type=int, default=cd.C.seed)
    ap.add_argument("--now", default=cd.C.now)
    a = ap.parse_args()
    C = cd.C
    C.active_members = C.active = a.members
    C.target_msgs = int(round(a.members * cd.MSG_PER_ACTIVE_MEMBER))   # 가상 메시지 규모 (TEXT 행은 만들지 않음)
    C.out_dir, C.seed, C.now = a.out, a.seed, a.now
    cd.rng = np.random.default_rng(C.seed)
    os.makedirs(C.out_dir, exist_ok=True)

    log_f = open(os.path.join(C.out_dir, "generation_log.txt"), "w", encoding="utf-8")
    sys.stdout = cd.Tee(sys.__stdout__, log_f)

    cd.init_time()
    t0 = time.time()
    print(f"▶ 활성 회원={C.active:,} / 가상 chat_message={C.target_msgs:,} / 출력={os.path.abspath(C.out_dir)}")
    for t in EXCLUDED_TABLES:                       # 이전 실행의 제외 테이블 CSV 가 남아 있으면 load.py 가 함께 적재하므로 삭제
        p = os.path.join(C.out_dir, f"{t}.csv")
        if os.path.exists(p):
            os.remove(p)
            print(f"  [삭제] 이전 {t}.csv (생성 제외 테이블)")
    cd.build_members()
    print("▶ 채팅 도메인 크기 역산 (가상 메시지 → partner_request → chat_room)")
    P = calibrate()
    print("▶ CSV 작성")
    cd.emit_masters()
    cd.emit_member_group()
    X = emit_chat(P)
    P.W = None; P.pr = {"s": P.pr["s"]}             # 이후 단계는 발신자 배열·방 정보만 사용
    cd.emit_rest(X)
    cd.assign_load_tier(X)
    cd.emit_member()
    cd.write_load_sql()
    print("\n=== 검증 지표 ===")
    print("\n".join(X["report"]))
    print(f"\n완료: 테이블 {len(cd.TABLES)}개, 총 {sum(t[2] for t in cd.TABLES):,} 행, {time.time() - t0:.1f}초")
    sys.stdout = sys.__stdout__
    log_f.close()


if __name__ == "__main__":
    main()
