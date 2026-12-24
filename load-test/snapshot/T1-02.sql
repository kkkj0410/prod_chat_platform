-- ## 미완료 회원에 값이 들어 있는 컬럼
WITH counted AS (
    SELECT COUNT(*) AS c1,
           COUNT(gender) AS c2,
           COUNT(birthday) AS c3,
           COUNT(height) AS c4,
           COUNT(weight) AS c5,
           COUNT(workout_goal) AS c6,
           COUNT(workout_style) AS c7,
           COUNT(workout_experience) AS c8,
           COUNT(nickname) AS c9
    FROM member
    WHERE signup_at IS NULL AND deleted_at IS NULL
)
SELECT '미완료 회원' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT 'gender에 값이 있음', '0건', c2 FROM counted
UNION ALL SELECT 'birthday에 값이 있음', '0건', c3 FROM counted
UNION ALL SELECT 'height에 값이 있음', '0건', c4 FROM counted
UNION ALL SELECT 'weight에 값이 있음', '0건', c5 FROM counted
UNION ALL SELECT 'workout_goal에 값이 있음', '0건', c6 FROM counted
UNION ALL SELECT 'workout_style에 값이 있음', '0건', c7 FROM counted
UNION ALL SELECT 'workout_experience에 값이 있음', '0건', c8 FROM counted
UNION ALL SELECT 'nickname에 값이 있음', '0건', c9 FROM counted;
