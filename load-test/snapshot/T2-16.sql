-- ## 활성 회원 한 명의 평균 채팅방 수
SELECT '평균 채팅방 수' AS `확인 항목`, '약 7개' AS `시나리오`,
       ROUND((SELECT COUNT(*) FROM chat_participant) / (SELECT COUNT(*) FROM member WHERE signup_at IS NOT NULL AND deleted_at IS NULL), 2) AS `실제`;
