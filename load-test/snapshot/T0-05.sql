-- ## 요청한 지 며칠 됐나
WITH actual AS (
    SELECT CASE WHEN TIMESTAMPDIFF(SECOND, requested_at, '2026-11-16 12:00:00') / 86400 < 0 THEN '기준 시각 이후'
                WHEN TIMESTAMPDIFF(SECOND, requested_at, '2026-11-16 12:00:00') / 86400 <= 7 THEN '최근 7일'
                WHEN TIMESTAMPDIFF(SECOND, requested_at, '2026-11-16 12:00:00') / 86400 <= 30 THEN '8~30일'
                WHEN TIMESTAMPDIFF(SECOND, requested_at, '2026-11-16 12:00:00') / 86400 <= 90 THEN '31~90일'
                ELSE '90일 초과' END AS label, COUNT(*) AS cnt
    FROM workout_partner_request
    GROUP BY label
)
SELECT e.label AS `구간`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '기준 시각 이후', '없어야 함'),
             ROW(2, '최근 7일', '33%'),
             ROW(3, '8~30일', '37%'),
             ROW(4, '31~90일', '30%'),
             ROW(5, '90일 초과', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
