-- 참고: CSV가 있는 7개 테이블 사이의 참조만 확인

-- ## 참조하는 행이 없는 경우
SELECT 'address.member_id' AS `컬럼`, '0건' AS `시나리오`, COALESCE(SUM(m.member_id IS NULL), 0) AS `없는 id를 가리킴`, COUNT(*) AS `전체 행`
FROM address x
LEFT JOIN member m ON m.member_id = x.member_id
UNION ALL
SELECT 'member_image.member_id', '0건', COALESCE(SUM(m.member_id IS NULL), 0), COUNT(*)
FROM member_image x
LEFT JOIN member m ON m.member_id = x.member_id
UNION ALL
SELECT 'workout_partner_request.from_member_id', '0건', COALESCE(SUM(m.member_id IS NULL), 0), COUNT(*)
FROM workout_partner_request x
LEFT JOIN member m ON m.member_id = x.from_member_id
UNION ALL
SELECT 'workout_partner_request.to_member_id', '0건', COALESCE(SUM(m.member_id IS NULL), 0), COUNT(*)
FROM workout_partner_request x
LEFT JOIN member m ON m.member_id = x.to_member_id
UNION ALL
SELECT 'chat_participant.member_id', '0건', COALESCE(SUM(m.member_id IS NULL), 0), COUNT(*)
FROM chat_participant x
LEFT JOIN member m ON m.member_id = x.member_id
UNION ALL
SELECT 'member_image.image_id', '0건', COALESCE(SUM(i.image_id IS NULL), 0), COUNT(*)
FROM member_image x
LEFT JOIN image i ON i.image_id = x.image_id
UNION ALL
SELECT 'chat_participant.chat_room_id', '0건', COALESCE(SUM(r.chat_room_id IS NULL), 0), COUNT(*)
FROM chat_participant x
LEFT JOIN chat_room r ON r.chat_room_id = x.chat_room_id;
