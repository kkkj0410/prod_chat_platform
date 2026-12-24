-- ## 활성 회원의 로그인 계정 중복
SELECT '계정이 겹치는 (provider, provider_id)' AS `확인 항목`, '0건' AS `시나리오`, COUNT(*) AS `실제`
FROM (SELECT provider, provider_id
      FROM member
      WHERE signup_at IS NOT NULL AND deleted_at IS NULL AND provider_id IS NOT NULL
      GROUP BY provider, provider_id
      HAVING COUNT(*) > 1) x;
