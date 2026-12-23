"""시나리오 검증 테스트 설정.

실행 (load-test 디렉터리에서):
    uv run pytest                                  # 전체
    uv run pytest tests/test_s1_member.py -k T1_05 # 특정 ID
환경변수: SCENARIO_DATA_DIR(CSV 디렉터리), SCENARIO_NOW(기준 시각), SCENARIO_CHUNK(청크 행 수)
"""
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
