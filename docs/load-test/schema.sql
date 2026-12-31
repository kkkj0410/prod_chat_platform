-- =====================================================================
-- 데이터 시나리오용 DDL 원본 (docs/load-test/schema.sql)
-- - 사람이 정의한 컬럼 단위 생성 규칙(값 범위, NULL 허용, UNIQUE, 코멘트)의 원본. AI는 수정하지 않는다.
-- - ERD 도구 export 형태라 그대로 실행되는 DDL이 아니다 (DEFAULT AUTO_INCREMENT 등). 실제 DB 스키마 비교는 load-test/data-gen/check.py.
-- - 시나리오 본문: docs/load-test/scenario.md
-- =====================================================================

CREATE TABLE `notification` (
    `notification_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '알림을 받는 회원',
    `from_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '알림을 발생시킨 회원(= member_id의 상대방 회원)',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `type`    varchar(100)    NULL,
    `is_read`    boolean    NOT NULL    DEFAULT false    COMMENT '해당 회원이 알림을 읽었는지 여부를 나타냄',
    `content`    json    NOT NULL    COMMENT 'notification_template의 content를 통해 만들어진 알림 내용',
    `sent_at`    datetime    NOT NULL    COMMENT '알람 보낸 시간'
);

CREATE TABLE `banner_dismiss_log` (
    `banner_dismiss_log_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `banner_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL,
    `expires_at`    datetime    NOT NULL    COMMENT '해당 만료일을 지나면 해당 회원에게 배너가 다시 조회된다.'
);

CREATE TABLE `workout_history` (
    `workout_history_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'workout_request에서 운동이 완료되면 workout_history에 저장',
    `chat_room_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '운동 성공이 일어난 채팅방',
    `workout_request_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_one_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'id 값이 상대적으로 낮은 member_id가 온다. CHECK (member_one_id < member_two_id)',
    `member_two_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'id 값이 상대적으로 높은 member_id가 온다',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `completed_at`    datetime    NOT NULL    COMMENT '회원이 운동 완료를 누른 시간. 즉, 운동을 했던 시간이 아니라, 회원이 운동 완료를 누른 시점'
);

CREATE TABLE `review_tag_count` (
    `review_tag_count_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'UNIQUE(member_id, review_tag_id)',
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '후기 태그를 받는 회원',
    `review_tag_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '회원이 받은 후기 태그',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `count`    int    NOT NULL    COMMENT '해당 review_tag_id에 대해서 몇개 받았는지 카운트'
);

CREATE TABLE `refresh_token` (
    `refresh_token_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'UUID로 고유 id 식별',
    `refresh_token_uid`    varchar(40)    NOT NULL    COMMENT 'UNIQUE. UUID 사용. refresh Token 발급 시, 보안상 refresh_token_id가 아닌 token_id 필드를 사용.',
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '해당 refresh_token 사용자',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `status`    varchar(40)    NOT NULL    DEFAULT ACTIVE    COMMENT 'ACTIVE : 현재 토큰 사용 가능, REVOKED : 토큰의 유효성이 제거된 상태(ex - 로그아웃, 다른 토큰 대체 등), EXPIRED : 토큰이 만료되어 유효성 없음',
    `expires_at`    datetime    NOT NULL    COMMENT '해당 refresh_token의 만료 예정 시간을 기록한다',
    `device_id`    varchar(100)    NULL    COMMENT '해당 refresh_token을 사용하는 모바일 기기 식별 번호. 웹일때는 없음'
);

CREATE TABLE `workout_partner` (
    `workout_partner_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_one_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'id값이 상대적으로 낮은 member_id',
    `member_two_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'id값이 상대적으로 높은 member_id',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `_active_check`    boolean    NULL    COMMENT '회원 간의 파트너 관계를 고유하게 유지하기 위한 필드. 가상 필드(IF(`deleted_at` IS NULL, TRUE, NULL)). UNIQUE(`member_one_id`, `member_two_id`, `_active_check`)'
);

CREATE TABLE `workout_reward_claim` (
    `workout_reward_claim_id`    bigint    NOT NULL    DEFAULT AUTU_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_by`    varchar(100)    NOT NULL,
    `updated_by`    varchar(100)    NOT NULL,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `phone_number`    varchar(50)    NOT NULL,
    `workout_count`    int    NOT NULL,
    `is_privacy_agreed`    boolean    NOT NULL,
    `coupon_status`    varchar(50)    NOT NULL    COMMENT 'PENDING, ISSUED',
    `coupon_type`    varchar(30)    NOT NULL    COMMENT 'BAEMIN, NAVER_PAY, COUPANG, GS25, EMART, STARBUCKS'
);

