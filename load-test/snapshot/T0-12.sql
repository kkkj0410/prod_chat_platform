-- 참고: 운동 요청 시각은 CSV가 없어 확인하지 못함

-- ## 회원 가입 시각
WITH actual AS (
    SELECT CASE WHEN DAYOFWEEK(signup_at) NOT IN (1, 7) AND HOUR(signup_at) >= 18 THEN '평일 18~24시'
                WHEN DAYOFWEEK(signup_at) NOT IN (1, 7) AND HOUR(signup_at) >= 9 THEN '평일 9~18시'
                WHEN DAYOFWEEK(signup_at) IN (1, 7) AND HOUR(signup_at) >= 12 THEN '주말 12~24시'
                ELSE '기타' END AS label, COUNT(*) AS cnt
    FROM member
    WHERE signup_at IS NOT NULL
    GROUP BY label
)
SELECT e.label AS `시간대`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '평일 18~24시', '40%'),
             ROW(2, '평일 9~18시', '20%'),
             ROW(3, '주말 12~24시', '25%'),
             ROW(4, '기타', '15%')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;

-- ## 파트너 요청 시각
WITH actual AS (
    SELECT CASE WHEN DAYOFWEEK(requested_at) NOT IN (1, 7) AND HOUR(requested_at) >= 18 THEN '평일 18~24시'
                WHEN DAYOFWEEK(requested_at) NOT IN (1, 7) AND HOUR(requested_at) >= 9 THEN '평일 9~18시'
                WHEN DAYOFWEEK(requested_at) IN (1, 7) AND HOUR(requested_at) >= 12 THEN '주말 12~24시'
                ELSE '기타' END AS label, COUNT(*) AS cnt
    FROM workout_partner_request
    GROUP BY label
)
SELECT e.label AS `시간대`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '평일 18~24시', '40%'),
             ROW(2, '평일 9~18시', '20%'),
             ROW(3, '주말 12~24시', '25%'),
             ROW(4, '기타', '15%')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;
