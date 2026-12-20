# 시나리오 ↔ 테스트 추적 매트릭스 (`docs/load-test/trace-matrix.md`)

> **자동 생성 파일입니다. 직접 수정하지 마세요.** 원본: `scenario.md`(조건·태그), `scenario-tests.md`(테스트)
> 재생성: `python load-test/script/trace_matrix.py`

조건 142개 중 테스트 연결 106개 / 테스트 122개 중 시나리오 연결 111개

---

## 1. 조건 → 테스트


### 0. 먼저 고정할 전제

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 19 | 기준 시각: `NOW`를 하나로 고정하고, 운영 기간 D = 90일로 둡니다. D가 길수록 오래된 데이터가 많아지고, 짧을수록 "최근 24시간 편중"이 커집니다. | T0-01 | 모든 테이블의 모든 datetime ≤ NOW, ≥ NOW−90일 (member.created_at 포함) | 불변식 |
| 20 | 만료 정책: 파트너 요청은 7일, 운동 요청은 24시간으로 둡니다. | T2-05 | PENDING은 모두 requested_at이 NOW−7일 이내, EXPIRE는 모두 7일 초과 | 불변식 |
|  | 〃 | T4-03 | PENDING은 모두 requested_at이 NOW−24h 이내, EXPIRE는 모두 24h 초과 | 불변식 |
| 21 | 파트너 수 상한: 회원당 활성 파트너 50명으로 두고, 초과 수락분은 EXPIRE로 돌립니다. | T2-10 | 회원당 활성 파트너(workout_partner) ≤ 50 | 불변식 |
|  | 〃 | T2-11 | 상한 초과로 돌린 수락은 EXPIRE (PENDING 아님) | 불변식 |
| 22 | 알림 저장: 채팅 메시지 알림은 notification에 저장하지 않습니다(푸시 전용으로 가정). | T6-01 | notification.csv 없음 (규모 예외) | 불변식 |
| 23 | 삭제 기능: 파트너 해제, 채팅방 나가기, 리뷰 삭제는 없다고 보고 `deleted_at`은 0%로 둡니다. member만 탈퇴로 `deleted_at`이 생깁니다. | T0-02 | member 외 모든 테이블 `deleted_at` NULL 100% (image 제외, T1-23 참조) | 불변식 |
| 24 | 리뷰: history당 1건입니다. | T5-01 | history당 review 최대 1건 | 불변식 |
| 27 | 시각 규칙(모든 시각은 부모보다 뒤) | T0-03 | 자식 시각 ≥ 부모 시각: signup ≤ partner requested ≤ responded = chat_room.created ≤ 메시지·운동요청 시각 ≤ scheduled ≤ completed ≤ review.posted | 불변식 |
| 31 | 이벤트: signup_at / 규칙: 최근 30일 45% / 31~60일 33% / 61~90일 22% | T0-04 | 가입 시점: 최근 30일 45 / 31~60일 33 / 61~90일 22 | 비율 |
|  | 〃 | T0-12 | 부모 없이 정해지는 시각(member.signup_at, 파트너 요청 requested_at, 운동 요청 requested_at): 평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15. 응답·완료·리뷰 등 "부모 + 지연" 시각은 대상 아님 (사용자 결정 2026-12-20) | 비율 |
| 32 | 이벤트: 파트너 requested_at / 규칙: signup 이후. 최근 7일 33% / 8~30일 37% / 31~90일 30% | T0-05 | 최근 7일 33 / 8~30일 37 / 31~90일 30 | 비율 |
|  | 〃 | T0-12 | 부모 없이 정해지는 시각(member.signup_at, 파트너 요청 requested_at, 운동 요청 requested_at): 평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15. 응답·완료·리뷰 등 "부모 + 지연" 시각은 대상 아님 (사용자 결정 2026-12-20) | 비율 |
| 33 | 이벤트: responded_at / 규칙: requested 후 1시간 이내 30% / 1~24시간 40% / 1~7일 30%. EXPIRE는 NULL(시스템 만료 가정) | T0-06 | requested 후 ≤1h 30 / 1~24h 40 / 1~7일 30 (응답 있는 건만) | 비율 |
|  | 〃 | T0-07 | EXPIRE 상태면 responded_at NULL | 불변식 |
| 34 | 이벤트: chat_room 생성 / 규칙: 수락 시각 | T0-08 | chat_room.created_at = 대응 ACCEPT 요청의 responded_at | 불변식 |
| 35 | 이벤트: 메시지·운동 요청 시각 / 규칙: 방 생성 이후 | T0-03 | 자식 시각 ≥ 부모 시각: signup ≤ partner requested ≤ responded = chat_room.created ≤ 메시지·운동요청 시각 ≤ scheduled ≤ completed ≤ review.posted | 불변식 |
|  | 〃 | T0-12 | 부모 없이 정해지는 시각(member.signup_at, 파트너 요청 requested_at, 운동 요청 requested_at): 평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15. 응답·완료·리뷰 등 "부모 + 지연" 시각은 대상 아님 (사용자 결정 2026-12-20) | 비율 |
| 36 | 이벤트: scheduled_at / 규칙: requested 후 6시간 이내 20% / 6~24시간 30% / 1~3일 35% / 3~7일 15% | T0-09 | requested 후 ≤6h 20 / 6~24h 30 / 1~3일 35 / 3~7일 15 | 비율 |
| 37 | 이벤트: completed_at / 규칙: scheduled 후 1시간 이내 40% / 1~6시간 40% / 6~24시간 20% (NOW 이하) | T0-10 | scheduled 후 ≤1h 40 / 1~6h 40 / 6~24h 20 | 비율 |
| 38 | 이벤트: review.posted_at / 규칙: completed 후 24시간 이내 60% / 24~72시간 25% / 3~14일 15% (NOW 이하로 자름) | T0-11 | completed 후 ≤24h 60 / 24~72h 25 / 3~14일 15 (NOW로 잘린 건 제외하고 계산) | 비율 |
| 40 | 시간대(모든 이벤트에 공통 적용): 평일 18~24시 40% / 평일 9~18시 20% / 주말 12~24시 25% / 기타 15%. | T0-12 | 부모 없이 정해지는 시각(member.signup_at, 파트너 요청 requested_at, 운동 요청 requested_at): 평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15. 응답·완료·리뷰 등 "부모 + 지연" 시각은 대상 아님 (사용자 결정 2026-12-20) | 비율 |