CREATE TABLE `api_stat` (
    `api_stat_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `stat_date`    date    NOT NULL    COMMENT 'INDEX(stat_date, count DESC), UNIQUE(stat_date, path, method)',
    `method`    varchar(20)    NOT NULL    COMMENT 'GET, POST, DELETE, PATCH',
    `path`    varchar(255)    NOT NULL    COMMENT 'ex) /api/v1/members, pathvariable은 {id}로 통일',
    `count`    bigint    NOT NULL    DEFAULT 0
);

CREATE TABLE `fcm_token` (
    `fcm_token_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `device_id`    varchar(100)    NOT NULL    COMMENT 'UUID 등. 기기를 식별할 수 있는 값. 한 계정에 대해서 여러 디바이스 사용이 가능하므로 필요',
    `token`    varchar(500)    NOT NULL    COMMENT 'FCM 토큰',
    `status`    varchar(40)    NOT NULL    DEFAULT ACTIVE    COMMENT 'ACTIVE(활성화), INVALID(해당 fcm 토큰은 유효한 토큰이 아님), REVOKED(해당 토큰의 유효성 회수 - ex) fcm 토큰은 동일하나, 다른 device에서 사용 시, 기존 fcm 토큰은 revoked))',
    `platform`    varchar(30)    NOT NULL    COMMENT 'ANDROID, IOS. -> 구분값(fcm 보낼때마다 플랫폼 별로 전송해야하는 필드 구조가 달라서 필요)',
    `_active_check`    boolean    NULL    COMMENT 'device_id 별로 활성 FCM 토큰을 1개로 관리하기 위한 필드. 가상 필드(IF(`status` = 'ACTIVE', TRUE, NULL)). UNIQUE(device_id, _active_check), UNIQUE(token, _active_check)'
);

CREATE TABLE `member` (
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_withdraw_reason_id`    bigint    NULL    COMMENT '탈퇴 회원만 값이 있음',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP    COMMENT 'INDEX(created_at)',
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `email`    varchar(100)    NOT NULL    DEFAULT INDEX(email)    COMMENT '로그인 시, id 필드(email로만 id 가능). INDEX(email)',
    `password`    varchar(255)    NOT NULL    COMMENT '로그인 시, 비밀번호. 암호화하여 저장',
    `role`    varchar(20)    NOT NULL    DEFAULT 'USER'    COMMENT '사용자 역할을 나타냄 - USER, ADMIN',
    `provider`    varchar(20)    NULL    COMMENT 'OAuth2 로그인 시, 가입 플랫폼을 지칭. APPLE, KAKAO, GOOGLE',
    `provider_id`    varchar(100)    NULL    COMMENT 'OAuth2 로그인에서 받을 수 있는 고유 id 값을 저장. INDEX(provider_id)',
    `signup_at`    datetime    NULL    COMMENT '회원 가입 시간. 회원가입 했으면 해당 시간이 적힘',
    `nickname`    varchar(100)    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용.  회원 별명. 아무값이나 가능. 10글자 제한',
    `intro`    varchar(1000)    NULL    COMMENT '회원의 자기소개글. 프로필 조회에서 해당 회원 소개글을 확인하는 용도. 필수값',
    `gender`    varchar(100)    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용. MALE, FEMALE',
    `birthday`    date    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용.  회원 생년월일',
    `height`    int    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용.  키cm, 0~300 제한',
    `weight`    int    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용.  체중kg, 0~200 제한',
    `workout_goal`    varchar(100)    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용. WEIGHT_LOSS(체중 감량), STRENGTH_GAIN(근력 증가), ENDURANCE(지구력 향상), BODY_CORRECTION(체형 교정), STRESS_RELIEF(스트레스 해소), PERFORMANCE_GOAL(퍼포먼스 목표), HEALTH_MAINTENANCE(건강 관리)',
    `workout_style`    varchar(100)    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용. CARDIO(유산소 위주 선호), STRENGTH(중량 위주 선호), TENSION(자극 위주 선호), BALANCE(전반적인 운동 균형 선호), PERFORMANCE(전반적인 신체 능력 향상 선호), PARTNER(같이 운동 선호)',
    `workout_experience`    varchar(100)    NULL    COMMENT '필수값. OAuth2 때문에 Null 허용.  JUST_STARTED(입문), UNDER_ONE_YEAR(1년 이하), ONE_TO_THREE_YEARS(1년~3년), FOUR_TO_SIX_YEARS(4년~6년), OVER_SEVEN_YEARS(7년 이상)',
    `score`    double    NOT NULL    DEFAULT 36    COMMENT '핏버디 온도값. 기본 36. 사용자들의 후기값이 종합적으로 반영되어 해당 score +- 값이 반영됨',
    `_active_check`    boolean    NULL    COMMENT '고유 회원 유지 용도 가상 필드. 가상 컬럼(IF(deleted_at IS NULL, TRUE, NULL)). UNIQUE(provider_id, provider, _active_check)'
);

CREATE TABLE `workout_request` (
    `workout_request_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `chat_message_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `from_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '운동 요청자',
    `to_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '운동 요청 받는자',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `status`    varchar(50)    NOT NULL    COMMENT 'PENDING : 요청 대기중, ACCEPT : to_member_id가 수락, REJECT : to_member_id가 거절, CANCEL : from_member_id가 취소, COMPLETE : 운동 완료까지 끝, EXPIRE : 만료',
    `location`    varchar(50)    NOT NULL    COMMENT '본인의 운동 장소를 제시. 임의로 적는 값이라서, 아무 값이나 올 수 있음. ex- 홍대체육관',
    `scheduled_at`    datetime    NOT NULL    COMMENT 'from_member_id가 to_member_id에게 이 시간에 같이 운동을 하자고 운동 시간을 지정',
    `requested_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP    COMMENT '요청 시간'
);

