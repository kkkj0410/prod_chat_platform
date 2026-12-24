-- ## 삭제된 image
WITH actual AS (
    SELECT IF(deleted_at IS NULL, '유지', '삭제') AS label, COUNT(*) AS cnt
    FROM image
    GROUP BY label
)
SELECT e.label AS `구간`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '삭제', '5%'),
             ROW(2, '유지', '95%')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
