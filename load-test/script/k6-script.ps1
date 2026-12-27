# 사용 예)
#   .\k6-script.ps1                                              # 기본 스크립트(주변 회원 조회), SEED_MODE=hit
#   .\k6-script.ps1 -EnvArgs SEED_MODE=miss -Tag miss            # 환경변수 전달 + 결과 파일명 태그
#   .\k6-script.ps1 -Script archive\GET_api_v1_chats_chatRoomId_messages.js
param(
    [string]$Script = "GET_api_v1_members_local_seed.js",   # load-test\k6 기준 상대경로
    [string[]]$EnvArgs = @(),                                # k6 -e 로 전달할 KEY=VALUE 목록
    [string]$Tag = ""                                        # 결과/샘플 로그 파일명에 붙일 태그
)

$root = $PSScriptRoot                                  # 이 ps1이 있는 폴더
$envFile = Join-Path $root "..\.env"                   # 루트(load-test)에 두면 Join-Path $root ".env"

# .env 읽기
$envVars = @{}
Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*([^#=\s]+)\s*=\s*(.*?)\s*$') {
        $envVars[$Matches[1]] = $Matches[2].Trim('"')
    }
}
if (-not $envVars["K6_IP"]) { throw "K6_IP가 .env에 없습니다." }


$key   = Join-Path $root "..\.ssh\stress.pem"
$src   = Join-Path $root "..\k6\$Script"
if (-not (Test-Path $src)) { throw "스크립트를 찾을 수 없습니다: $src" }
$sampleDir  = Join-Path $root "..\out\result"           # 요청/응답 샘플 로그
$metricsDir = Join-Path $root "..\out\metrics"          # k6 결과: <테스트 시각>\k6.log (metrics.py 결과도 같은 폴더에 저장됨)
$host_ = "ubuntu@$($envVars['K6_IP'])"

# 1. script.js 업로드
scp -i $key $src "${host_}:~/k6/script.js"

# 2. k6 실행 (run.sh 내용을 직접 전달)
$remoteCmd = @'
cd ~/k6
mkdir -p result
ts=$(date +%Y%m%d_%H%M%S)__TAG__
k6 run \
  -e LOGIN_CSV=/home/ubuntu/k6/login/login.csv \
  __EXTRA_ENV__ \
  -e RESULT_FILE=result/result-$ts.log \
  --log-output="file=./result/sample-$ts.log" \
  --log-format=json \
  script.js
'@ -replace "`r", ""
$extraEnv = ($EnvArgs | ForEach-Object { "-e $_" }) -join " "
$tagSuffix = if ($Tag) { "_$Tag" } else { "" }
$remoteCmd = $remoteCmd.Replace('__EXTRA_ENV__', $extraEnv).Replace('__TAG__', $tagSuffix)

ssh -t -i $key $host_ $remoteCmd

# 3. 로컬에 없는 로그만 가져오기 (샘플 -> out\result, 결과 -> out\metrics\<테스트 시각>\k6.log)
New-Item -ItemType Directory -Force -Path $sampleDir | Out-Null
$remote = ssh -i $key $host_ "ls ~/k6/result/*.log" | ForEach-Object { Split-Path $_ -Leaf }

foreach ($f in $remote) {
    $target = Join-Path $sampleDir $f
    if ($f -match '^result-(.+)\.log$') {
        $runDir = Join-Path $metricsDir $Matches[1]
        $target = Join-Path $runDir "k6.log"
        New-Item -ItemType Directory -Force -Path $runDir | Out-Null
    }
    if (-not (Test-Path $target)) {
        scp -i $key "${host_}:~/k6/result/$f" $target
    } else {
        Write-Host "skip: $f"
    }
}

# 4. 서버에서 오늘 생성된 로그 외 삭제
ssh -i $key $host_ "find ~/k6/result -name '*.log' ! -newermt 'today 00:00' -delete"
