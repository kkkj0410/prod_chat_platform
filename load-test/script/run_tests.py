#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
시나리오 테스트를 모두 실행한다: TEST_ 인덱스 생성 → tests/test_s*.py 실행 → TEST_ 인덱스 삭제

- 결과 문서는 각 테스트가 load-test/out/snapshot/<테스트 파일명>_<년월일_시분초>.md 로 만든다
- 테스트가 실패하거나 Ctrl+C로 멈춰도 인덱스는 지운다 (강제 종료했다면 tests/index.py drop)

실행 (load-test 폴더에서)
  uv run python script/run_tests.py
"""
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent.parent / "tests"
sys.path.insert(0, str(TESTS_DIR))
import index  # noqa: E402


def main():
    failed = []
    try:
        index.create()
        for test in sorted(TESTS_DIR.glob("test_s*.py")):
            print(f"\n[{test.stem}]", flush=True)
            if subprocess.run([sys.executable, str(test)]).returncode:
                failed.append(test.stem)
    finally:
        print()
        index.drop()
    if failed:
        sys.exit(f"실패: {', '.join(failed)}")


if __name__ == "__main__":
    main()
