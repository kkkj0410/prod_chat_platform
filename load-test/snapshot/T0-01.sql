-- 참고: CSV가 있는 7개 테이블만 확인

-- ## member
WITH counted AS (
    SELECT MIN(created_at) AS min1, MAX(created_at) AS max1, COALESCE(SUM(created_at < '2026-08-18 12:00:00' OR created_at > '2026-11-16 12:00:00'), 0) AS bad1,
           MIN(updated_at) AS min2, MAX(updated_at) AS max2, COALESCE(SUM(updated_at < '2026-08-18 12:00:00' OR updated_at > '2026-11-16 12:00:00'), 0) AS bad2,
           MIN(deleted_at) AS min3, MAX(deleted_at) AS max3, COALESCE(SUM(deleted_at < '2026-08-18 12:00:00' OR deleted_at > '2026-11-16 12:00:00'), 0) AS bad3,
           MIN(signup_at) AS min4, MAX(signup_at) AS max4, COALESCE(SUM(signup_at < '2026-08-18 12:00:00' OR signup_at > '2026-11-16 12:00:00'), 0) AS bad4
    FROM member
)
SELECT 'created_at' AS `컬럼`, '08-18 12:00 ~ 11-16 12:00' AS `시나리오 (90일)`, min1 AS `가장 이른 시각`, max1 AS `가장 늦은 시각`, bad1 AS `벗어난 건수 (0이어야 함)` FROM counted
UNION ALL SELECT 'updated_at', '08-18 12:00 ~ 11-16 12:00', min2, max2, bad2 FROM counted
UNION ALL SELECT 'deleted_at', '08-18 12:00 ~ 11-16 12:00', min3, max3, bad3 FROM counted
UNION ALL SELECT 'signup_at', '08-18 12:00 ~ 11-16 12:00', min4, max4, bad4 FROM counted;

-- ## address
WITH counted AS (
    SELECT MIN(created_at) AS min1, MAX(created_at) AS max1, COALESCE(SUM(created_at < '2026-08-18 12:00:00' OR created_at > '2026-11-16 12:00:00'), 0) AS bad1,
           MIN(updated_at) AS min2, MAX(updated_at) AS max2, COALESCE(SUM(updated_at < '2026-08-18 12:00:00' OR updated_at > '2026-11-16 12:00:00'), 0) AS bad2
    FROM address
)
SELECT 'created_at' AS `컬럼`, '08-18 12:00 ~ 11-16 12:00' AS `시나리오 (90일)`, min1 AS `가장 이른 시각`, max1 AS `가장 늦은 시각`, bad1 AS `벗어난 건수 (0이어야 함)` FROM counted
UNION ALL SELECT 'updated_at', '08-18 12:00 ~ 11-16 12:00', min2, max2, bad2 FROM counted;

-- ## member_image
WITH counted AS (
    SELECT MIN(created_at) AS min1, MAX(created_at) AS max1, COALESCE(SUM(created_at < '2026-08-18 12:00:00' OR created_at > '2026-11-16 12:00:00'), 0) AS bad1,
           MIN(updated_at) AS min2, MAX(updated_at) AS max2, COALESCE(SUM(updated_at < '2026-08-18 12:00:00' OR updated_at > '2026-11-16 12:00:00'), 0) AS bad2
    FROM member_image
)
SELECT 'created_at' AS `컬럼`, '08-18 12:00 ~ 11-16 12:00' AS `시나리오 (90일)`, min1 AS `가장 이른 시각`, max1 AS `가장 늦은 시각`, bad1 AS `벗어난 건수 (0이어야 함)` FROM counted
UNION ALL SELECT 'updated_at', '08-18 12:00 ~ 11-16 12:00', min2, max2, bad2 FROM counted;

