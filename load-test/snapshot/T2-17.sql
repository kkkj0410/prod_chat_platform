-- 참고: 표본: 요청은 100건 중 1건(약 31만 쌍), 무작위 쌍은 활성 회원 10명 중 1명(약 31만 쌍)

-- ## 속성이 같은 쌍의 비중 (시나리오: 모두 무작위보다 높음)
WITH request_pair AS (
    SELECT from_member_id AS a, to_member_id AS b
    FROM workout_partner_request
    WHERE workout_partner_request_id % 100 = 0
), sample_member AS (
    SELECT member_id
    FROM member
    WHERE signup_at IS NOT NULL AND deleted_at IS NULL AND member_id % 10 = 0
), random_pair AS (
    SELECT x.member_id AS a, y.member_id AS b
    FROM (SELECT member_id, ROW_NUMBER() OVER (ORDER BY MD5(CONCAT('a', member_id))) AS no FROM sample_member) x
    JOIN (SELECT member_id, ROW_NUMBER() OVER (ORDER BY MD5(CONCAT('b', member_id))) AS no FROM sample_member) y ON y.no = x.no
    WHERE x.member_id <> y.member_id
), pair AS (
    SELECT '요청' AS kind, a, b FROM request_pair
    UNION ALL SELECT '무작위', a, b FROM random_pair
), compared AS (
    SELECT p.kind,
           ABS(CAST(CASE WHEN TIMESTAMPDIFF(YEAR, x.birthday, '2026-11-16') < 20 THEN 1 WHEN TIMESTAMPDIFF(YEAR, x.birthday, '2026-11-16') >= 50 THEN 5 ELSE TIMESTAMPDIFF(YEAR, x.birthday, '2026-11-16') DIV 10 END AS SIGNED)
             - CAST(CASE WHEN TIMESTAMPDIFF(YEAR, y.birthday, '2026-11-16') < 20 THEN 1 WHEN TIMESTAMPDIFF(YEAR, y.birthday, '2026-11-16') >= 50 THEN 5 ELSE TIMESTAMPDIFF(YEAR, y.birthday, '2026-11-16') DIV 10 END AS SIGNED)) AS age_gap,
           x.workout_goal = y.workout_goal AS same_goal,
           x.workout_style = y.workout_style AS same_style,
           x.workout_experience = y.workout_experience AS same_experience
    FROM pair p
    JOIN member x ON x.member_id = p.a
    JOIN member y ON y.member_id = p.b
)
SELECT kind AS `쌍`, ROUND(100 * AVG(age_gap = 0), 2) AS `같은 나이대 %`, ROUND(100 * AVG(age_gap = 1), 2) AS `인접 나이대 %`,
       ROUND(100 * AVG(same_goal), 2) AS `같은 목적 %`, ROUND(100 * AVG(same_style), 2) AS `같은 스타일 %`,
       ROUND(100 * AVG(same_experience), 2) AS `같은 경력 %`
FROM compared
GROUP BY kind;
