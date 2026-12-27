import os
import subprocess
import json
import urllib.request
import time  # time 모듈이 import 되어 있는지 확인하세요!

# GitHub Actions 환경변수 로드
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
token_raw = os.getenv("GITHUB_TOKEN")
GITHUB_TOKEN = token_raw.strip() if token_raw else None
PR_NUMBER = os.getenv("PR_NUMBER")
REPO = os.getenv("GITHUB_REPOSITORY")
TARGET_BRANCH = os.getenv("TARGET_BRANCH")
CURRENT_BRANCH = os.getenv("GITHUB_HEAD_REF")

WORKLOG_DIR = "docs/diff/worklog"
# AI에게 넘길 자료별 최대 글자 수
MAX_WORKLOG = 120_000
MAX_FILES = 20_000
MAX_CODE = 80_000


def git_diff(*args):
    return subprocess.check_output(
        ['git', '-c', 'core.quotepath=false', 'diff', *args],
        encoding='utf-8', errors='replace'
    )


def limit(text, size):
    return text if len(text) <= size else text[:size] + "\n(분량 제한으로 이하 생략)"


def collect_changes():
    """PR 본문의 자료: 이 PR에서 추가된 작업 일지, 전체 변경 파일 목록, 애플리케이션 코드 diff"""
    target = f'origin/{TARGET_BRANCH}...HEAD'
    worklog_diff = git_diff(target, '--', f'{WORKLOG_DIR}/2*.md')
    worklog = "\n".join(
        line[1:] for line in worklog_diff.splitlines()
        if line.startswith('+') and not line.startswith('+++')
    )
    files = git_diff('--stat=200', target)
    # 일지가 있으면 문서와 부하 테스트 코드는 일지로 충분하므로 diff에서 뺀다
    exclude = [':(exclude)docs', ':(exclude)load-test', ':(exclude)CLAUDE.md'] if worklog.strip() else []
    code = git_diff(target, '--', '.', *exclude)
    return {
        "worklog": limit(worklog, MAX_WORKLOG).strip() or "(없음)",
        "files": limit(files, MAX_FILES).strip(),
        "code": limit(code, MAX_CODE).strip() or "(없음)",
    }


