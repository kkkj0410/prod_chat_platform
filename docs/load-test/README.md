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
| **회원 수 기준 대용량 생성 (500만)** | `load-test/data-gen/member_data.py` | 주변 회원 조회 API 전용 생성기. `--members`(활성, 기본 312.5만 → member 500만) 기준으로 API가 읽는 7개 테이블(member, address, member_image, image, workout_partner_request, chat_room, chat_participant)만 만들고, 출력 폴더에 남은 다른 테이블 CSV는 삭제. archive를 import하지 않는 독립 스크립트. 요청 생성 방식·생략 테이블에서 오는 값(score 36, last_message_at NULL)·조정 파라미터는 파일 상단 docstring과 상수 주석 |
| **데이터 시나리오 확인 (원본)** | `docs/load-test/scenario.md`<br>`docs/load-test/schema.sql` | 사람이 정의한 시나리오 원본과 컬럼 단위 생성 규칙(DDL). AI 수정 금지, 생성 스크립트보다 우선 |
| **시나리오 검증 절차 (작업 방식)** | `docs/load-test/scenario-verification.md` | 시나리오 원본 고정 → 테스트 목록 작성 → 태그 연결 → 추적 매트릭스로 빈틈 확인 → 사용자에게 이유별 보고 → 결정 반영 순서. 테스트 목록이나 시나리오 태그를 다루기 전에 먼저 읽을 것 |
| **시나리오 ↔ 테스트 대조 (추적 매트릭스)** | `load-test/script/trace_matrix.py`<br>`load-test/out/trace-matrix/` | 시나리오 태그와 테스트 목록을 읽어 조건별 테스트 표, 테스트 없는 조건, 태그 없는 테스트, 잘못된 태그를 `trace-matrix-YYYYMMDD_HHMMSS.md`로 출력 (자동 생성, git 제외). 실행: `python load-test/script/trace_matrix.py` |
| **추적 매트릭스 AI 분석** | `docs/load-test/trace-matrix-analysis/` | 매트릭스와 같은 타임스탬프의 `analysis-*.md`. 불일치·빈틈마다 이유와 타당성, 사람 결정 기록 (git 포함). 구성은 디렉토리 `README.md` |
| **시나리오 검증 테스트 목록** | `docs/load-test/scenario-tests.md` | 적재된 데이터가 시나리오를 지키는지 확인할 항목(ID·근거·판정). 사람이 확정한 뒤 조회 SQL(`load-test/tests/test_s*.py`) 작성 |
| **시나리오 테스트 전체 실행** | `load-test/script/run_tests.py` | `TEST_` 인덱스 생성 → `tests/test_s*.py` 전부 실행 → `TEST_` 인덱스 삭제 (실패·Ctrl+C에도 삭제). 대상은 `localhost:LOCAL_PORT`(`load-test/.env`)의 `perf`. 데이터는 적재하지 않음. 실행: load-test에서 `uv run python script/run_tests.py` |
| **시나리오 테스트 SQL 확인/수정** | `load-test/tests/test_s0_time.py` ~ `test_s8_ddl.py`<br>`load-test/tests/sql.py` | 절마다 파일 하나. SQL을 안에 두고 조회 결과를 `out/query/*.json`으로 저장한 뒤 `report.py`로 문서를 만듦. 모든 테이블이 적재된 것을 전제로 작성 (사용자 결정 2026-12-25). 여러 파일이 함께 쓰는 SQL 틀(비율표, 위반 건수, 상위 회원 비중, 순위 상관)은 `sql.py`. T8-01(CSV 머리글 비교)은 SQL로 확인할 수 없어 제외. 테이블 전체를 읽는 쿼리는 보조 인덱스를 고르지 않게 `NO_INDEX` 힌트를 둠 |
| **테스트 결과 문서 형식 수정** | `load-test/tests/report.py`<br>`load-test/out/snapshot/` | 시나리오 원문 → 테스트 항목 → 결과표 → 사용한 쿼리(토글) 순서의 `<YYYYMMDD_HHMMSS>/<테스트 파일명>.md` 생성. 디렉터리는 실행할 때마다 새로 만들고, `run_tests.py`로 실행하면 T0~T8 문서가 한 디렉터리에 모임 (판정 없음, git 제외). 쿼리를 다시 돌리지 않고 문서만 만들려면 `uv run python tests/report.py out/query/<파일>.json` |
| **테스트용 인덱스 추가/삭제** | `load-test/tests/index.py` | 이름은 `TEST_`로 시작. **SQL을 고쳐도 단독 실행이 30초를 넘는 쿼리에만** 추가 (사용자 결정 2026-12-25). `EXPLAIN ANALYZE`도 30초를 넘으면 중단하고 판단. 직접 실행: `uv run python tests/index.py create` 또는 `drop` |
| **테스트 DB 접속·동시 실행 수 수정** | `load-test/tests/db.py` | 접속 정보, 세션 메모리 설정, 동시 실행 수(3) |
| **모의 데이터 분포 수정** | `load-test/data-gen/member_data.py` 상단 상수 | 시나리오 값(§ 표시)과 시나리오에 없어 정한 생성 파라미터(`SEND_SIGMA`, `POP_CLAMP_Q` 등, 테스트 결과로 조정)를 나눠 둠 |
| **[보관] 메시지 기준 생성기** | `load-test/data-gen/archive/chat_message_data.py` | 전체 테이블을 만들던 이전 생성기 (수정 금지, 현재 파이프라인에서 쓰지 않음) |
| **MySQL 대량 적재 로직 수정** | `load-test/data-gen/load.py` | `LOAD DATA LOCAL INFILE` 멀티스레드 병렬 적재 및 스키마 초기화 |
| **NHN DB 적재** | `load-test/data-gen/load.py` | 로컬과 NHN 모두 `load.py`로 적재 (사용자 결정 2026-12-27). SSH 터널(3308)을 연 뒤 load-test에서 `uv run python data-gen/load.py --truncate --no-wipe`. 주의점은 4절 3) |
| **DB 스키마 정합성 검증** | `load-test/data-gen/check.py` | DDL 정의와 MySQL `perf` 데이터베이스 간 컬럼/타입 일치 여부 비교 |
| **데이터 준비 파이프라인 일괄 실행** | `load-test/script/data_gen_run.py` | SSH 터널 자동 수립(3308) → `member_data.py` → `load.py` → `member_login.py` 순차 실행 및 터널 자동 종료 헬퍼 |
| **부하테스트 계정/토큰 생성** | `load-test/data-gen/member_login.py` | member.csv 스트리밍 + 등급별 저수지 샘플링으로 Heavy(5%)/Normal(25%)/Light(70%) 계정 선택, `.env`의 `JWT_SECRET`(서버의 `jwt.secret`과 같은 값)으로 HS256 JWT 발급 (`out/login/login.csv`: tier,email,member_id,accessToken) |
| **채팅 조회용 계정/방 목록 생성 (보관)** | `load-test/data-gen/archive/chat_message_login.py` | [보관] JWT + 회원별 최근 방(recent_rooms)/나머지 방(other_rooms) 추출. archive k6 채팅 조회 스크립트용 |
| **주변 회원 조회 API k6 시나리오 확인/수정** | `load-test/k6/GET_api_v1_members_local_seed.js` | `GET /api/v1/members/local/{seed}` 대상 폐쇄형(VU 고정) 부하. 핵심 지표 goodput(초당 200+ok+`GOOD_MS` 이내 응답 수). 1페이지마다 login.csv 전체에서 랜덤 선택한 회원과 새 seed를 쓰고, 정상 응답이면서 `hasNext`가 true면 30% 확률로 같은 회원·seed·필터의 다음 페이지를 요청(`NEXT_PAGE_RATE`로 조정, 0이면 1페이지만). 요청 비율은 1페이지 약 70%, 2페이지 이상 약 30% (사용자 결정 2026-12-30). 결과의 `by page` 표에 페이지별(1, 2, 3, 4+) 비율과 응답 시간이 나옴. `BASE_URL`은 필수이며 `k6-script.ps1`이 `.env`의 `BASE_IP`로 만들어 넘김(공개 저장소라 스크립트에 서버 주소를 적지 않음). 필터: 70% 없음(`NO_FILTER_RATE`) / 10% 좁은 필터, 목표 1개 + 스타일 1개 42가지(`NARROW_FILTER_RATE`, 사용자 결정 2026-12-30) / 나머지 20% 넓은 필터, FILTER_PRESETS 5종 31가지 조합. 결과의 `by filter` 표에 필터별 응답 시간이 나옴. 넓은 필터의 각 프리셋은 슬로우쿼리 탐지 목적으로 넓은 값 범위 적용 (age 20~30대, goal 상위 3개, style 4개, experience 전범위-13%, body ±2σ) |
| **채팅 조회 API k6 시나리오 확인/수정** | `load-test/k6/archive/GET_api_v1_chats_chatRoomId_messages.js` | `GET /api/v1/chats/{roomId}/messages` 대상 단계별 RPS, 스크롤(30%), SLO 임계치 설정 (보관용, 신규 스크립트는 `load-test/k6/`에 추가) |
| **부하 테스트 실행 (k6 + 지표 추출)** | `load-test/script/k6-script.ps1`<br>`load-test/.env` | 한 번 실행으로 서버 점검(k6·캐시·WAS 접속, WAS에서 Redis·DB 연결) → 로컬 도구 점검(Prometheus·Pinpoint·Grafana, 꺼져 있으면 켬) → `perf-re` 터널 연결 → WAS 컨테이너 재시작 → CPU 안정 대기(10% 미만 60초, 최대 5분) → 원격 k6 실행 → 결과 다운로드 → `metrics.py`로 같은 측정 시간대의 지표 추출까지 수행. 결과는 `out/metrics/<테스트 시각>/`에 모임. 준비 단계에서 문제가 있으면 테스트를 시작하지 않음 (`-Script` 대상 스크립트, `-EnvArgs` k6 환경변수, `-Tag` 폴더 이름 태그, `-CheckOnly` 재시작 없이 점검만, `-SkipMetrics` 준비·추출 없이 k6만) |
| **부하 테스트 결과 AI 분석** | `docs/load-test/metrics-analysis/` | 부하 테스트 요청을 받았을 때의 실행 순서와 분석 규칙(`README.md`), 결과 폴더와 같은 이름의 `analysis-*.md`. 병목 추정과 근거, 사람 결정 기록 (git 포함) |
| **테스트 결과/로그 확인** | `load-test/out/metrics/<테스트 시각>/k6.log`<br>`load-test/out/result/` | `k6.log`는 VU(RPS) 단계별 처리량·응답 시간·오류 요약표이며, `metrics.py --last-log`의 DB·Pinpoint·Prometheus 결과가 같은 폴더에 모임. `out/result/`에는 `sample-*.log`(요청/응답 JSON 샘플)만 받음. 2026-12-27 이전 샘플은 `sample_*.log` |
| **지표 추출 전체 실행** | `load-test/script/metrics.py`<br>`load-test/metrics/` | 조회 구간을 한 번 정해 `metrics/*.py`의 `run(source, phases, out_dir)`에 넘겨 모두 실행 (모든 지표가 같은 구간 사용, 개별 실행 없음). 새 지표는 `run()`이 있는 파일을 `load-test/metrics/`에 넣으면 자동 포함되며, 결과는 `k6.log`가 있는 폴더(k6 로그를 쓰지 않으면 실행 시각으로 만든 `load-test/out/metrics/<YYYYMMDD_HHMMSS>/`)에 `<스크립트 이름>.md`로 모임 (git 제외). 측정이 없거나 조회에 실패한 지표는 이유만 적은 `.md`를 남김. 실행: load-test에서 `uv run python script/metrics.py` (최근 30분), 부하 테스트 직후에는 `--last-log` (최근 k6 로그의 단계별), 그 밖에 로그 경로나 `--from`/`--to` |
| **DB 서버 지표 추출 (CPU·메모리·디스크)** | `load-test/metrics/db_metrics.py`<br>`load-test/out/metrics/<실행 시각>/db_metrics.md`, `.csv` | NHN RDS API에서 지표 11종을 받아 k6 결과 로그의 단계별 측정 구간마다 평균/최대 표(`.md`)와 1분 단위 원본(`.csv`)을 만듦 (git 제외). `.env`에 `NHN_RDS_APPKEY`, `NHN_DB_INSTANCE_ID` 필요. 조회 전용인 v2.0 API를 쓰므로 Access Key·Secret은 넣지 않음. 지표가 1분 간격이라 기본 측정 시간(2분)에서는 단계마다 값이 2개 정도라 참고만 하고, 자세히 볼 때만 k6를 `MEASURE_S=300`으로 실행. |
| **WAS·k6 서버 지표 추출 (Prometheus)** | `load-test/metrics/prometheus_metrics.py`<br>`load-test/out/metrics/<실행 시각>/prometheus_metrics.md`, `.csv` | Prometheus(`localhost:9090`, 보관 15일)에서 WAS 서버(CPU 사용처, 네트워크 등)·JVM(힙, GC, 스레드)·웹 요청(Tomcat, 처리 시간, 오류)·DB 커넥션(HikariCP)·k6 서버 지표 36종을 구간별 평균/최대로 정리. 지표를 추가하려면 파일 상단 `SECTIONS`에 조회식을 넣음 |
| **느린 요청 분석 (Pinpoint)** | `load-test/metrics/pinpoint_metrics.py`<br>`load-test/out/metrics/<실행 시각>/pinpoint_metrics.md` | Pinpoint 웹(`localhost:8079`)의 비공식 API(2.5.4 확인)로 측정 구간마다 가장 느린 50건의 호출 상세를 받아 메서드·SQL별 자체 시간 순위와 가장 느린 3건(토글에 전체 호출 트리)을 `.md`로 정리 (git 제외). 요청 수·p95는 k6 결과를 기준으로 할 것. |
| **느린 쿼리 분석 (EXPLAIN)** | `load-test/metrics/slow_query.py`<br>`load-test/out/metrics/<실행 시각>/slow_query.md` | 측정 구간에 최대 1초(`long_query_time`) 이상 걸린 SELECT 중 총 실행 시간이 가장 긴 1개를 `performance_schema`에서 골라, 실행 통계·실제 값이 든 쿼리·`EXPLAIN`·`EXPLAIN ANALYZE` 결과를 `.md`로 정리 (git 제외). WAS를 거치는 SSH 터널을 직접 열고 닫으며, 읽기 전용으로 접속해 쿼리를 한 번 실행함(최대 60초). 통계는 DB 시작 이후 누적값이고, 1,024바이트를 넘어 잘린 쿼리는 제외 |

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

