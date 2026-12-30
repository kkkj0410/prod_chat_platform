# 부하 테스트 준비부터 지표 추출까지 한 번에 한다
#   서버 점검 -> 로컬 모니터링 도구와 perf-re 터널 점검(꺼져 있으면 켬) -> WAS 컨테이너 재시작 -> CPU 안정 대기
#   -> k6 실행 -> 결과 받기 -> metrics.py로 같은 시간대의 DB, Pinpoint, Prometheus 지표 추출
#   결과: out\metrics\<테스트 시각>\ (k6.log와 지표), out\result\sample-<테스트 시각>.log
#
# 사용 예)
#   .\k6-script.ps1                                                 # 기본 스크립트(주변 회원 조회), 단계당 2분 측정
#   .\k6-script.ps1 -EnvArgs MEASURE_S=300                          # DB 서버 지표(1분 간격)를 자세히 볼 때만
#   .\k6-script.ps1 -EnvArgs "LEVELS=10,50","MEASURE_S=60" -Tag short   # 환경변수 여러 개 + 폴더/파일명 태그
#   .\k6-script.ps1 -EnvArgs "LEVELS=10","MEASURE_S=30" -SkipMetrics    # 사전 점검과 지표 추출 없이 k6만
#   .\k6-script.ps1 -CheckOnly                                      # 점검만 (WAS 재시작과 k6 실행 안 함)
#   .\k6-script.ps1 -Script archive\GET_api_v1_chats_chatRoomId_messages.js
# 지표만 다시 뽑으려면 (load-test 폴더에서)
#   uv run python script/metrics.py out/metrics/<테스트 시각>/k6.log
param(
    [string]$Script = "GET_api_v1_members_local_seed.js",   # load-test\k6 기준 상대경로
    [string[]]$EnvArgs = @(),                                # k6 -e 로 전달할 KEY=VALUE 목록
    [string]$Tag = "",                                       # 결과 폴더와 샘플 로그 이름에 붙일 태그
    [switch]$SkipMetrics,                                    # 준비 단계(점검, 재시작, 안정 대기)와 지표 추출을 하지 않음
    [switch]$CheckOnly                                       # 서버, 로컬 도구, 터널 점검만 하고 끝냄
)

$METRICS_WAIT_S = 70      # 마지막 측정 시각의 DB 지표(1분 간격)가 들어올 때까지 기다릴 시간
$CLOCK_WARN_S = 5         # PC와 k6 서버의 시각 차이가 이보다 크면 경고
$WAS_CONTAINER = "backend-perf"      # 재시작할 컨테이너. 부하 테스트 WAS에만 있는 이름
$TUNNEL_PORTS = 9991, 9992, 9993     # perf-re: WAS의 Pinpoint 에이전트가 PC의 collector로 보내는 포트
$CPU_IDLE_PERCENT = 10    # WAS CPU가 이 값 미만으로
$CPU_IDLE_S = 60          # 이 시간 동안 유지되면 안정된 것으로 본다
$CPU_WAIT_S = 300         # 이 시간 안에 안정되지 않으면 테스트를 시작하지 않는다
$POLL_S = 5               # 상태를 다시 확인하는 간격

$root = $PSScriptRoot                                  # 이 ps1이 있는 폴더
$envFile = Join-Path $root "..\.env"                   # 루트(load-test)에 두면 Join-Path $root ".env"

# .env 읽기
$envVars = @{}
Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*([^#=\s]+)\s*=\s*(.*?)\s*$') {
        $envVars[$Matches[1]] = $Matches[2].Trim('"')
    }
}
foreach ($name in "K6_IP", "BASE_IP", "CACHE_IP", "DB_URL") {
    if (-not $envVars[$name]) { throw "$name 값이 .env에 없습니다." }
}


$key   = Join-Path $root "..\.ssh\stress.pem"
$src   = Join-Path $root "..\k6\$Script"
if (-not (Test-Path $src)) { throw "스크립트를 찾을 수 없습니다: $src" }
$sampleDir  = Join-Path $root "..\out\result"           # 요청/응답 샘플 로그
$metricsDir = Join-Path $root "..\out\metrics"          # k6 결과: <테스트 시각>\k6.log (metrics.py 결과도 같은 폴더에 저장됨)
$host_ = "ubuntu@$($envVars['K6_IP'])"

$tagSuffix = if ($Tag) { "_$Tag" } else { "" }
$ts = (Get-Date -Format "yyyyMMdd_HHmmss") + $tagSuffix   # 이번 테스트의 이름

