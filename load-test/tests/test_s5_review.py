"""§5 리뷰 계열 (scenario-tests.md T5-01 ~ T5-11)"""
import numpy as np
import pandas as pd

from support import (
    DAY, NOW, check_ratio, histories, load, reviews, violations,
)

# T5-07 긍정·부정 태그 구분: review_tag.display_text 기준 고정 목록 (사용자 결정 2026-12-23)
POSITIVE_TAGS = {
    "열정적이에요", "끝까지 함께해요", "집중해서 운동해요",
    "매너가 좋아요", "배려심이 깊어요", "존중해줘요",
    "약속을 잘 지켜요", "시간 약속이 철저해요",
    "운동 자세가 좋아요", "운동을 잘 알려줘요", "같이 하면 동기부여돼요",
    "대화가 즐거워요", "응답이 빨라요", "소통이 잘 돼요",
}
NEGATIVE_TAGS = {
    "운동에 집중하지 않아요", "중간에 포기해요",
    "말투가 불편해요", "매너가 아쉬워요",
    "지각했어요", "연락 없이 늦었어요", "약속을 어겼어요",
    "자세 지적이 과해요",
    "답장이 느려요", "소통이 어려워요",
}


def tags() -> pd.DataFrame:
    return load("review_tag", ("review_tag_id", "review_category_id", "display_text", "seq"))


def relations() -> pd.DataFrame:
    return load("review_tag_relation", ("review_tag_relation_id", "review_id", "review_tag_id"))


def test_T5_01_one_review_per_history():
    """history당 review 최대 1건"""
    rv = reviews()
    fails = violations("같은 history의 리뷰 2건 이상", rv["workout_history_id"].duplicated(keep=False), rv)
    assert not fails, "\n".join(fails)


def test_T5_02_review_rate():
    """completed_at이 NOW−14일 이전인 history 중 리뷰 있는 비율 30%"""
    h = histories()
    old = h[h["completed_at"] <= NOW - 14 * DAY]
    has = old["workout_history_id"].isin(reviews()["workout_history_id"])
    fails = check_ratio("T5-02 리뷰 작성률", {"작성": int(has.sum()), "미작성": int((~has).sum())},
                        {"작성": 30, "미작성": 70})
    assert not fails, "\n".join(fails)


def test_T5_03_writer():
    """작성자가 두 회원 중 50:50, from ≠ to, 둘 다 history 회원"""
    rv = reviews()
    h = histories().set_index("workout_history_id")
    one = rv["workout_history_id"].map(h["member_one_id"])
    two = rv["workout_history_id"].map(h["member_two_id"])
    fails = violations("from = to", rv["from_member_id"] == rv["to_member_id"], rv)
    pair_ok = ((rv["from_member_id"] == one) & (rv["to_member_id"] == two)) | \
              ((rv["from_member_id"] == two) & (rv["to_member_id"] == one))
    fails += violations("from/to가 history의 두 회원이 아님", ~pair_ok, rv)
    writer = np.where(rv["from_member_id"] == one, "member_one", "member_two")
    fails += check_ratio("T5-03 작성자", pd.Series(writer[pair_ok.to_numpy()]).value_counts(),
                         {"member_one": 50, "member_two": 50})
    assert not fails, "\n".join(fails)


def test_T5_04_type_and_score():
    """GOOD 75 / NORMAL 18 / BAD 7, score는 GOOD 80~100 / NORMAL 40~70 / BAD 0~30"""
    rv = reviews()
    fails = check_ratio("T5-04 review type", rv["type"].value_counts(), {"GOOD": 75, "NORMAL": 18, "BAD": 7})
    for t, (lo, hi) in {"GOOD": (80, 100), "NORMAL": (40, 70), "BAD": (0, 30)}.items():
        sel = rv["type"] == t
        fails += violations(f"{t} score {lo}~{hi} 밖", sel & ((rv["score"] < lo) | (rv["score"] > hi)), rv)
    assert not fails, "\n".join(fails)


def test_T5_05_private_and_content():
    """is_private 15%, content 있음 60%, content 길이 10~50 60 / 50~200 30 / 200~500 10"""
    rv = reviews()
    priv = rv["is_private"].astype(bool)
    fails = check_ratio("T5-05 is_private", {"비공개": int(priv.sum()), "공개": int((~priv).sum())},
                        {"비공개": 15, "공개": 85})
    has = rv["content"].notna() & (rv["content"].astype("string") != "")
    fails += check_ratio("T5-05 content 있음", {"있음": int(has.sum()), "없음": int((~has).sum())},
                         {"있음": 60, "없음": 40})
    ln = rv.loc[has, "content"].astype(str).str.len()
    label = pd.Series(np.select([ln < 10, ln <= 50, ln <= 200, ln <= 500],
                                ["10자 미만", "10~50자", "50~200자", "200~500자"], "500자 초과"))
    fails += check_ratio("T5-05 content 길이", label.value_counts(), {"10~50자": 60, "50~200자": 30, "200~500자": 10})
    assert not fails, "\n".join(fails)


def test_T5_06_tags_per_review():
    """리뷰당 태그 수 0 15 / 1 20 / 2 25 / 3 20 / 4 12 / 5 8, 최대 5개, 리뷰 내 태그 중복 없음"""
    rel = relations()
    n = rel.groupby("review_id").size().reindex(reviews()["review_id"], fill_value=0)
    label = n.map(lambda k: f"{k}개" if k <= 5 else "6개+")
    fails = check_ratio("T5-06 리뷰당 태그 수", label.value_counts(),
                        {"0개": 15, "1개": 20, "2개": 25, "3개": 20, "4개": 12, "5개": 8})
    fails += violations("리뷰 내 태그 중복", rel.duplicated(["review_id", "review_tag_id"], keep=False), rel)
    assert not fails, "\n".join(fails)


