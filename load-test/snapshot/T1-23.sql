-- ## 가입 완료 회원 한 명의 PROFILE 사진 수
WITH actual AS (
    SELECT label AS label, COUNT(*) AS cnt
    FROM (SELECT CASE WHEN c.n IS NULL THEN '0장' WHEN c.n = 1 THEN '1장' ELSE '2장 이상' END AS label
          FROM member m
          LEFT JOIN (SELECT member_id, COUNT(*) AS n FROM member_image WHERE type = 'PROFILE' GROUP BY member_id) c ON c.member_id = m.member_id
          WHERE m.signup_at IS NOT NULL OR m.deleted_at IS NOT NULL) x
    GROUP BY label
)
SELECT e.label AS `사진 수`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '0장', '15%'),
             ROW(2, '1장', '85%'),
             ROW(3, '2장 이상', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;

-- ## PROFILE 사진의 seq
WITH counted AS (
    SELECT COUNT(*) AS c1,
           COUNT(seq) AS c2
    FROM member_image
    WHERE type = 'PROFILE'
)
SELECT 'PROFILE 사진' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT 'seq에 값이 있음', '0건', c2 FROM counted;
