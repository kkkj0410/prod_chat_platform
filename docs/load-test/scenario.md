# 데이터 시나리오 원본 (`docs/load-test/scenario.md`)

> **이 문서는 사람이 정의한 시나리오 원본입니다. AI는 이 문서의 본문(0~7절)을 수정하지 않습니다.**
> - 생성 스크립트(`load-test/data-gen/`)를 보고 시나리오를 역으로 쓰거나 보완하지 않습니다. 스크립트에 있는 규칙이 여기 없으면 스크립트 쪽 불일치로 봅니다.
> - 시나리오 일치 여부는 결과 CSV 테스트로 확인합니다 (`docs/load-test/scenario-tests.md`).
> - 컬럼 단위 생성 규칙(값 범위, NULL 허용, UNIQUE, 코멘트)은 DDL 원본 `docs/load-test/schema.sql`을 따릅니다.
> - 규모 확대(member 500만)에 따른 예외는 맨 아래 **[규모 예외]** 절에만 적습니다.

---

- **시간 분포는 입력이 아니라 출력입니다.** 각 이벤트를 "부모 이벤트 + 지연"으로 생성하고, 현재 기준 24시간/7일/30일 비중은 생성 후 검증 지표로만 씁니다.
- **메시지 타입 비율도 입력이 아니라 출력입니다.** 방 등급과 상태 전이 규칙에서 자동으로 나옵니다.
- **파생 테이블은 원본에서 계산합니다.**

### 0. 먼저 고정할 전제

- **기준 시각:** `NOW`를 하나로 고정하고, 운영 기간 **D = 90일**로 둡니다. D가 길수록 오래된 데이터가 많아지고, 짧을수록 "최근 24시간 편중"이 커집니다.
- **만료 정책:** 파트너 요청은 7일, 운동 요청은 24시간으로 둡니다.
- **파트너 수 상한:** 회원당 활성 파트너 50명으로 두고, 초과 수락분은 EXPIRE로 돌립니다.
- **알림 저장:** 채팅 메시지 알림은 notification에 저장하지 않습니다(푸시 전용으로 가정).
- **삭제 기능:** 파트너 해제, 채팅방 나가기, 리뷰 삭제는 없다고 보고 `deleted_at`은 0%로 둡니다. member만 탈퇴로 `deleted_at`이 생깁니다.
- **리뷰:** history당 1건입니다.
- **생성 순서:** member → address / workout_time / term / member_image → workout_partner_request → workout_partner → chat_room / chat_participant → chat_message → workout_request → workout_history → review 계열 → 알림·통계 계열.

**시각 규칙(모든 시각은 부모보다 뒤)**

| 이벤트 | 규칙 |
| --- | --- |
| signup_at | 최근 30일 45% / 31~60일 33% / 61~90일 22% |
| 파트너 requested_at | signup 이후. 최근 7일 33% / 8~30일 37% / 31~90일 30% |
| responded_at | requested 후 1시간 이내 30% / 1~24시간 40% / 1~7일 30%. EXPIRE는 NULL(시스템 만료 가정) |
| chat_room 생성 | 수락 시각 |
| 메시지·운동 요청 시각 | 방 생성 이후 |
| scheduled_at | requested 후 6시간 이내 20% / 6~24시간 30% / 1~3일 35% / 3~7일 15% |
| completed_at | scheduled 후 1시간 이내 40% / 1~6시간 40% / 6~24시간 20% (NOW 이하) |
| review.posted_at | completed 후 24시간 이내 60% / 24~72시간 25% / 3~14일 15% (NOW 이하로 자름) |

**시간대(모든 이벤트에 공통 적용):** 평일 18~24시 40% / 평일 9~18시 20% / 주말 12~24시 25% / 기타 15%.

### 1. member 군 (member, address, workout_time, term, member_image)

**member 규모**

- 가입 완료 활성 회원을 10만 명으로 잡으면 전체 member는 16만 행입니다. 가입 완료 62.5%(10만) / 가입 미완료 19.2%(약 3.07만) / 탈퇴 18.3%(약 2.93만)입니다.
- 요청·채팅은 가입 완료 활성 회원만 생성합니다. 대신 탈퇴 회원 필터는 member 조회에서만 검증됩니다.
- 미완료 회원은 `signup_at`과 속성이 NULL이고 address도 없습니다.

