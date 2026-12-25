#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
§5 리뷰 계열 (scenario-tests.md T5-01 ~ T5-11)을 로컬 DB에서 조회하고 결과 문서를 만든다.

모든 테이블에 데이터가 적재되어 있다고 보고 작성한다.

실행 (load-test 폴더에서). 인덱스 생성·삭제까지 하려면 script/run_tests.py
  uv run python tests/test_s5_review.py
"""
import report
from sql import NOW, checks, ratio, value_ratio, violations

REVIEW_AND_HISTORY = """\
FROM review v
    LEFT JOIN workout_history h ON h.workout_history_id = v.workout_history_id"""


# ═════════════════════════════ T5-01 ~ T5-05 review ═════════════════════════════

ONE_REVIEW = checks("FROM review", [
    ("전체 리뷰", "-", "COUNT(*)"),
    ("같은 workout_history의 두 번째 이후 리뷰", "0건", "COUNT(*) - COUNT(DISTINCT workout_history_id)"),
])

REVIEW_RATE = ratio(f"""\
FROM workout_history h
    LEFT JOIN (SELECT DISTINCT workout_history_id FROM review) v ON v.workout_history_id = h.workout_history_id
    WHERE h.completed_at <= {NOW} - INTERVAL 14 DAY""", [
    ("리뷰 있음", "30%", "v.workout_history_id IS NOT NULL"), ("리뷰 없음", "70%", "v.workout_history_id IS NULL")])

WRITER = ratio(REVIEW_AND_HISTORY, [
    ("member_one이 작성", "50%", "v.from_member_id = h.member_one_id AND v.to_member_id = h.member_two_id"),
    ("member_two가 작성", "50%", "v.from_member_id = h.member_two_id AND v.to_member_id = h.member_one_id"),
    ("두 회원 사이의 리뷰가 아님", "없어야 함",
     "h.workout_history_id IS NULL OR v.from_member_id = v.to_member_id"
     " OR v.from_member_id NOT IN (h.member_one_id, h.member_two_id) OR v.to_member_id NOT IN (h.member_one_id, h.member_two_id)"),
], first_column="작성자")

REVIEW_TYPE = value_ratio("review", "type", [
    ("GOOD", "75%", ["GOOD"]), ("NORMAL", "18%", ["NORMAL"]), ("BAD", "7%", ["BAD"])], "종류")

SCORE = """\
SELECT type AS `종류`, CASE type WHEN 'GOOD' THEN '80~100' WHEN 'NORMAL' THEN '40~70' WHEN 'BAD' THEN '0~30' END AS `시나리오 점수`,
       MIN(score) AS `가장 낮은 점수`, MAX(score) AS `가장 높은 점수`, COUNT(*) AS `리뷰 수`
FROM review
GROUP BY type
ORDER BY MAX(score) DESC"""

PRIVATE = ratio("FROM review", [("비공개", "15%", "is_private = 1"), ("공개", "85%", "is_private = 0")], first_column="공개 여부")

CONTENT = ratio("FROM review", [
    ("내용 있음", "60%", "content <> ''"), ("내용 없음", "40%", "content IS NULL OR content = ''")], first_column="내용")

CONTENT_LENGTH = ratio("FROM (SELECT CHAR_LENGTH(content) AS n FROM review WHERE content <> '') x", [
    ("10자 미만", "없어야 함", "n < 10"), ("10~50자", "60%", "n BETWEEN 10 AND 50"), ("51~200자", "30%", "n BETWEEN 51 AND 200"),
    ("201~500자", "10%", "n BETWEEN 201 AND 500"), ("500자 초과", "없어야 함", "n > 500")], first_column="내용 길이")


# ═════════════════════════════ T5-06 ~ T5-09 태그 ═════════════════════════════

TAGS_PER_REVIEW = ratio("""\
FROM (SELECT COALESCE(t.n, 0) AS n
          FROM review v
          LEFT JOIN (SELECT review_id, COUNT(*) AS n FROM review_tag_relation GROUP BY review_id) t ON t.review_id = v.review_id) x""", [
    (f"{n}개", f"{percent}%", f"n = {n}") for n, percent in enumerate((15, 20, 25, 20, 12, 8))] + [
    ("6개 이상", "없어야 함", "n >= 6")], first_column="태그 수")

TAG_DUPLICATE = checks("FROM review_tag_relation", [
    ("한 리뷰에 같은 태그가 다시 붙은 행", "0건", "COUNT(*) - COUNT(DISTINCT review_id, review_tag_id)")])

TOP_TAGS = """\
SELECT c.display_text AS `카테고리`, '약 50%' AS `시나리오`,
       ROUND(100.0 * SUM(CASE WHEN x.no <= 3 THEN x.n ELSE 0 END) / SUM(x.n), 2) AS `상위 3개 태그 %`, CAST(SUM(x.n) AS SIGNED) AS `태그 사용 수`
FROM (SELECT g.review_category_id, COUNT(r.review_tag_relation_id) AS n,
             ROW_NUMBER() OVER (PARTITION BY g.review_category_id ORDER BY COUNT(r.review_tag_relation_id) DESC) AS no
      FROM review_tag g
      LEFT JOIN review_tag_relation r ON r.review_tag_id = g.review_tag_id
      GROUP BY g.review_tag_id, g.review_category_id) x
