-- ## 나이대 (가입 완료 회원, 기준 시각의 만 나이)
WITH actual AS (
    SELECT CASE WHEN TIMESTAMPDIFF(YEAR, birthday, '2026-11-16') < 20 THEN '10대'
                WHEN TIMESTAMPDIFF(YEAR, birthday, '2026-11-16') < 30 THEN '20대'
                WHEN TIMESTAMPDIFF(YEAR, birthday, '2026-11-16') < 40 THEN '30대'
                WHEN TIMESTAMPDIFF(YEAR, birthday, '2026-11-16') < 50 THEN '40대'
                ELSE '50대+' END AS label, COUNT(*) AS cnt
    FROM member
    WHERE birthday IS NOT NULL AND (signup_at IS NOT NULL OR deleted_at IS NOT NULL)
    GROUP BY label
)
SELECT e.label AS `나이대`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '10대', '6.5%'),
             ROW(2, '20대', '50.4%'),
             ROW(3, '30대', '35.6%'),
             ROW(4, '40대', '6.7%'),
             ROW(5, '50대+', '0.8%')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
