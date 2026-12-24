-- ## 가입 완료 회원 한 명의 주소 수
WITH actual AS (
    SELECT label AS label, COUNT(*) AS cnt
    FROM (SELECT CASE WHEN c.n IS NULL THEN '0건' WHEN c.n = 1 THEN '1건' ELSE '2건 이상' END AS label
          FROM member m
          LEFT JOIN (SELECT member_id, COUNT(*) AS n FROM address GROUP BY member_id) c ON c.member_id = m.member_id
          WHERE m.signup_at IS NOT NULL OR m.deleted_at IS NOT NULL) x
    GROUP BY label
)
SELECT e.label AS `주소 수`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '0건', '없어야 함'),
             ROW(2, '1건', '100%'),
             ROW(3, '2건 이상', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
