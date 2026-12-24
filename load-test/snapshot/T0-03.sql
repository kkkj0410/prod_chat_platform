-- 참고: 채팅방 이후 단계(메시지·운동 요청·완료·리뷰)는 CSV가 없어 확인하지 못함

-- ## 가입 ≤ 파트너 요청
WITH counted AS (
    SELECT COUNT(*) AS c1,
           COALESCE(SUM(r.requested_at < f.signup_at), 0) AS c2,
           COALESCE(SUM(r.requested_at < t.signup_at), 0) AS c3,
           COALESCE(SUM(f.signup_at IS NULL OR t.signup_at IS NULL), 0) AS c4
    FROM workout_partner_request r
    LEFT JOIN member f ON f.member_id = r.from_member_id
    LEFT JOIN member t ON t.member_id = r.to_member_id
)
SELECT '비교한 요청' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '보낸 회원의 가입보다 먼저 요청', '0건', c2 FROM counted
UNION ALL SELECT '받은 회원의 가입보다 먼저 요청', '0건', c3 FROM counted
UNION ALL SELECT '가입 시각이 없는 회원의 요청', '0건', c4 FROM counted;

-- ## 파트너 요청 ≤ 응답
WITH counted AS (
    SELECT COUNT(responded_at) AS c1,
           COALESCE(SUM(responded_at < requested_at), 0) AS c2
    FROM workout_partner_request
)
SELECT '비교한 요청 (응답 있음)' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '요청보다 먼저 응답', '0건', c2 FROM counted;

-- ## 수락 ≤ 채팅방 생성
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
    SELECT COALESCE(SUM(room_at IS NOT NULL AND accept_at IS NOT NULL), 0) AS c1,
           COALESCE(SUM(room_at < accept_at), 0) AS c2
    FROM pair
)
SELECT '비교한 회원 쌍 (방과 수락이 모두 있음)' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '수락보다 먼저 만든 방', '0건', c2 FROM counted;
