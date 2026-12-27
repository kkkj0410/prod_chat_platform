#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pinpoint에 기록된 느린 요청을 뽑아 어디에서 시간을 썼는지 정리한다

- 구간(k6 결과 로그를 주면 VU 또는 RPS 단계)마다 가장 느린 요청 SLOW_COUNT건의 호출 상세를 받아,
  메서드별 자체 시간(하위 호출을 뺀 시간)을 더해 순위를 매긴다
- 가장 느린 DETAIL_COUNT건은 요청별로도 보여 주고, 토글 안에 전체 호출 트리를 넣는다
- 결과: load-test/out/metrics/<실행한 년월일_시분초>/pinpoint_metrics.md

준비: Pinpoint 웹이 켜져 있어야 한다. 주소나 앱 이름이 다르면 load-test/.env에 지정
  PINPOINT_URL   생략하면 http://localhost:8079
  PINPOINT_APP   생략하면 chat-perf

실행: script/metrics.py가 조회 구간을 정해 run()을 부른다 (직접 실행하지 않음)

주의
- Pinpoint 웹 화면이 쓰는 비공식 API라 버전이 바뀌면 고쳐야 할 수 있다 (2.5.4에서 확인)
- 샘플링으로 일부 요청만 기록될 수 있으므로 요청 수와 p95는 k6 결과를 쓴다
"""
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

KST = timezone(timedelta(hours=9))
SLOW_COUNT = 50         # 구간마다 순위 계산에 쓸 느린 요청 수
DETAIL_COUNT = 3        # 요청별로 보여 줄 건수
RANK_COUNT = 10         # 순위표에 보여 줄 줄 수
PAGE_SIZE = 5000        # 요청 목록을 한 번에 받는 수
WORKERS = 4             # 동시에 보낼 조회 수
EXCLUDE = ("/actuator",)    # 부하 테스트 대상이 아닌 요청

URL = (os.environ.get("PINPOINT_URL") or "http://localhost:8079").rstrip("/")
APP = os.environ.get("PINPOINT_APP") or "chat-perf"


def get(path: str, **params) -> dict:
    try:
        res = requests.get(f"{URL}/{path}.pinpoint", params=params, timeout=30)
        res.raise_for_status()
        return res.json()
    except requests.ConnectionError:
        sys.exit(f"Pinpoint에 연결할 수 없습니다: {URL}")


def fetch_requests(start: datetime, stop: datetime) -> list[dict]:
    """구간에 기록된 요청 목록. 최신순으로 PAGE_SIZE건씩 받는다"""
    begin, end = int(start.timestamp() * 1000), int(stop.timestamp() * 1000)
    found = {}
    while begin <= end:
        page = get("getScatterData", application=APP, to=end, limit=PAGE_SIZE,
                   xGroupUnit=1, yGroupUnit=1, backwardDirection="true", **{"from": begin})
        scatter = page["scatter"]
        for x, elapsed, meta, seq, success, *_ in scatter["dotList"]:
            agent, _, agent_start = scatter["metadata"][str(meta)]
            trace = f"{agent}^{agent_start}^{seq}"
            found[trace] = {"trace": trace, "agent": agent, "time": page["from"] + x, "ms": elapsed, "ok": success == 1}
        if page["complete"] or not scatter["dotList"]:
            break
        end = min(page["resultFrom"], end) - 1
    return list(found.values())


def fetch_calls(request: dict) -> dict | None:
    """요청 하나의 호출 상세를 붙인다. 상세가 없거나 제외 대상이면 None"""
    try:
        info = get("transactionInfo", traceId=request["trace"], focusTimestamp=request["time"],
                   agentId=request["agent"], spanId=-1)
    except requests.HTTPError:
        return None
    index, rows = info["callStackIndex"], info["callStack"]
    if not rows:
        return None
    cell = lambda row, key: row[index[key]]
    path = cell(rows[0], "arguments") or ""
    if path.startswith(EXCLUDE):
        return None

    details = defaultdict(dict)     # 메서드 id → {"SQL": ..., "http.param": ...}
    for row in rows:
        if not cell(row, "isMethod"):
            details[cell(row, "parentId")].setdefault(cell(row, "title"), cell(row, "arguments"))
    calls, tree = [], []            # tree: (깊이, 전체 시간, 자체 시간, 이름, 값). 메서드가 아니면 시간은 None
    query = ""
    number = lambda row, key: int(str(cell(row, key) or "0").replace(",", ""))
    for row in rows:
        depth = int(cell(row, "tab") or 0)
        if not cell(row, "isMethod"):
            tree.append((depth, None, None, cell(row, "title"), cell(row, "arguments") or ""))
            continue
        detail = details[cell(row, "id")]
        query = query or detail.get("http.param") or ""
        name = re.sub(r"\(.*", "()", cell(row, "title"), flags=re.S)
        owner = cell(row, "simpleClassName")
        name = f"{owner}.{name}" if owner else name
        calls.append((name, normalize(detail.get("SQL")), number(row, "executionMilliseconds")))
        tree.append((depth, number(row, "elapsedTime"), number(row, "executionMilliseconds"), name, ""))
    return {**request, "path": path + (f"?{query}" if query else ""), "calls": calls, "tree": tree}


def normalize(sql: str | None) -> str:
    """값만 다른 SQL을 같은 것으로 묶는다"""
    if not sql:
        return ""
    sql = re.sub(r"\s+", " ", sql).strip()
    sql = re.sub(r"'[^']*'|\b\d+(\.\d+)?\b", "?", sql)
    return re.sub(r"\(\s*\?(\s*,\s*\?)+\s*\)", "(?, ...)", sql)


def rank(slow: list[dict]) -> list[tuple[str, str, int, int]]:
    """(메서드, SQL, 자체 시간 합, 호출 수)를 시간이 긴 순서로"""
    total, count = defaultdict(int), defaultdict(int)
    for request in slow:
        for name, sql, ms in request["calls"]:
            total[name, sql] += ms
            count[name, sql] += 1
    return [(*key, total[key], count[key]) for key in sorted(total, key=total.get, reverse=True) if total[key]]


def run(source: str, phases: list[tuple[str, datetime, datetime]], out_dir: Path):
    sql_ids = {}

    def label(name: str, sql: str) -> str:
        return f"`{name}`" + (f" [S{sql_ids.setdefault(sql, len(sql_ids) + 1)}]" if sql else "")

    def call_tree(request: dict) -> list[str]:
        """전체 호출 순서를 들여쓰기로 나타낸 토글"""
        lines = ["  전체(ms)   자체(ms)  호출"]
        for depth, total_ms, self_ms, title, value in request["tree"]:
            if total_ms is not None:
                lines.append(f"{total_ms:>10,} {self_ms:>10,}  {'  ' * depth}{title}")
                continue
            if title == "SQL":
                sql = normalize(value)
                value = f"[S{sql_ids.setdefault(sql, len(sql_ids) + 1)}]"
            value = " ".join(str(value).split()).replace("`", "")
            lines.append(f"{'':>10} {'':>10}  {'  ' * depth}- {title}: {value}")
        return ["", "<details>", f"<summary>전체 호출 트리 ({len(request['calls'])}개 호출)</summary>", "",
                "```text", *lines, "```", "", "</details>"]

    summary, body = [], []
    with ThreadPoolExecutor(WORKERS) as pool:
        listed = list(pool.map(lambda p: fetch_requests(p[1], p[2]), phases))
        if not any(listed):
            sys.exit(f"해당 시간대의 지표 측정이 없습니다. {APP}의 요청 기록이 0건입니다. 테스트 중 Pinpoint와 WAS가 연결돼 있었는지 확인하세요.")
        for (phase, _, _), found in zip(phases, listed):
            found.sort(key=lambda r: r["ms"], reverse=True)
            slow = [r for r in pool.map(fetch_calls, found[:SLOW_COUNT]) if r]
            failed = sum(not r["ok"] for r in found)
            if not slow:
                summary.append(f"| {phase} | {len(found):,} | {failed:,} | - | - |")
                continue
            ranking, spent = rank(slow), sum(r["ms"] for r in slow) or 1
            top = f"{label(*ranking[0][:2])} ({ranking[0][2] / spent:.0%})" if ranking else "-"
            summary.append(f"| {phase} | {len(found):,} | {failed:,} | {len(slow)}건, {slow[-1]['ms']:,}~{slow[0]['ms']:,}ms | {top} |")

            body += ["", f"## {phase}", "", f"### 시간을 많이 쓴 곳 (느린 요청 {len(slow)}건 합계)", "",
                     "| 위치 | 비중 | 요청당 평균 (ms) | 호출 수 |", "| :--- | ---: | ---: | ---: |"]
            body += [f"| {label(name, sql)} | {ms / spent:.1%} | {ms / len(slow):,.1f} | {count:,} |"
                     for name, sql, ms, count in ranking[:RANK_COUNT]]
            body += ["", f"### 가장 느린 요청 {min(DETAIL_COUNT, len(slow))}건"]
            for r in slow[:DETAIL_COUNT]:
                at = datetime.fromtimestamp(r["time"] / 1000, KST)
                body += ["", f"**{r['ms']:,}ms**{'' if r['ok'] else ' (실패)'} · {at:%Y-%m-%d %H:%M:%S} · `{r['path']}`", "",
                         "| 위치 | 자체 시간 (ms) | 호출 수 |", "| :--- | ---: | ---: |"]
                body += [f"| {label(name, sql)} | {ms:,} | {count} |" for name, sql, ms, count in rank([r])[:5]]
                body += call_tree(r)

    lines = [f"# 느린 요청 분석 (Pinpoint, {APP})", "", f"- 대상: {source} ({phases[0][1].astimezone(KST):%Y-%m-%d %H:%M} ~ {phases[-1][2].astimezone(KST):%Y-%m-%d %H:%M})",
             "- 자체 시간: 하위 호출을 뺀, 그 메서드에서만 쓴 시간",
             "- 기록된 요청은 샘플링으로 실제보다 적을 수 있음. 요청 수와 p95는 k6 결과를 볼 것", "",
             "| 구간 | 기록된 요청 | 실패 | 분석한 느린 요청 | 가장 오래 걸린 곳 (비중) |",
             "| :--- | ---: | ---: | :--- | :--- |", *summary, *body]
    if sql_ids:
        lines += ["", "## SQL"]
        for sql, no in sql_ids.items():
            lines += ["", f"**[S{no}]**", "", "```sql", sql, "```"]

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "pinpoint_metrics.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:lines.index("")] + [""] + lines[6:8 + len(summary)]))
    print(f"\n저장: {path.name}")
