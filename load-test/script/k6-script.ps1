# 부하 테스트 실행부터 지표 추출까지 한 번에 한다
#   사전 점검 -> k6 실행 -> 결과 받기 -> metrics.py로 같은 시간대의 DB, Pinpoint, Prometheus 지표 추출
#   결과: out\metrics\<테스트 시각>\ (k6.log와 지표), out\result\sample-<테스트 시각>.log
#
# 사용 예)
#   .\k6-script.ps1 -EnvArgs MEASURE_S=300                          # 기본 스크립트(주변 회원 조회). DB 지표가 1분 간격이라 300초 권장
#   .\k6-script.ps1 -EnvArgs "LEVELS=10,50","MEASURE_S=60" -Tag short   # 환경변수 여러 개 + 폴더/파일명 태그
#   .\k6-script.ps1 -EnvArgs "LEVELS=10","MEASURE_S=30" -SkipMetrics    # 사전 점검과 지표 추출 없이 k6만
#   .\k6-script.ps1 -Script archive\GET_api_v1_chats_chatRoomId_messages.js
# 지표만 다시 뽑으려면 (load-test 폴더에서)
#   uv run python script/metrics.py out/metrics/<테스트 시각>/k6.log
param(
    [string]$Script = "GET_api_v1_members_local_seed.js",   # load-test\k6 기준 상대경로
    [string[]]$EnvArgs = @(),                                # k6 -e 로 전달할 KEY=VALUE 목록
    [string]$Tag = "",                                       # 결과 폴더와 샘플 로그 이름에 붙일 태그
    [switch]$SkipMetrics                                     # 사전 점검과 지표 추출을 하지 않음
)

$METRICS_WAIT_S = 70      # 마지막 측정 시각의 DB 지표(1분 간격)가 들어올 때까지 기다릴 시간
$CLOCK_WARN_S = 5         # PC와 k6 서버의 시각 차이가 이보다 크면 경고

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

$tagSuffix = if ($Tag) { "_$Tag" } else { "" }
$ts = (Get-Date -Format "yyyyMMdd_HHmmss") + $tagSuffix   # 이번 테스트의 이름

# 0. 사전 점검: 테스트가 끝난 뒤에야 지표가 없다는 것을 알게 되지 않도록 먼저 확인한다
function Test-Monitoring {
    $problems = @()
    $prometheus = if ($envVars["PROMETHEUS_URL"]) { $envVars["PROMETHEUS_URL"].TrimEnd("/") } else { "http://localhost:9090" }
    $pinpoint = if ($envVars["PINPOINT_URL"]) { $envVars["PINPOINT_URL"].TrimEnd("/") } else { "http://localhost:8079" }
    $app = if ($envVars["PINPOINT_APP"]) { $envVars["PINPOINT_APP"] } else { "chat-perf" }

    try {
        $targets = (Invoke-RestMethod "$prometheus/api/v1/targets?state=active" -TimeoutSec 10).data.activeTargets
        foreach ($job in "spring-perf", "node", "node-k6") {
            $target = $targets | Where-Object { $_.labels.job -eq $job } | Select-Object -First 1
            if (-not $target) { $problems += "Prometheus에 $job 수집 대상이 없습니다." }
            elseif ($target.health -ne "up") { $problems += "Prometheus가 $job 지표를 수집하지 못하고 있습니다. ($($target.lastError))" }
        }
    } catch { $problems += "Prometheus에 연결할 수 없습니다: $prometheus" }

    # Prometheus가 WAS를 5초마다 호출하므로, 연결돼 있다면 부하가 없어도 최근 기록이 있다
    try {
        $now = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()
        $scatter = Invoke-RestMethod "$pinpoint/getScatterData.pinpoint?application=$app&from=$($now - 120000)&to=$now&limit=10&xGroupUnit=1&yGroupUnit=1&backwardDirection=true" -TimeoutSec 20
        if (@($scatter.scatter.dotList).Count -eq 0) { $problems += "Pinpoint에 최근 2분간 $app 기록이 없습니다. WAS와의 터널을 확인하세요. (WAS를 방금 켰다면 잠시 뒤 다시 실행)" }
    } catch { $problems += "Pinpoint에 연결할 수 없습니다: $pinpoint" }

    # k6 서버의 시각이 요청 전후의 PC 시각 사이에 있으면 차이가 없는 것으로 본다
    $before = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()
    $server = ssh -i $key $host_ "date +%s%3N" | Select-Object -Last 1
    $after = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()
    if ($server -notmatch '^\d{13}$') { $problems += "k6 서버에 접속할 수 없습니다: $host_" }
    else {
        $gap = [Math]::Max(0, [Math]::Max($before - [long]$server, [long]$server - $after)) / 1000
        if ($gap -gt $CLOCK_WARN_S) { Write-Warning "PC와 k6 서버의 시각이 $([Math]::Round($gap))초 이상 다릅니다. 지표가 엉뚱한 시간대로 뽑힐 수 있으니 시각을 동기화하세요." }
    }

    if ($problems) {
        Write-Host "사전 점검에서 문제를 찾아 부하 테스트를 시작하지 않았습니다." -ForegroundColor Red
        $problems | ForEach-Object { Write-Host " - $_" }
        Write-Host "지표 없이 k6만 실행하려면 -SkipMetrics를 붙이세요."
        return $false
    }
    Write-Host "사전 점검 통과"
    return $true
}
if (-not $SkipMetrics -and -not (Test-Monitoring)) { exit 1 }

# 1. script.js 업로드
scp -i $key $src "${host_}:~/k6/script.js"

# 2. k6 실행 (run.sh 내용을 직접 전달)
$remoteCmd = @'
cd ~/k6
mkdir -p result
ts=__TS__
k6 run \
  -e LOGIN_CSV=/home/ubuntu/k6/login/login.csv \
  __EXTRA_ENV__ \
  -e RESULT_FILE=result/result-$ts.log \
  --log-output="file=./result/sample-$ts.log" \
  --log-format=json \
  script.js
'@ -replace "`r", ""
$extraEnv = ($EnvArgs | ForEach-Object { "-e $_" }) -join " "
$remoteCmd = $remoteCmd.Replace('__EXTRA_ENV__', $extraEnv).Replace('__TS__', $ts)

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

# 5. 이번 테스트의 측정 시간대로 지표 추출. 오류율이 높아 중단된 테스트도 원인을 봐야 하므로 추출한다
$k6Log = Join-Path $metricsDir "$ts\k6.log"
if (-not (Test-Path $k6Log)) {
    Write-Host "k6 결과가 없어 지표를 뽑지 않습니다. 위의 k6 출력을 확인하세요." -ForegroundColor Red
    exit 1
}
if ($SkipMetrics) { exit 0 }

Write-Host "`n마지막 DB 지표가 들어올 때까지 ${METRICS_WAIT_S}초 기다립니다."
Start-Sleep -Seconds $METRICS_WAIT_S
Push-Location (Join-Path $root "..")
try { uv run python script/metrics.py "out/metrics/$ts/k6.log" }
finally { Pop-Location }