def test_T5_07_tag_polarity():
    """GOOD은 긍정 태그만, BAD는 부정 태그만 (긍정·부정은 display_text 고정 목록)"""
    tg = tags().set_index("review_tag_id")["display_text"]
    unknown = sorted(set(tg) - POSITIVE_TAGS - NEGATIVE_TAGS)
    rel = relations()
    df = rel.assign(review_type=rel["review_id"].map(reviews().set_index("review_id")["type"].astype(str)),
                    text=rel["review_tag_id"].map(tg))
    fails = [f"긍정·부정 목록에 없는 태그: {unknown}"] if unknown else []
    fails += violations("GOOD 리뷰에 긍정 아닌 태그", (df["review_type"] == "GOOD") & ~df["text"].isin(POSITIVE_TAGS), df)
    fails += violations("BAD 리뷰에 부정 아닌 태그", (df["review_type"] == "BAD") & ~df["text"].isin(NEGATIVE_TAGS), df)
    assert not fails, "\n".join(fails)


def test_T5_08_top3_tags_per_category():
    """카테고리 안에서 상위 3개 태그가 약 50% (카테고리마다 판정)"""
    tg = tags().set_index("review_tag_id")["review_category_id"]
    rel = relations()
    cnt = rel.groupby("review_tag_id").size()
    fails = []
    for cat, ids in tg.groupby(tg).groups.items():
        c = cnt.reindex(ids, fill_value=0).sort_values(ascending=False)
        top = c.iloc[:3].sum() / c.sum() * 100 if c.sum() else 0.0
        fails += check_ratio(f"T5-08 카테고리 {cat} 상위 3개", {"상위 3개": top, "나머지": 100 - top},
                             {"상위 3개": 50, "나머지": 50})
    assert not fails, "\n".join(fails)


def test_T5_09_tag_count_matches_relation():
    """review_tag_count = review_tag_relation을 (받은 회원, 태그)로 집계한 값과 정확히 일치, UNIQUE(member, tag)"""
    rel = relations()
    to = rel["review_id"].map(reviews().set_index("review_id")["to_member_id"])
    exp = rel.assign(member_id=to).groupby(["member_id", "review_tag_id"]).size().rename("기대")
    tc = load("review_tag_count", ("review_tag_count_id", "member_id", "review_tag_id", "count"))
    fails = violations("(member, tag) 중복", tc.duplicated(["member_id", "review_tag_id"], keep=False), tc)
    act = tc.groupby(["member_id", "review_tag_id"])["count"].sum().rename("실제")
    diff = pd.concat([exp, act], axis=1).fillna(0)
    bad = diff[diff["기대"] != diff["실제"]]
    if len(bad):
        fails.append(f"집계 불일치 {len(bad):,}건\n{bad.head().to_string()}")
    assert not fails, "\n".join(fails)


def test_T5_10_reminder_log():
    """completed+24h ≤ NOW이고 그 시점까지 리뷰 없는 history마다 정확히 1행, sent_at = completed+24h, type REVIEW_24H"""
    h = histories().set_index("workout_history_id")
    due = h["completed_at"] + DAY
    posted = reviews().groupby("workout_history_id")["posted_at"].min()
    reviewed_by_due = posted.reindex(h.index) <= due
    target = h.index[(due <= NOW) & ~reviewed_by_due.fillna(False)]
    log = load("review_reminder_log", ("review_reminder_log_id", "workout_history_id", "type", "sent_at"),
               dates=("sent_at",))
    n = log.groupby("workout_history_id").size()
    fails = violations("대상 history 알림 ≠ 1행", n.reindex(target, fill_value=0) != 1,
                       n.reindex(target, fill_value=0).rename("행 수").to_frame())
    fails += violations("대상이 아닌 history에 알림", ~log["workout_history_id"].isin(target), log)
    fails += violations("sent_at ≠ completed+24h", log["sent_at"] != log["workout_history_id"].map(due), log)
    fails += violations("type ≠ REVIEW_24H", log["type"] != "REVIEW_24H", log)
    assert not fails, "\n".join(fails)


def test_T5_11_master_tables():
    """review_category 5~6개, 카테고리당 tag 4~6개, seq 100 단위"""
    cat = load("review_category", ("review_category_id", "seq"))
    tg = tags()
    fails = [] if 5 <= len(cat) <= 6 else [f"review_category {len(cat)}개 (기대 5~6개)"]
    per = tg.groupby("review_category_id").size().reindex(cat["review_category_id"], fill_value=0)
    fails += violations("카테고리당 tag 4~6개 밖", (per < 4) | (per > 6), per.rename("tag 수").to_frame())

    def seq_ok(seq: pd.Series) -> bool:
        return sorted(seq.tolist()) == list(range(100, 100 * len(seq) + 1, 100))

    if not seq_ok(cat["seq"]):
        fails.append(f"review_category seq가 100, 200, ... 아님: {sorted(cat['seq'].tolist())}")
    bad = [k for k, g in tg.groupby("review_category_id")["seq"] if not seq_ok(g)]
    if bad:
        fails.append(f"review_tag seq가 카테고리 안에서 100, 200, ... 아님: 카테고리 {bad}")
    assert not fails, "\n".join(fails)