$was_ = "ubuntu@$($envVars['BASE_IP'])"
$cache_ = "ubuntu@$($envVars['CACHE_IP'])"
$sshOpts = "-i", $key, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=accept-new"
$prometheus = if ($envVars["PROMETHEUS_URL"]) { $envVars["PROMETHEUS_URL"].TrimEnd("/") } else { "http://localhost:9090" }
$grafana = if ($envVars["GRAFANA_URL"]) { $envVars["GRAFANA_URL"].TrimEnd("/") } else { "http://localhost:3000" }
$pinpoint = if ($envVars["PINPOINT_URL"]) { $envVars["PINPOINT_URL"].TrimEnd("/") } else { "http://localhost:8079" }
$pinpointApp = if ($envVars["PINPOINT_APP"]) { $envVars["PINPOINT_APP"] } else { "chat-perf" }
$script:tunnel = $null    # 이 스크립트가 연 perf-re 터널. 끝날 때 이것만 닫는다

# 따옴표가 깨지지 않도록 base64로 감싸 원격에서 실행한다
function Invoke-Remote([string]$target, [string]$command) {
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($command -replace "`r", "")))
    ssh @sshOpts $target "echo $encoded | base64 -d | bash"
}

function Test-Http([string]$url) {
    try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 5 | Out-Null; return $true } catch { return $false }
}

# 준비를 멈춘다. 이유는 화면에 남긴다
function Stop-Prepare([string[]]$problems) {
    Write-Host "준비 단계에서 문제를 찾아 부하 테스트를 시작하지 않았습니다." -ForegroundColor Red
    $problems | ForEach-Object { Write-Host " - $_" }
    exit 1
}

