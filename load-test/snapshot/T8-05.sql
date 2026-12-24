-- 참고: CSV가 있는 테이블만 확인

-- ## member
SELECT 'role' AS `컬럼`, role AS `값`,
       IF(role IS NULL OR role IN ('USER', 'ADMIN'), '예', '아니오') AS `DDL에 있는 값인가`, COUNT(*) AS `건수`
FROM member
GROUP BY role
UNION ALL
SELECT 'provider', provider,
       IF(provider IS NULL OR provider IN ('APPLE', 'KAKAO', 'GOOGLE'), '예', '아니오'), COUNT(*)
FROM member
GROUP BY provider
UNION ALL
SELECT 'gender', gender,
       IF(gender IS NULL OR gender IN ('MALE', 'FEMALE'), '예', '아니오'), COUNT(*)
FROM member
GROUP BY gender
UNION ALL
SELECT 'workout_goal', workout_goal,
       IF(workout_goal IS NULL OR workout_goal IN ('WEIGHT_LOSS', 'STRENGTH_GAIN', 'ENDURANCE', 'BODY_CORRECTION', 'STRESS_RELIEF', 'PERFORMANCE_GOAL', 'HEALTH_MAINTENANCE'), '예', '아니오'), COUNT(*)
FROM member
GROUP BY workout_goal
UNION ALL
SELECT 'workout_style', workout_style,
       IF(workout_style IS NULL OR workout_style IN ('CARDIO', 'STRENGTH', 'TENSION', 'BALANCE', 'PERFORMANCE', 'PARTNER'), '예', '아니오'), COUNT(*)
FROM member
GROUP BY workout_style
UNION ALL
SELECT 'workout_experience', workout_experience,
       IF(workout_experience IS NULL OR workout_experience IN ('JUST_STARTED', 'UNDER_ONE_YEAR', 'ONE_TO_THREE_YEARS', 'FOUR_TO_SIX_YEARS', 'OVER_SEVEN_YEARS'), '예', '아니오'), COUNT(*)
FROM member
GROUP BY workout_experience;

-- ## address
SELECT 'si_do' AS `컬럼`, si_do AS `값`,
       IF(si_do IS NULL OR si_do IN ('서울', '부산', '인천', '대구', '대전', '광주', '울산', '세종특별자치시', '경기', '충북', '충남', '전남', '전북특별자치도', '경북', '경남', '강원특별자치도', '제주특별자치도'), '예', '아니오') AS `DDL에 있는 값인가`, COUNT(*) AS `건수`
FROM address
GROUP BY si_do;

-- ## member_image
SELECT 'type' AS `컬럼`, type AS `값`,
       IF(type IS NULL OR type IN ('PROFILE', 'WORKOUT'), '예', '아니오') AS `DDL에 있는 값인가`, COUNT(*) AS `건수`
FROM member_image
GROUP BY type;

-- ## workout_partner_request
SELECT 'status' AS `컬럼`, status AS `값`,
       IF(status IS NULL OR status IN ('PENDING', 'REJECT', 'CANCEL', 'ACCEPT', 'EXPIRE'), '예', '아니오') AS `DDL에 있는 값인가`, COUNT(*) AS `건수`
FROM workout_partner_request
GROUP BY status
UNION ALL
SELECT 'content', content,
       IF(content IS NULL OR content IN ('BURN', 'ONE_MORE_SET', 'SEAT', 'TOGETHER', 'CHALLENGE', 'LIGHT'), '예', '아니오'), COUNT(*)
FROM workout_partner_request
GROUP BY content;

-- ## chat_room
SELECT 'type' AS `컬럼`, type AS `값`,
       IF(type IS NULL OR type IN ('PRIVATE', 'OPEN'), '예', '아니오') AS `DDL에 있는 값인가`, COUNT(*) AS `건수`
FROM chat_room
GROUP BY type;