### 1. member 군 (member, address, workout_time, term, member_image)

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 46 | [member 규모] 가입 완료 활성 회원을 10만 명으로 잡으면 전체 member는 16만 행입니다. 가입 완료 62.5%(10만) / 가입 미완료 19.2%(약 3.07만) / 탈퇴 18.3%(약 2.93만)입니다. | T1-01 | member 상태 비율: 활성 62.5 / 미완료 19.2 / 탈퇴 18.3 | 비율 |
| 47 | [member 규모] 요청·채팅은 가입 완료 활성 회원만 생성합니다. 대신 탈퇴 회원 필터는 member 조회에서만 검증됩니다. | T1-04 | 파트너 요청·채팅·운동 요청의 회원은 모두 활성 회원 | 불변식 |
| 48 | [member 규모] 미완료 회원은 `signup_at`과 속성이 NULL이고 address도 없습니다. | T1-02 | 미완료 회원: signup_at·gender·birthday·height·weight·goal·style·experience·nickname 전부 NULL | 불변식 |
|  | 〃 | T1-03 | 미완료 회원의 address 0건 | 불변식 |
| 52 | [가입 완료 회원 속성] 실분포를 그대로 씁니다. 성별 80/20, 나이대 20대 50.4 / 30대 35.6 / 40대 6.7 / 10대 6.5 / 50대+ 0.8, provider 카카오 72.5 / 구글 14.6 / 애플 12.9 등입니다. | T1-05 | 성별 남 80 / 여 20 | 비율 |
|  | 〃 | T1-06 | 나이대 20대 50.4 / 30대 35.6 / 40대 6.7 / 10대 6.5 / 50대+ 0.8 (birthday 기준, NOW 시점 나이) | 비율 |
|  | 〃 | T1-07 | provider KAKAO 72.5 / GOOGLE 14.6 / APPLE 12.9 | 비율 |
| 54 | [가입 완료 회원 속성] 성별 → 키 → 체중(BMI) 순으로 조건부 생성하고, 주변 분포는 실분포에 맞춰 보정합니다. | T1-08 | 키가 성별에 따라 다름(남 평균 > 여 평균), 체중이 키와 양의 상관 | 산출 |
| 55 | [가입 완료 회원 속성] 목적 → 스타일은 연관을 줍니다(예: 근력 증가 ↔ 중량/자극, 체중 감량 ↔ 유산소/균형). 기준은 실데이터 371명 교차표(스무딩)입니다. | T1-09 | 목적 × 스타일 교차표가 독립이 아님 (카이제곱 검정 p < 0.01) | 불변식 |
| 56 | [가입 완료 회원 속성] provider가 APPLE이면 fcm platform은 IOS로 둡니다. | T1-10 | APPLE 회원의 fcm_token.platform = IOS 100% | 불변식 |
| 57 | [가입 완료 회원 속성] 인기도 `pop_j`는 회원 속성으로 하나 만들어 요청 수신, 찜, 신고에서 공유합니다. 분포는 2번 항목에 있습니다. | T2-02 | 수신 상위 1%가 30~35%, 상위 10%가 약 60% | 비율 |
|  | 〃 | T7-07 | 찜 대상이 인기 회원으로 편중 (pop 상위 10%가 무작위 대비 높은 비중) | 산출 |
| 58 | [가입 완료 회원 속성] `score`는 36 + 받은 리뷰 type 가산(GOOD +0.2 / NORMAL 0 / BAD −0.3)으로 계산합니다. 리뷰가 없으면 36입니다. | T1-11 | member.score = 36 + Σ(받은 리뷰 GOOD +0.2 / NORMAL 0 / BAD −0.3), 리뷰 없으면 36 | 불변식 |
| 59 | [가입 완료 회원 속성] 그 외: `role` ADMIN은 극소수, `intro` 채움 50%(가정)입니다. | T1-12 | role ADMIN 극소수(1건 이상, 0.1% 미만) | 불변식 |
|  | 〃 | T1-13 | intro 채움 50% (가입 완료 회원 기준) | 비율 |
| 63 | [address] 가입 완료 회원당 1건, 서울 100%입니다. 정책 때문에 실데이터의 서울 49%는 쓰지 않습니다. | T1-14 | 가입 완료 회원당 address 정확히 1건 | 불변식 |
|  | 〃 | T1-15 | si_do 서울 100% | 불변식 |
| 64 | [address] 구 비율은 실측 서울 182명 70% + 균등 30%로 섞어 스무딩합니다. 서초구 8.4% 같은 값이 지인 계정 때문에 부풀었을 수 있습니다. | T1-16 | 구 비율 = 실측 182명 70% + 균등 30% 혼합 (서초 상위 등) | 비율 |
| 65 | [address] 좌표는 구 중심에 가우시안 지터(σ 1.5~2km)를 주고 서울 경계로 자릅니다. 읍면동은 구당 10~25개 중 Zipf로 고릅니다. | T1-17 | 좌표가 서울 경계 안, 해당 구 중심에서 대부분 수 km 이내 | 불변식 |
|  | 〃 | T1-18 | 구당 읍면동 종류 10~25개 | 불변식 |
| 69 | [workout_time] 인당 슬롯 수는 1개 15% / 2개 25% / 3개 25% / 4개 20% / 5~6개 15%로 평균 3.0입니다. | T1-19 | 인당 슬롯 수 1개 15 / 2개 25 / 3개 25 / 4개 20 / 5~6개 15, 평균 약 3.0 | 비율 |
| 70 | [workout_time] 슬롯은 실측 8개 슬롯 비율을 가중치로 비복원 추출합니다. 생성 후 마진이 실측과 맞는지 확인하세요. | T1-20 | 회원당 슬롯 중복 없음 (비복원) | 불변식 |
| 71 | [workout_time] 약 30만 행입니다. | T1-19 | 인당 슬롯 수 1개 15 / 2개 25 / 3개 25 / 4개 20 / 5~6개 15, 평균 약 3.0 | 비율 |
| 75 | [term] 가입 완료 회원은 4건 모두 `is_agreed=true`입니다. 미완료 회원은 40%가 AGE_OVER_14만 있습니다. | T1-21 | 가입 완료 회원: 4개 약관 모두 is_agreed=true | 불변식 |
|  | 〃 | T1-22 | 미완료 회원: 40%가 AGE_OVER_14 1건만, 나머지 60%는 0건 | 비율 |
| 79 | [member_image] PROFILE은 가입 완료 회원의 85%가 1장(seq NULL)입니다. | T1-23 | PROFILE: 가입 완료 회원의 85%가 1장, seq NULL | 비율 / 불변식 |
| 80 | [member_image] WORKOUT은 0장 45% / 1장 25% / 2장 15% / 3장 15%이고 seq는 100 단위입니다. | T1-24 | WORKOUT 장수 0장 45 / 1장 25 / 2장 15 / 3장 15, seq 100·200·300 | 비율 / 불변식 |
| 81 | [member_image] `image`는 `member_image`와 1:1로 약 18.5만 행입니다. `deleted_at`은 5%입니다. | T1-25 | image와 member_image 1:1 | 불변식 |
|  | 〃 | T1-26 | image.deleted_at 5% | 비율 |

