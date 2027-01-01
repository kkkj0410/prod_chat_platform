# API Guide (`docs/api`)

부하 테스트 스크립트 작성용 API 안내서입니다. **전체 API를 나열하지 않으며**, 부하 테스트 대상 API만 기술합니다. 그 외 API는 컨트롤러 소스를 확인하십시오.
대상 API가 늘어나면 아래 목차에 추가하고, 소스 변경 시 해당 절을 갱신합니다.

## 목차
- [GET /api/v1/members/local/{seed}](#get-apiv1memberslocalseed)

---

## 공통 규칙

- **인증**: USER 권한 JWT 필요. `Authorization: Bearer <JWT>` (토큰은 `load-test/data-gen/member_login.py`가 만든 `login.csv` 사용).
- **응답 래퍼**: `{ status, code, message, data }`
- **페이지 응답**: `data = { content: [...], pagination: { page, size, totalElements, totalPages, hasNext, hasPrevious } }` (`page`는 1부터 시작)

---

## GET /api/v1/members/local/{seed}

내 동네 운동 파트너 후보를 시드 기반 랜덤 순서로 페이징 조회합니다.

### 요청

| 구분 | 이름 | 타입 | 기본값 | 설명 |
| :--- | :--- | :--- | :--- | :--- |
| Path | `seed` | Long | 필수 | 랜덤 순서를 결정하는 시드 |
| Query | `page` | Int | 1 | 페이지 번호 |
| Query | `size` | Int | 10 | 페이지 크기 |
| Query | `radiusKm` | Int | 5 | 내 주소 기준 반경(km) |
| Query | `minWorkoutExperience`, `maxWorkoutExperience` | Enum | - | 운동 경력 범위 |
| Query | `workoutStyle` | Enum 리스트 | - | 운동 스타일 |
| Query | `workoutGoal` | Enum 리스트 | - | 운동 목표 |
| Query | `age` | Enum 리스트 | - | 연령대 |
| Query | `minHeight`, `maxHeight` | Int | - | 키 범위 |
| Query | `minWeight`, `maxWeight` | Int | - | 몸무게 범위 |

- 모든 필터는 선택이며, 리스트는 반복 키로 전달합니다 (`workoutStyle=CARDIO&workoutStyle=STRENGTH`).

**Enum 값**

| 파라미터 | 값 |
| :--- | :--- |
| `min/maxWorkoutExperience` | `JUST_STARTED`, `UNDER_ONE_YEAR`, `ONE_TO_THREE_YEARS`, `FOUR_TO_SIX_YEARS`, `OVER_SEVEN_YEARS` |
| `workoutStyle` | `CARDIO`, `STRENGTH`, `TENSION`, `BALANCE`, `PERFORMANCE`, `PARTNER` |
| `workoutGoal` | `WEIGHT_LOSS`, `STRENGTH_GAIN`, `ENDURANCE`, `BODY_CORRECTION`, `STRESS_RELIEF`, `PERFORMANCE_GOAL`, `HEALTH_MAINTENANCE` |
| `age` | `TEEN_LATE`, `TWENTIES_EARLY`, `TWENTIES_MID`, `TWENTIES_LATE`, `THIRTIES_EARLY`, `THIRTIES_MID`, `THIRTIES_LATE`, `FORTIES_EARLY`, `FORTIES_MID`, `FORTIES_LATE`, `FIFTIES_AND_ABOVE` |

### 응답

```json
{
  "status": 200,
  "code": "ok",
  "message": "OK",
  "data": {
    "content": [
      {
        "memberId": 123,
        "nickname": "string",
        "workoutExperience": "UNDER_ONE_YEAR",
        "workoutStyle": "CARDIO",
        "workoutGoal": "WEIGHT_LOSS",
        "profileImageUrl": "https://...",
        "lastWorkoutPartnerRequest": { "workoutPartnerRequestId": 1, "status": "ACCEPT", "chatRoomId": 10 }
      }
    ],
    "pagination": { "page": 1, "size": 10, "totalElements": 0, "totalPages": 0, "hasNext": true, "hasPrevious": false }
  }
}
```

- `lastWorkoutPartnerRequest`: 진행 중인 파트너 요청이 없으면 `null`. `chatRoomId`는 `status=ACCEPT`일 때만 값이 있음.

### 부하 테스트 참고

- **요청한 페이지까지만 조회**: `seed`로 정한 시작 회원부터 회원 ID순으로 `page × size + 1`명(최대 300명)을 조회하고, 마지막 페이지 분량만 `seed`로 섞어 돌려줍니다. 커서가 없으면 `page`가 커질수록 DB 비용이 늘어납니다. 전체 개수는 세지 않으므로 `totalElements`와 `totalPages`는 항상 0이고, 다음 페이지가 있는지는 1명 더 조회해 정한 `hasNext`로 판단합니다.
- **이어서 조회하는 커서(Redis, TTL 30분)**: 다음 페이지가 있으면 그때까지 보여 준 회원 ID를 저장하고, 다음 페이지는 마지막 회원 다음부터 조회합니다. `seed`, 시작 회원, 위치, 필터, `size`가 모두 같고 페이지를 차례로 넘길 때만 쓰입니다. 페이지를 건너뛰거나, 서울 회원을 채운 페이지의 다음이거나, 값이 만료되면 처음부터 조회합니다.
- **seed 캐시(Redis, TTL 30분)**: 같은 `(회원, seed)`는 캐시 히트, 새 `seed`는 미스입니다. 시나리오를 분리하십시오. 스크롤 시뮬레이션은 같은 `seed`로 `page`만 증가시킵니다.
- **호출 계정 조건**: 주소 데이터가 있는 회원이어야 하며(없으면 서버 오류), 서울 주소 회원을 권장합니다.
- **필터는 후보 수에 영향**: 후보가 `page × size`명 미만이면 서울 회원을 필터 무시하고 보충하므로 결과가 비지 않을 수 있습니다.