-- ## image
WITH counted AS (
    SELECT MIN(created_at) AS min1, MAX(created_at) AS max1, COALESCE(SUM(created_at < '2026-08-18 12:00:00' OR created_at > '2026-11-16 12:00:00'), 0) AS bad1,
           MIN(updated_at) AS min2, MAX(updated_at) AS max2, COALESCE(SUM(updated_at < '2026-08-18 12:00:00' OR updated_at > '2026-11-16 12:00:00'), 0) AS bad2,
           MIN(deleted_at) AS min3, MAX(deleted_at) AS max3, COALESCE(SUM(deleted_at < '2026-08-18 12:00:00' OR deleted_at > '2026-11-16 12:00:00'), 0) AS bad3
    FROM image
)
SELECT 'created_at' AS `컬럼`, '08-18 12:00 ~ 11-16 12:00' AS `시나리오 (90일)`, min1 AS `가장 이른 시각`, max1 AS `가장 늦은 시각`, bad1 AS `벗어난 건수 (0이어야 함)` FROM counted
UNION ALL SELECT 'updated_at', '08-18 12:00 ~ 11-16 12:00', min2, max2, bad2 FROM counted
UNION ALL SELECT 'deleted_at', '08-18 12:00 ~ 11-16 12:00', min3, max3, bad3 FROM counted;

-- ## workout_partner_request
WITH counted AS (
    SELECT MIN(created_at) AS min1, MAX(created_at) AS max1, COALESCE(SUM(created_at < '2026-08-18 12:00:00' OR created_at > '2026-11-16 12:00:00'), 0) AS bad1,
           MIN(updated_at) AS min2, MAX(updated_at) AS max2, COALESCE(SUM(updated_at < '2026-08-18 12:00:00' OR updated_at > '2026-11-16 12:00:00'), 0) AS bad2,
           MIN(requested_at) AS min3, MAX(requested_at) AS max3, COALESCE(SUM(requested_at < '2026-08-18 12:00:00' OR requested_at > '2026-11-16 12:00:00'), 0) AS bad3,
           MIN(responded_at) AS min4, MAX(responded_at) AS max4, COALESCE(SUM(responded_at < '2026-08-18 12:00:00' OR responded_at > '2026-11-16 12:00:00'), 0) AS bad4
    FROM workout_partner_request
)
SELECT 'created_at' AS `컬럼`, '08-18 12:00 ~ 11-16 12:00' AS `시나리오 (90일)`, min1 AS `가장 이른 시각`, max1 AS `가장 늦은 시각`, bad1 AS `벗어난 건수 (0이어야 함)` FROM counted
UNION ALL SELECT 'updated_at', '08-18 12:00 ~ 11-16 12:00', min2, max2, bad2 FROM counted
UNION ALL SELECT 'requested_at', '08-18 12:00 ~ 11-16 12:00', min3, max3, bad3 FROM counted
UNION ALL SELECT 'responded_at', '08-18 12:00 ~ 11-16 12:00', min4, max4, bad4 FROM counted;

-- ## chat_room
WITH counted AS (
    SELECT MIN(created_at) AS min1, MAX(created_at) AS max1, COALESCE(SUM(created_at < '2026-08-18 12:00:00' OR created_at > '2026-11-16 12:00:00'), 0) AS bad1,
           MIN(updated_at) AS min2, MAX(updated_at) AS max2, COALESCE(SUM(updated_at < '2026-08-18 12:00:00' OR updated_at > '2026-11-16 12:00:00'), 0) AS bad2
    FROM chat_room
)
SELECT 'created_at' AS `컬럼`, '08-18 12:00 ~ 11-16 12:00' AS `시나리오 (90일)`, min1 AS `가장 이른 시각`, max1 AS `가장 늦은 시각`, bad1 AS `벗어난 건수 (0이어야 함)` FROM counted
UNION ALL SELECT 'updated_at', '08-18 12:00 ~ 11-16 12:00', min2, max2, bad2 FROM counted;

-- ## chat_participant
WITH counted AS (
    SELECT MIN(created_at) AS min1, MAX(created_at) AS max1, COALESCE(SUM(created_at < '2026-08-18 12:00:00' OR created_at > '2026-11-16 12:00:00'), 0) AS bad1,
           MIN(updated_at) AS min2, MAX(updated_at) AS max2, COALESCE(SUM(updated_at < '2026-08-18 12:00:00' OR updated_at > '2026-11-16 12:00:00'), 0) AS bad2
    FROM chat_participant
)
SELECT 'created_at' AS `컬럼`, '08-18 12:00 ~ 11-16 12:00' AS `시나리오 (90일)`, min1 AS `가장 이른 시각`, max1 AS `가장 늦은 시각`, bad1 AS `벗어난 건수 (0이어야 함)` FROM counted
UNION ALL SELECT 'updated_at', '08-18 12:00 ~ 11-16 12:00', min2, max2, bad2 FROM counted;
