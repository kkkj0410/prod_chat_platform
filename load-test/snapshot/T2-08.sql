-- ## 서로에게 동시에 PENDING인 쌍
SELECT '양방향 PENDING 쌍' AS `확인 항목`, '0건' AS `시나리오`, COALESCE(SUM(both_ways), 0) AS `실제`, COUNT(*) AS `PENDING이 있는 쌍`
FROM (SELECT SQL_BIG_RESULT MIN(from_member_id) <> MAX(from_member_id) AS both_ways
      FROM workout_partner_request
      WHERE status = 'PENDING'
      GROUP BY LEAST(from_member_id, to_member_id), GREATEST(from_member_id, to_member_id)) x;
