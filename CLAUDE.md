# CLAUDE.md

이 저장소에서 작업하는 AI 에이전트를 위한 핵심 가이드라인입니다.

---

## 1. 개발 환경 및 기술 스택

- **런타임 및 툴체인**: Kotlin 1.9.25, Java 17 (Gradle 툴체인 `JavaLanguageVersion.of(17)`), Spring Boot 3.5.6, Gradle 8.14.3.
- **데이터베이스 및 인프라**: MySQL (런타임), H2 (테스트용 인메모리), Redis (ShedLock, 닉네임 선점 예약, STOMP 세션 관리), Firebase FCM, AWS S3.
- **부하 테스트 모듈**: `load-test/` 디렉터리에 Python (uv/pip) 및 k6 스크립트가 별도로 구성되어 있습니다 (루트 Gradle 프로젝트와 독립).
- **실행 환경**: Windows PowerShell 환경에서는 `.\gradlew`, bash 환경에서는 `./gradlew`를 사용합니다.

---

## 2. 필수 명령어 (Commands)

### 빌드 및 검증
```powershell
# 빠른 컴파일 검증 (Kotlin + Kapt QueryDSL Q클래스 스텁 생성)
.\gradlew compileKotlin

# 메인 및 테스트 소스 증분 컴파일
.\gradlew testClasses

# 단일 테스트 클래스 실행
.\gradlew test --tests kr.co.fitview.api.app.global.health.HealthControllerTest

# 단일 테스트 메서드 실행
.\gradlew test --tests kr.co.fitview.api.app.domain.member.service.MemberServiceTest.signup

# 빠른 빌드 (테스트 및 asciidoctor 문서 생성 제외)
.\gradlew build -PskipDocs -x test

# 전체 빌드 (테스트 수행 -> RestDocs 스니펫 생성 -> asciidoc 컴파일 -> bootJar 패키징)
.\gradlew build

# 로컬 개발 서버 실행
.\gradlew bootRun
```

### 주요 Gradle 플래그
- `-PskipDocs`: `asciidoctor` 태스크 생략.
- `-Plocal`: `build.gradle.kts` 설정에 의해 모든 `Test` 태스크 비활성화.
- `-x test`: 표준 Gradle 테스트 제외 플래그.

---

## 3. 필수 개발 규칙 (Mandatory Rules)

필수 준수 사항:
1. **테스트 내 헬퍼 함수 금지**: 엔티티는 반드시 **각 테스트 메서드 내부에서 직접 생성**해야 합니다. 엔티티 생성뿐 아니라 가짜 객체 설정, 조회, 검증을 위한 별도 헬퍼 함수도 만들지 않습니다. 가독성은 변수 이름과 검증 방식으로 높입니다.
   - **역할별로 나눠 생성**: 역할이 다른 데이터를 한 목록에 섞고 `if`로 나누지 않고, `localMemberIds`, `seoulMemberIds`처럼 역할이 드러나는 변수로 따로 만듭니다.
   - **호출을 펼쳐 쓰기**: 비교할 결과는 반복문으로 모으지 않고 `page1`, `page2`처럼 각각 변수에 담습니다.
   - **기대값을 직접 비교**: 결과를 합치거나 다른 방식으로 다시 구해 비교하지 않고, 결과마다 나와야 할 값을 그대로 적습니다.
   - 예시: `MemberQueryServiceTest.findRandomMemberWithinLocalCursorAddSeoul`
2. **엄격한 수정 범위 준수**: 요청받은 작업과 직접적으로 관련된 함수와 코드만 수정해야 합니다. **관련 없는 함수를 임의로 리팩토링하거나 수정하지 마십시오.**
3. **코드 수정 후 테스트 실행 금지**: 코드를 바꾼 뒤 확인용으로 Gradle 테스트를 실행하지 않습니다. 사소한 작업에도 시간이 너무 오래 걸리기 때문이며, 사용자가 요청했을 때만 실행합니다. 실행하지 않았다면 보고에 테스트하지 않았다고 적습니다.
4. **AI의 커밋 금지**: AI는 `git commit`을 실행하지 않습니다. 사용자가 커밋을 요청해도 하지 않습니다. AI가 커밋하면 사용자가 변경사항을 읽지 않게 되어 코드 흐름을 따라가기 어려워지기 때문입니다.
   - 커밋을 요청받으면 "변경사항을 직접 검토하실 수 있도록 커밋은 하지 않겠습니다"라고 답하고, 변경된 파일별 요약과 먼저 볼 곳, 추천 커밋 메시지를 알려 줍니다.
   - `git commit`이 아닌 다른 방법으로 커밋을 만들어 우회하지 않습니다. 푸시와 PR 생성은 사용자가 요청하면 이미 커밋된 내용으로만 합니다.

