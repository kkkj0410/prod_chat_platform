# 시나리오 검증 테스트 목록 (`docs/load-test/scenario-tests.md`)

결과 CSV(`load-test/out/data/*.csv`)가 시나리오 원본(`scenario.md`)과 DDL(`schema.sql`)을 지키는지 확인할 테스트 목록입니다.
**사람이 이 목록을 검토·확정한 뒤에** 테스트 코드를 작성합니다. 목록에 없는 규칙을 AI가 테스트 코드에 임의로 추가하지 않습니다.

## 공통 규칙
- **근거:** 각 항목은 `scenario.md`의 절 번호나 `schema.sql`의 컬럼만 근거로 씁니다. 생성 스크립트는 근거가 될 수 없습니다.
- **태그 연결:** `scenario.md`의 조건 문장 끝에 이 문서의 테스트 ID(`[T0-01]`)가 달려 있습니다. 사람이 테스트하지 않기로 정한 조건에는 `[생략]` 태그를 달고 이 문서에 테스트를 두지 않습니다. 항목을 추가·삭제·ID 변경하면 `scenario.md` 태그도 함께 갱신하고 `python load-test/script/trace_matrix.py`로 매트릭스를 재생성합니다 (절차: `scenario-verification.md`).
- **판정 종류**
  - `불변식`: 위반 0건이어야 통과입니다.
  - `비율`: 목표 5% 이상은 목표 ±2%p (예: 80% → 78~82%), 목표 5% 미만은 목표 × 0.7~1.3 (예: 1% → 0.7~1.3%) (사용자 결정 2026-12-20)
  - `산출`: 시나리오가 "산출값/근사치"라고 한 항목입니다. 실패로 처리하지 않고 값만 리포트합니다.
- **규모:** 건수는 절대값이 아니라 "활성 회원당" 또는 "부모 행당" 비율로 비교합니다. 시나리오는 활성 10만 기준이고 member_data.py는 312.5만 기준입니다.
- **전체 행 전제:** 모든 테스트는 모든 테이블의 행(TEXT 메시지, 그 읽음 상태, notification 포함)이 온전히 생성되었다고 보고 작성합니다. `제외` 판정은 쓰지 않습니다 (사용자 결정 2026-12-20).
- **용어:** `활성` = member 중 `signup_at` 있고 `deleted_at` NULL / `미완료` = `signup_at` NULL / `탈퇴` = `deleted_at` 있음.
  - `가입 완료` = **활성 + 탈퇴** (사용자 결정 2026-12-20). 단 §1 규모의 "가입 완료 62.5%"와 §2·§7의 "활성 회원"은 활성만 뜻함.
- **대상 데이터:** `load-test/out/data` (member 500만 출력). 대용량 CSV는 청크 단위로 읽음 (사용자 결정 2026-12-20). 단, 테이블을 통째로 쓰는 `load()`는 속도를 위해 테이블마다 CSV를 pyarrow로 한 번 읽어 parquet 캐시(`<데이터 폴더>/.cache/`)로 저장하고 이후 필요한 컬럼만 꺼냄 (사용자 승인 2026-12-23, 결과는 청크 방식과 같음을 확인)
- **생성 범위와의 관계 (사용자 결정 2026-12-23):** `member_data.py`는 주변 회원 조회 API가 읽는 7개 테이블만 만들지만, 전체 행 전제는 바꾸지 않음. 생략한 테이블을 읽는 테스트는 실패로 남겨 두고 감안해서 봄
- **T2-11 삭제 (사용자 결정 2026-12-23):** CSV에서는 상한 때문에 EXPIRE가 된 요청과 원래 EXPIRE를 구분할 수 없어 테스트하지 않음(`scenario.md` 해당 문장을 나눠 `[생략]`). 검사 가능한 부분은 T2-10(파트너 50명 이하)과 T2-05(PENDING은 7일 이내)가 다룸
- **T5-07 삭제 (사용자 결정 2026-12-23):** review_tag에는 긍정·부정을 나타내는 컬럼(ENUM 등)이 없고 태그 목록도 시나리오·DDL에 없어 데이터로 검사할 근거가 없음. `scenario.md` 해당 조건은 `[생략]`
- **테스트 코드:** `load-test/tests/test_s0_time.py` ~ `test_s8_ddl.py` (함수명에 ID). 코드를 쓰며 AI가 정한 해석은 맨 아래 "테스트 코드 해석" 절에 있음 (사람 확인 필요)
- **불일치 처리:** 테스트로 확정된 불일치는 항목별로 사람이 결정 (생성기 수정 / 문서에 예외로 수용). `archive/chat_message_data.py`는 수정하지 않음.

