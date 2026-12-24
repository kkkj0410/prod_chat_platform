-- 참고: 리뷰와 앱 피드백은 CSV가 없어 확인하지 못함

-- ## member 값 범위
WITH counted AS (
    SELECT CONCAT(MIN(height), '~', MAX(height)) AS c1,
           CONCAT(MIN(weight), '~', MAX(weight)) AS c2,
           MAX(CHAR_LENGTH(nickname)) AS c3,
           CONCAT(MIN(score), '~', MAX(score)) AS c4
    FROM member
)
SELECT '키 범위' AS `확인 항목`, '0~300' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '몸무게 범위', '0~200', c2 FROM counted
UNION ALL SELECT '가장 긴 닉네임', '10자 이하', c3 FROM counted
UNION ALL SELECT '온도 범위', '0~100', c4 FROM counted;