### 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건)

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 87 | [보내는 쪽과 받는 쪽] 발송: 회원별 가중치를 로그정규(σ=1)로 줍니다. 상위 10%가 약 40%를 보냅니다. | T2-01 | 발송 상위 10% 회원이 요청의 약 40% | 비율 |
| 88 | [보내는 쪽과 받는 쪽] 수신 편중: 고정 ×10 대신 Zipf(s≈0.8)를 쓰고 상한 clamp를 겁니다. 그러면 상위 1%가 약 30~35%, 상위 10%가 약 60%를 받습니다. 지금의 “10% ×10"과 헤드 비중은 비슷한데, 롱테일이 생겨서 한 회원이 수천 건을 받는 핫 키 케이스가 나옵니다. | T2-02 | 수신 상위 1%가 30~35%, 상위 10%가 약 60% | 비율 |
| 89 | [보내는 쪽과 받는 쪽] 최종 가중치: `pop_j × 거리 × 나이대 × 목적 × 스타일 × 경력 × 성별`입니다. | T2-03 | 같은 구/인접 구 요청 비중이 무작위 대비 높음, 같은 성별 비중이 무작위 대비 높음 | 산출 |
| 90 | [보내는 쪽과 받는 쪽] 거리: ×8 / ×4 / ×2 / ×1(기존 그대로) | T2-03 | 같은 구/인접 구 요청 비중이 무작위 대비 높음, 같은 성별 비중이 무작위 대비 높음 | 산출 |
| 95 | [보내는 쪽과 받는 쪽] 성별(추가, 가정): 같은 성별 ×2 | T2-03 | 같은 구/인접 구 요청 비중이 무작위 대비 높음, 같은 성별 비중이 무작위 대비 높음 | 산출 |
| 101 | [상태] 응답 유형을 먼저 뽑습니다: 수락 35 / 거절 15 / 취소 5 / 무응답 45. | T2-04 | ACCEPT 35 / REJECT 15 / CANCEL 5 / PENDING 15 / EXPIRE 30 | 비율 |
| 102 | [상태] 무응답은 요청 나이로 결정합니다. 7일 이내면 PENDING(15%), 아니면 EXPIRE(30%)입니다. | T2-04 | ACCEPT 35 / REJECT 15 / CANCEL 5 / PENDING 15 / EXPIRE 30 | 비율 |
|  | 〃 | T2-05 | PENDING은 모두 requested_at이 NOW−7일 이내, EXPIRE는 모두 7일 초과 | 불변식 |
| 107 | [제약] 같은 쌍(from, to)에는 PENDING이나 ACCEPT 활성 요청이 1건만 허용합니다. | T2-06 | 같은 쌍(from, to)에 PENDING·ACCEPT 활성 요청 최대 1건 | 불변식 |
| 108 | [제약] REJECT/CANCEL/EXPIRE 이후 재요청은 쌍당 최대 2회입니다. | T2-07 | 같은 쌍의 재요청(REJECT/CANCEL/EXPIRE 이후) 최대 2회 → 쌍당 요청 최대 3건 | 불변식 |
| 109 | [제약] 반대 방향 동시 PENDING은 금지합니다. | T2-08 | 반대 방향 동시 PENDING 없음 | 불변식 |
| 110 | [제약] ACCEPT는 `workout_partner`의 `UNIQUE(one, two, _active_check)`를 지켜야 합니다. | T2-13 | workout_partner (one, two) 중복 없음 | 불변식 |
| 111 | [제약] `content` 6종은 TOGETHER 25 / LIGHT 25 / BURN 15 / ONE_MORE_SET 15 / CHALLENGE 10 / SEAT 10 그대로입니다. | T2-09 | content 비율 TOGETHER 25 / LIGHT 25 / BURN 15 / ONE_MORE_SET 15 / CHALLENGE 10 / SEAT 10 | 비율 |
| 115 | [파생] workout_partner는 ACCEPT 약 35만 건에서 나오고, `member_one_id < member_two_id`를 보장합니다. | T2-12 | workout_partner 건수 = ACCEPT 요청 건수, member_one_id < member_two_id | 불변식 |
| 116 | [파생] chat_room은 PRIVATE 100%, 1:1로 약 35만 개입니다. chat_participant는 방당 2행(약 70만)입니다. | T2-14 | chat_room 건수 = workout_partner 건수, type PRIVATE 100% | 불변식 |
|  | 〃 | T2-15 | chat_participant 방당 정확히 2행, 두 회원이 workout_partner 쌍과 일치 | 불변식 |
| 117 | [파생] 회원당 평균 7개 방입니다. 상한 50이 인기 회원의 방 수를 제한합니다. | T2-16 | 활성 회원당 평균 방 수 약 7 | 산출 |
|  | 〃 | T2-10 | 회원당 활성 파트너(workout_partner) ≤ 50 | 불변식 |

