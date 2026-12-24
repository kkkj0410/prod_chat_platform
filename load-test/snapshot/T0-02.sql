-- 참고: CSV가 있는 테이블만 확인

-- ## deleted_at에 값이 있는 행
SELECT 'address' AS `테이블`, '0건' AS `시나리오`, COUNT(deleted_at) AS `실제`, COUNT(*) AS `전체 행` FROM address
UNION ALL SELECT 'member_image', '0건', COUNT(deleted_at), COUNT(*) FROM member_image
UNION ALL SELECT 'chat_room', '0건', COUNT(deleted_at), COUNT(*) FROM chat_room
UNION ALL SELECT 'chat_participant', '0건', COUNT(deleted_at), COUNT(*) FROM chat_participant;
