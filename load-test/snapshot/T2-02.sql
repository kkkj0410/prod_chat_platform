-- ## 많이 받은 회원의 비중 (활성 회원 기준)
WITH per_member AS (
    SELECT to_member_id AS member_id, COUNT(*) AS n
    FROM workout_partner_request
    GROUP BY to_member_id
), ranked AS (
    SELECT n, ROW_NUMBER() OVER (ORDER BY n DESC) AS no
    FROM per_member
), active AS (
    SELECT COUNT(*) AS members
    FROM member
    WHERE signup_at IS NOT NULL AND deleted_at IS NULL
)
SELECT '상위 1% 회원이 받은 요청' AS `확인 항목`, '30~35%' AS `시나리오`, CONCAT(ROUND(100.0 * SUM(IF(no <= CEIL((SELECT members FROM active) * 0.01), n, 0)) / SUM(n), 2), '%') AS `실제` FROM ranked
UNION ALL SELECT '상위 10% 회원이 받은 요청', '약 60%', CONCAT(ROUND(100.0 * SUM(IF(no <= CEIL((SELECT members FROM active) * 0.10), n, 0)) / SUM(n), 2), '%') FROM ranked
UNION ALL SELECT '가장 많이 받은 회원의 요청 수', '-', MAX(n) FROM ranked;