### 3. chat_message

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 125 | [방 등급] 등급: 휴면 / 방 비율: 30% / TEXT 건수: 0~2 / 운동 요청: 0 | T3-01 | 방별 TEXT 건수 분포가 등급 비율(30/35/25/9/1)·구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)과 일치 | 제외 (행 없음) |
|  | 〃 | T3-02 | 방별 운동 요청 수 구간: 휴면 0 / 저 0~1 / 중 1~3 / 고 3~10 / 초고 10~30 (방당 WR 수 분포로 확인) | 비율 |
| 126 | [방 등급] 등급: 저활성 / 방 비율: 35% / TEXT 건수: 3~10 / 운동 요청: 0~1 | T3-01 | 방별 TEXT 건수 분포가 등급 비율(30/35/25/9/1)·구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)과 일치 | 제외 (행 없음) |
|  | 〃 | T3-02 | 방별 운동 요청 수 구간: 휴면 0 / 저 0~1 / 중 1~3 / 고 3~10 / 초고 10~30 (방당 WR 수 분포로 확인) | 비율 |
| 127 | [방 등급] 등급: 중활성 / 방 비율: 25% / TEXT 건수: 11~40 / 운동 요청: 1~3 | T3-01 | 방별 TEXT 건수 분포가 등급 비율(30/35/25/9/1)·구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)과 일치 | 제외 (행 없음) |
|  | 〃 | T3-02 | 방별 운동 요청 수 구간: 휴면 0 / 저 0~1 / 중 1~3 / 고 3~10 / 초고 10~30 (방당 WR 수 분포로 확인) | 비율 |
| 128 | [방 등급] 등급: 고활성 / 방 비율: 9% / TEXT 건수: 41~200 / 운동 요청: 3~10 | T3-01 | 방별 TEXT 건수 분포가 등급 비율(30/35/25/9/1)·구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)과 일치 | 제외 (행 없음) |
|  | 〃 | T3-02 | 방별 운동 요청 수 구간: 휴면 0 / 저 0~1 / 중 1~3 / 고 3~10 / 초고 10~30 (방당 WR 수 분포로 확인) | 비율 |
| 129 | [방 등급] 등급: 초고활성 / 방 비율: 1% / TEXT 건수: 201~2,000 / 운동 요청: 10~30 | T3-01 | 방별 TEXT 건수 분포가 등급 비율(30/35/25/9/1)·구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)과 일치 | 제외 (행 없음) |
|  | 〃 | T3-02 | 방별 운동 요청 수 구간: 휴면 0 / 저 0~1 / 중 1~3 / 고 3~10 / 초고 10~30 (방당 WR 수 분포로 확인) | 비율 |
| 131 | [방 등급] 등급 안의 값은 로그균등으로 뽑습니다. 균등으로 뽑으면 초고활성 평균이 약 1,100건이 되어 분포가 달라집니다. | T3-01 | 방별 TEXT 건수 분포가 등급 비율(30/35/25/9/1)·구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)과 일치 | 제외 (행 없음) |
| 132 | [방 등급] 방 나이로 clamp합니다. 생성 7일 미만인 방은 고활성 이상이 될 수 없습니다. | T3-03 | 생성 7일 미만 방은 운동 요청 수가 중활성 상한(3) 이하 | 불변식 |
| 136 | [방 등급] 발화자는 A:B = 60:40 정도의 군집으로 둡니다. | T3-04 | 방 안 TEXT 발화자 A:B ≈ 60:40 | 제외 (행 없음) |
| 138 | [방 등급] 타입 비율은 산출값입니다. 위 설정으로 계산하면 방 35만 개 기준 대략 이렇게 나옵니다. | T3-05 | TEXT 89 / WR 5 / NOTICE 6 | 제외 (행 없음) |
| 140 | [방 등급] TEXT 약 868만 건(약 89%) | T3-05 | TEXT 89 / WR 5 / NOTICE 6 | 제외 (행 없음) |
| 141 | [방 등급] WORKOUT_REQUEST 약 48만 건(약 5%) | T3-05 | TEXT 89 / WR 5 / NOTICE 6 | 제외 (행 없음) |
| 142 | [방 등급] NOTICE 약 62만 건(약 6%) | T3-05 | TEXT 89 / WR 5 / NOTICE 6 | 제외 (행 없음) |
| 148 | [content] TEXT: 1~10자 40% / 11~40자 40% / 41~200자 17% / 201~1,000자 3% | T3-06 | TEXT 길이 1~10 40 / 11~40 40 / 41~200 17 / 201~1000 3 | 제외 (행 없음) |
| 150 | [content] `send_at = created_at` | T3-07 | sent_at = created_at | 불변식 |
| 151 | [content] NOTICE는 `member_id`가 NULL입니다. | T3-08 | NOTICE의 member_id NULL, 그 외 NOT NULL | 불변식 |
| 152 | [content] `chat_room.last_message_at`은 방의 최신 `send_at`입니다. 메시지가 없으면 NULL입니다. | T3-10 | chat_room.last_message_at = 방의 최신 sent_at (생성된 WR·NOTICE보다 같거나 늦음), 메시지 없으면 NULL | 불변식 |
| 156 | [message_read_status] 행은 (메시지 × 수신자 1명)입니다. 1:1 방이라 TEXT와 WR 합계인 약 916만 행이고, NOTICE는 제외합니다. | T3-11 | 행 = (TEXT+WR 메시지 × 수신자 1명), NOTICE 행 없음, 수신자 ≠ 발신자이고 방 참여자 | 불변식 (WR분만) |
| 157 | [message_read_status] “85% 전부 읽음 / 15% 안 읽음 있음”의 단위는 (방, 회원) 쌍입니다. 70만 쌍 중 약 10.5만 쌍에 안 읽음이 있습니다. | T3-12 | 안 읽음이 있는 (방, 회원) 쌍 약 15% | 제외 (TEXT 없이 산출 불가, 리포트만) |
| 158 | [message_read_status] 안 읽은 개수 U는 1~3개 60% / 4~20개 30% / 21개+ 10%입니다. U는 상대가 보낸 메시지 수를 넘을 수 없습니다(휴면과 저활성 방은 자연히 작음). | T3-14 | U 분포 1~3 60 / 4~20 30 / 21+ 10 | 제외 (리포트만) |
| 159 | [message_read_status] 안 읽음은 방의 가장 최근 메시지 U개에만 둡니다. 마지막 메시지가 최근일수록 확률을 높이되 전체 15%가 되게 보정합니다. | T3-13 | 안 읽음은 해당 쌍의 가장 최근 메시지 U개에만 존재 (안 읽음 뒤에 읽음 없음) | 불변식 |

