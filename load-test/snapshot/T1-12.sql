-- ## 회원 역할
WITH actual AS (
    SELECT CASE WHEN role IN ('USER', 'ADMIN') THEN role ELSE '그 외' END AS label, COUNT(*) AS cnt
    FROM member
    GROUP BY label
)
SELECT e.label AS `값`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, 'USER', '100%'),
             ROW(2, 'ADMIN', '없어야 함'),
             ROW(3, '그 외', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
