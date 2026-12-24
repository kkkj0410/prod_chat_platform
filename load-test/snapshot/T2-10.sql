-- 참고: workout_partner CSV가 없어 수락한 요청(ACCEPT) 수로 대신 셈

-- ## 회원 한 명의 파트너 수
WITH per_member AS (
    SELECT member_id, COUNT(*) AS n
    FROM (SELECT from_member_id AS member_id FROM workout_partner_request WHERE status = 'ACCEPT'
          UNION ALL SELECT to_member_id FROM workout_partner_request WHERE status = 'ACCEPT') x
    GROUP BY member_id
)
SELECT '가장 많은 파트너 수' AS `확인 항목`, '50명 이하' AS `시나리오`, MAX(n) AS `실제` FROM per_member
UNION ALL SELECT '50명을 넘긴 회원', '0명', COUNT(*) FROM per_member WHERE n > 50;