**가입 완료 회원 속성**

- 실분포를 그대로 씁니다. 성별 80/20, 나이대 20대 50.4 / 30대 35.6 / 40대 6.7 / 10대 6.5 / 50대+ 0.8, provider 카카오 72.5 / 구글 14.6 / 애플 12.9 등입니다.
- 독립 추출하지 말고 이렇게 연결합니다.
    - 성별 → 키 → 체중(BMI) 순으로 조건부 생성하고, 주변 분포는 실분포에 맞춰 보정합니다.
    - 목적 → 스타일은 연관을 줍니다(예: 근력 증가 ↔ 중량/자극, 체중 감량 ↔ 유산소/균형). 기준은 실데이터 371명 교차표(스무딩)입니다.
- provider가 APPLE이면 fcm platform은 IOS로 둡니다.
- 인기도 `pop_j`는 회원 속성으로 하나 만들어 요청 수신, 찜, 신고에서 공유합니다. 분포는 2번 항목에 있습니다.
- `score`는 36 + 받은 리뷰 type 가산(GOOD +0.2 / NORMAL 0 / BAD −0.3)으로 계산합니다. 리뷰가 없으면 36입니다.
- 그 외: `role` ADMIN은 극소수, `intro` 채움 50%(가정)입니다.

**address**

- 가입 완료 회원당 1건, 서울 100%입니다. 정책 때문에 실데이터의 서울 49%는 쓰지 않습니다.
- 구 비율은 실측 서울 182명 70% + 균등 30%로 섞어 스무딩합니다. 서초구 8.4% 같은 값이 지인 계정 때문에 부풀었을 수 있습니다.
- 좌표는 구 중심에 가우시안 지터(σ 1.5~2km)를 주고 서울 경계로 자릅니다. 읍면동은 구당 10~25개 중 Zipf로 고릅니다.

**workout_time**

- 인당 슬롯 수는 1개 15% / 2개 25% / 3개 25% / 4개 20% / 5~6개 15%로 평균 3.0입니다.
- 슬롯은 실측 8개 슬롯 비율을 가중치로 비복원 추출합니다. 생성 후 마진이 실측과 맞는지 확인하세요.
- 약 30만 행입니다.

**term**

- 가입 완료 회원은 4건 모두 `is_agreed=true`입니다. 미완료 회원은 40%가 AGE_OVER_14만 있습니다.

**member_image**

- PROFILE은 가입 완료 회원의 85%가 1장(seq NULL)입니다.
- WORKOUT은 0장 45% / 1장 25% / 2장 15% / 3장 15%이고 seq는 100 단위입니다.
- `image`는 `member_image`와 1:1로 약 18.5만 행입니다. `deleted_at`은 5%입니다.

### 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건)

**보내는 쪽과 받는 쪽**

- **발송:** 회원별 가중치를 로그정규(σ=1)로 줍니다. 상위 10%가 약 40%를 보냅니다.
- **수신 편중:** 고정 ×10 대신 Zipf(s≈0.8)를 쓰고 상한 clamp를 겁니다. 그러면 상위 1%가 약 30~35%, 상위 10%가 약 60%를 받습니다. 지금의 “10% ×10"과 헤드 비중은 비슷한데, 롱테일이 생겨서 한 회원이 수천 건을 받는 핫 키 케이스가 나옵니다.
- **최종 가중치:** `pop_j × 거리 × 나이대 × 목적 × 스타일 × 경력 × 성별`입니다.
    - 거리: ×8 / ×4 / ×2 / ×1(기존 그대로)
    - 나이대: ×2 / ×1.5
    - 목적: ×1.5
    - 스타일: ×1.3
    - 경력: ×1.2
    - 성별(추가, 가정): 같은 성별 ×2
- **샘플링 방식:** 거리 구간을 먼저 뽑고(구간 내 후보 수 × 배수에 비례), 그 구간 안에서 뽑습니다. 그리드나 geohash 버킷을 쓰면 10만×10만 계산을 피합니다.
- 목적·스타일·경력 가중치(1.2~1.5)는 거리와 인기도에 눌려서 효과가 작습니다. 필터 선택도 테스트가 목적이면 마진 분포가 선택도를 결정합니다.

