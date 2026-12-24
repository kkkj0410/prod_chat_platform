-- 참고: 표본: 요청은 100건 중 1건(약 31만 쌍), 무작위 쌍은 활성 회원 10명 중 1명(약 31만 쌍)

-- ## 거리별 비중 (시나리오: 가까울수록 배수가 크고, 가중치는 8 : 4 : 2 : 1)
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
), measured AS (
    SELECT p.kind, ST_Distance_Sphere(POINT(x.lng, x.lat), POINT(y.lng, y.lat)) / 1000 AS km
    FROM pair p
    JOIN address x ON x.member_id = p.a
    JOIN address y ON y.member_id = p.b
), counted AS (
    SELECT CASE WHEN km <= 2 THEN 1 WHEN km <= 5 THEN 2 WHEN km <= 10 THEN 3 ELSE 4 END AS no,
           SUM(kind = '요청') / SUM(SUM(kind = '요청')) OVER () AS req,
           SUM(kind = '무작위') / SUM(SUM(kind = '무작위')) OVER () AS rnd
    FROM measured
    GROUP BY no
)
SELECT ELT(no, '2km 이내', '2~5km', '5~10km', '10km 초과') AS `거리`, ELT(no, '×8', '×4', '×2', '×1') AS `시나리오 가중치`,
       ROUND(100 * req, 2) AS `요청 %`, ROUND(100 * rnd, 2) AS `무작위 %`,
       ROUND(req / rnd, 2) AS `배수 (요청 ÷ 무작위)`, ROUND(req / rnd / MAX(IF(no = 4, req / rnd, 0)) OVER (), 2) AS `10km 초과를 1로 볼 때`
FROM counted
ORDER BY no;

-- ## 같은 성별 비중 (시나리오: 무작위보다 높음, 가중치 ×2)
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
)
SELECT p.kind AS `쌍`, ROUND(100 * AVG(x.gender = y.gender), 2) AS `같은 성별 %`, COUNT(*) AS `쌍 수`
FROM pair p
JOIN member x ON x.member_id = p.a
JOIN member y ON y.member_id = p.b
GROUP BY p.kind;
