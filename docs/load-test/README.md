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
| **모의 데이터 생성 및 분포 수정** | `load-test/data-gen/data.py` | 38개 테이블 데이터 생성 로직 (건수, Zipf 인기도, 시간대/지역 가중치 등) |
| **MySQL 대량 적재 로직 수정** | `load-test/data-gen/load.py` | `LOAD DATA LOCAL INFILE` 멀티스레드 병렬 적재 및 스키마 초기화 |
| **DB 스키마 정합성 검증** | `load-test/data-gen/check.py` | DDL 정의와 MySQL `perf` 데이터베이스 간 컬럼/타입 일치 여부 비교 |
| **데이터 준비 파이프라인 일괄 실행** | `load-test/script/data-gen-run.py` | SSH 터널 자동 수립(3308) → `data.py` → `load.py` → `login.py` 순차 실행 및 터널 자동 종료 헬퍼 |
| **부하테스트 계정/토큰/방 목록 생성** | `load-test/data-gen/login.py` | Heavy(5%)/Normal(25%)/Light(70%) 계정 분할, HS256 JWT 및 상위 방 추출 (`login.csv` 생성) |
| **주변 회원 조회 API k6 시나리오 확인/수정** | `load-test/k6/GET_api_v1_members_local_seed.js` | `GET /api/v1/members/local/{seed}` 대상 폐쇄형(VU 고정) 부하. 핵심 지표 goodput(초당 200+ok+`GOOD_MS` 이내 응답 수). 요청마다 새 seed, login.csv 전체 랜덤 선택. 필터: 70% 없음 / 30% FILTER_PRESETS 5종 31가지 조합 균등 랜덤(`NO_FILTER_RATE`로 비율 조정) |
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
2. **합성 데이터 생성**: `python load-test/data-gen/data.py` (대용량 무결성 CSV 파일 생성).
3. **고속 DB 적재**: `python load-test/data-gen/load.py` 실행 (로컬 `localhost:3308` 터널을 통해 RDS MySQL로 `LOAD DATA LOCAL INFILE` 고속 병렬 적재).
4. **인증 토큰 발급 및 k6 동기화**: `python load-test/data-gen/login.py`로 `login.csv` 생성.
5. **터널 안전 회수**: 파이프라인 완료(또는 예외 발생) 시 기동했던 SSH 터널 프로세스를 안전하게 종료 (`--no-tunnel` 옵션으로 터널 생략 가능).

---

## 5. 파일을 열어보기 전 알아야 할 핵심 사항
1. **WAS 컨테이너 재시작 필수**: 이전 테스트 후 잔여 메모리/GC 상태를 초기화하여 공정한 환경을 보장하기 위해 부하 테스트 전 WAS 컨테이너 재시작이 필요합니다.
2. **보안 주의 (`.gitignore`)**: `load-test/.env` 및 `load-test/.ssh/stress.pem` 파일은 서버 접속 비밀키이므로 커밋하거나 외부에 노출하지 마십시오.
3. **독립된 Python 런타임**: 루트 Gradle 프로젝트와 독립된 Python >= 3.14 (`uv`) 환경을 사용합니다 (`load-test/pyproject.toml`).
