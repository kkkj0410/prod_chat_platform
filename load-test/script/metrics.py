#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
load-test/metrics 폴더의 지표 추출 스크립트를 모두 실행한다

- metrics/*.py를 이름순으로 찾아 실행하므로, 새 스크립트는 폴더에 넣기만 하면 된다 (_로 시작하는 파일은 제외)
- 받은 인자를 각 스크립트에 그대로 넘긴다. 새 스크립트도 아래와 같은 인자를 받아야 한다
- 결과는 각 스크립트가 load-test/out/metrics/<이름>/ 에 저장한다
- 하나가 실패해도 나머지는 실행하고, 마지막에 실패한 스크립트를 알려 준다

실행 (load-test 폴더에서)
  uv run python script/metrics.py                                   # 지금부터 최근 30분
  uv run python script/metrics.py --last-log                        # 가장 최근 k6 결과 로그 (부하 테스트 직후)
  uv run python script/metrics.py out/result/result-xxx.log
  uv run python script/metrics.py --from "2026-12-27 10:00" --to "2026-12-27 10:10"   # 한국 시각
"""
import subprocess
import sys
from pathlib import Path

METRICS_DIR = Path(__file__).resolve().parent.parent / "metrics"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    scripts = sorted(p for p in METRICS_DIR.glob("*.py") if not p.name.startswith("_"))
    if not scripts:
        sys.exit(f"실행할 스크립트가 없습니다: {METRICS_DIR}")
    failed = []
    for script in scripts:
        print(f"\n[{script.stem}]", flush=True)
        if subprocess.run([sys.executable, str(script), *sys.argv[1:]]).returncode:
            failed.append(script.stem)
    if failed:
        sys.exit(f"\n실패: {', '.join(failed)}")


if __name__ == "__main__":
    main()
