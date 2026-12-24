-- ## 구별 읍면동 종류
SELECT si_gun_gu AS `구`, '10~25개' AS `시나리오`, COUNT(DISTINCT eup_myeon_dong) AS `실제`
FROM address
GROUP BY si_gun_gu
ORDER BY 3, 1;
