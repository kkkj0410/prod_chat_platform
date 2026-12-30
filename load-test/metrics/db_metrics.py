#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NHN Cloud RDS for MySQL의 DB 서버 지표(CPU, 메모리, 디스크 등)를 뽑아 표로 만든다

- 넘겨받은 구간(k6 결과 로그를 주면 VU 또는 RPS 단계별 측정 구간)마다 평균/최대를 계산한다
- 결과: load-test/out/metrics/<실행한 년월일_시분초>/db_metrics.md (평균/최대 표), db_metrics.csv (1분 단위 원본 값)

준비 (load-test/.env)
  NHN_RDS_APPKEY      RDS for MySQL 서비스의 Appkey (조회만 되는 v2.0 API라 Access Key는 필요 없음)
  NHN_DB_INSTANCE_ID  DB 인스턴스 ID
  NHN_RDS_REGION      생략하면 kr1 (판교)

실행: script/metrics.py가 조회 구간을 정해 run()을 부른다 (직접 실행하지 않음)

주의: 지표가 1분 간격이라 기본 측정 시간(120초)에서는 단계마다 값이 2개 정도라 참고만 한다. 자세히 볼 때만 k6를 MEASURE_S=300으로 실행한다
"""
import csv
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

KST = timezone(timedelta(hours=9))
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


def fetch(name: str, start: datetime, stop: datetime) -> list[tuple[datetime, float]]:
    region = os.environ.get("NHN_RDS_REGION") or "kr1"
    iso = lambda d: d.astimezone(KST).isoformat(timespec="milliseconds")
    res = requests.get(
        f"https://{region}-rds-mysql.api.nhncloudservice.com/v2.0/metric-statistics",
        headers={"X-TC-APP-KEY": os.environ["NHN_RDS_APPKEY"]},
        params={"instanceId": os.environ["NHN_DB_INSTANCE_ID"], "measureName": name,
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


def run(source: str, phases: list[tuple[str, datetime, datetime]], out_dir: Path):
    for key in ("NHN_RDS_APPKEY", "NHN_DB_INSTANCE_ID"):
        if not os.environ.get(key):
            sys.exit(f"load-test/.env에 {key}가 없습니다.")

    first, last = phases[0][1], phases[-1][2]
    series = {name: fetch(name, first, last) for name, _, _ in METRICS}
    if not any(series.values()):
        sys.exit("해당 시간대의 지표 측정이 없습니다. DB가 꺼져 있었거나 보관 기간이 지났을 수 있습니다.\n"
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

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "db_metrics.md"
    path.write_text(text, encoding="utf-8")
    by_time = {name: dict(points) for name, points in series.items()}
    with open(path.with_suffix(".csv"), "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_kst"] + [name for name, _, _ in METRICS])
        for t in sorted({t for points in by_time.values() for t in points}):
            writer.writerow([f"{t:%Y-%m-%d %H:%M:%S}"] + [by_time[name].get(t, "") for name, _, _ in METRICS])
    print(text)
    print(f"저장: {path.name}, {path.with_suffix('.csv').name}")