### 4. workout_request → chat_notice_message → workout_history

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 165 | [workout_request] WORKOUT_REQUEST 메시지와 1:1이라 약 48만 건입니다. | T4-01 | workout_request와 WORKOUT_REQUEST 메시지 1:1 (chat_message_id 유일, 타입 일치) | 불변식 |
| 166 | [workout_request] 상태는 기존 그대로입니다: COMPLETE 33 / EXPIRE 22 / REJECT 17 / ACCEPT 13 / CANCEL 11 / PENDING 4. | T4-02 | 상태 COMPLETE 33 / EXPIRE 22 / REJECT 17 / ACCEPT 13 / CANCEL 11 / PENDING 4 | 비율 |
| 167 | [workout_request] PENDING은 24시간 이내 요청에서만 나옵니다. 무응답(PENDING+EXPIRE=26%) 중 최근 24시간 비중이 4/26이 되도록 시각 분포를 맞춥니다. | T4-03 | PENDING은 모두 requested_at이 NOW−24h 이내, EXPIRE는 모두 24h 초과 | 불변식 |
| 168 | [workout_request] ACCEPT는 `scheduled_at`이 아직 안 지난 요청에서만 나옵니다. 수락 경로(COMPLETE+ACCEPT 46%) 중 28%이므로 위 `scheduled_at` 지연 분포로 맞춥니다. 오래된 ACCEPT를 허용하면 앱이 실제로 그런지 먼저 확인하세요. | T4-04 | ACCEPT는 모두 scheduled_at > NOW | 불변식 |
| 169 | [workout_request] EXPIRE와 CANCEL은 수락 전에만 일어납니다. | T4-09 | 상태 전이가 유효함 (PENDING→ACCEPT→COMPLETE, PENDING→REJECT/CANCEL/EXPIRE만), EXPIRE·CANCEL은 ACCEPT 이전에만 | 불변식 |
| 170 | [workout_request] `location`은 거주 구 기반 장소 풀(구당 30~50개)을 Zipf로 고릅니다. | T4-06 | location은 거주 구 기반 장소명, 구당 종류 30~50개 | 불변식 |
| 174 | [workout_request_snapshot] 상태 변경 시 1건씩 쌓는다고 가정하면 요청당 약 2.3행, 약 110만 행입니다. | T4-07 | 요청당 스냅샷 평균 약 2.3행, 첫 스냅샷은 PENDING | 산출 / 불변식 |
|  | 〃 | T4-08 | 마지막 스냅샷 status = workout_request.status | 불변식 |
| 178 | [chat_notice_message] 전이 1건당 1행이라 요청 100건당 129행입니다. | T4-10 | 상태 전이 1건당 notice 1행, 요청 100건당 약 129행 | 불변식 / 산출 |
| 179 | [chat_notice_message] type 비율은 ACCEPT 35.7 / COMPLETE 25.6 / EXPIRE 17.1 / REJECT 13.2 / CANCEL 8.5입니다. | T4-11 | type 비율 ACCEPT 35.7 / COMPLETE 25.6 / EXPIRE 17.1 / REJECT 13.2 / CANCEL 8.5 | 비율 |
| 180 | [chat_notice_message] COMPLETE만 `workout_history_id`를 채웁니다. | T4-12 | COMPLETE만 workout_history_id NOT NULL, 그 history와 같은 방 | 불변식 |
| 184 | [workout_history] COMPLETE 건수와 같아서 약 15.9만 행이고, `member_one_id < member_two_id`입니다. | T4-13 | history 건수 = COMPLETE 요청 건수, 1:1 | 불변식 |
|  | 〃 | T4-14 | member_one_id < member_two_id, chat_room_id가 요청의 방과 일치 | 불변식 |
| 185 | [workout_history] `completed_at`은 위 시각 규칙을 따릅니다. | T0-10 | scheduled 후 ≤1h 40 / 1~6h 40 / 6~24h 20 | 비율 |