# 준비 1. k6, 캐시, WAS 서버와 DB. 꺼진 서버는 켜지 않고 알리기만 한다
function Test-Servers {
    $problems = @()

    # k6 서버의 시각이 요청 전후의 PC 시각 사이에 있으면 차이가 없는 것으로 본다
    $before = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()
    $k6State = @(Invoke-Remote $host_ 'date +%s%3N; pgrep -x k6 >/dev/null && echo RUNNING || echo IDLE')
    $after = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()
    if ($k6State.Count -lt 2 -or $k6State[0] -notmatch '^\d{13}$') { $problems += "k6 서버에 접속할 수 없습니다." }
    else {
        $server = [long]$k6State[0]
        $gap = [Math]::Max(0, [Math]::Max($before - $server, $server - $after)) / 1000
        if ($gap -gt $CLOCK_WARN_S) { Write-Warning "PC와 k6 서버의 시각이 $([Math]::Round($gap))초 이상 다릅니다. 지표가 엉뚱한 시간대로 뽑힐 수 있으니 시각을 동기화하세요." }
        if ($k6State[1] -eq "RUNNING") { $problems += "k6 서버에서 이미 다른 부하 테스트가 실행 중입니다." }
    }

    if ((Invoke-Remote $cache_ 'echo OK') -ne "OK") { $problems += "캐시 서버에 접속할 수 없습니다." }

    $db = $envVars["DB_URL"] -replace '^[a-z0-9+:]+://', '' -replace '/.*$', ''
    $dbHost, $dbPort = $db -split ':', 2
    if (-not $dbPort) { $dbPort = "3306" }
    $wasState = @(Invoke-Remote $was_ @"
echo SSH=OK
open() { timeout 5 bash -c "</dev/tcp/`$1/`$2" 2>/dev/null && echo OK || echo FAIL; }
echo REDIS=`$(open $($envVars['CACHE_IP']) 6379)
echo DB=`$(open $dbHost $dbPort)
sudo -n docker inspect $WAS_CONTAINER >/dev/null 2>&1 && echo CONTAINER=OK || echo CONTAINER=FAIL
"@)
    if ($wasState -notcontains "SSH=OK") { $problems += "WAS 서버에 접속할 수 없습니다." }
    else {
        if ($wasState -notcontains "REDIS=OK") { $problems += "WAS에서 Redis(6379)에 연결할 수 없습니다." }
        if ($wasState -notcontains "DB=OK") { $problems += "WAS에서 DB($dbPort)에 연결할 수 없습니다. DB 인스턴스가 켜져 있는지 확인하세요." }
        if ($wasState -notcontains "CONTAINER=OK") { $problems += "WAS 서버에 $WAS_CONTAINER 컨테이너가 없습니다. 배포가 됐는지 확인하세요." }
    }
    if ($problems) { Stop-Prepare $problems }
    Write-Host "[1/5] 서버 확인: k6, 캐시, WAS, Redis, DB 정상"
}

# 응답이 없는 로컬 도구의 컨테이너를 켠다. 이미 켜진 컨테이너는 그대로 둔다
function Start-LocalTool([string]$label, [string]$url, [string]$containerPattern, [int]$waitS) {
    if (Test-Http $url) { return $true }
    $names = @(docker ps -a --format '{{.Names}}' | Where-Object { $_ -match $containerPattern })
    if (-not $names) { return $false }
    Write-Host "  $label 응답이 없어 컨테이너를 켭니다."
    docker start $names | Out-Null
    for ($i = 0; $i -lt $waitS / $POLL_S; $i++) {
        Start-Sleep -Seconds $POLL_S
        if (Test-Http $url) { return $true }
    }
    return $false
}

# 준비 2. 로컬 모니터링 도구
function Test-LocalTools {
    $problems = @()
    if (-not (Start-LocalTool "Prometheus" "$prometheus/-/ready" '^prometheus-prometheus' 60)) { $problems += "Prometheus를 켤 수 없습니다. Docker Desktop이 켜져 있는지 확인하세요." }
    if (-not (Start-LocalTool "Pinpoint" $pinpoint '^pinpoint-(docker-zoo|hbase|mysql|collector|web|batch|flink)' 240)) { $problems += "Pinpoint를 켤 수 없습니다. Docker Desktop이 켜져 있는지 확인하세요." }
    if ($problems) { Stop-Prepare $problems }
    # 지표는 Prometheus에서 뽑으므로 Grafana가 꺼져 있어도 테스트는 할 수 있다
    if (-not (Start-LocalTool "Grafana" "$grafana/api/health" '^prometheus-grafana' 60)) { Write-Warning "Grafana가 응답하지 않습니다. 화면으로는 볼 수 없지만 테스트는 계속합니다." }

    for ($i = 0; $i -lt 12; $i++) {
        $down = @("node", "node-k6" | Where-Object { (Get-TargetHealth $_) -ne "up" })
        if (-not $down) { break }
        Start-Sleep -Seconds $POLL_S
    }
    if ($down) { Stop-Prepare "Prometheus가 $($down -join ', ') 지표를 수집하지 못하고 있습니다." }
    Write-Host "[2/5] 로컬 도구 확인: Prometheus, Pinpoint 정상"
}

function Get-TargetHealth([string]$job) {
    try {
        $targets = (Invoke-RestMethod "$prometheus/api/v1/targets?state=active" -TimeoutSec 10).data.activeTargets
        return ($targets | Where-Object { $_.labels.job -eq $job } | Select-Object -First 1).health
    } catch { return $null }
}

# 준비 3. perf-re 리버스 터널. WAS에서 포트가 열려 있는지로 판단한다
function Get-OpenTunnelPorts {
    $listening = @(Invoke-Remote $was_ "ss -ltnH | awk '{print `$4}' | sed 's/.*://' | sort -u")
    return @($TUNNEL_PORTS | Where-Object { $listening -contains "$_" })
}

function Open-Tunnel {
    $open = @(Get-OpenTunnelPorts)
    if ($open.Count -eq $TUNNEL_PORTS.Count) { Write-Host "[3/5] perf-re 터널: 이미 연결됨"; return }
    if ($open.Count -gt 0) { Stop-Prepare "perf-re 포트 중 $($open -join ', ')만 열려 있습니다. 연결된 perf-re를 끊고 다시 실행하세요." }

    $forwards = ($TUNNEL_PORTS | ForEach-Object { "-R ${_}:localhost:$_" }) -join " "
    $arguments = "-i `"$((Resolve-Path $key).Path)`" -N $forwards -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes $was_"
    $script:tunnel = Start-Process ssh -ArgumentList $arguments -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 4; $i++) {
        Start-Sleep -Seconds $POLL_S
        if (@(Get-OpenTunnelPorts).Count -eq $TUNNEL_PORTS.Count) { Write-Host "[3/5] perf-re 터널: 새로 연결함 (끝나면 닫음)"; return }
    }
    Stop-Prepare "perf-re 터널을 연결하지 못했습니다."
}

function Close-Tunnel {
    if ($script:tunnel -and -not $script:tunnel.HasExited) { Stop-Process -Id $script:tunnel.Id -Force }
}

# 준비 4. WAS 재시작. 이전 테스트가 남긴 메모리의 영향을 없앤다
function Restart-Was {
    Write-Host "  $WAS_CONTAINER 컨테이너를 재시작합니다."
    $result = @(Invoke-Remote $was_ @"
started() { sudo -n docker inspect -f '{{.State.StartedAt}}' $WAS_CONTAINER; }
before=`$(started)
sudo -n docker restart $WAS_CONTAINER >/dev/null || exit 1
[ "`$before" != "`$(started)" ] && echo RESTARTED
for i in `$(seq 60); do
  [ "`$(curl -s -m 3 -o /dev/null -w '%{http_code}' localhost:8080/health)" = 200 ] && echo HEALTHY && exit
  sleep 3
done
"@)
    if ($result -notcontains "RESTARTED") { Stop-Prepare "$WAS_CONTAINER 컨테이너를 재시작하지 못했습니다." }
    if ($result -notcontains "HEALTHY") { Stop-Prepare "WAS를 재시작했지만 /health가 응답하지 않습니다. 'sudo docker logs $WAS_CONTAINER'를 확인하세요." }
    Write-Host "[4/5] WAS 재시작: /health 정상"
}

# 준비 5. 시작 직후의 CPU 사용이 잦아들 때까지 기다린 뒤, 재시작한 WAS의 지표가 들어오는지 확인한다
function Wait-WasIdle {
    $query = [Uri]::EscapeDataString('100 * (1 - avg(rate(node_cpu_seconds_total{job="node",mode="idle"}[30s])))')
    $needed = [Math]::Ceiling($CPU_IDLE_S / $POLL_S)
    $streak = 0; $cpu = $null
    for ($i = 1; $i -le $CPU_WAIT_S / $POLL_S; $i++) {
        Start-Sleep -Seconds $POLL_S
        $cpu = $null
        try {
            $value = @((Invoke-RestMethod "$prometheus/api/v1/query?query=$query" -TimeoutSec 10).data.result)[0].value[1]
            if ($value -match '^[\d.eE+-]+$') { $cpu = [Math]::Round([double]$value, 1) }
        } catch { }
        if ($null -ne $cpu -and $cpu -lt $CPU_IDLE_PERCENT) { $streak++ } else { $streak = 0 }
        if ($i % 6 -eq 0) { Write-Host "  WAS CPU $cpu% (${CPU_IDLE_PERCENT}% 미만 유지 $($streak * $POLL_S)/${CPU_IDLE_S}초)" }
        if ($streak -ge $needed) { break }
    }
    if ($streak -lt $needed) { Stop-Prepare "WAS CPU가 ${CPU_WAIT_S}초 안에 안정되지 않았습니다. (마지막 값: $cpu%) 부하 없이 CPU를 쓰는 작업이 있는지 확인하세요." }

    # Prometheus가 WAS를 5초마다 호출하므로, 연결돼 있다면 부하가 없어도 Pinpoint에 최근 기록이 있다
    for ($i = 0; $i -lt 12; $i++) {
        $problems = @()
        if ((Get-TargetHealth "spring-perf") -ne "up") { $problems += "Prometheus가 spring-perf 지표를 수집하지 못하고 있습니다." }
        try {
            $now = [DateTimeOffset]::Now.ToUnixTimeMilliseconds()
            $scatter = Invoke-RestMethod "$pinpoint/getScatterData.pinpoint?application=$pinpointApp&from=$($now - 60000)&to=$now&limit=10&xGroupUnit=1&yGroupUnit=1&backwardDirection=true" -TimeoutSec 20
            if (@($scatter.scatter.dotList).Count -eq 0) { $problems += "Pinpoint에 최근 1분간 $pinpointApp 기록이 없습니다. perf-re 터널을 확인하세요." }
        } catch { $problems += "Pinpoint에서 기록을 조회할 수 없습니다." }
        if (-not $problems) { break }
        Start-Sleep -Seconds $POLL_S
    }
    if ($problems) { Stop-Prepare $problems }
    Write-Host "[5/5] WAS 안정: CPU $cpu%, Prometheus와 Pinpoint 기록 정상"
}

try {
if (-not $SkipMetrics -or $CheckOnly) {
    Test-Servers
    Test-LocalTools
    Open-Tunnel
    if ($CheckOnly) { Write-Host "점검을 마쳤습니다. WAS 재시작과 k6 실행은 하지 않았습니다."; exit 0 }
    Restart-Was
    Wait-WasIdle
}

# 1. script.js 업로드
scp -i $key $src "${host_}:~/k6/script.js"

# 2. k6 실행 (run.sh 내용을 직접 전달)
$remoteCmd = @'
cd ~/k6
mkdir -p result
ts=__TS__
k6 run \
  -e LOGIN_CSV=/home/ubuntu/k6/login/login.csv \
  -e BASE_URL=http://__BASE_IP__ \
  __EXTRA_ENV__ \
  -e RESULT_FILE=result/result-$ts.log \
  --log-output="file=./result/sample-$ts.log" \
  --log-format=json \
  script.js
'@ -replace "`r", ""
$extraEnv = ($EnvArgs | ForEach-Object { "-e $_" }) -join " "
$remoteCmd = $remoteCmd.Replace('__BASE_IP__', $envVars['BASE_IP']).Replace('__EXTRA_ENV__', $extraEnv).Replace('__TS__', $ts)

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
}
finally { Close-Tunnel }
