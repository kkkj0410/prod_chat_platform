#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NHN Cloud RDS for MySQL의 DB 서버 지표(CPU, 메모리, 디스크 등)를 뽑아 표로 만든다

- k6 결과 로그를 주면 timeline의 단계(VU 또는 RPS)별 측정 구간마다 평균/최대를 계산한다
- 시각을 직접 주면 그 구간 하나만, 아무것도 주지 않으면 지금부터 최근 30분을 계산한다
- 결과: load-test/out/metrics/db-metrics/<구간 시작 년월일_시분초>.md (평균/최대 표), .csv (1분 단위 원본 값)

준비 (load-test/.env)
  NHN_RDS_APPKEY      RDS for MySQL 서비스의 Appkey (조회만 되는 v2.0 API라 Access Key는 필요 없음)
  NHN_DB_INSTANCE_ID  DB 인스턴스 ID
  NHN_RDS_REGION      생략하면 kr1 (판교)

실행 (load-test 폴더에서)
  uv run python metrics/db_metrics.py                                   # 지금부터 최근 30분
  uv run python metrics/db_metrics.py --last-log                        # 가장 최근 k6 결과 로그 (부하 테스트 직후)
  uv run python metrics/db_metrics.py out/result/result-xxx.log
  uv run python metrics/db_metrics.py --from "2026-12-27 10:00" --to "2026-12-27 10:10"   # 한국 시각

