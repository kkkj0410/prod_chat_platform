-- 시나리오: responded_at은 requested 후 1시간 이내 30% / 1~24시간 40% / 1~7일 30%. EXPIRE는 NULL
-- 조회만 한다. DB 도구(DataGrip 등)에 그대로 붙여 넣어도 실행된다.

-- ## 1. 응답까지 걸린 시간 (응답이 있는 요청만)
WITH answered AS (
    SELECT TIMESTAMPDIFF(SECOND, requested_at, responded_at) AS delay_sec
    FROM workout_partner_request
    WHERE responded_at IS NOT NULL
), counted AS (
    SELECT CASE
               WHEN delay_sec < 0           THEN 1
               WHEN delay_sec <= 3600       THEN 2
               WHEN delay_sec <= 24 * 3600  THEN 3
               WHEN delay_sec <= 168 * 3600 THEN 4
               ELSE 5
           END            AS no,
           COUNT(*)       AS cnt,
           MIN(delay_sec) AS min_sec,
           MAX(delay_sec) AS max_sec
    FROM answered
    GROUP BY no
), expected AS (
    SELECT 1 AS no, '요청보다 먼저 응답' AS label, '없어야 함' AS target
    UNION ALL SELECT 2, '1시간 이내', '30%'
    UNION ALL SELECT 3, '1~24시간',   '40%'
    UNION ALL SELECT 4, '1~7일',      '30%'
    UNION ALL SELECT 5, '7일 초과',   '없어야 함'
)
SELECT e.label                                                               AS `구간`,
       e.target                                                              AS `시나리오`,
       ROUND(100.0 * COALESCE(c.cnt, 0) / (SELECT SUM(cnt) FROM counted), 2) AS `실제 %`,
       COALESCE(c.cnt, 0)                                                    AS `건수`,
       ROUND(c.min_sec / 3600.0, 2)                                          AS `가장 짧은 시간(h)`,
       ROUND(c.max_sec / 3600.0, 2)                                          AS `가장 긴 시간(h)`
FROM expected e
LEFT JOIN counted c ON c.no = e.no
ORDER BY e.no;

-- ## 2. 상태별로 응답 시각이 있는지 (EXPIRE는 "응답 있음"이 0이어야 함)
SELECT status                            AS `status`,
       COUNT(*)                          AS `전체`,
       COUNT(responded_at)               AS `응답 있음`,
       COUNT(*) - COUNT(responded_at)    AS `응답 없음(NULL)`
FROM workout_partner_request
GROUP BY status
ORDER BY status;

-- ## 3. 실제 행: 응답이 가장 늦은 5건
SELECT workout_partner_request_id, status, requested_at, responded_at,
       ROUND(TIMESTAMPDIFF(SECOND, requested_at, responded_at) / 3600.0, 2) AS `걸린 시간(h)`
FROM workout_partner_request
WHERE responded_at IS NOT NULL
ORDER BY TIMESTAMPDIFF(SECOND, requested_at, responded_at) DESC, workout_partner_request_id
LIMIT 5;

-- ## 4. 실제 행: 먼저 만들어진 10건
SELECT workout_partner_request_id, status, requested_at, responded_at,
       ROUND(TIMESTAMPDIFF(SECOND, requested_at, responded_at) / 3600.0, 2) AS `걸린 시간(h)`
FROM workout_partner_request
ORDER BY workout_partner_request_id
LIMIT 10;
