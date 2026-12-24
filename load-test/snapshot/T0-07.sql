-- ## EXPIRE 요청의 응답 시각
WITH counted AS (
    SELECT COUNT(*) AS c1,
           COUNT(responded_at) AS c2
    FROM workout_partner_request
    WHERE status = 'EXPIRE'
)
SELECT 'EXPIRE 요청' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '응답 시각이 있는 EXPIRE', '0건', c2 FROM counted;