---

## 0. 전제·시각 규칙

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T0-01 | §0 기준 시각 | 발생 시각(created_at, signup_at, requested_at, sent_at, completed_at 등)은 NOW−90일 이상 NOW 이하 (member.created_at 포함). 미래를 뜻하는 값(scheduled_at, expires_at)은 NOW 이후 허용 (사용자 결정 2026-12-20) | 불변식 |
| T0-02 | §0 삭제 기능 | member 외 모든 테이블 `deleted_at` NULL 100% (image 제외, T1-26 참조) | 불변식 |
| T0-03 | §0 시각 규칙 | 자식 시각 ≥ 부모 시각: signup ≤ partner requested ≤ responded = chat_room.created ≤ 메시지·운동요청 시각 ≤ scheduled ≤ completed ≤ review.posted | 불변식 |
| T0-04 | §0 signup_at | 가입 시점: 최근 30일 45 / 31~60일 33 / 61~90일 22 | 비율 |
| T0-05 | §0 파트너 requested_at | 최근 7일 33 / 8~30일 37 / 31~90일 30 | 비율 |
| T0-06 | §0 responded_at | requested 후 ≤1h 30 / 1~24h 40 / 1~7일 30 (응답 있는 건만) | 비율 |
| T0-07 | §0 responded_at | EXPIRE 상태면 responded_at NULL | 불변식 |
| T0-08 | §0 chat_room 생성 | chat_room.created_at = 대응 ACCEPT 요청의 responded_at | 불변식 |
| T0-09 | §0 scheduled_at | requested 후 ≤6h 20 / 6~24h 30 / 1~3일 35 / 3~7일 15 | 비율 |
| T0-10 | §0 completed_at | scheduled 후 ≤1h 40 / 1~6h 40 / 6~24h 20 | 비율 |
| T0-11 | §0 review.posted_at | completed 후 ≤24h 60 / 24~72h 25 / 3~14일 15 (NOW로 잘린 건 제외하고 계산) | 비율 |
| T0-12 | §0 시간대 | 부모 없이 정해지는 시각(member.signup_at, 파트너 요청 requested_at, 운동 요청 requested_at): 평일 18~24시 40 / 평일 9~18시 20 / 주말 12~24시 25 / 기타 15. 응답·완료·리뷰 등 "부모 + 지연" 시각은 대상 아님 (사용자 결정 2026-12-20) | 비율 |