CREATE TABLE `chat_notice_message` (
    `chat_notice_message_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `chat_message_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `workout_history_id`    bigint    NULL    DEFAULT AUTO_INCREMENT    COMMENT 'WORKOUT_REQUEST_COMPLETE 시, workout_history_id 채움',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `type`    varchar(100)    NOT NULL    COMMENT 'WORKOUT_REQUEST_ACCEPT(운동 신청 수락), WORKOUT_REQUEST_CANCEL(운동 신청 취소), WORKOUT_REQUEST_REJECT(운동 신청 거절), WORKOUT_REQUEST_EXPIRE(운동 신청 만료), WORKOUT_REQUEST_COMPLETE(운동 완료)'
);

CREATE TABLE `review_tag` (
    `review_tag_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `review_category_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `display_text`    varchar(100)    NOT NULL    DEFAULT UI에서 보이는 화면 글자    COMMENT 'category 분류 안에서 각 태그값. ex) 운동 자세가 좋아요',
    `seq`    int    NOT NULL    DEFAULT 100 단위 사용. 100, 200, 300.. 값으로 순차적으로 생성
);

CREATE TABLE `active_member_stat` (
    `active_member_stat_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '앱 사용자',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `stat_date`    date    NOT NULL    COMMENT 'UNIQUE(stat_date, member_id)'
);

CREATE TABLE `app_feedback` (
    `app_feedback_id`    bigint    NOT NULL,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_by`    varchar(100)    NOT NULL,
    `updated_by`    varchar(100)    NOT NULL,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `coupon_status`    varchar(50)    NOT NULL    COMMENT 'NOT_ELIGIBLE, PENDING, ISSUED',
    `rating`    int    NOT NULL    COMMENT '별점 1~5점',
    `pain_point`    varchar(500)    NOT NULL    COMMENT '설문 조사 내용',
    `improvement`    varchar(500)    NULL    COMMENT '설문 조사 내용',
    `is_privacy_agreed`    boolean    NOT NULL,
    `phone_number`    varchar(50)    NULL
);

CREATE TABLE `message_read_status` (
    `message_read_status_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `chat_room_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `chat_message_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `is_read`    boolean    NOT NULL    DEFAULT FALSE    COMMENT '해당 회원이 chat_message를 읽었다면 true. 아니면 false'
);

CREATE TABLE `report` (
    `report_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '신고를 발생시킨 회원',
    `report_reason_id`    bigint    NOT NULL,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `target_type`    varchar(100)    NOT NULL    COMMENT '자식 테이블 유형. MEMBER, CHAT_ROOM',
    `description`    text    NULL    COMMENT '회원이 신고 사유를 자유롭게 적는 칸',
    `reported_at`    datetime    NOT NULL    COMMENT '신고 시간'
);