### 2) 데이터 적재 파이프라인 자동화 흐름 (`data_gen_run.py`)
`python load-test/script/data_gen_run.py` 실행 시 아래 순서로 인프라 터널링 및 데이터 주입이 원스톱 자동화됩니다:
1. **터널링 자동 수립/확인**: 로컬 포트 `3308`이 열려있는지 확인하고, 미연결 시 `stress.pem`과 `BASE_IP`를 사용하여 백그라운드 SSH 터널링 프로세스를 실행 (바인딩 완료 대기).
2. **합성 데이터 생성**: `python load-test/data-gen/member_data.py` (회원 500만 기준, 주변 회원 조회 API가 읽는 7개 테이블 CSV 생성).
3. **고속 DB 적재**: `python load-test/data-gen/load.py` 실행 (로컬 `localhost:3308` 터널을 통해 RDS MySQL로 `LOAD DATA LOCAL INFILE` 고속 병렬 적재).
4. **인증 토큰 발급 및 k6 동기화**: `python load-test/data-gen/member_login.py`로 `login.csv` 생성.
5. **터널 안전 회수**: 파이프라인 완료(또는 예외 발생) 시 기동했던 SSH 터널 프로세스를 안전하게 종료 (`--no-tunnel` 옵션으로 터널 생략 가능).

