# Load Test Guide (`docs/load-test`)

이 문서는 부하 테스트 모듈(`load-test/`)에서 작업하는 에이전트를 위한 사전 안내서입니다.
이 디렉토리가 무엇을 다루는지, 그리고 특정 작업을 수행할 때 어떤 파일을 열어보아야 하는지 안내하며, 상세 구현 내용은 담지 않습니다.

---

## 1. 다루는 내용
- **대규모 합성 데이터 생성 및 DB 적재 파이프라인**: 38개 테이블 간 무결성을 유지하는 대용량 모의 데이터 생성 및 MySQL 고속 적재
- **부하테스트용 계정 및 인증 토큰 발급**: 실제 활동 가중치 기반 사용자 등급 분할, HS256 JWT 및 주요 채팅방 목록 추출
- **k6 부하 테스트 시나리오**: 채팅 메시지 조회 API 대상 계단식 RPS 증가 및 연속 커서 스크롤 시뮬레이션
- **원격 부하 테스트 자동화 및 결과 수집**: k6 원격 인스턴스 실행 및 결과 로그 동기화

---

## 2. 작업별 파일 탐색 가이드

수행하려는 작업에 따라 아래의 해당 파일만 열어보고 작업을 진행하십시오.

| 작업 목적 | 읽어야 할 파일 | 역할 및 내용 |
| :--- | :--- | :--- |
| **회원 수 기준 대용량 생성 (500만)** | `load-test/data-gen/member_data.py` | `--members`(활성, 기본 312.5만 → member 500만) 기준으로 채팅 도메인 역산. `archive/chat_message_data.py`를 import해 분포 공유. TEXT 메시지·그 읽음 상태·notification은 생성 제외 (사유·예상 규모는 파일 상단 docstring) |
| **모의 데이터 분포 수정** | `load-test/data-gen/archive/chat_message_data.py` | [보관] 메시지 기준 생성기이자 분포 상수 원본 (건수, Zipf 인기도, 시간대/지역 가중치 등). `member_data.py`가 import하므로 분포 수정은 여기서 |
| **MySQL 대량 적재 로직 수정** | `load-test/data-gen/load.py` | `LOAD DATA LOCAL INFILE` 멀티스레드 병렬 적재 및 스키마 초기화 |
| **DB 스키마 정합성 검증** | `load-test/data-gen/check.py` | DDL 정의와 MySQL `perf` 데이터베이스 간 컬럼/타입 일치 여부 비교 |
| **데이터 준비 파이프라인 일괄 실행** | `load-test/script/data-gen-run.py` | SSH 터널 자동 수립(3308) → `member_data.py` → `load.py` → `member_login.py` 순차 실행 및 터널 자동 종료 헬퍼 |
| **부하테스트 계정/토큰 생성** | `load-test/data-gen/member_login.py` | member.csv 스트리밍 + 등급별 저수지 샘플링으로 Heavy(5%)/Normal(25%)/Light(70%) 계정 선택, HS256 JWT 발급 (`out/login/login.csv`: tier,email,member_id,accessToken) |
| **채팅 조회용 계정/방 목록 생성 (보관)** | `load-test/data-gen/archive/chat_message_login.py` | [보관] JWT + 회원별 최근 방(recent_rooms)/나머지 방(other_rooms) 추출. archive k6 채팅 조회 스크립트용 |
| **주변 회원 조회 API k6 시나리오 확인/수정** | `load-test/k6/GET_api_v1_members_local_seed.js` | `GET /api/v1/members/local/{seed}` 대상 폐쇄형(VU 고정) 부하. 핵심 지표 goodput(초당 200+ok+`GOOD_MS` 이내 응답 수). 요청마다 새 seed, login.csv 전체 랜덤 선택. 필터: 70% 없음 / 30% FILTER_PRESETS 5종 31가지 조합 균등 랜덤(`NO_FILTER_RATE`로 비율 조정). 각 프리셋은 슬로우쿼리 탐지 목적으로 넓은 값 범위 적용 (age 20~30대, goal 상위 3개, style 4개, experience 전범위-13%, body ±2σ) |
| **채팅 조회 API k6 시나리오 확인/수정** | `load-test/k6/archive/GET_api_v1_chats_chatRoomId_messages.js` | `GET /api/v1/chats/{roomId}/messages` 대상 단계별 RPS, 스크롤(30%), SLO 임계치 설정 (보관용, 신규 스크립트는 `load-test/k6/`에 추가) |
| **원격 k6 실행 및 로그 동기화** | `load-test/script/k6-script.ps1`<br>`load-test/.env` | k6 서버로의 스크립트 전송, 원격 실행 및 로컬 결과 다운로드 자동화 (`-Script`로 대상 스크립트, `-EnvArgs`로 k6 환경변수, `-Tag`로 결과 파일명 태그 지정) |
| **테스트 결과/로그 확인** | `load-test/out/result/` | `result-*.log` (RPS별 Latency, Error 요약표), `sample_*.log` (요청/응답 JSON 샘플) |
| **인프라 및 모니터링 환경 확인** | `load-test/!read/readme.md` | 서버/DB 기동, Grafana(3000), Pinpoint(8079) 터널링 절차 |

