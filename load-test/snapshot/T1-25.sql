-- ## image와 member_image 짝
SELECT 'image 행 수' AS `확인 항목`, 'member_image와 같음' AS `시나리오`, COUNT(*) AS `실제` FROM image
UNION ALL SELECT 'member_image 행 수', 'image와 같음', COUNT(*) FROM member_image
UNION ALL SELECT '여러 번 쓰인 image_id', '0건', COUNT(*) - COUNT(DISTINCT image_id) FROM member_image
UNION ALL SELECT 'image에 없는 image_id', '0건', COUNT(*) FROM member_image mi LEFT JOIN image i ON i.image_id = mi.image_id WHERE i.image_id IS NULL;
