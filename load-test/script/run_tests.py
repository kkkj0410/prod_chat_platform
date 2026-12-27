#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
시나리오 테스트를 모두 실행한다: TEST_ 인덱스 생성 → tests/test_s*.py 실행 → TEST_ 인덱스 삭제

- 결과 문서는 load-test/out/snapshot/<실행을 시작한 년월일_시분초>/<테스트 파일명>.md 로 모인다
- 테스트가 실패하거나 Ctrl+C로 멈춰도 인덱스는 지운다 (강제 종료했다면 tests/index.py drop)

실행 (load-test 폴더에서)
  uv run python script/run_tests.py
"""
import os
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent.parent / "tests"
sys.path.insert(0, str(TESTS_DIR))
import index  # noqa: E402
import report  # noqa: E402


def main():
    failed = []
    env = {**os.environ, report.RUN_ENV: report.run_name()}       # 모든 테스트가 같은 디렉터리에 저장
    try:
        index.create()
        for test in sorted(TESTS_DIR.glob("test_s*.py")):
            print(f"\n[{test.stem}]", flush=True)
            if subprocess.run([sys.executable, str(test)], env=env).returncode:
                failed.append(test.stem)
    finally:
        print()
        index.drop()
    if failed:
        sys.exit(f"실패: {', '.join(failed)}")


if __name__ == "__main__":
    main()