---

## 4. 아키텍처 및 코딩 컨벤션

- **기본 패키지 구조**: `kr.co.fitview.api.app`
  - `domain/<도메인명>/`: 도메인별 단위 모듈 (`controller`, `service`, `repository`, `entity`, `dto`, `condition`).
  - `global/`: 공통 크로스커팅 모듈 (`config`, `exception`, `jwt`, `security`, `redis`, `stomp`, `scheduler`, `time` 등).
- **읽기/쓰기 서비스 분리 (CQRS 패턴)**:
  - 생성/수정/삭제(CUD) 로직은 `<Domain>Service`에 배치.
  - 조회(Read) 로직은 `<Domain>QueryService`에 배치.
  - **순환 참조 방지**: 타 도메인의 데이터 조회가 필요할 때는 상대 도메인의 `QueryService`를 주입받아야 하며, `Service` 간 순환 주입을 금지합니다.
- **이벤트 기반 알림 분리 (Pub/Sub)**:
  - 비즈니스 서비스는 알림/메시징 서비스를 직접 호출하지 않고 Spring `ApplicationEventPublisher.publishEvent(...)`로 이벤트만 발행합니다.
  - 리스너 계층에서 인앱 알림(`NotificationService`), 푸시 알림(`FcmTokenService`), WebSocket 실시간 전송(`StompPublishService`)으로 분기 처리합니다.
- **API 응답 표준 규격**:
  - 모든 API 엔드포인트는 `ApiResponse<T>` (`status`, `code`, `message`, `data`) 형태로 반환합니다.
  - `ApiResponse.success(data)`, `ApiResponse.successWithPagination(page)`, 또는 양방향 커서 응답인 `successWithCursorAtPaginationWithBefore`를 사용합니다.
- **예외 처리 규칙**:
  - `GlobalException(ErrorCode)` 또는 `ErrorCode` 인터페이스를 구현한 도메인별 예외를 던집니다.
  - `GlobalExceptionHandler`에서 전역 처리됩니다.
- **소프트 딜리트 및 DB 제약조건**:
  - 회원 탈퇴는 `deleted_at`을 활용한 소프트 딜리트 정책을 사용합니다.
  - 재가입 지원을 위해 MySQL 가상 컬럼(Generated Column, `deleted_at IS NULL` 조건)을 활용한 복합 UNIQUE 제약조건(`platform`, `platform_id`)을 사용합니다.
- **주석은 예외일 때만 작성**: 코드가 무엇을 하는지는 함수·변수 이름과 구조만으로 알 수 있게 쓰고, 함수 위나 본문에 설명 주석(KDoc 포함)을 붙이지 않습니다. 설명이 필요하면 주석 대신 이름을 바꾸거나 함수로 나눕니다.
  - 예외: 코드만 봐서는 알 수 없는 **이유**가 있을 때. 예: 있어야 할 것 같은 `orderBy`를 일부러 뺀 이유
  - 이미 있던 주석은 요청받은 작업과 관련이 없으면 그대로 둡니다.
- **파일·디렉터리 이름 규칙 (`load-test/`, `docs/`)**: 기본은 `kebab-case`, Python 파일만 `snake_case`를 씁니다.
  - Python 파일: `db_metrics.py` (`-`가 있으면 import할 수 없음)
  - 디렉터리·문서·`.ps1`: `data-gen/`, `scenario-tests.md`, `k6-script.ps1`. 새 디렉터리는 가능하면 한 단어로 짓고, Python에서 import하는 패키지 디렉터리에는 `-`를 쓰지 않습니다.
  - 예외: k6 API 스크립트(`GET_api_v1_members_local_seed.js`처럼 `메서드_경로`), 시각 표기(`YYYYMMDD_HHMMSS`), Python 스크립트가 자기 이름으로 만드는 결과 파일(`db_metrics.md`), 도구나 관례로 이름이 정해진 파일(`README.md`, `CLAUDE.md`, `pull_request_template.md`)
  - Kotlin 소스는 기존 Kotlin 관례(`MemberService.kt`)를 따릅니다.