---

## 3. 인프라 아키텍처 및 네트워크 토폴로지

부하 테스트 및 데이터 적재를 위한 전체 서버 구성과 네트워크 연결 흐름입니다.

```text
[ 로컬 개발 머신 ]
  │
  ├─ (1) k6 부하 스크립트 전송 및 원격 실행
  │      └──> [ K6 서버 (K6_URL / K6_IP) ]
  │                 │
  │                 └──> [ HTTP 부하 트래픽 (RPS) ] ───> [ WAS 서버 (BASE_URL / BASE_IP) ]
  │                                                               │
  └─ (2) 데이터 적재용 SSH 터널링 (Port Forwarding)               │ (NHN Cloud VPC 내부망)
         └──> SSH (Port 22, stress.pem) ──────────────────────────┘
              └──> Local:3308 ──(WAS 경유)──> [ RDS MySQL (DB_URL:3306) ]
```

### 1) 환경 변수(`.env`) 및 서버 역할 매핑
- **`BASE_URL` / `BASE_IP` (WAS 서버)**:
  - Spring Boot 애플리케이션 컨테이너가 구동되는 실제 부하 수신 서버.
  - VPC 내부망에 위치한 RDS MySQL에 접근하기 위한 SSH 터널링 게이트웨이(Bastion) 역할을 겸합니다.
- **`K6_URL` / `K6_IP` (k6 부하 서버)**:
  - k6 런타임이 설치되어 있는 독립 부하 발생 서버.
  - 업로드된 k6 스크립트(원격 파일명 `script.js`)에 따라 WAS 서버(`BASE_URL`)로 실제 RPS 부하를 발생시킵니다.
- **`DB_URL` (RDS MySQL)**:
  - NHN Cloud VPC 내부망 전용 MySQL 인스턴스 (포트: 3306).
  - 공인 IP가 없으므로 외부에서 직접 접근할 수 없으며, 반드시 WAS 서버를 경유해야 합니다.
- **공통 SSH 인증 키 (`load-test/.ssh/*.pem`)**:
  - `load-test/.ssh/` 디렉터리에 위치한 단일 `.pem` 파일(`stress.pem`)로 WAS 서버와 K6 서버 모두 인증 및 접속합니다.

---

## 4. 데이터 적재를 위한 SSH 터널링 (Port: 3308)

### 1) SSH 터널링 구성 원리
RDS MySQL(`DB_URL`)은 외부 공인 IP가 차단되어 있으므로, 데이터 적재 스크립트(`load.py`) 및 로컬 DB GUI 도구가 접근할 수 있도록 WAS 서버를 거치는 로컬 포트 포워딩(Local Port Forwarding)을 사용합니다.
- **로컬 바인딩 포트**: **`3308`**
- **원격 타깃**: `DB_URL:3306`