### 5. 리뷰 계열

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 189 | 작성률 30%의 분모: 14일 이상 지난 history 기준으로 정의합니다. 최근 history는 작성 가능 시점이 안 지나서 실효 작성률이 낮게 나옵니다. | T5-02 | completed_at이 NOW−14일 이전인 history 중 리뷰 있는 비율 30% | 비율 |
| 190 | 건수: 리뷰 약 4.8만 건이고, 작성자는 두 회원 중 50:50입니다. | T5-03 | 작성자가 두 회원 중 50:50, from ≠ to, 둘 다 history 회원 | 비율 / 불변식 |
| 191 | type/score: GOOD 75 / NORMAL 18 / BAD 7, score는 GOOD 80~100 / NORMAL 40~70 / BAD 0~30입니다. | T5-04 | GOOD 75 / NORMAL 18 / BAD 7, score는 GOOD 80~100 / NORMAL 40~70 / BAD 0~30 | 비율 / 불변식 |
| 192 | 나머지 비율: `is_private` 15%, content 60%(길이 10~50자 60 / 50~200자 30 / 200~500자 10), `deleted_at` 0%입니다. | T5-05 | is_private 15%, content 있음 60%, content 길이 10~50 60 / 50~200 30 / 200~500 10 | 비율 |
| 193 | review_tag_relation: 리뷰당 태그 수는 0개 15 / 1개 20 / 2개 25 / 3개 20 / 4개 12 / 5개 8로 평균 2.18개, 약 10.4만 행입니다. | T5-06 | 리뷰당 태그 수 0 15 / 1 20 / 2 25 / 3 20 / 4 12 / 5 8, 최대 5개, 리뷰 내 태그 중복 없음 | 비율 / 불변식 |
| 194 | BAD 리뷰는 부정 태그 풀(없으면 0개 확률 상향), GOOD은 긍정 태그 풀에서 뽑습니다. | T5-07 | GOOD은 긍정 태그만, BAD는 부정 태그만 | 불변식 |
| 195 | 태그 선택은 카테고리 안에서 Zipf로, 상위 3개가 약 50%입니다. | T5-08 | 카테고리 안에서 상위 3개 태그가 약 50% | 비율 |
| 196 | review_tag_count: `review_tag_relation`을 (받은 회원, 태그)로 집계한 값입니다. | T5-09 | review_tag_count = review_tag_relation을 (받은 회원, 태그)로 집계한 값과 정확히 일치, UNIQUE(member, tag) | 불변식 |
| 197 | review_reminder_log: `completed_at + 24시간`에 리뷰가 없는 history마다 1행입니다(`sent_at = completed + 24h`). 24시간 안 리뷰가 18%이므로 대상 약 82%, 약 13만 행입니다. | T5-10 | completed+24h ≤ NOW이고 그 시점까지 리뷰 없는 history마다 정확히 1행, sent_at = completed+24h, type REVIEW_24H | 불변식 |
| 198 | 마스터: `review_category` 5~6개 × `review_tag` 카테고리당 4~6개이고, seq는 100 단위입니다. | T5-11 | review_category 5~6개, 카테고리당 tag 4~6개, seq 100 단위 | 불변식 |

