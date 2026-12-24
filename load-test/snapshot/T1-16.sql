-- ## 구별 비율 (구 25개가 모두 나와야 함)
SELECT ROW_NUMBER() OVER (ORDER BY si_gun_gu) AS `번호`, si_gun_gu AS `구`, '4%' AS `시나리오`,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS `실제 %`, COUNT(*) AS `건수`
FROM address
GROUP BY si_gun_gu
ORDER BY si_gun_gu;
