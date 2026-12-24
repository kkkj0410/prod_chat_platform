-- ## 성별 키·몸무게 (시나리오: 남자 평균 키가 더 큼, 키가 크면 몸무게도 큼)
SELECT gender AS `성별`, COUNT(*) AS `회원 수`, ROUND(AVG(height), 1) AS `평균 키`, ROUND(AVG(weight), 1) AS `평균 몸무게`,
       ROUND((AVG(height * weight) - AVG(height) * AVG(weight)) / (STDDEV_POP(height) * STDDEV_POP(weight)), 3) AS `키-몸무게 상관 (0보다 커야 함)`
FROM member
WHERE (signup_at IS NOT NULL OR deleted_at IS NOT NULL)
GROUP BY gender
ORDER BY gender DESC;
