-- ## 자기소개 (가입 완료 회원)
WITH actual AS (
    SELECT IF(intro IS NULL OR intro = '', '비움', '채움') AS label, COUNT(*) AS cnt
    FROM member
    WHERE signup_at IS NOT NULL OR deleted_at IS NOT NULL
    GROUP BY label
)
SELECT e.label AS `구간`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '채움', '50%'),
             ROW(2, '비움', '50%')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