```bash
# 수동 SSH 터널링 실행 명령어 (필요 시)
ssh -i load-test/.ssh/stress.pem -L 3308:<DB_URL>:3306 ubuntu@<BASE_IP> -N
```

### 2) 데이터 적재 파이프라인 자동화 흐름 (`data-gen-run.py`)
`python load-test/script/data-gen-run.py` 실행 시 아래 순서로 인프라 터널링 및 데이터 주입이 원스톱 자동화됩니다:
1. **터널링 자동 수립/확인**: 로컬 포트 `3308`이 열려있는지 확인하고, 미연결 시 `stress.pem`과 `BASE_IP`를 사용하여 백그라운드 SSH 터널링 프로세스를 실행 (바인딩 완료 대기).
2. **합성 데이터 생성**: `python load-test/data-gen/member_data.py` (회원 500만 기준 대용량 무결성 CSV 파일 생성).
3. **고속 DB 적재**: `python load-test/data-gen/load.py` 실행 (로컬 `localhost:3308` 터널을 통해 RDS MySQL로 `LOAD DATA LOCAL INFILE` 고속 병렬 적재).
4. **인증 토큰 발급 및 k6 동기화**: `python load-test/data-gen/member_login.py`로 `login.csv` 생성.
5. **터널 안전 회수**: 파이프라인 완료(또는 예외 발생) 시 기동했던 SSH 터널 프로세스를 안전하게 종료 (`--no-tunnel` 옵션으로 터널 생략 가능).

---

## 5. 데이터 시나리오 (`archive/chat_message_data.py` 분포 / `member_data.py` 규모 / `member_login.py` 기준)

> ★ 표시된 항목은 실측 데이터로 교체가 권장되는 플레이스홀더입니다.
> 기준 시각: **2026-11-16 12:00:00** (고정), 운영 기간: **90일**, 랜덤 시드: **42**

---

### 1) 전체 규모

| 테이블 | 건수 (기준값) | 비고 |
| :--- | :--- | :--- |
| member | **500만** | 활성 312.5만 / 가입 미완료 96만 / 탈퇴 91.5만 (`member_data.py --members`로 조정) |
| 채팅 도메인 | 활성 회원 × 97.8 (가상 메시지) 기준 역산 | 활성 회원당 채팅방 약 8개. TEXT 메시지·notification은 생성 제외 |
| 나머지 테이블 | 활성 회원 수에 비례 | 아래 각 군 참조 |

`archive/chat_message_data.py`(메시지 기준)로 생성하면 chat_message 100만 기준, 활성 회원 약 1만으로 축소 생성됩니다.

---

### 2) 회원 군

**member** (전체 500만)

| 속성 | 분포 |
| :--- | :--- |
| 상태 | 활성 62.5% / 가입 미완료 19.2% / 탈퇴 18.3% |
| 성별 | 남 80% / 여 20% |
| 연령대 | 20대 50.4% / 30대 35.6% / 10대 6.5% / 40대 6.7% / 50+ 0.8% |
| 가입 플랫폼 | Kakao 72.5% / Google 14.6% / Apple 12.9% |
| 운동 목표 ★ | WEIGHT_LOSS 30% / STRENGTH_GAIN 25% / HEALTH_MAINTENANCE 15% / 나머지 30% |
| 운동 스타일 ★ | 목표 × 성별 7×6 교차 행렬 (371명 실측으로 교체 권장) |
| 운동 경력 | JUST_STARTED 20% / UNDER_ONE_YEAR 25% / ONE_TO_THREE_YEARS 27% / FOUR_TO_SIX_YEARS 15% / OVER_SEVEN_YEARS 13% |
| 신체 | 남: 키 N(174, 6) / 여: 키 N(161, 5), BMI 기반 체중 역산 |
| 가입 시기 | 최근 30일 45% / 30~60일 33% / 60~90일 22% |

**address** (활성 회원 전원, 서울 한정)

| 구 (상위) | 가중치 |
| :--- | :--- |
| 서초구 | 8.4% |
| 강남구 | 7.0% |
| 송파구 | 6.0% |
| 관악구·마포구 | 각 5.0% |
| 나머지 20개 구 | 균등+실측 혼합 |