def build_prompt(changes):
    return f"""
    너는 바쁜 팀원들을 위해 핵심만 명확하게 전달하는 시니어 백엔드 개발자야. 
    아래 [작업 일지], [변경 파일 목록], [코드 diff]를 분석해서 [PR 템플릿] 양식에 맞춰 한국어로 작성해줘.

    [자료 사용법 - 매우 중요]
    - [작업 일지]가 주 자료다. 무엇을 왜 했는지는 일지의 What과 Why를 근거로 쓴다. 일지가 "(없음)"이면 [코드 diff]를 근거로 쓴다.
    - 일지에는 만들었다가 없앤 중간 과정도 있다. 같은 대상을 여러 번 바꿨다면 마지막 상태만 쓰고, [변경 파일 목록]과 맞지 않는 작업은 뺀다.
    - 일지에 없지만 [변경 파일 목록]이나 [코드 diff]에 큰 변경이 있으면 `(일지에 없음)`을 붙여 함께 쓴다.
    - 자료에 없는 내용은 추측해서 쓰지 않는다. 비밀키, 토큰, 서버 IP는 쓰지 않는다.

    [작성 지침 - 매우 중요]
    1. 간결성: 줄글 형태의 장황한 설명과 파일 경로/이름 나열은 절대 금지한다.
    2. 목적 중심: '어떤 코드를 바꿨는지'보다 '무엇을, 왜 추가/수정했는지' 기능 위주로 요약한다.
    3. TMI 제외: 단순 공백 제거, Import 구문 수정, 사소한 오타 수정 등 비즈니스 로직과 무관한 변경사항은 요약에서 철저히 제외한다.
    4. 분량 제한: `## 작업사항`의 관련된 작업끼리 주제별로 묶고, 각 항목은 '- **주제**: 무엇을 했는지 (왜 했는지)' 형식의 개조식으로 2줄 이내로 쓴다. 중요한 순서로 최대 8개 항목을 넘지 않도록 한다.
    5. 조건부 생략: 제공된 내용에서 관련 Issue Number를 찾을 수 없다면, `## 관련 Issue Number` 목차(Heading) 자체를 결과물에서 완전히 제외하고 출력하지 않는다.
    6. 조건부 생략(테스트): 코드 변경사항에 테스트 코드(ex. `src/test/` 경로, `*Test` 파일 등) 추가/수정 내역이 없다면, `## 테스트 방법` 목차 아래에는 어떠한 말도 지어내지 말고 완전히 빈칸으로 둔다.
    7. 체크리스트: 빌드와 테스트 통과 여부는 자료로 알 수 없으므로 체크하지 않고 `- [ ]` 그대로 둔다.
    8. PR 본문만 출력한다. 인사말이나 코드 블록(```)으로 감싸지 않는다.
    
    [PR 템플릿]
    ## PR 타입(하나 이상의 PR 타입을 선택해주세요)
    - [ ] 기능 추가
    - [ ] 기능 삭제
    - [ ] 기능 수정
    - [ ] 버그 수정
    - [ ] 의존성, 환경 변수, 빌드 관련 코드 업데이트
    
    ## 관련 Issue Number
    ex)
    - #130 fix: 회원가입 시 이메일 검증 오류 수정
    - #135 chore: Gradle 빌드 경량화
    
    ## 체크리스트
    - [ ] 코드가 빌드되는지 확인함
    - [ ] 모든 테스트가 통과하는지 확인함
    
    ## 반영 브랜치
    {CURRENT_BRANCH} -> {TARGET_BRANCH}
    
    ## 작업사항
    `해당 이슈사항을 해결하기 위해 어떤 작업을 했는지 남겨주세요.`
    
    ## 테스트 방법
    `테스트 위치/대상/유형을 남겨주세요.`
    `(테스트를 위해 준비해야되는 환경이 있다면 남겨주세요)`
    ex)
    1. test/kotlin/kr/co/fitview/api/app/domain/auth/controller/AuthControllerTest
    - User 도메인에 대한 Repository 테스트 완료
    - Mock 객체 기반 단위 테스트 진행
    2. test/kotlin/kr/co/fitview/api/app/domain/auth/service/AuthServiceTest
    - User 도메인에 대한 Service 테스트 완료
    - 통합 테스트(h2 DB) 진행
    
    [작업 일지]
    {changes["worklog"]}

    [변경 파일 목록]
    {changes["files"]}

    [코드 diff]
    {changes["code"]}
    """


def ask_ai(prompt):
    print("🤖 AI 분석 시작...")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req) as response:
        result = json.loads(response.read().decode('utf-8'))
        return result['candidates'][0]['content']['parts'][0]['text']

def update_pr_body(body):
    print(f"🚀 PR #{PR_NUMBER} 본문 업데이트 중...")
    url = f"https://api.github.com/repos/{REPO}/pulls/{PR_NUMBER}"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json",
        "Content-Type": "application/json",
        "User-Agent": "github-actions-ai-summarizer"
    }
    data = json.dumps({"body": body}).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers=headers, method='PATCH')
    with urllib.request.urlopen(req) as response:
        if response.status == 200:
            print("✅ PR 업데이트 성공!")

if __name__ == "__main__":
    try:
        changes = collect_changes()

        if changes["files"]:
            # 1. AI 답변을 먼저 생성합니다.
            ai_response = ask_ai(build_prompt(changes))

            # 3. 그 다음 업데이트를 시도합니다.
            update_pr_body(ai_response)
        else:
            print("⚠️ 변경 사항이 없어 스킵합니다.")

    except urllib.error.HTTPError as e:
        print(f"❌ HTTP 에러 발생: {e.code} {e.reason}")
        print(f"🔍 서버 응답 상세 내용: {e.read().decode('utf-8')}")
    except Exception as e:
        print(f"❌ 에러 발생: {e}")