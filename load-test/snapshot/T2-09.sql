-- ## 요청 메시지
WITH actual AS (
    SELECT CASE WHEN content IN ('TOGETHER', 'LIGHT', 'BURN', 'ONE_MORE_SET', 'CHALLENGE', 'SEAT') THEN content ELSE '그 외' END AS label, COUNT(*) AS cnt
    FROM workout_partner_request
    GROUP BY label
)
SELECT e.label AS `값`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, 'TOGETHER', '25%'),
             ROW(2, 'LIGHT', '25%'),
             ROW(3, 'BURN', '15%'),
             ROW(4, 'ONE_MORE_SET', '15%'),
             ROW(5, 'CHALLENGE', '10%'),
             ROW(6, 'SEAT', '10%'),
             ROW(7, '그 외', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
