-- 참고: 파트너 상한 50명을 넘긴 수락은 EXPIRE나 PENDING으로 바뀌므로 PENDING이 15%보다 높게 나오는 것은 이미 알고 넘어가기로 한 차이 (사용자 결정 2026-12-23)

-- ## 요청 상태
WITH actual AS (
    SELECT IF(status IN ('ACCEPT', 'EXPIRE'), 'ACCEPT + EXPIRE', status) AS label, COUNT(*) AS cnt
    FROM workout_partner_request
    GROUP BY label
)
SELECT e.label AS `상태`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, 'REJECT', '15%'),
             ROW(2, 'CANCEL', '5%'),
             ROW(3, 'PENDING', '15%'),
             ROW(4, 'ACCEPT + EXPIRE', '65%')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;

-- ## ACCEPT와 EXPIRE를 나눠 본 값 (참고)
SELECT status AS `상태`, ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS `실제 %`, COUNT(*) AS `건수`
FROM workout_partner_request
GROUP BY status
ORDER BY status;