**상태**

- 응답 유형을 먼저 뽑습니다: 수락 35 / 거절 15 / 취소 5 / 무응답 45.
- 무응답은 요청 나이로 결정합니다. 7일 이내면 PENDING(15%), 아니면 EXPIRE(30%)입니다.
- 이 15:30 비율은 최근 7일 요청 비중(약 1/3)과 연동됩니다. 둘을 따로 정하면 어긋나니, 시각 분포를 맞추는 쪽이 낫습니다.

**제약**

- 같은 쌍(from, to)에는 PENDING이나 ACCEPT 활성 요청이 1건만 허용합니다.
- REJECT/CANCEL/EXPIRE 이후 재요청은 쌍당 최대 2회입니다.
- 반대 방향 동시 PENDING은 금지합니다.
- ACCEPT는 `workout_partner`의 `UNIQUE(one, two, _active_check)`를 지켜야 합니다.
- `content` 6종은 TOGETHER 25 / LIGHT 25 / BURN 15 / ONE_MORE_SET 15 / CHALLENGE 10 / SEAT 10 그대로입니다.

**파생**

- workout_partner는 ACCEPT 약 35만 건에서 나오고, `member_one_id < member_two_id`를 보장합니다.
- chat_room은 PRIVATE 100%, 1:1로 약 35만 개입니다. chat_participant는 방당 2행(약 70만)입니다.
- 회원당 평균 7개 방입니다. 상한 50이 인기 회원의 방 수를 제한합니다.

### 3. chat_message

**방 등급**

| 등급 | 방 비율 | TEXT 건수 | 운동 요청 |
| --- | --- | --- | --- |
| 휴면 | 30% | 0~2 | 0 |
| 저활성 | 35% | 3~10 | 0~1 |
| 중활성 | 25% | 11~40 | 1~3 |
| 고활성 | 9% | 41~200 | 3~10 |
| 초고활성 | 1% | 201~2,000 | 10~30 |

- 등급 안의 값은 로그균등으로 뽑습니다. 균등으로 뽑으면 초고활성 평균이 약 1,100건이 되어 분포가 달라집니다.
- 방 나이로 clamp합니다. 생성 7일 미만인 방은 고활성 이상이 될 수 없습니다.
- 시간은 이렇게 둡니다.
    - 휴면과 저활성은 방 생성 후 7일 안에 몰립니다.
    - 중활성 이상은 NOW까지 이어지고 최근 가중입니다.
- 발화자는 A:B = 60:40 정도의 군집으로 둡니다.

**타입 비율은 산출값입니다.** 위 설정으로 계산하면 방 35만 개 기준 대략 이렇게 나옵니다.

- TEXT 약 868만 건(약 89%)
- WORKOUT_REQUEST 약 48만 건(약 5%)
- NOTICE 약 62만 건(약 6%)

상위 10% 방이 TEXT의 약 2/3를 차지합니다. 이 숫자는 로그균등과 위 중간값을 가정한 근사치입니다.

**content**

- TEXT: 1~10자 40% / 11~40자 40% / 41~200자 17% / 201~1,000자 3%
- WR과 NOTICE: NULL이나 짧은 템플릿
- `send_at = created_at`
- NOTICE는 `member_id`가 NULL입니다.
- `chat_room.last_message_at`은 방의 최신 `send_at`입니다. 메시지가 없으면 NULL입니다.

**message_read_status**

- 행은 (메시지 × 수신자 1명)입니다. 1:1 방이라 TEXT와 WR 합계인 약 916만 행이고, NOTICE는 제외합니다.
- “85% 전부 읽음 / 15% 안 읽음 있음”의 단위는 **(방, 회원) 쌍**입니다. 70만 쌍 중 약 10.5만 쌍에 안 읽음이 있습니다.
- 안 읽은 개수 U는 1~3개 60% / 4~20개 30% / 21개+ 10%입니다. U는 상대가 보낸 메시지 수를 넘을 수 없습니다(휴면과 저활성 방은 자연히 작음).
- 안 읽음은 방의 **가장 최근 메시지 U개**에만 둡니다. 마지막 메시지가 최근일수록 확률을 높이되 전체 15%가 되게 보정합니다.

