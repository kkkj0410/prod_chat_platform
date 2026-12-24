-- 참고: workout_partner CSV가 없어 수락한 요청(ACCEPT) 수와 비교

-- ## 채팅방 종류와 수
SELECT '채팅방 수' AS `확인 항목`, '수락한 요청 수와 같음' AS `시나리오`, COUNT(*) AS `실제` FROM chat_room
UNION ALL SELECT '수락한 요청 수', '채팅방 수와 같음', COUNT(*) FROM workout_partner_request WHERE status = 'ACCEPT'
UNION ALL SELECT 'PRIVATE이 아닌 방', '0건', COUNT(*) FROM chat_room WHERE type <> 'PRIVATE';
