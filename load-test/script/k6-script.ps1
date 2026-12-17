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
$src   = Join-Path $root "..\k6\archive\GET_api_v1_chats_chatRoomId_messages.js"
$dest  = Join-Path $root "..\k6\out\result"
$host_ = "ubuntu@$($envVars['K6_IP'])"

# 1. script.js 업로드
scp -i $key $src "${host_}:~/k6/script.js"

# 2. k6 실행 (run.sh 내용을 직접 전달)
$remoteCmd = @'
cd ~/k6
mkdir -p result
ts=$(date +%Y%m%d_%H%M%S)
k6 run \
  -e LOGIN_CSV=/home/ubuntu/k6/login/login.csv \
  -e RESULT_FILE=result/result-$ts.log \
  --log-output="file=./result/sample_$ts.log" \
  --log-format=json \
  script.js
'@ -replace "`r", ""

ssh -t -i $key $host_ $remoteCmd

# 3. 로컬에 없는 로그만 가져오기
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$remote = ssh -i $key $host_ "ls ~/k6/result/*.log" | ForEach-Object { Split-Path $_ -Leaf }

foreach ($f in $remote) {
    if (-not (Test-Path (Join-Path $dest $f))) {
        scp -i $key "${host_}:~/k6/result/$f" $dest
    } else {
        Write-Host "skip: $f"
    }
}

# 4. 서버에서 오늘 생성된 로그 외 삭제
ssh -i $key $host_ "find ~/k6/result -name '*.log' ! -newermt 'today 00:00' -delete"