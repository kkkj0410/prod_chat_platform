-- ## 시/도
WITH actual AS (
    SELECT CASE WHEN si_do IN ('서울') THEN si_do ELSE '그 외' END AS label, COUNT(*) AS cnt
    FROM address
    GROUP BY label
)
SELECT e.label AS `값`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '서울', '100%'),
             ROW(2, '그 외', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