### 7. 나머지 테이블 (저볼륨·운영성)

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 224 | 테이블: refresh_token / 건수: 가입 완료 회원 평균 2.5행 / 비율·편중: 기기 1개 80 / 2개 18 / 3개 2. 회원·기기당 ACTIVE 최대 1건, 나머지 REVOKED, `expires_at`(created+30일 가정)이 지난 ACTIVE는 EXPIRED | T7-01 | 가입 완료 회원 평균 2.5행, 기기 수 1개 80 / 2개 18 / 3개 2 | 비율 |
|  | 〃 | T7-02 | (회원, 기기)당 ACTIVE 최대 1건, expires_at = created+30일, 만료 지난 ACTIVE 없음(→ EXPIRED) | 불변식 |
| 225 | 테이블: fcm_token / 건수: 가입 완료 회원의 90% / 비율·편중: 기기당 ACTIVE 1건. platform ANDROID 60 / IOS 40 (APPLE 로그인은 IOS). status ACTIVE 85 / INVALID 10 / REVOKED 5 | T7-04 | 가입 완료 회원의 90% 보유, platform ANDROID 60 / IOS 40, status ACTIVE 85 / INVALID 10 / REVOKED 5 | 비율 |
| 226 | 테이블: favorite / 건수: 약 30만 / 비율·편중: 회원당 찜 수 로그정규(40% 0건). 대상은 `pop_j` 공유. UNIQUE(from, to) | T7-06 | 회원의 40%는 0건, UNIQUE(from, to), from ≠ to | 비율 / 불변식 |
|  | 〃 | T7-07 | 찜 대상이 인기 회원으로 편중 (pop 상위 10%가 무작위 대비 높은 비중) | 산출 |
| 227 | 테이블: report + member_report / chat_room_report / 건수: 약 1,000 / 비율·편중: MEMBER 70 / CHAT_ROOM 30. 대상은 인기 회원·초고활성 방 쪽 편중. 신고자는 해당 방 참여자. description 50% | T7-08 | 활성 회원 대비 약 1%, MEMBER 70 / CHAT_ROOM 30, description 50% | 비율 |
|  | 〃 | T7-09 | report ↔ member_report / chat_room_report 1:1, target_type 일치, 채팅방 신고자는 그 방 참여자 | 불변식 |
| 228 | 테이블: report_reason, member_withdraw_reason / 건수: 마스터 각 5~8개 / 비율·편중: 탈퇴 사유는 Zipf, 1위 약 35% | T7-11 | report_reason, member_withdraw_reason 각 5~8개 | 불변식 |
|  | 〃 | T7-12 | 탈퇴 회원의 사유 1위 약 35%, 탈퇴 회원만 member_withdraw_reason_id 있음 | 비율 / 불변식 |
| 229 | 테이블: api_stat / 건수: 약 60 엔드포인트 × 90일 / 비율·편중: 상위 5개 엔드포인트가 약 70%. 최근일수록 증가 | T7-13 | 엔드포인트 약 60개 × 90일, 상위 5개 약 70%, UNIQUE(stat_date, path, method), 최근일수록 count 증가 | 비율 / 불변식 |
| 230 | 테이블: active_member_stat / 건수: 일별 DAU 합 (약 100만 행 규모) / 비율·편중: DAU는 활성 회원의 15~20%, 최근일수록 증가. 활동 이벤트가 있는 회원 + 추가분, 파워 유저 10%가 활동일의 50% | T7-14 | 일별 DAU = 활성 회원의 15~20%, 최근일수록 증가, UNIQUE(stat_date, member_id) | 비율 / 불변식 |
|  | 〃 | T7-15 | 파워 유저 10%가 활동일의 약 50% | 비율 |
| 231 | 테이블: banner / 건수: 1~3 / 비율·편중: APP_FEEDBACK 1개 ACTIVE | T7-16 | 1~3개, APP_FEEDBACK ACTIVE 1개 | 불변식 |
| 232 | 테이블: banner_dismiss_log, recommendation_app_feedback_dismiss_log / 건수: 대상 회원의 40% / 30% / 비율·편중: `expires_at`은 created + 7일(정책값으로 교체) | T7-17 | banner_dismiss 대상 회원의 40% / recommendation 30%, expires_at = created+7일 | 비율 / 불변식 |
| 233 | 테이블: app_feedback / 건수: 가입 완료 회원의 5% / 비율·편중: rating 5점 40 / 4점 30 / 3점 15 / 2점 8 / 1점 7. coupon_status NOT_ELIGIBLE 20 / PENDING 30 / ISSUED 50. NOT_ELIGIBLE이면 phone_number NULL, `is_privacy_agreed=false` | T7-18 | 가입 완료 회원의 5%, rating 5점 40 / 4 30 / 3 15 / 2 8 / 1 7, coupon NOT_ELIGIBLE 20 / PENDING 30 / ISSUED 50 | 비율 |
|  | 〃 | T7-19 | NOT_ELIGIBLE이면 phone_number NULL이고 is_privacy_agreed=false | 불변식 |
| 234 | 테이블: workout_reward_claim / 건수: 자격 회원의 20% / 비율·편중: `workout_count`는 회원의 실제 완료 수와 일치(임계값 이상만 신청). coupon_type BAEMIN 30 / NAVER_PAY 25 / STARBUCKS 20 / COUPANG 10 / GS25 10 / EMART 5. status PENDING 25 / ISSUED 75 | T7-20 | workout_count = 회원의 실제 완료 history 수, 임계값 이상만, 자격 회원의 20% | 불변식 / 비율 |
|  | 〃 | T7-21 | coupon_type BAEMIN 30 / NAVER_PAY 25 / STARBUCKS 20 / COUPANG 10 / GS25 10 / EMART 5, status PENDING 25 / ISSUED 75 | 비율 |
| 235 | 테이블: image / 건수: member_image와 1:1 / 비율·편중: URL은 100~200자 | T1-27 | image.url 길이 100~200자 | 불변식 |

### [규모 예외] member 500만 생성 시 (`member_data.py`)

| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |
| :--- | :--- | :--- | :--- | :--- |
| 247 | `notification` 테이블 전체 | T6-01 | notification.csv 없음 (규모 예외) | 불변식 |

---

## 2. 테스트가 없는 시나리오 조건

