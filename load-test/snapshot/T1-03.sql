-- ## 회원 상태별 주소 수
SELECT CASE WHEN m.deleted_at IS NOT NULL THEN '탈퇴' WHEN m.signup_at IS NULL THEN '미완료' ELSE '활성' END AS `회원 상태`,
       IF(m.signup_at IS NULL AND m.deleted_at IS NULL, '0건 (행이 없어야 함)', '-') AS `시나리오`,
       COUNT(*) AS `주소 수`
FROM address a
LEFT JOIN member m ON m.member_id = a.member_id
GROUP BY 1, 2
ORDER BY 1;
