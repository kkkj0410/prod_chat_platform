-- ## 가입 완료 회원 한 명의 WORKOUT 사진 수
WITH actual AS (
    SELECT label AS label, COUNT(*) AS cnt
    FROM (SELECT CASE WHEN c.n IS NULL THEN '0장' WHEN c.n <= 3 THEN CONCAT(c.n, '장') ELSE '4장 이상' END AS label
          FROM member m
          LEFT JOIN (SELECT member_id, COUNT(*) AS n FROM member_image WHERE type = 'WORKOUT' GROUP BY member_id) c ON c.member_id = m.member_id
          WHERE m.signup_at IS NOT NULL OR m.deleted_at IS NOT NULL) x
    GROUP BY label
)
SELECT e.label AS `사진 수`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '0장', '45%'),
             ROW(2, '1장', '25%'),
             ROW(3, '2장', '15%'),
             ROW(4, '3장', '15%'),
             ROW(5, '4장 이상', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;

-- ## 회원별 seq 조합 (시나리오: 100부터 100씩 증가)
SELECT seqs AS `seq 조합`, COUNT(*) AS `회원 수`
FROM (SELECT GROUP_CONCAT(COALESCE(seq, 'NULL') ORDER BY seq) AS seqs
      FROM member_image
      WHERE type = 'WORKOUT'
      GROUP BY member_id) x
GROUP BY seqs
ORDER BY COUNT(*) DESC
LIMIT 20;