실측 분포 70% + 균등 분포 30% 혼합. ★ 182명 실측 분포로 교체 권장.

**workout_time** (활성 회원)
1인당 슬롯 1~6개 (15%/25%/25%/20%/7.5%/7.5%), 8개 슬롯 ★ 중 가중치 비례 선택.
슬롯: `WEEKDAY_DAWN/MORNING/AFTERNOON/EVENING`, `WEEKEND_DAWN/MORNING/AFTERNOON/EVENING`
저녁(WEEKDAY_EVENING) 25%, 주말 오후(WEEKEND_AFTERNOON) 15% 등 최고 비중.

**term**: 가입 완료 회원 전원 4개 약관 동의. 미완료 회원 40%는 AGE_OVER_14만 동의.

**member_image**: 가입 완료 전원 프로필 1장. 활성 회원 운동 사진 0~3장 (0장 45% / 1장 25% / 2장 15% / 3장 15%).

---

### 3) 파트너 요청 → 채팅방 군

**workout_partner_request**

| 결과 | 비율 |
| :--- | :--- |
| ACCEPT | 35% |
| 무응답 → PENDING(7일 이내) / EXPIRE(7일 초과) | 45% |
| REJECT | 15% |
| CANCEL | 5% |

재요청률: 거절/취소/만료 후 10% 재시도.
응답 시간 분포: 1시간 이내 30% / 1시간~1일 40% / 1일~7일 30%.
파트너 상한: 회원당 50명 (초과 수락은 PENDING/EXPIRE 처리).

**workout_partner / chat_room / chat_participant**
수락된 파트너 요청 1건 = workout_partner 1건 = chat_room(PRIVATE) 1개 = chat_participant 2행.

**chat_message** (목표 100만)

| 타입 | 구성 |
| :--- | :--- |
| TEXT | 전체의 대부분. 채팅방 등급별 로그유니폼 분포 |
| WORKOUT_REQUEST | 운동 요청 1건당 1개 |
| NOTICE | 운동 요청 상태 전이 1건당 1개 |

채팅방 등급(TIER_P): 1등급 30% / 2등급 35% / 3등급 25% / 4등급 9% / 5등급 1%.
등급별 TEXT 건수: 1등급 0~2건 / 2등급 3~10건 / 3등급 11~40건 / 4등급 41~200건 / 5등급 201~2000건.
메시지 길이: 1~10자 40% / 11~40자 40% / 41~200자 17% / 201~1000자 3%.
발신자: 방 양쪽 회원 중 한 명, 개인별 발송 성향(로그정규 σ=1.0) 적용.

**message_read_status**: TEXT + WORKOUT_REQUEST 메시지마다 수신자 1행. 미읽음 쌍 비율 약 15%.

---

### 4) 운동 요청 군

**workout_request** (채팅방 등급별 건수)

| 상태 | 비율 |
| :--- | :--- |
| PENDING | ~4% (최근 24시간 이내 요청) |
| COMPLETE | ~30% |
| ACCEPT (미래 예정) | ~8% |
| REJECT | ~17% |
| CANCEL | ~21% |
| EXPIRE | ~20% |

응답 시간: 24h 이내 무응답 → PENDING, 24h 초과 무응답 → EXPIRE.
예약 일정: 요청~6시간 20% / 6시간~1일 30% / 1~3일 35% / 3~7일 15%.

**workout_request_snapshot**: 요청 1건당 최초 PENDING 스냅샷 + 상태 전이마다 1행.

**workout_history**: COMPLETE 상태 운동 요청 1건 = history 1행.

**review**: history 대비 작성률 30%. 작성 시점: 완료 후 1일 이내 60% / 1~3일 25% / 3~14일 15%.
유형: GOOD 75% / NORMAL 18% / BAD 7%. 비공개 15%, 텍스트 작성 60%.
태그: 5개 카테고리(운동태도/매너/시간약속/운동실력/소통) × 긍/부정 태그.

