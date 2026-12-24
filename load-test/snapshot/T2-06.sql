-- ## 같은 (보낸, 받은) 쌍의 PENDING·ACCEPT 요청 수
WITH actual AS (
    SELECT IF(n = 1, '1건', '2건 이상') AS label, COUNT(*) AS cnt
    FROM (SELECT SQL_BIG_RESULT COUNT(*) AS n
          FROM workout_partner_request
          WHERE status IN ('PENDING', 'ACCEPT')
          GROUP BY from_member_id, to_member_id) x
    GROUP BY label
)
SELECT e.label AS `요청 수`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '1건', '100%'),
             ROW(2, '2건 이상', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