## 1. member 군

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T1-01 | §1 규모 | member 상태 비율: 활성 62.5 / 미완료 19.2 / 탈퇴 18.3 | 비율 |
| T1-02 | §1 규모 | 미완료 회원: signup_at·gender·birthday·height·weight·goal·style·experience·nickname 전부 NULL | 불변식 |
| T1-03 | §1 규모 | 미완료 회원의 address 0건 | 불변식 |
| T1-04 | §1 규모 | 파트너 요청·채팅·운동 요청의 회원은 모두 활성 회원 | 불변식 |
| T1-05 | §1 속성 | 성별 남 80 / 여 20 | 비율 |
| T1-06 | §1 속성 | 나이대 20대 50.4 / 30대 35.6 / 40대 6.7 / 10대 6.5 / 50대+ 0.8 (birthday 기준, NOW 시점 나이) | 비율 |
| T1-07 | §1 속성 | provider KAKAO 72.5 / GOOGLE 14.6 / APPLE 12.9 | 비율 |
| T1-08 | §1 속성 | 키가 성별에 따라 다름(남 평균 > 여 평균), 체중이 키와 양의 상관 | 산출 |
| T1-10 | §1 속성 | APPLE 회원의 fcm_token.platform = IOS 100% | 불변식 |
| T1-11 | §1 속성 | member.score = 36 + Σ(받은 리뷰 GOOD +0.2 / NORMAL 0 / BAD −0.3), 리뷰 없으면 36 | 불변식 |
| T1-12 | §1 속성 | role ADMIN 0건 (전원 USER) | 불변식 |
| T1-13 | §1 속성 | intro 채움 50% (가입 완료 회원 기준) | 비율 |
| T1-14 | §1 address | 가입 완료 회원당 address 정확히 1건 | 불변식 |
| T1-15 | §1 address | si_do 서울 100% | 불변식 |
| T1-16 | §1 address | 서울 25개 구 균등: 각 구 4% | 비율 |
| T1-18 | §1 address | 구당 읍면동 종류 10~25개 | 불변식 |
| T1-19 | §1 workout_time | 인당 슬롯 수 1개 15 / 2개 25 / 3개 25 / 4개 20 / 5~6개 15, 평균 약 3.0 | 비율 |
| T1-17 | §1 address | 같은 (si_gun_gu, eup_myeon_dong) 회원의 좌표는 서로 100m 이내 (그룹 안 최대 쌍 거리 ≤ 100m) | 불변식 |
| T1-20 | §1 workout_time | 회원당 슬롯 중복 없음 (비복원), workout_time 행의 name 비율 = 실측 슬롯 비율 (평일 새벽 4.9 / 오전 8.6 / 오후 13.3 / 저녁 22.7, 주말 새벽 4.1 / 오전 13.5 / 오후 20.3 / 저녁 12.6) | 불변식 / 비율 |
| T1-21 | §1 term | 가입 완료 회원: 4개 약관 모두 is_agreed=true | 불변식 |
| T1-22 | §1 term | 미완료 회원: 40%가 AGE_OVER_14 1건만, 나머지 60%는 0건 | 비율 |
| T1-23 | §1 member_image | PROFILE: 가입 완료 회원의 85%가 1장, seq NULL | 비율 / 불변식 |
| T1-24 | §1 member_image | WORKOUT 장수 0장 45 / 1장 25 / 2장 15 / 3장 15, seq 100·200·300 | 비율 / 불변식 |
| T1-25 | §1 member_image | image와 member_image 1:1 | 불변식 |
| T1-26 | §1 member_image | image.deleted_at 5% | 비율 |
| T1-27 | §7 image | image.url 길이 100~200자 | 불변식 |

## 2. 파트너 요청 → 파트너 → 채팅방

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T2-01 | §2 발송 | 발송 상위 10% 회원이 요청의 약 40% | 비율 |
| T2-02 | §2 수신 편중 | 수신 상위 1%가 30~35%, 상위 10%가 약 60% | 비율 |
| T2-03 | §2 최종 가중치 | 요청 쌍의 주소 좌표 거리 구간(2km 이내 / 2~5km / 5~10km / 10km 초과)별 "요청 비중 ÷ 무작위 쌍 비중"이 가까운 구간일수록 큼(값 자체는 8:4:2:1과 함께 리포트), 같은 성별 비중이 무작위 대비 높음 | 불변식 (순서) / 산출 (배수) |
| T2-04 | §2 상태 | REJECT 15 / CANCEL 5 / PENDING 15, ACCEPT+EXPIRE 합계 65. ACCEPT·EXPIRE 개별 비율은 검사하지 않음: 상한(50명) 초과 수락이 EXPIRE로 바뀌어 값이 달라지고 CSV에서 두 EXPIRE를 구분할 수 없음 (사용자 결정 2026-12-20) | 비율 |
| T2-05 | §2 상태 | PENDING은 모두 requested_at이 NOW−7일 이내, EXPIRE는 모두 7일 초과 | 불변식 |
| T2-06 | §2 제약 | 같은 쌍(from, to)에 PENDING·ACCEPT 활성 요청 최대 1건 | 불변식 |
| T2-07 | §2 제약 | 같은 쌍의 재요청(REJECT/CANCEL/EXPIRE 이후) 최대 2회 → 쌍당 요청 최대 3건 | 불변식 |
| T2-08 | §2 제약 | 반대 방향 동시 PENDING 없음 | 불변식 |
| T2-09 | §2 제약 | content 비율 TOGETHER 25 / LIGHT 25 / BURN 15 / ONE_MORE_SET 15 / CHALLENGE 10 / SEAT 10 | 비율 |
| T2-10 | §0 상한 | 회원당 활성 파트너(workout_partner) ≤ 50 | 불변식 |
| T2-12 | §2 파생 | workout_partner 건수 = ACCEPT 요청 건수, member_one_id < member_two_id | 불변식 |
| T2-13 | §2 파생 | workout_partner (one, two) 중복 없음 | 불변식 |
| T2-14 | §2 파생 | chat_room 건수 = workout_partner 건수, type PRIVATE 100% | 불변식 |
| T2-15 | §2 파생 | chat_participant 방당 정확히 2행, 두 회원이 workout_partner 쌍과 일치 | 불변식 |
| T2-16 | §2 파생 | 활성 회원당 평균 방 수 약 7 | 산출 |
| T2-17 | §2 최종 가중치 | 요청 쌍에서 같은 나이대·인접 나이대·같은 목적·같은 스타일·같은 경력 비중이 각각 무작위 쌍 대비 높음 | 산출 |