### 4. workout_request → chat_notice_message → workout_history

**workout_request**

- WORKOUT_REQUEST 메시지와 1:1이라 약 48만 건입니다.
- 상태는 기존 그대로입니다: COMPLETE 33 / EXPIRE 22 / REJECT 17 / ACCEPT 13 / CANCEL 11 / PENDING 4.
- PENDING은 24시간 이내 요청에서만 나옵니다. 무응답(PENDING+EXPIRE=26%) 중 최근 24시간 비중이 4/26이 되도록 시각 분포를 맞춥니다.
- ACCEPT는 `scheduled_at`이 아직 안 지난 요청에서만 나옵니다. 수락 경로(COMPLETE+ACCEPT 46%) 중 28%이므로 위 `scheduled_at` 지연 분포로 맞춥니다. 오래된 ACCEPT를 허용하면 앱이 실제로 그런지 먼저 확인하세요.
- EXPIRE와 CANCEL은 수락 전에만 일어납니다.
- `location`은 거주 구 기반 장소 풀(구당 30~50개)을 Zipf로 고릅니다.

**workout_request_snapshot**

- 상태 변경 시 1건씩 쌓는다고 가정하면 요청당 약 2.3행, 약 110만 행입니다.

**chat_notice_message**

- 전이 1건당 1행이라 요청 100건당 129행입니다.
- type 비율은 ACCEPT 35.7 / COMPLETE 25.6 / EXPIRE 17.1 / REJECT 13.2 / CANCEL 8.5입니다.
- COMPLETE만 `workout_history_id`를 채웁니다.

**workout_history**

- COMPLETE 건수와 같아서 약 15.9만 행이고, `member_one_id < member_two_id`입니다.
- `completed_at`은 위 시각 규칙을 따릅니다.

### 5. 리뷰 계열

- **작성률 30%의 분모:** 14일 이상 지난 history 기준으로 정의합니다. 최근 history는 작성 가능 시점이 안 지나서 실효 작성률이 낮게 나옵니다.
- **건수:** 리뷰 약 4.8만 건이고, 작성자는 두 회원 중 50:50입니다.
- **type/score:** GOOD 75 / NORMAL 18 / BAD 7, score는 GOOD 80~100 / NORMAL 40~70 / BAD 0~30입니다.
- **나머지 비율:** `is_private` 15%, content 60%(길이 10~50자 60 / 50~200자 30 / 200~500자 10), `deleted_at` 0%입니다.
- **review_tag_relation:** 리뷰당 태그 수는 0개 15 / 1개 20 / 2개 25 / 3개 20 / 4개 12 / 5개 8로 평균 2.18개, 약 10.4만 행입니다.
    - BAD 리뷰는 부정 태그 풀(없으면 0개 확률 상향), GOOD은 긍정 태그 풀에서 뽑습니다.
    - 태그 선택은 카테고리 안에서 Zipf로, 상위 3개가 약 50%입니다.
- **review_tag_count:** `review_tag_relation`을 (받은 회원, 태그)로 집계한 값입니다.
- **review_reminder_log:** `completed_at + 24시간`에 리뷰가 없는 history마다 1행입니다(`sent_at = completed + 24h`). 24시간 안 리뷰가 18%이므로 대상 약 82%, 약 13만 행입니다.
- **마스터:** `review_category` 5~6개 × `review_tag` 카테고리당 4~6개이고, seq는 100 단위입니다.

### 6. notification (약 375만 행, 이벤트에서 파생)

| type | 행 수 | 비중 |
| --- | --- | --- |
| WORKOUT_PARTNER_REQUEST (수신자) | 100만 | 26.7% |
| WORKOUT_PARTNER_ACCEPT (양측) | 70만 | 18.7% |
| WORKOUT_PARTNER_REJECT (신청자) | 15만 | 4.0% |
| WORKOUT_REQUEST (수신자) | 48만 | 12.8% |
| WORKOUT_REQUEST_ACCEPT (양측) | 44만 | 11.7% |
| WORKOUT_REQUEST_REJECT (거절·취소·만료 양측) | 48만 | 12.8% |
| WORKOUT_COMPLETE (양측) | 32만 | 8.5% |
| REVIEW_RECEIVE (수신자) | 5만 | 1.3% |
| REVIEW_REQUEST (미작성자) | 13만 | 3.5% |

