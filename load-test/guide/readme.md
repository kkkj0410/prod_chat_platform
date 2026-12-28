## 세팅
- nhn cloud -> server, db 켜기
- server -> 서버 컨테이너 실행

## 모니터링 툴 실행 절차
- prometheus, grafana 실행
- pinpoint 실행
- pinpoint) perf-re (ssh 리버스 터널링)
- db) perf-db (ssh 터널링)

## 모니터링 툴 사용
- grafana -> localhost:3000
- pinpoint -> localhost:8079

## 부하 테스트 과정
- 아래 재시작과 모니터링 툴, perf-re 터널 확인은 k6-script.ps1이 자동으로 함 (NHN 서버와 DB는 직접 켜야 함)
- was 서버 컨테이너 restart 할 것 (부하 테스트떄마다 동일 환경을 위함. 부하 테스트 이후에 was가 메모리를 잡아먹고 안놓는 변수가 있음)

## k6 서버
- ~/k6/run.sh (script.js 실행)
- result 디렉토리 (로그 파일 결과)
- script.js 덮어쓰기 + 실행 + log 결과 로컬로 가져오기
  - & "load-test\script\k6-script.ps1"
  - (k6-script.ps1에 스크립트 있음)