## 3. chat_message

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T3-01 | §3 방 등급 | 방별 TEXT 건수 구간(0~2 / 3~10 / 11~40 / 41~200 / 201~2000)으로 나눈 방 비율 30 / 35 / 25 / 9 / 1 | 비율 |
| T3-02 | §3 방 등급 | T3-01의 TEXT 건수로 정한 방 등급별 운동 요청 수가 구간 안: 휴면 0 / 저 0~1 / 중 1~3 / 고 3~10 / 초고 10~30 | 불변식 |
| T3-03 | §3 방 등급 | 생성 7일 미만 방은 운동 요청 수가 중활성 상한(3) 이하 | 불변식 |
| T3-04 | §3 발화자 | 방 안 TEXT 발화자 A:B ≈ 60:40 (전체 TEXT 중 많이 보낸 쪽 비중) | 비율 |
| T3-05 | §3 타입 비율 | TEXT 89 / WR 5 / NOTICE 6 | 비율 |
| T3-06 | §3 content | TEXT 길이 1~10 40 / 11~40 40 / 41~200 17 / 201~1000 3 | 비율 |
| T3-07 | §3 content | sent_at = created_at | 불변식 |
| T3-08 | §3 content | NOTICE의 member_id NULL, 그 외 NOT NULL | 불변식 |
| T3-09 | §3 content | WORKOUT_REQUEST 메시지 발신자는 해당 방 참여자 | 불변식 |
| T3-10 | §3 content | chat_room.last_message_at = 방의 최신 sent_at (생성된 WR·NOTICE보다 같거나 늦음), 메시지 없으면 NULL | 불변식 |
| T3-11 | §3 read_status | 행 = (TEXT+WR 메시지 × 수신자 1명), NOTICE 행 없음, 수신자 ≠ 발신자이고 방 참여자 | 불변식 |
| T3-12 | §3 read_status | 안 읽음이 있는 (방, 회원) 쌍 약 15% | 비율 |
| T3-13 | §3 read_status | 안 읽음은 해당 쌍의 가장 최근 메시지 U개에만 존재 (안 읽음 뒤에 읽음 없음) | 불변식 |
| T3-14 | §3 read_status | 안 읽음이 있는 쌍의 U 분포 1~3 60 / 4~20 30 / 21+ 10, U ≤ 상대가 보낸 메시지 수 | 비율 / 불변식 |
| T3-15 | §3 방 등급 시간 | 휴면·저활성 방(TEXT 10건 이하)의 메시지 대부분이 방 생성 후 7일 이내, 중활성 이상 방은 마지막 메시지가 최근 7일에 몰림 | 산출 |