| 줄 | 절 | 시나리오 조건 |
| :--- | :--- | :--- |
| 13 |  | 시간 분포는 입력이 아니라 출력입니다. 각 이벤트를 "부모 이벤트 + 지연"으로 생성하고, 현재 기준 24시간/7일/30일 비중은 생성 후 검증 지표로만 씁니다. |
| 14 |  | 메시지 타입 비율도 입력이 아니라 출력입니다. 방 등급과 상태 전이 규칙에서 자동으로 나옵니다. |
| 15 |  | 파생 테이블은 원본에서 계산합니다. |
| 25 | 0. 먼저 고정할 전제 | 생성 순서: member → address / workout_time / term / member_image → workout_partner_request → workout_partner → chat_room / chat_participant → chat_message → workout_request → workout_history → review 계열 → 알림·통계 계열. |
| 53 | 1. member 군 (member, address, workout_time, term, member_image) | [가입 완료 회원 속성] 독립 추출하지 말고 이렇게 연결합니다. |
| 91 | 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건) | [보내는 쪽과 받는 쪽] 나이대: ×2 / ×1.5 |
| 92 | 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건) | [보내는 쪽과 받는 쪽] 목적: ×1.5 |
| 93 | 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건) | [보내는 쪽과 받는 쪽] 스타일: ×1.3 |
| 94 | 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건) | [보내는 쪽과 받는 쪽] 경력: ×1.2 |
| 96 | 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건) | [보내는 쪽과 받는 쪽] 샘플링 방식: 거리 구간을 먼저 뽑고(구간 내 후보 수 × 배수에 비례), 그 구간 안에서 뽑습니다. 그리드나 geohash 버킷을 쓰면 10만×10만 계산을 피합니다. |
| 97 | 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건) | [보내는 쪽과 받는 쪽] 목적·스타일·경력 가중치(1.2~1.5)는 거리와 인기도에 눌려서 효과가 작습니다. 필터 선택도 테스트가 목적이면 마진 분포가 선택도를 결정합니다. |
| 103 | 2. 파트너 요청 → 파트너 → 채팅방 (요청 100만 건) | [상태] 이 15:30 비율은 최근 7일 요청 비중(약 1/3)과 연동됩니다. 둘을 따로 정하면 어긋나니, 시각 분포를 맞추는 쪽이 낫습니다. |
| 133 | 3. chat_message | [방 등급] 시간은 이렇게 둡니다. |
| 134 | 3. chat_message | [방 등급] 휴면과 저활성은 방 생성 후 7일 안에 몰립니다. |
| 135 | 3. chat_message | [방 등급] 중활성 이상은 NOW까지 이어지고 최근 가중입니다. |
| 144 | 3. chat_message | [방 등급] 상위 10% 방이 TEXT의 약 2/3를 차지합니다. 이 숫자는 로그균등과 위 중간값을 가정한 근사치입니다. |
| 149 | 3. chat_message | [content] WR과 NOTICE: NULL이나 짧은 템플릿 |
| 204 | 6. notification (약 375만 행, 이벤트에서 파생) | type: WORKOUT_PARTNER_REQUEST (수신자) / 행 수: 100만 / 비중: 26.7% |
| 205 | 6. notification (약 375만 행, 이벤트에서 파생) | type: WORKOUT_PARTNER_ACCEPT (양측) / 행 수: 70만 / 비중: 18.7% |
| 206 | 6. notification (약 375만 행, 이벤트에서 파생) | type: WORKOUT_PARTNER_REJECT (신청자) / 행 수: 15만 / 비중: 4.0% |
| 207 | 6. notification (약 375만 행, 이벤트에서 파생) | type: WORKOUT_REQUEST (수신자) / 행 수: 48만 / 비중: 12.8% |
| 208 | 6. notification (약 375만 행, 이벤트에서 파생) | type: WORKOUT_REQUEST_ACCEPT (양측) / 행 수: 44만 / 비중: 11.7% |
| 209 | 6. notification (약 375만 행, 이벤트에서 파생) | type: WORKOUT_REQUEST_REJECT (거절·취소·만료 양측) / 행 수: 48만 / 비중: 12.8% |
| 210 | 6. notification (약 375만 행, 이벤트에서 파생) | type: WORKOUT_COMPLETE (양측) / 행 수: 32만 / 비중: 8.5% |
| 211 | 6. notification (약 375만 행, 이벤트에서 파생) | type: REVIEW_RECEIVE (수신자) / 행 수: 5만 / 비중: 1.3% |
| 212 | 6. notification (약 375만 행, 이벤트에서 파생) | type: REVIEW_REQUEST (미작성자) / 행 수: 13만 / 비중: 3.5% |
| 214 | 6. notification (약 375만 행, 이벤트에서 파생) | 파트너 취소와 만료는 알림이 없습니다. |
| 215 | 6. notification (약 375만 행, 이벤트에서 파생) | 운동 요청 거절·취소·만료를 REJECT 타입 하나로 묶은 건 가정입니다(타입이 9개뿐이라서). 별도 타입이 있으면 분리하세요. |
| 216 | 6. notification (약 375만 행, 이벤트에서 파생) | `sent_at`은 이벤트 시각입니다. |
| 217 | 6. notification (약 375만 행, 이벤트에서 파생) | 읽음률은 24시간 이내 40% / 1~7일 75% / 7일+ 95%이고, `deleted_at`은 0%입니다. |
| 218 | 6. notification (약 375만 행, 이벤트에서 파생) | 인기 회원이 받는 알림은 요청 수에 비례해 자연히 몰립니다. |
| 243 | [규모 예외] member 500만 생성 시 (`member_data.py`) | 규모: 위 본문의 건수(활성 10만, 요청 100만 등)는 비율 기준값입니다. `member_data.py`는 활성 회원 312.5만(member 500만)으로 같은 비율을 확대합니다. |
| 244 | [규모 예외] member 500만 생성 시 (`member_data.py`) | 행 생성 제외: |
| 245 | [규모 예외] member 500만 생성 시 (`member_data.py`) | `chat_message`의 TEXT 행 |
| 246 | [규모 예외] member 500만 생성 시 (`member_data.py`) | `message_read_status`의 TEXT분 (WORKOUT_REQUEST분은 생성) |
| 248 | [규모 예외] member 500만 생성 시 (`member_data.py`) | 제외 항목의 처리: TEXT는 방별 건수만 계산해 방 등급, `chat_room.last_message_at` 산정에 사용합니다. 시나리오 검증은 행 대신 이 계산값으로 합니다. |

---

## 3. 시나리오 태그가 없는 테스트

| 테스트 | 근거 | 검증 내용 |
| :--- | :--- | :--- |
| T3-09 | §3 content | WR 발신자는 해당 방 참여자 |
| T4-05 | §4 WR | from/to는 해당 방의 두 참여자 |
| T7-03 | DDL refresh_token | refresh_token_uid UNIQUE |
| T7-05 | DDL fcm_token | ACTIVE 중 device_id 중복 없음, token 중복 없음 |
| T7-10 | §7 report | report_reason의 target_type이 신고 target_type과 일치 |
| T8-01 | schema.sql | CSV 컬럼 집합 = DDL 컬럼 집합 (가상 컬럼 `_active_check` 제외) |
| T8-02 | schema.sql | NOT NULL 컬럼에 NULL 없음 |
| T8-03 | schema.sql | 모든 FK 성격 컬럼(`*_id`)이 참조 테이블에 존재 |
| T8-04 | schema.sql | 값 범위: height 0~300, weight 0~200, nickname ≤ 10자, review.content ≤ 500자, rating 1~5, score 0~100 |
| T8-05 | schema.sql | enum 컬럼 값이 코멘트에 적힌 값 집합 안에 있음 (status, type, provider, goal, style 등) |
| T8-06 | schema.sql member | 활성 회원 중 (provider_id, provider) 중복 없음 |

---

## 4. 존재하지 않는 테스트를 가리키는 태그

없음
