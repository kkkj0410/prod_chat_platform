-- ## image.url 길이
WITH counted AS (
    SELECT MIN(CHAR_LENGTH(url)) AS c1,
           MAX(CHAR_LENGTH(url)) AS c2,
           COALESCE(SUM(CHAR_LENGTH(url) NOT BETWEEN 100 AND 200), 0) AS c3
    FROM image
)
SELECT '가장 짧은 url' AS `확인 항목`, '100자 이상' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '가장 긴 url', '200자 이하', c2 FROM counted
UNION ALL SELECT '100~200자를 벗어난 url', '0건', c3 FROM counted;
