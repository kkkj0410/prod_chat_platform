-- 참고: 채팅 메시지와 운동 요청은 CSV가 없어 확인하지 못함

-- ## 활성 회원이 아닌 경우
SELECT 'workout_partner_request.from_member_id' AS `컬럼`, '0건' AS `시나리오`, COALESCE(SUM(m.member_id IS NULL OR m.signup_at IS NULL OR m.deleted_at IS NOT NULL), 0) AS `활성이 아닌 회원`, COUNT(*) AS `전체 행`
FROM workout_partner_request x
LEFT JOIN member m ON m.member_id = x.from_member_id
UNION ALL
SELECT 'workout_partner_request.to_member_id', '0건', COALESCE(SUM(m.member_id IS NULL OR m.signup_at IS NULL OR m.deleted_at IS NOT NULL), 0), COUNT(*)
FROM workout_partner_request x
LEFT JOIN member m ON m.member_id = x.to_member_id
UNION ALL
SELECT 'chat_participant.member_id', '0건', COALESCE(SUM(m.member_id IS NULL OR m.signup_at IS NULL OR m.deleted_at IS NOT NULL), 0), COUNT(*)
FROM chat_participant x
LEFT JOIN member m ON m.member_id = x.member_id;