- 파트너 취소와 만료는 알림이 없습니다.
- 운동 요청 거절·취소·만료를 REJECT 타입 하나로 묶은 건 가정입니다(타입이 9개뿐이라서). 별도 타입이 있으면 분리하세요.
- `sent_at`은 이벤트 시각입니다.
- 읽음률은 24시간 이내 40% / 1~7일 75% / 7일+ 95%이고, `deleted_at`은 0%입니다.
- 인기 회원이 받는 알림은 요청 수에 비례해 자연히 몰립니다.

### 7. 나머지 테이블 (저볼륨·운영성)

| 테이블 | 건수 | 비율·편중 |
| --- | --- | --- |
| refresh_token | 가입 완료 회원 평균 2.5행 | 기기 1개 80 / 2개 18 / 3개 2. 회원·기기당 ACTIVE 최대 1건, 나머지 REVOKED, `expires_at`(created+30일 가정)이 지난 ACTIVE는 EXPIRED |
| fcm_token | 가입 완료 회원의 90% | 기기당 ACTIVE 1건. platform ANDROID 60 / IOS 40 (APPLE 로그인은 IOS). status ACTIVE 85 / INVALID 10 / REVOKED 5 |
| favorite | 약 30만 | 회원당 찜 수 로그정규(40% 0건). 대상은 `pop_j` 공유. UNIQUE(from, to) |
| report + member_report / chat_room_report | 약 1,000 | MEMBER 70 / CHAT_ROOM 30. 대상은 인기 회원·초고활성 방 쪽 편중. 신고자는 해당 방 참여자. description 50% |
| report_reason, member_withdraw_reason | 마스터 각 5~8개 | 탈퇴 사유는 Zipf, 1위 약 35% |
| api_stat | 약 60 엔드포인트 × 90일 | 상위 5개 엔드포인트가 약 70%. 최근일수록 증가 |
| active_member_stat | 일별 DAU 합 (약 100만 행 규모) | DAU는 활성 회원의 15~20%, 최근일수록 증가. 활동 이벤트가 있는 회원 + 추가분, 파워 유저 10%가 활동일의 50% |
| banner | 1~3 | APP_FEEDBACK 1개 ACTIVE |
| banner_dismiss_log, recommendation_app_feedback_dismiss_log | 대상 회원의 40% / 30% | `expires_at`은 created + 7일(정책값으로 교체) |
| app_feedback | 가입 완료 회원의 5% | rating 5점 40 / 4점 30 / 3점 15 / 2점 8 / 1점 7. coupon_status NOT_ELIGIBLE 20 / PENDING 30 / ISSUED 50. NOT_ELIGIBLE이면 phone_number NULL, `is_privacy_agreed=false` |
| workout_reward_claim | 자격 회원의 20% | `workout_count`는 회원의 실제 완료 수와 일치(임계값 이상만 신청). coupon_type BAEMIN 30 / NAVER_PAY 25 / STARBUCKS 20 / COUPANG 10 / GS25 10 / EMART 5. status PENDING 25 / ISSUED 75 |
| image | member_image와 1:1 | URL은 100~200자 |

---

## [규모 예외] member 500만 생성 시 (`member_data.py`)

> 사용자 결정(2026-12-20)으로 추가된 절입니다. 위 본문의 규칙은 바꾸지 않고, 규모 때문에 **행을 만들지 않는 항목**만 적습니다.

- **규모:** 위 본문의 건수(활성 10만, 요청 100만 등)는 비율 기준값입니다. `member_data.py`는 활성 회원 312.5만(member 500만)으로 같은 비율을 확대합니다.
- **행 생성 제외:**
  - `chat_message`의 TEXT 행
  - `message_read_status`의 TEXT분 (WORKOUT_REQUEST분은 생성)
  - `notification` 테이블 전체
- **제외 항목의 처리:** TEXT는 방별 건수만 계산해 방 등급, `chat_room.last_message_at` 산정에 사용합니다. 시나리오 검증은 행 대신 이 계산값으로 합니다.
