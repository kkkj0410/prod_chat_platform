-- ## PENDING·EXPIRE의 요청 시각
WITH counted AS (
    SELECT COALESCE(SUM(status = 'PENDING' AND requested_at < '2026-11-16 12:00:00' - INTERVAL 7 DAY), 0) AS c1,
           COALESCE(SUM(status = 'EXPIRE' AND requested_at >= '2026-11-16 12:00:00' - INTERVAL 7 DAY), 0) AS c2,
           MIN(IF(status = 'PENDING', requested_at, NULL)) AS c3,
           MAX(IF(status = 'EXPIRE', requested_at, NULL)) AS c4
    FROM workout_partner_request
)
SELECT '7일이 지났는데 PENDING' AS `확인 항목`, '0건' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '7일 이내인데 EXPIRE', '0건', c2 FROM counted
UNION ALL SELECT '가장 오래된 PENDING', '11-09 12:00 이후', c3 FROM counted
UNION ALL SELECT '가장 최근 EXPIRE', '11-09 12:00 이전', c4 FROM counted;
