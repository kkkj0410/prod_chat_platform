-- ## 가입 플랫폼 (가입 완료 회원)
WITH actual AS (
    SELECT CASE WHEN provider IN ('KAKAO', 'GOOGLE', 'APPLE') THEN provider ELSE '그 외' END AS label, COUNT(*) AS cnt
    FROM member
    WHERE signup_at IS NOT NULL OR deleted_at IS NOT NULL
    GROUP BY label
)
SELECT e.label AS `값`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, 'KAKAO', '72.5%'),
             ROW(2, 'GOOGLE', '14.6%'),
             ROW(3, 'APPLE', '12.9%'),
             ROW(4, '그 외', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
