-- 참고: workout_partner CSV가 없어 수락한 요청(ACCEPT)의 회원 쌍과 비교

-- ## 채팅방 한 개의 참여자 수
WITH actual AS (
    SELECT label AS label, COUNT(*) AS cnt
    FROM (SELECT CASE WHEN c.n = 2 THEN '2명' WHEN c.n IS NULL THEN '0명' ELSE '그 외' END AS label
          FROM chat_room r
          LEFT JOIN (SELECT chat_room_id, COUNT(DISTINCT member_id) AS n FROM chat_participant GROUP BY chat_room_id) c
                 ON c.chat_room_id = r.chat_room_id) x
    GROUP BY label
)
SELECT e.label AS `참여자 수`,
       e.target AS `시나리오`,
       ROUND(100.0 * COALESCE(a.cnt, 0) / (SELECT SUM(cnt) FROM actual), 2) AS `실제 %`,
       COALESCE(a.cnt, 0) AS `건수`
FROM (VALUES ROW(1, '2명', '100%'),
             ROW(2, '0명', '없어야 함'),
             ROW(3, '그 외', '없어야 함')) AS e (no, label, target)
LEFT JOIN actual a ON a.label = e.label
ORDER BY e.no;

-- ## 참여자 쌍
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
    SELECT COALESCE(SUM(rooms > 1), 0) AS c1,
           COALESCE(SUM(rooms > 0 AND accept_at IS NULL), 0) AS c2
    FROM pair
)
SELECT '방이 2개 이상인 회원 쌍' AS `확인 항목`, '0건' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '수락한 요청이 없는 방의 쌍', '0건', c2 FROM counted;