주의: 지표가 1분 간격이라 측정 구간이 120초면 값이 2개뿐이다. k6를 MEASURE_S=300 이상으로 실행할 것
"""
import argparse
import csv
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

LOAD_TEST_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = LOAD_TEST_DIR / ".env"
OUT_DIR = LOAD_TEST_DIR / "out" / "metrics" / "db-metrics"
RESULT_DIRS = [LOAD_TEST_DIR / "k6" / "out" / "result", LOAD_TEST_DIR / "out" / "result"]
KST = timezone(timedelta(hours=9))
DEFAULT_MINUTES = 30    # 인자 없이 실행하면 조회할 최근 시간(분)
MIN_POINTS = 3          # 구간의 값이 이보다 적으면 표 아래에 경고
MB = 1024 * 1024

# (지표 이름, 표에 쓸 이름, 나눌 값). 전체 목록은 GET /v2.0/metrics
METRICS = [
    ("CPU_USAGE", "CPU (%)", 1),
    ("CPU_USAGE_IOWAIT", "CPU 디스크 대기 (%)", 1),
    ("MEMORY_USAGE", "메모리 (%)", 1),
    ("INNODB_BUFFER_POOL_USED_BYTES", "버퍼 풀 사용 (MB)", MB),
    ("STORAGE_IO_READ", "디스크 읽기 (MB/s)", MB),
    ("STORAGE_IO_WRITE", "디스크 쓰기 (MB/s)", MB),
    ("CONNECTION_RUNNING", "실행 중인 연결 (개)", 1),
    ("QUERIES_PER_SEC", "초당 쿼리 (건)", 1),
    ("ROW_ACCESS_INDEX", "인덱스로 읽은 행 (초당)", 1),
    ("ROW_ACCESS_FULL_SCAN", "풀스캔으로 읽은 행 (초당)", 1),
    ("SLOW_QUERY", "느린 쿼리 (분당)", 1),
]


def load_env() -> dict[str, str]:
    env = {}
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"\s*([^#=\s]+)\s*=\s*(.*?)\s*$", line)
        if m:
            env[m[1]] = re.sub(r"\s+#.*$", "", m[2]).strip().strip("\"'")
    return env


def latest_log() -> Path:
    logs = [p for d in RESULT_DIRS for p in d.glob("result*.log")]
    if not logs:
        sys.exit("k6 결과 로그가 없습니다. 로그 경로나 --from/--to를 지정하세요.")
    return max(logs, key=lambda p: p.stat().st_mtime)


def read_timeline(log: Path) -> list[tuple[str, datetime, datetime]]:
    """k6 결과 로그의 timeline에서 (단계, 측정 시작, 측정 종료)를 읽는다"""
    text = log.read_text(encoding="utf-8")
    offset = re.search(r"timeline \(UTC([+-][\d.]+)", text)
    if not offset:
        sys.exit(f"timeline이 없는 로그입니다: {log}")
    tz = timezone(timedelta(hours=float(offset[1])))
    time = r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)"
    parse = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=tz)

    # 중단된 단계의 measure_end는 예정 시각이라 실제 종료 시각으로 자른다
    end = re.search(rf"^test_end\s*:\s*{time}", text, re.M)
    test_end = parse(end[1]) if end else datetime.max.replace(tzinfo=timezone.utc)
    unit = "VU" if re.search(r"^vus \| level_start", text, re.M) else "RPS"
    phases = []
    for level, start, stop in re.findall(rf"^(\d+) \| [^|]+ \| {time} \| {time} \|", text, re.M):
        start, stop = parse(start), min(parse(stop), test_end)
        if start < stop:
            phases.append((f"{unit} {level}", start, stop))
    if not phases:
        sys.exit(f"측정 구간이 없는 로그입니다: {log}")
    return phases


def fetch(env: dict[str, str], name: str, start: datetime, stop: datetime) -> list[tuple[datetime, float]]:
    region = env.get("NHN_RDS_REGION") or "kr1"
    iso = lambda d: d.astimezone(KST).isoformat(timespec="milliseconds")
    res = requests.get(
        f"https://{region}-rds-mysql.api.nhncloudservice.com/v2.0/metric-statistics",
        headers={"X-TC-APP-KEY": env["NHN_RDS_APPKEY"]},
        params={"instanceId": env["NHN_DB_INSTANCE_ID"], "measureName": name,
                "from": iso(start), "to": iso(stop), "interval": 1},
        timeout=15,
    )
    try:
        body = res.json()
    except ValueError:
        sys.exit(f"{name} 조회 실패: HTTP {res.status_code}")
    # 성공 응답에는 header가 없고, 실패 응답에만 있다
    if "metricStatistics" not in body:
        header = body.get("header") or {}
        sys.exit(f"{name} 조회 실패: HTTP {res.status_code} {header.get('resultCode')} {header.get('resultMessage')}")
    return [(datetime.fromtimestamp(int(ts), KST), float(value))
            for instance in body["metricStatistics"] or []
            for metric in instance["metrics"]
            for ts, value in metric["values"] if value is not None]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="NHN RDS 지표를 k6 측정 구간별로 정리")
    ap.add_argument("log", nargs="?", type=Path, help="k6 결과 로그")
    ap.add_argument("--last-log", action="store_true", help="가장 최근 k6 결과 로그 사용")
    ap.add_argument("--from", dest="start", help='시작 시각 (한국 시각, "YYYY-MM-DD HH:MM")')
    ap.add_argument("--to", dest="stop", help="종료 시각")
    args = ap.parse_args()
    if bool(args.start) != bool(args.stop) or sum(map(bool, (args.log, args.last_log, args.start))) > 1:
        ap.error("로그 경로, --last-log, --from/--to 한 쌍 중 하나만 지정하세요")

    env = load_env()
    for key in ("NHN_RDS_APPKEY", "NHN_DB_INSTANCE_ID"):
        if not env.get(key):
            sys.exit(f"load-test/.env에 {key}가 없습니다.")

    if args.start:
        start, stop = (datetime.fromisoformat(s).replace(tzinfo=KST) for s in (args.start, args.stop))
        if start >= stop:
            ap.error("--to는 --from보다 뒤여야 합니다")
        source, phases = "직접 지정한 구간", [("전체", start, stop)]
    elif args.log or args.last_log:
        log = args.log or latest_log()
        source, phases = log.name, read_timeline(log)
    else:
        now = datetime.now(KST)
        source, phases = f"최근 {DEFAULT_MINUTES}분", [("전체", now - timedelta(minutes=DEFAULT_MINUTES), now)]

    first, last = phases[0][1], phases[-1][2]
    print(f"조회 대상: {source} ({first.astimezone(KST):%Y-%m-%d %H:%M} ~ {last.astimezone(KST):%Y-%m-%d %H:%M})\n", flush=True)
    series = {name: fetch(env, name, first, last) for name, _, _ in METRICS}
    if not any(series.values()):
        sys.exit("해당 시간대의 지표가 없습니다. DB가 꺼져 있었거나 보관 기간이 지났을 수 있습니다.\n"
                 '다른 시간대를 보려면 로그 경로나 --from "YYYY-MM-DD HH:MM" --to "YYYY-MM-DD HH:MM"을 지정하세요.')

    # 값은 직전 1분의 기록으로 보고 (시작, 종료]에 찍힌 값만 쓴다
    header = ["구간"] + [label for _, label, _ in METRICS]
    rows, sparse = [], []
    for phase, start, stop in phases:
        cells = []
        for name, _, scale in METRICS:
            values = [v / scale for t, v in series[name] if start < t <= stop]
            cells.append(f"{sum(values) / len(values):,.1f} / {max(values):,.1f}" if values else "-")
            if name == "CPU_USAGE" and len(values) < MIN_POINTS:
                sparse.append(f"{phase}({len(values)}개)")
        rows.append([phase] + cells)

    # 단계가 많아도 읽기 쉽게 지표를 행, 단계를 열로 둔다
    table = [list(col) for col in zip(header, *rows)]
    lines = ["# DB 서버 지표 (NHN RDS)", "", f"- 대상: {source}", "- 값: 평균 / 최대 (1분 간격)", "",
             "| " + " | ".join(table[0]) + " |", "| :--- " + "| ---: " * len(rows) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in table[1:]]
    lines += ["", "| 구간 | 시작 (한국 시각) | 종료 |", "| :--- | :--- | :--- |"]
    lines += [f"| {p} | {s.astimezone(KST):%Y-%m-%d %H:%M:%S} | {e.astimezone(KST):%H:%M:%S} |" for p, s, e in phases]
    if sparse:
        lines += ["", f"> 주의: CPU 값이 {MIN_POINTS}개 미만인 구간: {', '.join(sparse)}. "
                      "측정 시간이 짧거나 지표가 아직 수집되지 않았을 수 있음"]
    text = "\n".join(lines) + "\n"

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{first.astimezone(KST):%Y%m%d_%H%M%S}.md"
    path.write_text(text, encoding="utf-8")
    by_time = {name: dict(points) for name, points in series.items()}
    with open(path.with_suffix(".csv"), "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_kst"] + [name for name, _, _ in METRICS])
        for t in sorted({t for points in by_time.values() for t in points}):
            writer.writerow([f"{t:%Y-%m-%d %H:%M:%S}"] + [by_time[name].get(t, "") for name, _, _ in METRICS])
    print(text)
    print(f"저장: {path}\n      {path.with_suffix('.csv')}")


if __name__ == "__main__":
    main()