## 4. workout_request → chat_notice_message → workout_history

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T4-01 | §4 WR | workout_request와 WORKOUT_REQUEST 메시지 1:1 (chat_message_id 유일, 타입 일치) | 불변식 |
| T4-02 | §4 WR | 상태 COMPLETE 33 / EXPIRE 22 / REJECT 17 / ACCEPT 13 / CANCEL 11 / PENDING 4 | 비율 |
| T4-03 | §4 WR | PENDING은 모두 requested_at이 NOW−24h 이내, EXPIRE는 모두 24h 초과 | 불변식 |
| T4-04 | §4 WR | ACCEPT는 모두 scheduled_at > NOW | 불변식 |
| T4-05 | §4 WR | from/to는 해당 방의 두 참여자 | 불변식 |
| T4-06 | §4 WR | location은 거주 구 기반 장소명, 구당 종류 30~50개 | 불변식 |
| T4-07 | §4 snapshot | 요청당 스냅샷 평균 약 2.3행, 첫 스냅샷은 PENDING | 산출 / 불변식 |
| T4-08 | §4 snapshot | 마지막 스냅샷 status = workout_request.status | 불변식 |
| T4-09 | §4 snapshot | 상태 전이가 유효함 (PENDING→ACCEPT→COMPLETE, PENDING→REJECT/CANCEL/EXPIRE만), EXPIRE·CANCEL은 ACCEPT 이전에만 | 불변식 |
| T4-10 | §4 notice | 상태 전이 1건당 notice 1행, 요청 100건당 약 129행 | 불변식 / 산출 |
| T4-11 | §4 notice | type 비율 ACCEPT 35.7 / COMPLETE 25.6 / EXPIRE 17.1 / REJECT 13.2 / CANCEL 8.5 | 비율 |
| T4-12 | §4 notice | COMPLETE만 workout_history_id NOT NULL, 그 history와 같은 방 | 불변식 |
| T4-13 | §4 history | history 건수 = COMPLETE 요청 건수, 1:1 | 불변식 |
| T4-14 | §4 history | member_one_id < member_two_id, chat_room_id가 요청의 방과 일치 | 불변식 |

## 5. 리뷰 계열

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T5-01 | §0 리뷰 / DDL review | history당 review 최대 1건 | 불변식 |
| T5-02 | §5 작성률 | completed_at이 NOW−14일 이전인 history 중 리뷰 있는 비율 30% | 비율 |
| T5-03 | §5 작성자 | 작성자가 두 회원 중 50:50, from ≠ to, 둘 다 history 회원 | 비율 / 불변식 |
| T5-04 | §5 type/score | GOOD 75 / NORMAL 18 / BAD 7, score는 GOOD 80~100 / NORMAL 40~70 / BAD 0~30 | 비율 / 불변식 |
| T5-05 | §5 나머지 | is_private 15%, content 있음 60%, content 길이 10~50 60 / 50~200 30 / 200~500 10 | 비율 |
| T5-06 | §5 tag_relation | 리뷰당 태그 수 0 15 / 1 20 / 2 25 / 3 20 / 4 12 / 5 8, 최대 5개, 리뷰 내 태그 중복 없음 | 비율 / 불변식 |
| T5-08 | §5 tag_relation | 카테고리 안에서 상위 3개 태그가 약 50% | 비율 |
| T5-09 | §5 tag_count | review_tag_count = review_tag_relation을 (받은 회원, 태그)로 집계한 값과 정확히 일치, UNIQUE(member, tag) | 불변식 |
| T5-10 | §5 reminder | completed+24h ≤ NOW이고 그 시점까지 리뷰 없는 history마다 정확히 1행, sent_at = completed+24h, type REVIEW_24H | 불변식 |
| T5-11 | §5 마스터 | review_category 5~6개, 카테고리당 tag 4~6개, seq 100 단위 | 불변식 |

## 6. notification

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T6-01 | §0 알림 저장 | notification type은 §6의 9개뿐 (채팅 메시지 알림 없음) | 불변식 |
| T6-02 | §6 type | type별 비중 26.7 / 18.7 / 4.0 / 12.8 / 11.7 / 12.8 / 8.5 / 1.3 / 3.5 | 비율 |
| T6-03 | §6 수신자 | 이벤트별 행 수: 파트너 요청 1(수신자), 파트너 수락 2(양측), 파트너 거절 1(신청자), 운동 요청 1(수신자), 운동 요청 수락·거절·취소·만료·완료 2(양측), 리뷰 받음 1, 리뷰 요청은 미작성자 1. member_id ≠ from_member_id | 불변식 |
| T6-04 | §6 | 파트너 CANCEL·EXPIRE 요청에는 알림 없음 | 불변식 |
| T6-05 | §6 | sent_at = 원본 이벤트 시각 | 불변식 |
| T6-06 | §6 | 읽음률: sent_at이 24시간 이내 40 / 1~7일 75 / 7일+ 95, deleted_at 0% | 비율 |
| T6-07 | §6 | 회원별 받은 알림 수와 받은 파트너 요청 수의 순위 상관이 양수 | 산출 |

