-- ## 회원 상태
WITH actual AS (
    SELECT CASE WHEN deleted_at IS NOT NULL THEN '탈퇴' WHEN signup_at IS NULL THEN '미완료' ELSE '활성' END AS label, COUNT(*) AS cnt
    FROM member
    GROUP BY label
)
SELECT e.label AS `상태`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '활성', '62.5%'),
             ROW(2, '미완료', '19.2%'),
             ROW(3, '탈퇴', '18.3%')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
