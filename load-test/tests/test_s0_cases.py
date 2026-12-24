"""cases/T0_01.yaml의 데이터를 하나씩 읽어, 그 시각 하나만 든 CSV로 T0-01을 실행하고 판단이 같은지 비교 (Tests as Data)"""
import re
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":   # 실행 버튼(▶)으로 바로 실행하면 load-test/.venv의 Python으로 pytest를 대신 실행
    root = Path(__file__).resolve().parents[1]
    sys.exit(subprocess.call([root / ".venv" / "Scripts" / "python.exe", "-m", "pytest", __file__], cwd=root))

import pytest
import yaml

import support
import test_s0_time as s0

TEXT = (Path(__file__).parent / "cases" / "T0_01.yaml").read_text(encoding="utf-8")
DATA = yaml.safe_load(TEXT)
CASES = [(c["column"], c["value"], c["note"], expected)
         for rule in DATA["rules"] for expected in ("valid", "invalid") for c in rule.get(expected, [])]
# 오타나 중복된 이름(예: 'invald' 또는 한 규칙에 'valid'가 두 번) 때문에 조용히 빠지는 데이터가 없는지 확인
assert CASES and len(CASES) == TEXT.count("column: "), "T0_01.yaml에 읽지 못한 데이터가 있음 (valid·invalid 이름 확인)"


@pytest.mark.parametrize("column, value, note, expected", CASES, ids=range(1, len(CASES) + 1))
def test_verify_T0_01(column, value, note, expected, tmp_path, monkeypatch):
    table, col = column.split(".")
    only = {table: [c for c in support.ddl()[table] if c[0] == col]}
    assert only[table], f"schema.sql에 없는 컬럼: {column}"
    # yaml의 now와 SCENARIO_NOW가 달라도 같은 간격이 되도록 옮김
    text = "\\N" if value is None else (value - DATA["now"] + support.NOW).strftime(support.TS_FMT)
    (tmp_path / f"{table}.csv").write_text(f"{col}\n{text}\n", encoding="utf-8")
    monkeypatch.setattr(support, "DATA_DIR", tmp_path)
    monkeypatch.setattr(s0, "ddl", lambda: only)
    try:
        s0.test_T0_01_event_times_within_operation_period()
        actual = "valid"
    except AssertionError as e:
        if not re.search(r"(90일 이전|NOW 이후) 1건", str(e)):   # CSV 없음 등 다른 이유의 실패는 invalid로 치지 않음
            raise
        actual = "invalid"
    assert actual == expected, f"{column} = {value} ({note}) → 파일: {expected} / T0-01의 판단: {actual}"