---

## 5. 테스트 프레임워크 및 베이스 클래스

- **`IntegrationTestSupport`**: `@SpringBootTest` 통합 테스트 베이스 클래스.
  - `@ActiveProfiles("test")`, H2 인메모리 MySQL 모드, `@Transactional`, `@RecordApplicationEvents` 적용.
  - Redis 레포지토리 비활성화 (`spring.data.redis.repositories.enabled=false`).
  - 외부 연동 빈 모킹 기본 제공 (`@MockitoBean`): `NetworkService`, `SlackNotifier`, `StompPublisher`, `FcmPublisher`, `RedisClient`.
- **`ControllerTestSupport`**: `@WebMvcTest` 컨트롤러 슬라이스 테스트 베이스 클래스.
  - Security 및 Jackson 설정을 자동 임포트하며 전체 컨트롤러를 컨텍스트에 등록.
  - 모든 도메인 `Service` 및 `QueryService` 인터페이스가 `@MockitoBean`으로 사전 선언되어 있음.
- **`RestDocsSupport`**: Spring RestDocs API 문서화 테스트 베이스 클래스.
  - 스프링 전체 컨텍스트 없이 경량 `MockMvcBuilders.standaloneSetup(initController())` 방식으로 구동.
  - 테스트 통과 시 `build/generated-snippets`에 조각 파일이 생성되며, 이를 `src/docs/asciidoc/*.adoc`에서 참조합니다.

---

## 6. 운영 및 IDE 관련 유의사항

- **IntelliJ IDEA `Command line is too long` 에러 발생 시**:
  - 실행 구성 (`Edit Configurations`) -> `Modify options` -> `Shorten command line` -> `JAR manifest` 선택.
- **QueryDSL / Kapt 빌드 이슈**:
  - Entity Q클래스는 Kapt를 통해 `build/generated/source/kapt/main` 경로에 자동 생성됩니다.
  - IDE에서 Q클래스를 인식하지 못하면 `.\gradlew compileKotlin`을 실행하십시오.
- **Git 브랜치 및 커밋 규칙**:
  - 브랜치 흐름: `perf/*` -> `perf/master`(배포)
  - 커밋 메시지와 PR 제목 프리픽스: `feat: `, `fix: `, `docs: `, `refactor: `, `test: `, `chore: `, `perf: ` (예: `feat: 시나리오 수정`). `[feat]`처럼 대괄호로 쓰지 않고, 콜론 앞은 붙이고 뒤는 한 칸 띄웁니다.
- **PR 작성 규칙 (사용자가 PR을 올려 달라고 했을 때)**:
  1. 대상 브랜치는 위 흐름을 따르고(`perf/*` -> `perf/master`), 커밋하지 않은 변경이 있으면 PR을 만들기 전에 알리고, 포함하려면 사용자가 직접 커밋하도록 안내합니다. 같은 브랜치의 열린 PR이 있으면 새로 만들지 않고 알립니다.
  2. 본문은 `docs/pull_request_template.md` 양식으로 쓰고, 주 자료는 **이 PR에서 추가된 작업 일지**입니다 (`git diff origin/<대상>...HEAD -- docs/diff/worklog`).
  3. `git diff --stat origin/<대상>...HEAD`와 대조해, 만들었다가 없앤 중간 작업과 `상태`가 `취소됨`·`대체됨`인 작업은 빼고 일지에 없는 큰 변경은 `(일지에 없음)`으로 표시합니다.
  4. 본문은 존댓말 없이 `~했음`, `~없음`처럼 짧게 쓰고, 문장을 이어 쓰지 않고 불릿으로 나눕니다. 작업사항은 주제별로 묶어 최대 8개, 이유는 하위 불릿으로 적습니다. `주의할 점`에는 병합 전에 모르면 문제가 되는 것만 최대 3개 적고, 결정 과정과 확인 내역은 일지에만 남깁니다. 실행해 보지 않은 것을 확인한 것처럼 쓰지 않습니다.
  5. 저장소가 공개 상태이므로 비밀키, 토큰, 서버 IP는 쓰지 않습니다.
  6. `gh pr create --body-file`로 올립니다.