**review_reminder_log**: COMPLETE 24시간 후 리뷰 미작성 history에 발송 기록 1행.

---

### 5) 알림 및 통계 군

**notification** 발생 이벤트:

| 이벤트 | 발생 조건 |
| :--- | :--- |
| WORKOUT_PARTNER_REQUEST | 파트너 요청 발송 시 수신자에게 |
| WORKOUT_PARTNER_ACCEPT/REJECT | 수락/거절 시 발신자+수신자 양쪽 |
| WORKOUT_REQUEST / _ACCEPT / _REJECT / _COMPLETE | 운동 요청 전이마다 양쪽 |
| REVIEW_RECEIVE | 리뷰 작성 시 수신자에게 |
| REVIEW_REQUEST | 리뷰 미작성 24시간 후 |

읽음률: 1일 이내 40% / 7일 이내 75% / 이후 95%.

**active_member_stat (DAU)**: 90일 × DAU(활성 회원 대비 15~20%) 행. 파워 유저(10%) 가중치 9배.

**api_stat**: 60개 엔드포인트 × 90일, Zipf 분포(s=1.4) 인기도, DAU당 40회 호출 기준.

---

### 6) 저볼륨 테이블

| 테이블 | 생성 기준 |
| :--- | :--- |
| refresh_token | 활성 회원 × 디바이스 수(1~3대, 80%/18%/2%) × 토큰 이력(Poisson λ≈1.05) |
| fcm_token | 활성 회원 × FCM 보유율 90% (Android 60% / iOS 40%) |
| favorite | 40%는 0건, 나머지는 로그정규(μ=5, σ=1) 건수, 인기도 비례 선택 |
| report | 활성 회원 대비 1%. 회원 신고 70% / 채팅방 신고 30% |
| app_feedback | 활성 회원 대비 5%. 별점 분포: 5점 40% / 4점 30% / 3점 15% / 2점 8% / 1점 7% |
| workout_reward_claim | 운동 완료 3회 이상 회원 중 20% |
| banner_dismiss_log | 활성 회원 40% |
| recommendation_app_feedback_dismiss_log | 활성 회원 30% |

---

### 7) 마스터 데이터 (고정)

| 테이블 | 건수 |
| :--- | :--- |
| review_category | 5개 (운동태도/매너/시간약속/운동실력/소통) |
| review_tag | 카테고리별 4~5개, 긍/부정 구분 |
| report_reason | 8개 (회원 5개 / 채팅방 3개) |
| member_withdraw_reason | 6개 |
| banner | 2개 (APP_FEEDBACK 타입, ACTIVE/INACTIVE) |

---

### 8) 부하 테스트 계정 등급 (`member_data.py` 등급 부여 / `member_login.py` 계정 선택)

활동 점수 = 파트너 요청 수(가중치 5) + 채팅 수(가중치 1) 정규화 합산 순위 기반 분할.

| 등급 | 비율 | 인원(`TRAFFIC=2000`) |
| :--- | :--- | :--- |
| heavy | 5% | 100명 |
| normal | 25% | 500명 |
| light | 70% | 1,400명 |

k6 스크립트는 `login.csv` 전체에서 랜덤 선택 → 이 비율이 부하에 그대로 반영.
`TRAFFIC` 값 변경으로 계정 수 조정 가능 (member.csv 보유 계정 범위 내).

---

## 6. 파일을 열어보기 전 알아야 할 핵심 사항
1. **WAS 컨테이너 재시작 필수**: 이전 테스트 후 잔여 메모리/GC 상태를 초기화하여 공정한 환경을 보장하기 위해 부하 테스트 전 WAS 컨테이너 재시작이 필요합니다.
2. **보안 주의 (`.gitignore`)**: `load-test/.env` 및 `load-test/.ssh/stress.pem` 파일은 서버 접속 비밀키이므로 커밋하거나 외부에 노출하지 마십시오.
3. **독립된 Python 런타임**: 루트 Gradle 프로젝트와 독립된 Python >= 3.14 (`uv`) 환경을 사용합니다 (`load-test/pyproject.toml`).
