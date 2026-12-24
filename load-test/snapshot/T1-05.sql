-- ## 성별 (가입 완료 회원)
WITH actual AS (
    SELECT CASE WHEN gender IN ('MALE', 'FEMALE') THEN gender ELSE '그 외' END AS label, COUNT(*) AS cnt
    FROM member
    WHERE signup_at IS NOT NULL OR deleted_at IS NOT NULL
    GROUP BY label
)
SELECT e.label AS `값`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, 'MALE', '80%'),
             ROW(2, 'FEMALE', '20%'),
             ROW(3, '그 외', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
