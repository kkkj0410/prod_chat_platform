#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prometheus에 쌓인 WAS 서버, WAS 앱, k6 서버의 지표를 구간별 평균/최대로 정리한다

- 결과: load-test/out/metrics/<실행한 년월일_시분초>/prometheus_metrics.md (평균/최대 표), prometheus_metrics.csv (STEP_S초 단위 원본 값)

준비: Prometheus가 켜져 있어야 한다. 주소가 다르면 load-test/.env에 PROMETHEUS_URL 지정 (생략하면 http://localhost:9090)

실행: script/metrics.py가 조회 구간을 정해 run()을 부른다 (직접 실행하지 않음)

주의: Prometheus의 보관 기간(현재 15일)이 지난 구간은 조회할 수 없다
"""
import csv
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

KST = timezone(timedelta(hours=9))
STEP_S = 5              # 조회 간격(초). Prometheus가 지표를 모으는 간격과 같음
RATE_S = 30             # 누적값의 초당 변화를 계산할 범위(초)
MAX_POINTS = 10_000     # Prometheus가 한 번에 주는 값의 한도(11,000)보다 작게
WORKERS = 4             # 동시에 보낼 조회 수
MB = 1024 * 1024

APP = 'job="spring-perf"'       # prometheus.yml의 job 이름
WAS = 'job="node"'
K6 = 'job="node-k6"'
API = APP + ',uri!~"/actuator.*|UNKNOWN"'


def rate(metric: str, labels: str) -> str:
    return f"sum(rate({metric}{{{labels}}}[{RATE_S}s]))"


def mean_ms(metric: str, labels: str) -> str:
    """누적 시간 ÷ 누적 횟수 = 한 번에 걸린 평균 시간(ms)"""
    return f"1000 * {rate(metric + '_sum', labels)} / {rate(metric + '_count', labels)}"


def cpu(labels: str, mode: str) -> str:
    return f'100 * avg(rate(node_cpu_seconds_total{{{labels},mode="{mode}"}}[{RATE_S}s]))'


def memory(labels: str) -> str:
    return f"100 * (1 - sum(node_memory_MemAvailable_bytes{{{labels}}}) / sum(node_memory_MemTotal_bytes{{{labels}}}))"


# (이름, 조회식, 한도 조회식). 한도는 설정된 최대값이 있는 지표만
METRICS = [
    ("WAS 서버 CPU (%)", f"100 - {cpu(WAS, 'idle')}", None),
    ("WAS 서버 메모리 (%)", memory(WAS), None),
    ("앱 CPU (%)", f"100 * max(process_cpu_usage{{{APP}}})", None),
    ("힙 사용 (MB)", f'sum(jvm_memory_used_bytes{{{APP},area="heap"}}) / {MB}', f'sum(jvm_memory_max_bytes{{{APP},area="heap"}}) / {MB}'),
    ("GC로 멈춘 시간 (%)", f"100 * {rate('jvm_gc_pause_seconds_sum', APP)}", None),
    ("처리 중인 Tomcat 스레드 (개)", f"sum(tomcat_threads_busy_threads{{{APP}}})", f"sum(tomcat_threads_config_max_threads{{{APP}}})"),
    ("사용 중인 DB 커넥션 (개)", f"sum(hikaricp_connections_active{{{APP}}})", f"sum(hikaricp_connections_max{{{APP}}})"),
    ("DB 커넥션 대기 (개)", f"sum(hikaricp_connections_pending{{{APP}}})", None),
    ("DB 커넥션 얻는 시간 (ms)", mean_ms("hikaricp_connections_acquire_seconds", APP), None),
    ("DB 커넥션 쓰는 시간 (ms)", mean_ms("hikaricp_connections_usage_seconds", APP), None),
    ("초당 처리 요청 (건)", rate("http_server_requests_seconds_count", API), None),
    ("서버 처리 시간 (ms)", mean_ms("http_server_requests_seconds", API), None),
    ("k6 서버 CPU (%)", f"100 - {cpu(K6, 'idle')}", None),
    ("k6 서버 메모리 (%)", memory(K6), None),
]
APP_CHECK = "처리 중인 Tomcat 스레드 (개)"     # 이 값이 없으면 앱 지표가 수집되지 않은 것


def fetch(query: str | None, start: datetime, stop: datetime) -> list[tuple[datetime, float]]:
    if not query:
        return []
    url = (os.environ.get("PROMETHEUS_URL") or "http://localhost:9090").rstrip("/")
    step = max(STEP_S, math.ceil((stop - start).total_seconds() / MAX_POINTS))
    try:
        res = requests.get(f"{url}/api/v1/query_range", timeout=30,
                           params={"query": query, "start": start.timestamp(), "end": stop.timestamp(), "step": step})
        body = res.json()
    except requests.ConnectionError:
        sys.exit(f"Prometheus에 연결할 수 없습니다: {url}")
    except ValueError:
        sys.exit(f"Prometheus 조회 실패: HTTP {res.status_code}")
    if body["status"] != "success":
        sys.exit(f"Prometheus 조회 실패: {body.get('error')} ({query})")
    points = [(datetime.fromtimestamp(t, KST), float(v)) for series in body["data"]["result"] for t, v in series["values"]]
    return [(t, v) for t, v in points if math.isfinite(v)]      # 요청이 없던 때의 0÷0 제외


def run(source: str, phases: list[tuple[str, datetime, datetime]], out_dir: Path):
    first, last = phases[0][1], phases[-1][2]
    with ThreadPoolExecutor(WORKERS) as pool:
        series = list(pool.map(lambda m: fetch(m[1], first, last), METRICS))
        limits = list(pool.map(lambda m: fetch(m[2], first, last), METRICS))
    if not any(series):
        sys.exit("해당 시간대의 지표 측정이 없습니다. Prometheus가 꺼져 있었거나 보관 기간이 지났을 수 있습니다.")

    lines = ["# WAS·k6 서버 지표 (Prometheus)", "", f"- 대상: {source}", f"- 값: 평균 / 최대 ({STEP_S}초 간격)", "",
             "| 구간 | " + " | ".join(p for p, _, _ in phases) + " | 한도 |", "| :--- " + "| ---: " * (len(phases) + 1) + "|"]
    for (name, query, _), points, limit in zip(METRICS, series, limits):
        # 초당 변화는 직전 RATE_S초로 계산하므로, 그만큼 지난 뒤의 값만 써야 구간 이전이 섞이지 않는다
        skip = timedelta(seconds=RATE_S if "rate(" in query else 0)
        cells = []
        for _, start, stop in phases:
            values = [v for t, v in points if start + skip <= t <= stop]
            cells.append(f"{sum(values) / len(values):,.1f} / {max(values):,.1f}" if values else "-")
        lines.append(f"| {name} | " + " | ".join(cells) + f" | {f'{max(v for _, v in limit):,.0f}' if limit else ''} |")
    lines += ["", "| 구간 | 시작 (한국 시각) | 종료 |", "| :--- | :--- | :--- |"]
    lines += [f"| {p} | {s.astimezone(KST):%Y-%m-%d %H:%M:%S} | {e.astimezone(KST):%H:%M:%S} |" for p, s, e in phases]

    app = series[[name for name, _, _ in METRICS].index(APP_CHECK)]
    missing = [p for p, s, e in phases if not any(s <= t <= e for t, _ in app)]
    if missing:
        lines += ["", f"> 주의: WAS 앱 지표가 없는 구간: {', '.join(missing)}. WAS 컨테이너가 꺼져 있었거나 Prometheus가 접속하지 못했을 수 있음"]
    short = [p for p, s, e in phases if (e - s).total_seconds() < RATE_S * 2]
    if short:
        lines += ["", f"> 주의: 측정 시간이 {RATE_S * 2}초 미만인 구간: {', '.join(short)}. 값이 적어 참고만 할 것"]
    text = "\n".join(lines) + "\n"

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "prometheus_metrics.md"
    path.write_text(text, encoding="utf-8")
    by_time = [dict(points) for points in series]
    with open(path.with_suffix(".csv"), "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_kst"] + [name for name, _, _ in METRICS])
        for t in sorted({t for points in by_time for t in points}):
            writer.writerow([f"{t:%Y-%m-%d %H:%M:%S}"] + [points.get(t, "") for points in by_time])
    print(text)
    print(f"저장: {path.name}, {path.with_suffix('.csv').name}")
