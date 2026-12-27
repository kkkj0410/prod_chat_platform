#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
조회할 구간을 한 번 정한 뒤, load-test/metrics 폴더의 지표 추출 스크립트를 모두 실행한다

- 모든 지표가 같은 구간을 쓰도록, 구간은 여기서만 정해 각 스크립트의 run(source, phases, out_dir)에 넘긴다
    source  조회 대상 이름 (k6 결과 로그 파일명 등)
    phases  [(단계, 시작, 종료), ...]  k6 결과 로그를 주면 VU 또는 RPS 단계별 측정 구간
    out_dir 결과를 저장할 폴더
- metrics/*.py를 이름순으로 찾아 실행하므로, 새 지표는 run()이 있는 파일을 폴더에 넣기만 하면 된다
- load-test/.env의 값은 환경변수로 올려 둔다
- 결과는 load-test/out/metrics/<실행한 년월일_시분초>/<스크립트 이름>.md 로 모인다
- 하나가 실패해도 나머지는 실행하고, 마지막에 결과가 없는 스크립트를 알려 준다
- 그 시간대의 측정이 없거나 조회에 실패한 지표는 이유만 적은 <스크립트 이름>.md를 남긴다

실행 (load-test 폴더에서)
  uv run python script/metrics.py                                   # 지금부터 최근 30분
  uv run python script/metrics.py --last-log                        # 가장 최근 k6 결과 로그 (부하 테스트 직후)
  uv run python script/metrics.py out/result/result-xxx.log
  uv run python script/metrics.py --from "2026-12-27 10:00" --to "2026-12-27 10:10"   # 한국 시각
"""
import argparse
import importlib
import os
import re
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOAD_TEST_DIR = Path(__file__).resolve().parent.parent
METRICS_DIR = LOAD_TEST_DIR / "metrics"
OUT_DIR = LOAD_TEST_DIR / "out" / "metrics"
ENV_FILE = LOAD_TEST_DIR / ".env"
RESULT_DIRS = [LOAD_TEST_DIR / "k6" / "out" / "result", LOAD_TEST_DIR / "out" / "result"]
KST = timezone(timedelta(hours=9))
DEFAULT_MINUTES = 30    # 인자 없이 실행하면 조회할 최근 시간(분)

Phase = tuple[str, datetime, datetime]      # (단계, 시작, 종료)


def load_env():
    """.env의 값을 환경변수로 올려 각 스크립트가 os.environ으로 읽게 한다"""
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"\s*([^#=\s]+)\s*=\s*(.*?)\s*$", line)
        if m:
            os.environ.setdefault(m[1], re.sub(r"\s+#.*$", "", m[2]).strip().strip("\"'"))


def latest_log() -> Path:
    logs = [p for d in RESULT_DIRS for p in d.glob("result*.log")]
    if not logs:
        sys.exit("k6 결과 로그가 없습니다. 로그 경로나 --from/--to를 지정하세요.")
    return max(logs, key=lambda p: p.stat().st_mtime)


def read_timeline(log: Path) -> list[Phase]:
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


def read_phases() -> tuple[str, list[Phase]]:
    """실행 인자를 읽어 (조회 대상 이름, 조회 구간 목록)을 돌려준다"""
    ap = argparse.ArgumentParser(description="부하 테스트 구간의 지표를 모두 추출")
    ap.add_argument("log", nargs="?", type=Path, help="k6 결과 로그")
    ap.add_argument("--last-log", action="store_true", help="가장 최근 k6 결과 로그 사용")
    ap.add_argument("--from", dest="start", help='시작 시각 (한국 시각, "YYYY-MM-DD HH:MM")')
    ap.add_argument("--to", dest="stop", help="종료 시각")
    args = ap.parse_args()
    if bool(args.start) != bool(args.stop) or sum(map(bool, (args.log, args.last_log, args.start))) > 1:
        ap.error("로그 경로, --last-log, --from/--to 한 쌍 중 하나만 지정하세요")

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
    return source, phases


def write_empty(path: Path, period: str, reason: str):
    """결과가 없는 지표의 자리에 이유만 적은 문서를 남긴다"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {path.stem}\n\n- 대상: {period}\n\n{reason}\n", encoding="utf-8")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    source, phases = read_phases()
    first, last = phases[0][1], phases[-1][2]
    period = f"{source} ({first.astimezone(KST):%Y-%m-%d %H:%M} ~ {last.astimezone(KST):%Y-%m-%d %H:%M})"
    print(f"조회 대상: {period}")

    load_env()
    out_dir = OUT_DIR / f"{datetime.now(KST):%Y%m%d_%H%M%S}"
    sys.path.insert(0, str(METRICS_DIR))
    failed = []
    for path in sorted(METRICS_DIR.glob("*.py")):
        print(f"\n[{path.stem}]", flush=True)
        try:
            importlib.import_module(path.stem).run(source, phases, out_dir)
        except SystemExit as e:         # 스크립트가 sys.exit("이유")로 알린 실패
            print(e)
            write_empty(out_dir / f"{path.stem}.md", period, str(e))
            failed.append(path.stem)
        except Exception as e:
            traceback.print_exc()
            write_empty(out_dir / f"{path.stem}.md", period, f"오류로 지표를 조회하지 못했습니다: {type(e).__name__}")
            failed.append(path.stem)
    print(f"\n결과 폴더: {out_dir}")
    if failed:
        sys.exit(f"\n결과 없음: {', '.join(failed)}")


if __name__ == "__main__":
    main()