CREATE TABLE `address` (
    `address_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '해당 주소 소유 회원',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `si_do`    varchar(50)    NOT NULL    COMMENT '한국 시/도를 나타냄. 다음 값만 가능: 서울, 부산, 인천, 대구, 대전, 광주, 울산, 세종특별자치시, 경기, 충북, 충남, 전남, 전북특별자치도, 경북, 경남, 강원특별자치도, 제주특별자치도. INDEX(si_do, member_id, lat, lng)',
    `si_gun_gu`    varchar(100)    NOT NULL    COMMENT '한국 시/군/구의 값을 넣음. 따로 값을 정해서 넣진 않고, 외부 API에 의존해서 해당 필드 채울 것',
    `eup_myeon_dong`    varchar(100)    NOT NULL    COMMENT '한국 읍/면/동 값을 넣음. 따로 값을 정해서 넣진 않고, 외부 API에 의존해서 값을 채울 것',
    `lat`    double    NOT NULL    COMMENT '해당 주소 위도 위치',
    `lng`    double    NOT NULL    COMMENT '해당 주소 경도 위치',
    `full_address`    varchar(255)    NOT NULL    COMMENT '전체 주소(상세 주소 제외). si_do, si_gun_gu, eup_myeon_dong 필드로는 전체 주소를 표기할 수 없음. 따라서, 주소 반환이 필요하면 해당 필드 사용. 해당 필드는 행정동 기반, 법정동 기반, 도로명 주소 아무거나 다 받음(상세 주소(oo아파트 1동)는 안받음))'
);

CREATE TABLE `favorite` (
    `favorite_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'UNIQUE(from_member_id, to_member_id)',
    `from_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '찜하는 회원',
    `to_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '찜대상 회원',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE `chat_message` (
    `chat_message_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NULL    DEFAULT AUTO_INCREMENT    COMMENT '채팅 메시지 보낸 회원. NOTICE의 경우에는 NULL',
    `chat_room_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '해당 메시지가 들어있는 채팅방',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `type`    varchar(50)    NOT NULL    COMMENT 'TEXT, WORKOUT_REQUEST, NOTICE',
    `content`    text    NULL    COMMENT '채팅 메시지 내용',
    `sent_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE `review` (
    `review_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `from_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `to_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `workout_history_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '1개의 workout_history에 대해서 1개의 review만 생성 가능',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `is_private`    boolean    NOT NULL    DEFAULT false    COMMENT 'false = 사용자들에게 공개 리뷰, true = 사용자들에게 비공개 리뷰',
    `type`    varchar(20)    NOT NULL    COMMENT 'GOOD(좋아요. +0.2), NORMAL(보통. +0.0), BAD(별로에요. -0.3)',
    `score`    double    NOT NULL    COMMENT 'to_member_id에게 내리는 평점. 제한값(0~100)사용자 현재 평점은 캐시로 쓸 예정',
    `content`    varchar(1000)    NULL    COMMENT '회원이 직접 작성하는 후기글. 제한 500자. 다른 회원들도 볼 수 있음',
    `posted_at`    datetime    NOT NULL    COMMENT '리뷰 개시 시간'
);

CREATE TABLE `workout_time` (
    `workout_time_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '각 회원의 운동 시간대를 나타냄.',
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `name`    varchar(100)    NOT NULL    COMMENT 'WEEKDAY_DAWN, WEEKDAY_MORNING, WEEKDAY_AFTERNOON, WEEKDAY_EVENING, WEEKEND_DAWN, WEEKEND_MORNING, WEEKEND_AFTERNOON, WEEKEND_EVENING'
);

CREATE TABLE `chat_participant` (
    `chat_participant_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `chat_room_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '채팅 참여방',
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '채팅 참여자 회원',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL
);

CREATE TABLE `review_category` (
    `review_category_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `display_text`    varchar(100)    NOT NULL    DEFAULT UI에서 보이는 화면 글자    COMMENT '후기 카테고리 분류.  해당 category 범주 안에 각 tag 가 들어감. ex) 운동 태도',
    `seq`    int    NOT NULL    DEFAULT 100 단위 사용. 100, 200, 300, ... 값으로 순차적으로 생성
);

CREATE TABLE `workout_partner_request` (
    `workout_partner_request_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `from_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '운동 파트너 요청자. INDEX(from_member_id, to_member_id)',
    `to_member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '운동 파트너 받는자',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `status`    varchar(50)    NOT NULL    COMMENT 'PENDING, REJECT, CANCEL, ACCEPT, EXPIRE - 대기, 거절, 취소, 수락, 만료',
    `requested_at`    datetime    NOT NULL    COMMENT '운동 파트너 신청일',
    `content`    varchar(100)    NOT NULL    COMMENT '운동 요청 메시지 BURN(불태워요), ONE_MORE_SET(한세트더), SWEAT(땀터진다), TOGETHER(함께해요), CHALLENGE(도전해요), LIGHT(가볍게요)',
    `responded_at`    datetime    NULL    COMMENT 'requested_at 이후에, 본인 or 상대방이 해당 운동 요청 상태를 변경 시킬 시, 해당 시간을 기록'
);

CREATE TABLE `recommendation_app_feedback_dismiss_log` (
    `recommendation_app_feedback_dismiss_log_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `expires_at`    datetime    NOT NULL    COMMENT '해당 만료일이 지나면 해당 설문조사가 회원에게 다시 조회된다.'
);

CREATE TABLE `term` (
    `term_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '동의한 회원 지정',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `name`    varchar(100)    NOT NULL    COMMENT 'AGE_OVER_14(만 14세 이상), PRIVACY_POLICY( 개인정보 이용 동의) ,    TERMS_OF_SERVICE(서비스 이용약관 동의) , LOCATION_SERVICE(위치정보 이용 동의)',
    `is_agreed`    boolean    NOT NULL    DEFAULT false    COMMENT '약관동의에 동의했으면 true, 아니면 false'
);

CREATE TABLE `chat_room_report` (
    `chat_room_report_id`    bigint    NOT NULL,
    `report_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `chat_room_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL
);

CREATE TABLE `banner` (
    `banner_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `image_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_by`    varchar(100)    NOT NULL,
    `updated_by`    varchar(100)    NOT NULL,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `banner_type`    varchar(50)    NOT NULL    COMMENT 'APP_FEEDBACK(사용자 피드백 설문조사)',
    `display_status`    varchar(50)    NOT NULL    COMMENT '화면에 보이게 할지 여부. ACTIVE, INACTIVE'
);

CREATE TABLE `member_image` (
    `member_image_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '해당 이미지를 소유하고 있는 회원',
    `image_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT '이미지 사진',
    `created_at`    datetime    NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `seq`    int    NULL    COMMENT '이미지의 순서번호. 100단위로 값을 증가 ex) 1번 이미지 = 100, 2번 이미지 = 200, ...',
    `type`    varchar(100)    NOT NULL    COMMENT 'PROFILE(1개 프로필 사진 - seq = NULL), WORKOUT(회원의 운동 대표 사진. 3개 제한.  - seq  구분 필요)'
);

CREATE TABLE `image` (
    `image_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `url`    VARCHAR(2048)    NOT NULL    COMMENT '이미지 링크 URL 표기'
);

CREATE TABLE `review_tag_relation` (
    `review_tag_relation_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `review_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `review_tag_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'review는 각 태그를 최대 5개 고를 수 있음',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL
);

CREATE TABLE `chat_room` (
    `chat_room_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `type`    varchar(50)    NOT NULL    COMMENT 'PRIVATE(1:1채팅방), OPEN(여러명 채팅방 - 현재는 요구사항이 없으나, 1:1만 고려했다가 오픈으로 바꾸면 구조 수정이 너무 많아서 오픈도 고려함)',
    `last_message_at`    datetime    NULL    COMMENT '채팅 메시지가 올라오면 해당 채팅 생성 시간을 넣기'
);

CREATE TABLE `member_withdraw_reason` (
    `member_withdraw_reason_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `reason_type`    varchar(100)    NOT NULL    COMMENT 'display_text와 1:1 대응하는 reason_type',
    `display_text`    varchar(200)    NOT NULL,
    `seq`    int    NOT NULL    COMMENT '100 단위 증가'
);

CREATE TABLE `review_reminder_log` (
    `review_reminder_log_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'UNIQUE(workout_history_id, type)',
    `workout_history_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT    COMMENT 'workout_request에서 운동이 완료되면 workout_history에 저장',
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `type`    varchar(50)    NOT NULL    COMMENT 'REVIEW_24H(24시간이 지난 후, 운동 이력에 대한 리뷰가 없으면 알람 발송)',
    `sent_at`    datetime    NOT NULL
);

CREATE TABLE `report_reason` (
    `report_reason_id`    bigint    NOT NULL,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL,
    `target_type`    varchar(100)    NULL    COMMENT '자식 테이블 유형. MEMBER, CHAT_ROOM',
    `reason_type`    varchar(100)    NOT NULL,
    `display_text`    varchar(200)    NOT NULL,
    `seq`    int    NOT NULL    COMMENT '100단위 증가'
);

CREATE TABLE `workout_request_snapshot` (
    `workout_request_snapshot_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `workout_request_id`    bigint    NOT NULL    COMMENT '스냅샷 대상 workout_request_id. INDEX(workout_request_id)',
    `chat_message_id`    bigint    NOT NULL    COMMENT 'workout_request.chat_message_id',
    `from_member_id`    bigint    NOT NULL    COMMENT 'workout_request.from_member_id',
    `to_member_id`    bigint    NOT NULL    COMMENT 'workout_request.to_member_id',
    `created_at`    datetime    NOT NULL    COMMENT 'workout_request.created_at',
    `updated_at`    datetime    NOT NULL    COMMENT 'workout_request.updated_at',
    `snapshot_created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `snapshot_updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `status`    varchar(50)    NOT NULL    COMMENT 'workout_request.status',
    `location`    varchar(50)    NOT NULL    COMMENT 'workout_request.location',
    `scheduled_at`    datetime    NOT NULL    COMMENT 'workout_request.scheduled_at',
    `requested_at`    datetime    NOT NULL    COMMENT 'workout_request.requested_at'
);

CREATE TABLE `member_report` (
    `member_report_id`    bigint    NOT NULL,
    `report_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `member_id`    bigint    NOT NULL    DEFAULT AUTO_INCREMENT,
    `created_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP,
    `updated_at`    datetime    NOT NULL    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `deleted_at`    datetime    NULL
);

ALTER TABLE `notification` ADD CONSTRAINT `PK_NOTIFICATION` PRIMARY KEY (
    `notification_id`
);

ALTER TABLE `banner_dismiss_log` ADD CONSTRAINT `PK_BANNER_DISMISS_LOG` PRIMARY KEY (
    `banner_dismiss_log_id`
);

ALTER TABLE `workout_history` ADD CONSTRAINT `PK_WORKOUT_HISTORY` PRIMARY KEY (
    `workout_history_id`
);

ALTER TABLE `review_tag_count` ADD CONSTRAINT `PK_REVIEW_TAG_COUNT` PRIMARY KEY (
    `review_tag_count_id`
);

ALTER TABLE `refresh_token` ADD CONSTRAINT `PK_REFRESH_TOKEN` PRIMARY KEY (
    `refresh_token_id`
);

ALTER TABLE `workout_partner` ADD CONSTRAINT `PK_WORKOUT_PARTNER` PRIMARY KEY (
    `workout_partner_id`
);

ALTER TABLE `workout_reward_claim` ADD CONSTRAINT `PK_WORKOUT_REWARD_CLAIM` PRIMARY KEY (
    `workout_reward_claim_id`
);

ALTER TABLE `api_stat` ADD CONSTRAINT `PK_API_STAT` PRIMARY KEY (
    `api_stat_id`
);

ALTER TABLE `fcm_token` ADD CONSTRAINT `PK_FCM_TOKEN` PRIMARY KEY (
    `fcm_token_id`
);

ALTER TABLE `member` ADD CONSTRAINT `PK_MEMBER` PRIMARY KEY (
    `member_id`
);

ALTER TABLE `workout_request` ADD CONSTRAINT `PK_WORKOUT_REQUEST` PRIMARY KEY (
    `workout_request_id`
);

ALTER TABLE `chat_notice_message` ADD CONSTRAINT `PK_CHAT_NOTICE_MESSAGE` PRIMARY KEY (
    `chat_notice_message_id`
);

ALTER TABLE `review_tag` ADD CONSTRAINT `PK_REVIEW_TAG` PRIMARY KEY (
    `review_tag_id`
);

ALTER TABLE `active_member_stat` ADD CONSTRAINT `PK_ACTIVE_MEMBER_STAT` PRIMARY KEY (
    `active_member_stat_id`
);

ALTER TABLE `app_feedback` ADD CONSTRAINT `PK_APP_FEEDBACK` PRIMARY KEY (
    `app_feedback_id`
);

ALTER TABLE `message_read_status` ADD CONSTRAINT `PK_MESSAGE_READ_STATUS` PRIMARY KEY (
    `message_read_status_id`
);

ALTER TABLE `report` ADD CONSTRAINT `PK_REPORT` PRIMARY KEY (
    `report_id`
);

ALTER TABLE `address` ADD CONSTRAINT `PK_ADDRESS` PRIMARY KEY (
    `address_id`
);

ALTER TABLE `favorite` ADD CONSTRAINT `PK_FAVORITE` PRIMARY KEY (
    `favorite_id`
);

ALTER TABLE `chat_message` ADD CONSTRAINT `PK_CHAT_MESSAGE` PRIMARY KEY (
    `chat_message_id`
);

ALTER TABLE `review` ADD CONSTRAINT `PK_REVIEW` PRIMARY KEY (
    `review_id`
);

ALTER TABLE `workout_time` ADD CONSTRAINT `PK_WORKOUT_TIME` PRIMARY KEY (
    `workout_time_id`
);

ALTER TABLE `chat_participant` ADD CONSTRAINT `PK_CHAT_PARTICIPANT` PRIMARY KEY (
    `chat_participant_id`
);

ALTER TABLE `review_category` ADD CONSTRAINT `PK_REVIEW_CATEGORY` PRIMARY KEY (
    `review_category_id`
);

ALTER TABLE `workout_partner_request` ADD CONSTRAINT `PK_WORKOUT_PARTNER_REQUEST` PRIMARY KEY (
    `workout_partner_request_id`
);

ALTER TABLE `recommendation_app_feedback_dismiss_log` ADD CONSTRAINT `PK_RECOMMENDATION_APP_FEEDBACK_DISMISS_LOG` PRIMARY KEY (
    `recommendation_app_feedback_dismiss_log_id`
);

ALTER TABLE `term` ADD CONSTRAINT `PK_TERM` PRIMARY KEY (
    `term_id`
);

ALTER TABLE `chat_room_report` ADD CONSTRAINT `PK_CHAT_ROOM_REPORT` PRIMARY KEY (
    `chat_room_report_id`
);

ALTER TABLE `banner` ADD CONSTRAINT `PK_BANNER` PRIMARY KEY (
    `banner_id`
);

ALTER TABLE `member_image` ADD CONSTRAINT `PK_MEMBER_IMAGE` PRIMARY KEY (
    `member_image_id`
);

ALTER TABLE `image` ADD CONSTRAINT `PK_IMAGE` PRIMARY KEY (
    `image_id`
);

ALTER TABLE `review_tag_relation` ADD CONSTRAINT `PK_REVIEW_TAG_RELATION` PRIMARY KEY (
    `review_tag_relation_id`
);

ALTER TABLE `chat_room` ADD CONSTRAINT `PK_CHAT_ROOM` PRIMARY KEY (
    `chat_room_id`
);

ALTER TABLE `member_withdraw_reason` ADD CONSTRAINT `PK_MEMBER_WITHDRAW_REASON` PRIMARY KEY (
    `member_withdraw_reason_id`
);

ALTER TABLE `review_reminder_log` ADD CONSTRAINT `PK_REVIEW_REMINDER_LOG` PRIMARY KEY (
    `review_reminder_log_id`
);

ALTER TABLE `report_reason` ADD CONSTRAINT `PK_REPORT_REASON` PRIMARY KEY (
    `report_reason_id`
);

ALTER TABLE `workout_request_snapshot` ADD CONSTRAINT `PK_WORKOUT_REQUEST_SNAPSHOT` PRIMARY KEY (
    `workout_request_snapshot_id`
);

ALTER TABLE `member_report` ADD CONSTRAINT `PK_MEMBER_REPORT` PRIMARY KEY (
    `member_report_id`
);

-- =====================================================================
-- 인덱스 (부하 테스트 DB에서 2026-12-31에 조회한 실제 상태, PRIMARY 제외)
-- - 인덱스는 이 구역을 기준으로 본다. 위 컬럼 코멘트의 INDEX/UNIQUE는 설계 메모라 빠지거나 다를 수 있다.
-- - DB의 인덱스를 추가, 변경, 삭제하면 여기도 함께 고친다.
-- - 이름이 _fk로 끝나거나 fk_로 시작하는 것은 외래 키용 인덱스다.
-- =====================================================================

-- notification
CREATE INDEX `notification_from_member_fk` ON `notification` (`from_member_id`);
CREATE INDEX `notification_member_fk` ON `notification` (`member_id`);

-- banner_dismiss_log
CREATE INDEX `banner_dismiss_log_banner_fk` ON `banner_dismiss_log` (`banner_id`);
CREATE INDEX `banner_dismiss_log_member_fk` ON `banner_dismiss_log` (`member_id`);

-- workout_history
CREATE INDEX `workout_history_chat_room_fk` ON `workout_history` (`chat_room_id`);
CREATE INDEX `workout_history_member_id_pair_idx` ON `workout_history` (`member_one_id`, `member_two_id`);
CREATE INDEX `workout_history_member_one_id_idx` ON `workout_history` (`member_one_id`);
CREATE INDEX `workout_history_member_two_id_idx` ON `workout_history` (`member_two_id`);
CREATE INDEX `workout_history_workout_request_fk` ON `workout_history` (`workout_request_id`);

-- review_tag_count
CREATE UNIQUE INDEX `review_tag_count_member_id_review_tag_id_uk` ON `review_tag_count` (`member_id`, `review_tag_id`);
CREATE INDEX `review_tag_count_review_tag_fk` ON `review_tag_count` (`review_tag_id`);

-- refresh_token
CREATE UNIQUE INDEX `refresh_token_refresh_token_uid_uk` ON `refresh_token` (`refresh_token_uid`);
CREATE INDEX `fk_refresh_token_member` ON `refresh_token` (`member_id`);

-- workout_partner
CREATE UNIQUE INDEX `workout_partner_member_one_id_member_two_id_active_check_uk` ON `workout_partner` (`member_one_id`, `member_two_id`, `_active_check`);
CREATE INDEX `workout_partner_member_one_id_idx` ON `workout_partner` (`member_one_id`);
CREATE INDEX `workout_partner_member_two_id_idx` ON `workout_partner` (`member_two_id`);

-- workout_reward_claim
CREATE INDEX `workout_reward_claim_member_id_idx` ON `workout_reward_claim` (`member_id`);

-- api_stat
CREATE UNIQUE INDEX `api_stat_stat_date_path_method_uk` ON `api_stat` (`stat_date`, `path`, `method`);
CREATE INDEX `api_stat_stat_date_count_desc_idx` ON `api_stat` (`stat_date`, `count` DESC);

-- fcm_token
CREATE UNIQUE INDEX `fcm_token_device_id_active_check_uk` ON `fcm_token` (`device_id`, `_active_check`);
CREATE UNIQUE INDEX `fcm_token_token_active_check_uk` ON `fcm_token` (`token`, `_active_check`);
CREATE INDEX `fcm_token_member_id_idx` ON `fcm_token` (`member_id`);

-- member
CREATE UNIQUE INDEX `member_nickname_active_check_uk` ON `member` (`nickname`, `_active_check`);
CREATE UNIQUE INDEX `member_provider_id_provider_active_check_uk` ON `member` (`provider_id`, `provider`, `_active_check`);
CREATE INDEX `member_created_at_idx` ON `member` (`created_at`);
CREATE INDEX `member_email_idx` ON `member` (`email`);
CREATE INDEX `member_member_withdraw_reason_fk` ON `member` (`member_withdraw_reason_id`);

-- workout_request
CREATE INDEX `workout_request_chat_message_id_idx` ON `workout_request` (`chat_message_id`);
CREATE INDEX `workout_request_from_member_id_idx` ON `workout_request` (`from_member_id`);
CREATE INDEX `workout_request_status_idx` ON `workout_request` (`status`);
CREATE INDEX `workout_request_to_member_id_idx` ON `workout_request` (`to_member_id`);

-- chat_notice_message
CREATE INDEX `chat_notice_message_chat_message_id_idx` ON `chat_notice_message` (`chat_message_id`);
CREATE INDEX `chat_notice_message_workout_history_id_idx` ON `chat_notice_message` (`workout_history_id`);

-- review_tag
CREATE INDEX `review_tag_review_category_id_idx` ON `review_tag` (`review_category_id`);

-- active_member_stat
CREATE UNIQUE INDEX `active_member_stat_stat_date_member_id_uk` ON `active_member_stat` (`stat_date`, `member_id`);
CREATE INDEX `active_member_stat_member_fk` ON `active_member_stat` (`member_id`);

-- app_feedback
CREATE INDEX `app_feedback_member_fk` ON `app_feedback` (`member_id`);

-- message_read_status
CREATE INDEX `message_read_status_chat_message_id_idx` ON `message_read_status` (`chat_message_id`);
CREATE INDEX `message_read_status_chat_room_id_idx` ON `message_read_status` (`chat_room_id`);
CREATE INDEX `message_read_status_member_id_idx` ON `message_read_status` (`member_id`);

-- report
CREATE INDEX `report_member_fk` ON `report` (`member_id`);
CREATE INDEX `report_report_reason_fk` ON `report` (`report_reason_id`);

-- address
CREATE INDEX `address_member_id_idx` ON `address` (`member_id`);
CREATE INDEX `address_si_do_member_id_lat_lng_idx` ON `address` (`si_do`, `member_id`, `lat`, `lng`);

-- favorite
CREATE UNIQUE INDEX `favorite_from_member_id_to_member_id_uk` ON `favorite` (`from_member_id`, `to_member_id`);
CREATE INDEX `favorite_to_member_id_fk` ON `favorite` (`to_member_id`);

-- chat_message
CREATE INDEX `chat_message_chat_room_id_idx` ON `chat_message` (`chat_room_id`);
CREATE INDEX `chat_message_member_id_idx` ON `chat_message` (`member_id`);

-- review
CREATE INDEX `review_from_member_id_idx` ON `review` (`from_member_id`);
CREATE INDEX `review_to_member_id_idx` ON `review` (`to_member_id`);
CREATE INDEX `review_workout_history_id_idx` ON `review` (`workout_history_id`);

-- workout_time
CREATE INDEX `workout_time_member_fk` ON `workout_time` (`member_id`);

-- chat_participant
CREATE INDEX `chat_participant_chat_room_id_idx` ON `chat_participant` (`chat_room_id`);
CREATE INDEX `chat_participant_member_id_idx` ON `chat_participant` (`member_id`);

-- review_category
CREATE INDEX `review_category_display_text_idx` ON `review_category` (`display_text`);

-- workout_partner_request
CREATE INDEX `workout_partner_request_from_to_idx` ON `workout_partner_request` (`from_member_id`, `to_member_id`);
CREATE INDEX `workout_partner_request_to_member_id_idx` ON `workout_partner_request` (`to_member_id`);

-- recommendation_app_feedback_dismiss_log
CREATE INDEX `recommendation_app_feedback_dismiss_log_expires_at_idx` ON `recommendation_app_feedback_dismiss_log` (`member_id`, `expires_at`);

-- term
CREATE INDEX `term_member_fk` ON `term` (`member_id`);

-- chat_room_report
CREATE INDEX `chat_room_report_chat_room_fk` ON `chat_room_report` (`chat_room_id`);
CREATE INDEX `chat_room_report_report_fk` ON `chat_room_report` (`report_id`);

-- banner
CREATE INDEX `banner_image_fk` ON `banner` (`image_id`);

-- member_image
CREATE INDEX `member_image_image_id_idx` ON `member_image` (`image_id`);
CREATE INDEX `member_image_member_id_idx` ON `member_image` (`member_id`);

-- review_tag_relation
CREATE INDEX `review_tag_relation_review_fk` ON `review_tag_relation` (`review_id`);
CREATE INDEX `review_tag_relation_review_tag_fk` ON `review_tag_relation` (`review_tag_id`);

-- review_reminder_log
CREATE UNIQUE INDEX `review_reminder_log_workout_history_id_type_uk` ON `review_reminder_log` (`workout_history_id`, `type`);

-- workout_request_snapshot
CREATE INDEX `workout_request_snapshot_workout_request_id_idx` ON `workout_request_snapshot` (`workout_request_id`);

-- member_report
CREATE INDEX `member_report_member_fk` ON `member_report` (`member_id`);
CREATE INDEX `member_report_report_fk` ON `member_report` (`report_id`);