## 7. 나머지 테이블

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T7-01 | §7 refresh_token | 가입 완료 회원 평균 2.5행, 기기 수 1개 80 / 2개 18 / 3개 2 | 비율 |
| T7-02 | §7 refresh_token | (회원, 기기)당 ACTIVE 최대 1건, expires_at = created+30일, 만료 지난 ACTIVE 없음(→ EXPIRED) | 불변식 |
| T7-03 | DDL refresh_token | refresh_token_uid UNIQUE | 불변식 |
| T7-04 | §7 fcm_token | 가입 완료 회원의 90% 보유, platform ANDROID 60 / IOS 40, status ACTIVE 85 / INVALID 10 / REVOKED 5 | 비율 |
| T7-05 | DDL fcm_token | ACTIVE 중 device_id 중복 없음, token 중복 없음 | 불변식 |
| T7-06 | §7 favorite | 회원의 40%는 0건, UNIQUE(from, to), from ≠ to | 비율 / 불변식 |
| T7-07 | §7 favorite | 찜 대상이 인기 회원으로 편중 (pop 상위 10%가 무작위 대비 높은 비중) | 산출 |
| T7-08 | §7 report | 활성 회원 대비 약 1%, MEMBER 70 / CHAT_ROOM 30, description 50% | 비율 |
| T7-09 | §7 report | report ↔ member_report / chat_room_report 1:1, target_type 일치, 채팅방 신고자는 그 방 참여자 | 불변식 |
| T7-10 | §7 report_reason | 신고에 쓰인 사유의 target_type = 신고의 target_type | 불변식 |
| T7-11 | §7 마스터 | report_reason의 (target_type, reason_type) 집합 = §7 목록 (MEMBER 7개, CHAT_ROOM 7개, 각각 OTHER 포함), display_text도 목록과 일치, member_withdraw_reason 5~8개 | 불변식 |
| T7-12 | §7 탈퇴 사유 | 탈퇴 회원의 사유 1위 약 35%, 탈퇴 회원만 member_withdraw_reason_id 있음 | 비율 / 불변식 |
| T7-13 | §7 api_stat | 엔드포인트 약 60개 × 90일, 상위 5개 약 70%, UNIQUE(stat_date, path, method), 최근일수록 count 증가(최근 45일 일평균 > 앞쪽 45일 일평균, 사용자 결정 2026-12-23) | 비율 / 불변식 |
| T7-14 | §7 active_member_stat | 일별 DAU 평균 = 활성 회원의 15~20%, 최근일수록 증가(T7-13과 같은 기준), UNIQUE(stat_date, member_id) (사용자 결정 2026-12-23) | 비율 / 불변식 |
| T7-15 | §7 active_member_stat | 파워 유저 10%가 활동일의 약 50% | 비율 |
| T7-16 | §7 banner | 1~3개, APP_FEEDBACK ACTIVE 1개 | 불변식 |
| T7-17 | §7 dismiss_log | banner_dismiss 대상 회원의 40% / recommendation 30% (대상 회원 = 활성 회원, 사용자 결정 2026-12-23), expires_at = created+7일 | 비율 / 불변식 |
| T7-18 | §7 app_feedback | 가입 완료 회원의 5%, rating 5점 40 / 4 30 / 3 15 / 2 8 / 1 7, coupon NOT_ELIGIBLE 20 / PENDING 30 / ISSUED 50 | 비율 |
| T7-19 | §7 app_feedback | NOT_ELIGIBLE이면 phone_number NULL이고 is_privacy_agreed=false | 불변식 |
| T7-20 | §7 reward_claim | workout_count ∈ {3, 5}, 회원당 최대 2행, workout_count=5 행이 있으면 3 행도 있음, 회원이 참여한 모든 완료 history 수(파트너 무관 합계) ≥ workout_count, 완료 3회 이상 회원의 20%가 신청 | 불변식 / 비율 |
| T7-22 | §1 pop_j / §7 favorite·report | 같은 인기도 공유: 회원별 받은 파트너 요청 수 ↔ 받은 찜 수 ↔ 받은 신고 수의 순위 상관이 양수 | 산출 |
| T7-23 | §7 report | 신고 대상 편중: member_report 대상 중 받은 요청 수 상위 10% 회원 비중이 10%보다 높음, chat_room_report 대상 중 초고활성 방(TEXT 201건+) 비중이 1%보다 높음 | 산출 |
| T7-21 | §7 reward_claim | coupon_type BAEMIN 30 / NAVER_PAY 25 / STARBUCKS 20 / COUPANG 10 / GS25 10 / EMART 5, status PENDING 25 / ISSUED 75 | 비율 |

