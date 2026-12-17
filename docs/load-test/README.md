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
| **데이터 준비 파이프라인 일괄 실행** | `load-test/script/data-gen-run.py` | `data.py` → `load.py` → `login.py` 순차 실행 헬퍼 |
| **부하테스트 계정/토큰/방 목록 생성** | `load-test/data-gen/login.py` | Heavy(5%)/Normal(25%)/Light(70%) 계정 분할, HS256 JWT 및 상위 방 추출 (`login.csv` 생성) |
| **메인 k6 부하 시나리오 수정** | `load-test/k6/script.js` | `GET /api/v1/chats/{roomId}/messages` 대상 단계별 RPS, 스크롤(30%), SLO 임계치 설정 |
| **디버그/보조 k6 시나리오 확인** | `load-test/k6/script2.js`<br>`load-test/k6/demo-script.js`<br>`load-test/k6/demo-script2.js` | 10~100 RPS 램핑 디버깅 및 장기 램핑 테스트 시나리오 |
| **원격 k6 실행 및 로그 동기화** | `load-test/script/k6-script.ps1`<br>`load-test/.env` | k6 서버로의 스크립트 전송, 원격 실행 및 로컬 결과 다운로드 자동화 |
| **테스트 결과/로그 확인** | `load-test/out/result/` | `result-*.log` (RPS별 Latency, Error 요약표), `sample_*.log` (요청/응답 JSON 샘플) |
| **인프라 및 모니터링 환경 확인** | `load-test/!read/readme.md` | 서버/DB 기동, Grafana(3000), Pinpoint(8079) 터널링 절차 |

---

## 3. 파일을 열어보기 전 알아야 할 핵심 사항
1. **WAS 컨테이너 재시작 필수**: 이전 테스트 후 잔여 메모리/GC 상태를 초기화하여 공정한 환경을 보장하기 위해 부하 테스트 전 WAS 컨테이너 재시작이 필요합니다.
2. **보안 주의 (`.gitignore`)**: `load-test/.env` 및 `load-test/key/stress.pem` 파일은 서버 접속 비밀키이므로 커밋하거나 외부에 노출하지 마십시오.
3. **독립된 Python 런타임**: 루트 Gradle 프로젝트와 독립된 Python >= 3.14 (`uv`) 환경을 사용합니다 (`load-test/pyproject.toml`).
