-- 참고: member_withdraw_reason을 만들지 않아 탈퇴 사유가 모두 NULL인 것은 이미 알고 넘어가기로 한 차이 (사용자 결정 2026-12-23). 사유 1위 비율은 확인하지 못함

-- ## 탈퇴 사유가 있는 회원
WITH counted AS (
    SELECT COALESCE(SUM(deleted_at IS NOT NULL), 0) AS c1,
           COALESCE(SUM(deleted_at IS NOT NULL AND member_withdraw_reason_id IS NULL), 0) AS c2,
           COALESCE(SUM(deleted_at IS NULL AND member_withdraw_reason_id IS NOT NULL), 0) AS c3
    FROM member
)
SELECT '탈퇴 회원' AS `확인 항목`, '-' AS `시나리오`, c1 AS `실제` FROM counted
UNION ALL SELECT '탈퇴했는데 사유가 없음', '0건', c2 FROM counted
UNION ALL SELECT '탈퇴하지 않았는데 사유가 있음', '0건', c3 FROM counted;
