-- ## 채팅방 생성 시각 = 수락 시각 (참여자 두 명의 쌍으로 대응)
WITH room_pair AS (
    SELECT chat_room_id, MIN(member_id) AS one, MAX(member_id) AS two
    FROM chat_participant
    GROUP BY chat_room_id
), merged AS (
    SELECT p.one, p.two, r.created_at AS room_at, NULL AS accept_at
    FROM chat_room r
    LEFT JOIN room_pair p ON p.chat_room_id = r.chat_room_id
    UNION ALL
    SELECT LEAST(from_member_id, to_member_id), GREATEST(from_member_id, to_member_id), NULL, responded_at
    FROM workout_partner_request
    WHERE status = 'ACCEPT'
), pair AS (
    SELECT SQL_BIG_RESULT one, two, COUNT(room_at) AS rooms, MAX(room_at) AS room_at, MAX(accept_at) AS accept_at
    FROM merged
    GROUP BY one, two
), counted AS (
    SELECT COUNT(*) AS c1,
           COALESCE(SUM(room_at <> accept_at), 0) AS c2,
           COALESCE(SUM(room_at IS NOT NULL AND accept_at IS NULL), 0) AS c3,
           COALESCE(SUM(room_at IS NULL AND accept_at IS NOT NULL), 0) AS c4
    FROM pair
)
SELECT '회원 쌍' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '두 시각이 다름', '0건', c2 FROM counted
UNION ALL SELECT '방은 있는데 수락한 요청이 없음', '0건', c3 FROM counted
UNION ALL SELECT '수락했는데 방이 없음', '0건', c4 FROM counted;