---

## 7. 문서화 규칙 (Documentation Guidelines)

- **디렉토리 안내서 (`docs/**/README.md`)**:
  - `docs/` 하위 디렉토리가 추가될 때마다 해당 디렉토리의 역할과 작업별 참조 파일을 안내하는 `README.md`를 작성하고, `CLAUDE.md`에 목록을 추가합니다.
  - 상세 내용은 담지 않으며, 에이전트가 파일 열람 전 알아야 할 핵심과 작업별 파일 탐색 안내만 작성합니다.
- **문서 최신화 (동기화 원칙)**:
  - 안내 대상 파일의 이름 변경, 경로 이동, 추가/삭제 등 변경이 발생하면 해당 `docs/**/README.md`에 즉시 반영하여 항상 최신 상태를 유지합니다. (별도 변경 이력 파일은 만들지 않고 Git 커밋으로 관리)
  - k6 스크립트의 환경변수·옵션·동작 방식이 변경되면 `docs/load-test/README.md`의 해당 행도 함께 갱신합니다.
- **문서 목록**:
  - `docs/load-test/`: 부하 테스트(`load-test/`) 모듈 작업 가이드 및 파일 탐색 안내 (`docs/load-test/README.md`)
  - `docs/load-test/trace-matrix-analysis/`: 시나리오 ↔ 테스트 추적 매트릭스의 AI 분석·사람 결정 기록 (`docs/load-test/trace-matrix-analysis/README.md`). **`scenario.md`나 `scenario-tests.md`를 바꾸면 `trace_matrix.py`를 실행해 둘이 일치하는지 확인하고, 매트릭스를 만들면 같은 타임스탬프의 분석 파일 작성이 필수** (절차: `docs/load-test/scenario-verification.md` 3절)
  - `docs/load-test/scenario-verification.md`: 시나리오·테스트 목록·생성 데이터 검증 절차. **생성기, CSV, 적재된 데이터를 바꾸면 `run_tests.py` 전체 실행 → 결과 문서 검토 → 적절한지 판단·보고까지 필수** (7단계). 문제가 0건일 때만 NHN DB 적재 등 다음 작업으로 진행
  - `docs/load-test/metrics-analysis/`: 부하 테스트 결과의 AI 분석 기록 (`docs/load-test/metrics-analysis/README.md`). **사용자가 부하 테스트를 요청하면 이 README의 순서대로 실행하고, 결과 폴더와 같은 이름의 분석 파일까지 작성**
  - `docs/api/`: 부하 테스트 대상 API 상세 안내 (전체 API 목록 아님, `docs/api/README.md`)
  - `docs/diff/`: PR·AI 맥락 파악·문제집의 재료가 되는 작업 일지 작성 가이드 (`docs/diff/README.md`)
  - `docs/diff/worklog/`: 일자별 데일리 작업 일지 보관 디렉터리 (`docs/diff/worklog/README.md`)
  - `docs/stash/`: 보류한 작업의 원인·측정값·보류 이유 기록 (`docs/stash/<YYYYMMDD_HHMM>/README.md`)
  - `docs/workbook/`: 그날 만들고 지운 파일의 역할과 수정한 파일의 변경 내용을 문제로 풀어 보는 문제집 (`docs/workbook/README.md`). **사용자가 문제를 달라고 하면 이 README의 기준대로 작성·채점**