### 3) NHN DB에 `load.py`로 적재할 때 주의점
- **접속 대상**: `DB_PORT`를 지정하지 않으면 3308(NHN DB 터널)로 접속합니다. 로컬 DB에 넣을 때는 `DB_PORT=3307`을 지정합니다.
- **`--no-wipe` 필수**: 빼면 적재할 테이블뿐 아니라 `perf`의 모든 테이블을 비웁니다. `data_gen_run.py`는 이 옵션 없이 `load.py`를 실행하므로 NHN DB의 모든 테이블을 비우고, CSV도 새로 만듭니다.
- **결과 확인**: 테이블 적재가 실패해도 종료 코드는 0입니다. 테이블별 메시지에서 실패와 경고를 보고, 행 수를 CSV와 비교합니다. 경고가 있으면 값까지 비교합니다.
- **연결 유지**: 끝날 때까지 PC와 터널이 켜져 있어야 합니다. 테이블 하나를 한 번에 커밋하므로, 끊기면 그 테이블은 처음부터 다시 넣습니다.

---

## 5. 데이터 시나리오

- **원본:** `docs/load-test/scenario.md` (사람이 정의, AI 수정 금지). 컬럼 단위 생성 규칙은 `docs/load-test/schema.sql`.
- **규모 예외:** `member_data.py`는 member 500만(활성 312.5만)으로 확대함.
- **생성 범위 (사용자 결정 2026-12-23):** 부하 테스트 대상이 주변 회원 조회 API라서 그 API가 읽는 7개 테이블만 생성함. 테스트 목록은 전체 행 전제를 유지하므로 생략한 테이블이 필요한 항목은 로컬에 남은 이전 데이터로 조회되어 이번 생성 데이터의 결과가 아님. 7개 테이블만으로 확인할 수 있는 항목 중 알려진 불일치는 T2-04(상한 초과 최근 요청을 PENDING으로 둬 PENDING이 목표 2%보다 높은 약 2.8%)와 T7-12(탈퇴 사유 마스터 미생성으로 사유 NULL)
- **파트너 요청 만료 24시간 (사용자 결정 2026-12-27):** 시나리오가 7일로 잘못 정해져 있어 실제 코드에 맞춰 24시간으로 고침. CSV와 로컬 DB는 같은 날 24시간 기준으로 다시 만들었고, NHN DB도 같은 날 24시간 기준 데이터로 다시 적재함. 기준 시각이 2026-11-16이므로 새로 만들어도 남은 PENDING은 현재 시각으로는 모두 만료 대상임
- **운동 요청 메시지 `SWEAT` (사용자 결정 2026-12-29):** 앱 코드에 맞춰 `SEAT`를 `SWEAT`으로 고침. NHN DB의 데이터도 같은 날 모두 바꿈. 그 전에 만든 CSV와 로컬 DB는 `SEAT`로 남아 있어, 로컬 테스트에서 T2-09와 T8-05가 어긋나고 이 CSV를 다시 적재하면 `SEAT`로 되돌아감. 적재 전에 CSV를 새로 만들 것
- **생략 테이블에서 오는 값 (사용자 결정 2026-12-23):** 원본이 없는 상태로 계산함. `member.score` 36, `chat_room.last_message_at` NULL, `member.member_withdraw_reason_id` NULL
- **파트너 상한 50명의 의도 (사용자 확인 2026-12-20):** 서버 비즈니스 규칙이 아님(서버에는 상한 없음). 인기도 편중 때문에 한 회원에게 채팅방이 비현실적으로 몰리는 것을 막는 현실성 장치. 상한을 바꾸거나 없애자고 제안할 때 이 의도를 기준으로 판단
- **사람 소유 문장:** `scenario.md` [규모 예외] 절의 "모든 테이블의 행을 본문대로 생성" 문장은 현재 생성 범위와 다르지만 사람이 고칠 부분이라 AI가 수정하지 않음
- **결과 확인 (사용자 결정 2026-12-25):** CSV를 읽는 pytest는 모두 없애고 로컬 `perf`를 SQL로 조회해 확인함. `uv run python script/run_tests.py` (load-test에서). 데이터나 생성기를 바꾸면 전체 실행 → 결과 문서 검토 → 적절한지 판단까지 수행함 (절차: `docs/load-test/scenario-verification.md` 7단계). 감안하기로 정한 불일치를 새로 정하면 이 절에 기록
- **로컬 적재:** `DB_PORT=3307`로 `load.py --truncate --no-wipe`. `--no-wipe`가 없으면 `perf` 스키마 전체를 비움. 로컬의 7개 생성 테이블은 이전 적재 때 보조 인덱스·FK를 뺀 상태이며, 저장해 둔 원래 구조는 `load-test/out/local-ddl/`에 있음
- **검증:** 시나리오 일치 여부는 테스트 목록(`docs/load-test/scenario-tests.md`)의 ID별 SQL 조회 결과를 사람이 보고 판단. 생성 스크립트를 보고 시나리오 문서를 역으로 쓰거나 보완하지 않음. 절차는 `docs/load-test/scenario-verification.md`.

