-- ## 같은 읍면동 회원이 퍼진 너비 (8개 방향으로 잰 최대 너비, 실제 최대 거리는 이보다 최대 2% 클 수 있음)
WITH dong AS (
    SELECT si_gun_gu, eup_myeon_dong, AVG(lat) AS lat0, AVG(lng) AS lng0, COUNT(*) AS members
    FROM address
    GROUP BY si_gun_gu, eup_myeon_dong
), point_m AS (
    SELECT d.si_gun_gu, d.eup_myeon_dong, d.members,
           RADIANS(a.lng - d.lng0) * COS(RADIANS(d.lat0)) * 6371000 AS x,
           RADIANS(a.lat - d.lat0) * 6371000 AS y
    FROM address a
    JOIN dong d ON d.si_gun_gu = a.si_gun_gu AND d.eup_myeon_dong = a.eup_myeon_dong
), width AS (
    SELECT si_gun_gu, eup_myeon_dong, members,
           GREATEST(MAX(x * COS(RADIANS(0)) + y * SIN(RADIANS(0))) - MIN(x * COS(RADIANS(0)) + y * SIN(RADIANS(0))),
                    MAX(x * COS(RADIANS(22)) + y * SIN(RADIANS(22))) - MIN(x * COS(RADIANS(22)) + y * SIN(RADIANS(22))),
                    MAX(x * COS(RADIANS(44)) + y * SIN(RADIANS(44))) - MIN(x * COS(RADIANS(44)) + y * SIN(RADIANS(44))),
                    MAX(x * COS(RADIANS(66)) + y * SIN(RADIANS(66))) - MIN(x * COS(RADIANS(66)) + y * SIN(RADIANS(66))),
                    MAX(x * COS(RADIANS(88)) + y * SIN(RADIANS(88))) - MIN(x * COS(RADIANS(88)) + y * SIN(RADIANS(88))),
                    MAX(x * COS(RADIANS(110)) + y * SIN(RADIANS(110))) - MIN(x * COS(RADIANS(110)) + y * SIN(RADIANS(110))),
                    MAX(x * COS(RADIANS(132)) + y * SIN(RADIANS(132))) - MIN(x * COS(RADIANS(132)) + y * SIN(RADIANS(132))),
                    MAX(x * COS(RADIANS(154)) + y * SIN(RADIANS(154))) - MIN(x * COS(RADIANS(154)) + y * SIN(RADIANS(154)))) AS meters
    FROM point_m
    GROUP BY si_gun_gu, eup_myeon_dong, members
)
SELECT COUNT(*) AS `읍면동 수`, '100m 이내' AS `시나리오`, ROUND(MAX(meters), 1) AS `가장 넓은 곳(m)`, SUM(meters > 100) AS `100m 넘는 읍면동 (0이어야 함)`
FROM width;

-- ## 가장 넓은 읍면동 5곳
WITH dong AS (
    SELECT si_gun_gu, eup_myeon_dong, AVG(lat) AS lat0, AVG(lng) AS lng0, COUNT(*) AS members
    FROM address
    GROUP BY si_gun_gu, eup_myeon_dong
), point_m AS (
    SELECT d.si_gun_gu, d.eup_myeon_dong, d.members,
           RADIANS(a.lng - d.lng0) * COS(RADIANS(d.lat0)) * 6371000 AS x,
           RADIANS(a.lat - d.lat0) * 6371000 AS y
    FROM address a
    JOIN dong d ON d.si_gun_gu = a.si_gun_gu AND d.eup_myeon_dong = a.eup_myeon_dong
), width AS (
    SELECT si_gun_gu, eup_myeon_dong, members,
           GREATEST(MAX(x * COS(RADIANS(0)) + y * SIN(RADIANS(0))) - MIN(x * COS(RADIANS(0)) + y * SIN(RADIANS(0))),
                    MAX(x * COS(RADIANS(22)) + y * SIN(RADIANS(22))) - MIN(x * COS(RADIANS(22)) + y * SIN(RADIANS(22))),
                    MAX(x * COS(RADIANS(44)) + y * SIN(RADIANS(44))) - MIN(x * COS(RADIANS(44)) + y * SIN(RADIANS(44))),
                    MAX(x * COS(RADIANS(66)) + y * SIN(RADIANS(66))) - MIN(x * COS(RADIANS(66)) + y * SIN(RADIANS(66))),
                    MAX(x * COS(RADIANS(88)) + y * SIN(RADIANS(88))) - MIN(x * COS(RADIANS(88)) + y * SIN(RADIANS(88))),
                    MAX(x * COS(RADIANS(110)) + y * SIN(RADIANS(110))) - MIN(x * COS(RADIANS(110)) + y * SIN(RADIANS(110))),
                    MAX(x * COS(RADIANS(132)) + y * SIN(RADIANS(132))) - MIN(x * COS(RADIANS(132)) + y * SIN(RADIANS(132))),
                    MAX(x * COS(RADIANS(154)) + y * SIN(RADIANS(154))) - MIN(x * COS(RADIANS(154)) + y * SIN(RADIANS(154)))) AS meters
    FROM point_m
    GROUP BY si_gun_gu, eup_myeon_dong, members
)
SELECT si_gun_gu AS `구`, eup_myeon_dong AS `읍면동`, members AS `회원 수`, ROUND(meters, 1) AS `너비(m)`
FROM width
ORDER BY meters DESC
LIMIT 5;