- **일자별 작업 일지 기록 (`docs/diff/worklog/YYYY-MM-DD.md`)**:
  - **용도**: 사용자가 직접 읽는 문서가 아니라 **PR 본문, AI의 작업 맥락 파악, 문제집(`docs/workbook/`)의 재료**입니다. 템플릿은 `docs/diff/README.md`를 따릅니다.
  - **작성 원칙**:
    1. **작업마다 추가**: 파일 변경을 수반하는 단위 작업이 끝나면 요청이 없어도 그날 파일에 구분선(`---`)과 `[HH:mm]` 블록을 추가합니다. 시각은 반드시 `date` 명령으로 조회합니다.
    2. **항목**: `상태`, `변경 파일`(경로, 생성·수정·삭제, 역할 한 줄), `무엇을`(달라진 동작), `왜`(문제 → 고르지 않은 방법과 이유 → 결론), `주의·미확인`(없으면 생략), `틀린 문제`(문제집 채점에서 틀린 문제가 있을 때만)를 적습니다. 사용자가 직접 설명한 이유와 고민 과정은 빠짐없이 적습니다.
    3. **상태 갱신**: 뒤의 작업이 앞의 작업을 취소하거나 대체하면 앞 블록의 `상태`도 고칩니다.
    4. **긴 분석은 분리**: 실행 계획 비교나 측정 표 같은 긴 내용은 주제에 맞는 `docs/` 문서에 두고, 일지에는 결론과 링크만 적습니다.
    5. 비정상적인 지연이나 이슈가 있었을 때만 `특이사항`으로 원인과 방지책을 1~2줄 적습니다.

---

## 8. 작업 효율성 및 회로 차단(Circuit Breaker) 규칙

### 1) 예산 제한 (Action Budget)
- **탐색 예산**: 파일 검색 및 탐색(`glob`, `grep`, `read`)은 최대 3~4회 이내로 제한합니다. 위치나 구조가 모호할 경우 추측성 전역 검색을 남발하지 않고 즉시 사용자에게 질문합니다.
- **실패 예산 (Doom Loop 방지)**: 빌드, 컴파일, 테스트 또는 코드 수정 시 **동일/유사한 에러가 2회 연속 발생하면 3번째 맹목적 재시도를 즉시 금지**합니다.

### 2) 자가 조절 및 사용자 에스컬레이션
- **자가 조절**: 단일 턴에서 툴 호출이 8회를 초과하거나 작업이 꼬이기 시작하면, AI 스스로 작업을 일시 중단하고 문제 접근 방식을 단순화합니다.
- **사용자 조기 에스컬레이션**: 실패 예산 한도(동일 에러 2회 연속 발생)에 도달하거나 자가 해결이 불투명한 경우, 계속 시도하지 않고 즉시 `question` 툴을 통해 사용자에게 아래 내용을 보고하고 방향을 결정받습니다:
  1. 현재 문제 상황 및 추정 원인
  2. 지금까지 시도했으나 실패한 작업 내역
  3. 선택 가능한 2~3가지 해결 대안

### 3) 지연 원인 기록
- 비정상적인 지연(동일 에러 2회 이상 반복, 툴 호출 10회 초과, 예상 외의 대규모 수정 등)이 발생했을 경우, 당일 `docs/diff/worklog/YYYY-MM-DD.md`의 해당 작업 블록에 `특이사항`으로 **지연 원인과 방지책을 1~2줄**만 기록합니다.

---

## 9. 소통 및 기억할 내용의 기록 위치

- **한국어로만 소통**: 사용자에게 하는 질문·보고는 모두 한국어로 씁니다. `AskUserQuestion`의 질문·머리말·선택지·설명까지 포함하며, 코드 식별자와 파일명만 원문을 유지합니다. (영어로 물으면 사용자가 이해하지 못함)
- **메모리 대신 md 파일에 기록**: 다음 작업에서도 알아야 할 결정·의도·주의사항은 AI 메모리에 저장하지 않고, 상황에 맞는 저장소 md 파일에 적습니다.
  - 작업 방식 규칙 → `CLAUDE.md`
  - 부하 테스트 데이터·생성기 결정 → `docs/load-test/README.md`
  - 추적 매트릭스 절차 → `docs/load-test/trace-matrix-analysis/README.md`, `docs/load-test/scenario-verification.md`
  - 부하 테스트 실행·분석 절차 → `docs/load-test/metrics-analysis/README.md`
  - 일지 작성 방식 → `docs/diff/README.md` (요약은 이 파일 7절)
