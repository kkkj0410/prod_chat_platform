#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
시나리오 검증 테스트(load-test/tests)를 전부 실행하고 결과를 한눈에 정리해 터미널에 출력합니다.

실패를 세 갈래로 나눠 보여 줍니다.
  - 확인 필요       : 데이터가 시나리오와 다르거나 테스트 코드 오류. 이것만 0이면 생성기는 기대대로 동작한 것
  - 알려진 실패     : 사용자가 감안하기로 정한 실패 (KNOWN 목록)
  - 생략 테이블     : member_data.py가 만들지 않는 테이블을 읽어 "CSV 없음"으로 실패 (사용자 결정 2026-12-23)

실행 (load-test 디렉터리에서):
    uv run python script/scenario_test_report.py                     # out/data 검사
    uv run python script/scenario_test_report.py --data-dir D:/x     # 다른 CSV 폴더
    uv run python script/scenario_test_report.py --measure           # 측정값 리포트도 출력
    uv run python script/scenario_test_report.py -k "T1 or T2"       # 일부만
종료 코드: 확인 필요 실패가 없으면 0, 있으면 1
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import defaultdict

LOAD_TEST = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SECTIONS = {"0": "§0 시간", "1": "§1 회원", "2": "§2 파트너 요청", "3": "§3 메시지", "4": "§4 운동 요청",
            "5": "§5 리뷰", "6": "§6 알림", "7": "§7 기타", "8": "§8 DDL"}
# 사용자가 감안하기로 정한 실패 (docs/load-test/README.md '생성 범위')
KNOWN = {
    "T2-04": "상한 50 초과 수락 중 최근 7일 요청을 PENDING으로 두고 보정하지 않음 (사용자 결정 2026-12-23)",
    "T7-12": "member_withdraw_reason을 만들지 않아 탈퇴 사유가 NULL (사용자 결정 2026-12-23)",
}
REPORT_HEADER = "시나리오 측정값 / 산출 리포트"


def parse_test_id(name: str) -> str:
    m = re.match(r"test_T(\d+)_(\d+)", name)
    return f"T{m.group(1)}-{m.group(2)}" if m else name


def first_line(msg: str) -> str:
    msg = (msg or "").strip().splitlines()[0] if (msg or "").strip() else ""
    return re.sub(r"^AssertionError:\s*", "", msg)


def main() -> int:
    ap = argparse.ArgumentParser(description="시나리오 검증 테스트 실행 + 결과 요약")
    ap.add_argument("--data-dir", help="CSV 폴더 (기본: SCENARIO_DATA_DIR 또는 load-test/out/data)")
    ap.add_argument("-k", dest="keyword", help="pytest -k 식 (일부 테스트만)")
    ap.add_argument("--measure", action="store_true", help="측정값 / 산출 리포트도 출력")
    a = ap.parse_args()

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if a.data_dir:
        env["SCENARIO_DATA_DIR"] = a.data_dir
    data_dir = env.get("SCENARIO_DATA_DIR", os.path.join(LOAD_TEST, "out", "data"))
    xml_path = os.path.join(tempfile.mkdtemp(prefix="scenario_test_"), "result.xml")
    cmd = [sys.executable, "-m", "pytest", "-q", "--tb=line", "-p", "no:cacheprovider", f"--junitxml={xml_path}"]
    if a.keyword:
        cmd += ["-k", a.keyword]

    print(f"▶ 시나리오 검증 테스트 실행 중 (데이터: {os.path.abspath(data_dir)}) — 전체 규모는 수 분 걸립니다")
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=LOAD_TEST, env=env, capture_output=True)
    out = proc.stdout.decode("utf-8", "replace")
    elapsed = time.time() - t0
    if not os.path.exists(xml_path):
        print(out[-3000:])
        print(proc.stderr.decode("utf-8", "replace")[-3000:])
        print("✖ pytest 결과 파일이 없습니다 (수집 단계 오류). 위 출력을 확인하세요.")
        return 2

    passed, unexpected, known, missing = [], [], [], defaultdict(list)
    for tc in ET.parse(xml_path).getroot().iter("testcase"):
        tid = parse_test_id(tc.get("name", ""))
        sec = re.search(r"test_s(\d)", tc.get("classname", "") + tc.get("file", ""))
        sec = sec.group(1) if sec else "?"
        bad = tc.find("failure") if tc.find("failure") is not None else tc.find("error")
        if tc.find("skipped") is not None:
            continue
        if bad is None:
            passed.append((sec, tid))
            continue
        msg = first_line(bad.get("message", "") or bad.text or "")
        msg = re.sub(rf"^{tid}\s+", "", msg)                 # 메시지 앞에 붙은 ID 중복 제거
        csv = re.search(r"CSV 없음: .*?([\w]+)\.csv", msg)
        if csv:
            missing[csv.group(1)].append(tid)
        elif tid in KNOWN:
            known.append((tid, msg))
        else:
            unexpected.append((sec, tid, msg))

    n_miss = sum(len(v) for v in missing.values())
    total = len(passed) + len(unexpected) + len(known) + n_miss
    line = "=" * 78
    print(f"\n{line}\n 시나리오 검증 결과  ({elapsed:.0f}초)\n{line}")
    print(f" 전체 {total}  |  통과 {len(passed)}  |  실패 {total - len(passed)}"
          f"  (확인 필요 {len(unexpected)} / 알려진 실패 {len(known)} / 생략 테이블 {n_miss})")

    print(f"\n■ 확인 필요 ({len(unexpected)})")
    if not unexpected:
        print("  없음 — 만든 테이블로 판정 가능한 테스트는 기대대로입니다")
    for sec, tid, msg in sorted(unexpected, key=lambda x: (x[0], x[1])):
        print(f"  ✖ {tid:<6} {msg}")

    print(f"\n■ 알려진 실패 ({len(known)})")
    for tid, msg in sorted(known):
        print(f"  △ {tid:<6} {msg}\n           └ {KNOWN[tid]}")
    if not known:
        print("  없음")

    print(f"\n■ 생략 테이블이라 실패 ({n_miss}) — member_data.py가 만들지 않는 테이블")
    for table, ids in sorted(missing.items(), key=lambda x: -len(x[1])):
        print(f"  - {table:<28} {len(ids):>3}개  {', '.join(sorted(ids))}")

    print(f"\n■ 통과 ({len(passed)})")
    by_sec = defaultdict(list)
    for sec, tid in passed:
        by_sec[sec].append(tid)
    for sec in sorted(by_sec):
        print(f"  {SECTIONS.get(sec, sec):<12} {len(by_sec[sec]):>3}개  {', '.join(sorted(by_sec[sec]))}")

    if a.measure and REPORT_HEADER in out:
        body = out.split(REPORT_HEADER, 1)[1].splitlines()[1:]
        body = [l for l in body if not re.match(r"^=+ .*(passed|failed|error).* =+$", l)]
        print(f"\n■ 측정값 / 산출 리포트\n" + "\n".join(body).rstrip())
    print(line)
    return 1 if unexpected else 0


if __name__ == "__main__":
    sys.exit(main())