## 8. DDL 공통

| ID | 근거 | 검증 내용 | 판정 |
|---|---|---|---|
| T8-01 | schema.sql | CSV 컬럼 집합 = DDL 컬럼 집합 (가상 컬럼 `_active_check` 제외) | 불변식 |
| T8-02 | schema.sql | NOT NULL 컬럼에 NULL 없음 | 불변식 |
| T8-03 | schema.sql | 모든 FK 성격 컬럼(`*_id`)이 참조 테이블에 존재 | 불변식 |
| T8-04 | schema.sql | 값 범위: height 0~300, weight 0~200, nickname ≤ 10자, review.content ≤ 500자, rating 1~5, score 0~100 | 불변식 |
| T8-05 | schema.sql | enum 컬럼 값이 코멘트에 적힌 값 집합 안에 있음 (status, type, provider, goal, style 등) | 불변식 |
| T8-06 | schema.sql member | 활성 회원 중 (provider_id, provider) 중복 없음 | 불변식 |

---

## 테스트 코드 해석 (AI 작성, 사람 확인 필요)

목록 문장만으로 계산 방법이 하나로 정해지지 않아 테스트 코드에서 정한 내용입니다.

| ID | 해석 |
|---|---|
| T0-03, T0-08 | chat_room과 ACCEPT 요청은 컬럼으로 연결되지 않아 방 참여자 두 명의 쌍으로 대응 |
| T0-11 | "NOW로 잘린 건 제외" = completed_at이 NOW−14일 이전인 history의 리뷰만 셈 |
| T0-12 | 주말 = 토·일. 세 시각(signup, 파트너 requested_at, 운동 requested_at)을 각각 따로 판정 |
| T1-05~T1-08 | 분모는 가입 완료 회원 |
| T1-19 | 분모는 workout_time이 1행 이상인 회원. 7개 이상은 목표에 없는 값으로 실패 |
| T2-01, T2-02 | 분모는 활성 회원(요청 0건 포함). T2-02 상위 1%는 시나리오가 준 범위 30~35%를 그대로 씀 |
| T2-03, T2-17 | 무작위 쌍은 활성 회원 중 요청 수만큼(최대 100만) seed 고정으로 뽑음. 거리는 address 좌표의 대원 거리 |
| T3-04 | 방마다 TEXT를 더 많이 보낸 쪽의 건수 합 ÷ 전체 TEXT |
| T3-13 | 순서는 (sent_at, chat_message_id). 한 쌍에서 가장 늦은 읽음이 가장 이른 안 읽음보다 뒤면 위반 |
| T4-06 | 장소 종류는 요청자(from_member)의 거주 구로 묶어 셈 |
| T4-10 | 전이(첫 PENDING 스냅샷 제외)와 notice를 (방, type)별 건수로 대조 |
| T5-11 | seq 100 단위 = 부모 안에서 100, 200, 300 … 순서 |
| T6-03, T6-05 | 운동 요청 수락·거절·취소·만료 알림 시각은 해당 스냅샷의 snapshot_created_at, 완료 알림은 workout_history.completed_at. REVIEW_REQUEST는 history 두 회원 사이, sent_at = 알림 로그 sent_at, 수신자 ≠ 실제 리뷰 작성자 |
| T7-01 | 기기 수 분포의 분모는 refresh_token이 있는 가입 완료 회원. device_id NULL도 기기 1개로 셈 |
| T7-06 | "회원의 40%는 0건"의 분모는 활성 회원 |
| T7-07, T7-22, T7-23 | 인기도 pop_j는 CSV에 없어 받은 파트너 요청 수로 대신함 |
| T8-03 | `*_id` 컬럼은 from_/to_ 접두어를 뗀 이름의 테이블을 참조한다고 봄. 그런 테이블이 없는 컬럼(provider_id, device_id)은 건너뜀 |