### `archive/chat_message_data.py`의 알려진 시나리오 불일치 (완료본, 수정하지 않음)

메시지 기준 생성기는 이미 끝난 보관본이라 아래 불일치를 고치지 않습니다 (사용자 결정 2026-12-20).

| 시나리오 (`scenario.md`) | `archive/chat_message_data.py` 동작 |
| :--- | :--- |
| §0 파트너 상한(50명) 초과 수락분은 EXPIRE | 요청 7일 이내면 PENDING, 이후면 EXPIRE |
| §1 PROFILE 사진은 가입 완료 회원의 85% | 가입 완료 회원 100% |
| §1 role ADMIN 극소수 | ADMIN 생성 코드가 주석 처리되어 0명 |
| §1 address는 가입 완료(활성 + 탈퇴) 회원당 1건 | 활성 회원에게만 생성 |

### 부하 테스트 계정 등급 (시나리오 외 규칙, `member_data.py` 등급 부여 / `member_login.py` 계정 선택)

활동 점수 = 회원이 보내고 받은 파트너 요청 수. 활성 회원을 이 순위로 나눠 email을 `{tier}{순위}@email.com`으로 씀 (채팅 메시지를 만들지 않아 채팅 수는 빠짐).

| 등급 | 비율 | 인원(`TRAFFIC=2000`) |
| :--- | :--- | :--- |
| heavy | 5% | 100명 |
| normal | 25% | 500명 |
| light | 70% | 1,400명 |

k6 스크립트는 `login.csv` 전체에서 랜덤 선택 → 이 비율이 부하에 그대로 반영.
`TRAFFIC` 값 변경으로 계정 수 조정 가능 (member.csv 보유 계정 범위 내).

---

## 6. 파일을 열어보기 전 알아야 할 핵심 사항
1. **WAS 컨테이너 재시작 필수**: 이전 테스트 후 잔여 메모리/GC 상태를 초기화하여 공정한 환경을 보장하기 위해 부하 테스트 전 WAS 컨테이너 재시작이 필요합니다. `k6-script.ps1`이 자동으로 합니다.
2. **보안 주의 (`.gitignore`)**: `load-test/.env` 및 `load-test/.ssh/stress.pem` 파일은 서버 접속 비밀키이므로 커밋하거나 외부에 노출하지 마십시오.
3. **독립된 Python 런타임**: 루트 Gradle 프로젝트와 독립된 Python >= 3.14 (`uv`) 환경을 사용합니다 (`load-test/pyproject.toml`).
