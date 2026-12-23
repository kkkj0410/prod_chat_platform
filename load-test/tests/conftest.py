"""시나리오 검증 테스트 설정.

실행 (load-test 디렉터리에서):
    uv run pytest                                  # 전체
    uv run pytest tests/test_s1_member.py -k T1_05 # 특정 ID
환경변수: SCENARIO_DATA_DIR(CSV 디렉터리), SCENARIO_NOW(기준 시각), SCENARIO_CHUNK(청크 행 수)

빠른 실패: 테스트 함수와 그 함수가 부르는 헬퍼(같은 모듈·support) 코드에 적힌 테이블 이름 중 CSV가 없는 것이 있으면,
데이터를 읽기 전에 support.csv_path와 같은 "CSV 없음" 메시지로 실패시킵니다 (큰 CSV를 다 읽은 뒤 실패하는 시간 낭비 방지).
"""
import inspect
import types

import pytest

import support


def pytest_report_header(config):
    return [f"scenario data={support.DATA_DIR}  NOW={support.NOW_STR}  chunk={support.CHUNK:,}"]


def pytest_terminal_summary(terminalreporter):
    if not support.REPORTS:
        return
    terminalreporter.section("시나리오 측정값 / 산출 리포트")
    for name, text in support.REPORTS:
        terminalreporter.write_line(f"[{name}]")
        for line in text.splitlines():
            terminalreporter.write_line(f"  {line}")


def _tables_used(func, namespaces: list[dict], tables: set[str]) -> set[str]:
    """함수 코드(중첩 함수 포함)의 문자열 상수 중 테이블 이름 + 이름으로 부르는 헬퍼를 따라가며 모음"""
    found: set[str] = set()
    seen: set[int] = set()

    def walk_func(f):
        f = inspect.unwrap(f)
        code = getattr(f, "__code__", None)
        if code is None or id(code) in seen:
            return
        walk_code(code)

    def walk_code(code):
        seen.add(id(code))
        for c in code.co_consts:
            if isinstance(c, str) and c in tables:
                found.add(c)
            elif isinstance(c, types.CodeType) and id(c) not in seen:
                walk_code(c)
        for name in code.co_names:
            for ns in namespaces:
                obj = ns.get(name)
                if callable(obj) and getattr(inspect.unwrap(obj), "__module__", None) in {m["__name__"] for m in namespaces}:
                    walk_func(obj)

    walk_func(func)
    return found


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_call(item):
    tables = set(support.ddl())
    missing = sorted(t for t in tables if not (support.DATA_DIR / f"{t}.csv").exists())
    if not missing:
        return
    used = _tables_used(item.function, [item.module.__dict__, support.__dict__], tables)
    gone = [t for t in missing if t in used]
    if gone:
        support.csv_path(gone[0])          # "CSV 없음" AssertionError (support와 같은 메시지)