JOIN review_category c ON c.review_category_id = x.review_category_id
GROUP BY c.review_category_id, c.display_text
ORDER BY c.review_category_id"""

# (받은 회원, 태그)마다 실제 태그 수에서 review_tag_count 값을 뺀 값이 0이어야 한다
TAG_COUNT = checks("""\
FROM (SELECT SUM(diff) AS diff, SUM(counted) AS counted
          FROM (SELECT v.to_member_id AS member_id, r.review_tag_id, 1 AS diff, 0 AS counted
                FROM review_tag_relation r
                JOIN review v ON v.review_id = r.review_id
                UNION ALL
                SELECT member_id, review_tag_id, -CAST(count AS SIGNED), 1 FROM review_tag_count) d
          GROUP BY member_id, review_tag_id) x""", [
    ("비교한 (회원, 태그)", "-", "COUNT(*)"),
    ("태그 수가 집계와 다른 (회원, 태그)", "0건", violations("diff <> 0")),
    ("review_tag_count에 여러 번 나오는 (회원, 태그)", "0건", violations("counted > 1")),
])


# ═════════════════════════════ T5-10, T5-11 알림 로그와 마스터 ═════════════════════════════

# 대상: 완료 24시간 뒤가 NOW를 넘지 않고, 그때까지 리뷰가 없던 운동
REMINDER = checks(f"""\
FROM (SELECT h.completed_at,
                 h.completed_at + INTERVAL 24 HOUR <= {NOW}
                 AND COALESCE(v.posted_at > h.completed_at + INTERVAL 24 HOUR, TRUE) AS target,
                 COALESCE(l.n, 0) AS n, l.first_at, l.last_at
          FROM workout_history h
          LEFT JOIN (SELECT workout_history_id, MIN(posted_at) AS posted_at FROM review GROUP BY workout_history_id) v
                 ON v.workout_history_id = h.workout_history_id
          LEFT JOIN (SELECT workout_history_id, COUNT(*) AS n, MIN(sent_at) AS first_at, MAX(sent_at) AS last_at
                     FROM review_reminder_log
                     GROUP BY workout_history_id) l ON l.workout_history_id = h.workout_history_id) x""", [
    ("알림 대상 운동", "-", violations("target")),
    ("대상인데 알림이 정확히 1건이 아님", "0건", violations("target AND n <> 1")),
    ("대상이 아닌데 알림이 있음", "0건", violations("NOT target AND n > 0")),
    ("보낸 시각이 완료 24시간 뒤가 아님", "0건",
     violations("n > 0 AND (first_at <> completed_at + INTERVAL 24 HOUR OR last_at <> completed_at + INTERVAL 24 HOUR)")),
    ("type이 REVIEW_24H가 아닌 알림", "0건", "(SELECT COUNT(*) FROM review_reminder_log WHERE type <> 'REVIEW_24H')"),
])

CATEGORIES = """\
SELECT '카테고리 수' AS `확인 항목`, '5~6개' AS `시나리오`, COUNT(*) AS `실제` FROM review_category
UNION ALL SELECT '카테고리 seq', '100, 200, 300 …', GROUP_CONCAT(seq ORDER BY seq SEPARATOR ', ') FROM review_category"""

TAGS_PER_CATEGORY = """\
SELECT c.display_text AS `카테고리`, '4~6개' AS `시나리오`, COUNT(g.review_tag_id) AS `태그 수`,
       GROUP_CONCAT(g.seq ORDER BY g.seq SEPARATOR ', ') AS `태그 seq (100, 200, 300 …)`
FROM review_category c
LEFT JOIN review_tag g ON g.review_category_id = c.review_category_id
GROUP BY c.review_category_id, c.display_text
ORDER BY c.review_category_id"""


# ═════════════════════════════ 테스트 ID → 결과표 ═════════════════════════════

QUERIES = {
    "T5-01": [("운동 하나의 리뷰 수", [ONE_REVIEW])],
    "T5-02": [("리뷰 작성률 (완료한 지 14일 지난 운동)", [REVIEW_RATE])],
    "T5-03": [("리뷰 작성자", [WRITER])],
    "T5-04": [("리뷰 종류", [REVIEW_TYPE]), ("종류별 점수", [SCORE])],
    "T5-05": [("공개 여부", [PRIVATE]), ("내용 유무", [CONTENT]), ("내용 길이", [CONTENT_LENGTH])],
    "T5-06": [("리뷰 하나의 태그 수", [TAGS_PER_REVIEW]), ("태그 중복", [TAG_DUPLICATE])],
    "T5-08": [("카테고리별 상위 3개 태그의 비중", [TOP_TAGS])],
    "T5-09": [("받은 태그 집계", [TAG_COUNT])],
    "T5-10": [("리뷰 요청 알림", [REMINDER])],
    "T5-11": [("카테고리", [CATEGORIES]), ("카테고리별 태그", [TAGS_PER_CATEGORY])],
}


if __name__ == "__main__":
    report.run(__file__, QUERIES)
