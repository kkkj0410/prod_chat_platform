"""cases/T0_*.yaml의 데이터를 하나씩 CSV로 만들어 test_s0_time.py의 같은 ID 테스트를 실행하고 판단을 비교 (Tests as Data)

일부만 실행: uv run pytest tests/test_s0_cases.py -k T0_04
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

if __name__ == "__main__":   # 실행 버튼(▶)으로 바로 실행하면 load-test/.venv의 Python으로 pytest를 대신 실행
    root = Path(__file__).resolve().parents[1]
    sys.exit(subprocess.call([root / ".venv" / "Scripts" / "python.exe", "-m", "pytest", __file__], cwd=root))

import pytest
import yaml

import support
import test_s0_time as s0

CASES_DIR = Path(__file__).parent / "cases"
BASE = yaml.safe_load((CASES_DIR / "base.yaml").read_text(encoding="utf-8"))
COLUMNS = {table: [c for c, _, _ in cols] for table, cols in support.ddl().items()}


def read_cases():
    for path in sorted(CASES_DIR.glob("T0_*.yaml")):
        text = path.read_text(encoding="utf-8")
        data = yaml.safe_load(text)
        cases = [(rule["rule"], c, expected)
                 for rule in data["rules"] for expected in ("valid", "invalid") for c in rule.get(expected, [])]
        # 이름 오타나 중복(예: 'invald', 한 규칙에 'valid'가 두 번) 때문에 조용히 빠지는 데이터가 없는지 확인
        assert cases and len(cases) == text.count("note: "), f"{path.name}에 읽지 못한 데이터가 있음 (valid·invalid 이름 확인)"
        for i, (rule, case, expected) in enumerate(cases, 1):
            yield pytest.param(path.stem, data, rule, case, expected, id=f"{path.stem}-{i}")


def change(world, column, value, row_id=None):
    """world에서 '테이블.컬럼' 값을 바꿈. row_id가 있으면 그 id의 행만."""
    table, col = column.split(".")
    assert col in COLUMNS.get(table, []), f"schema.sql에 없는 컬럼: {column}"
    rows = [r for r in world[table] if row_id is None or r[f"{table}_id"] == row_id]
    assert rows, f"base.yaml에 바꿀 행이 없음: {column} (id {row_id})"
    for r in rows:
        r[col] = value


def build_rows(data, case):
    """rows의 count만큼 base 데이터 세트를 복사하면서 값을 바꾸고, 세트끼리 겹치지 않게 id를 옮김"""
    assert not case.keys() - {"column", "id", "value", "note", "rows"}, f"모르는 이름: {sorted(case)}"
    columns = case.get("column", data.get("column", []))
    columns = [columns] if isinstance(columns, str) else columns
    tables, n = {t: [] for t in COLUMNS}, 0
    for group in case.get("rows") or [{"value": case["value"]}]:
        for _ in range(group.get("count", 1)):
            world = {t: [dict(r) for r in rows] for t, rows in BASE.items()}
            for column, value in data.get("base", {}).items():
                change(world, column, value)
            if "value" in group:
                assert columns, "value를 넣을 column이 없음"
                for column in columns:
                    change(world, column, group["value"], case.get("id"))
            for column in group.keys() - {"count", "value"}:
                change(world, column, group[column])
            for table, rows in world.items():
                tables[table] += [{c: v + n * 10 if c.endswith("_id") else v for c, v in r.items()} for r in rows]
            n += 1
    return tables


def to_text(value):
    if value is None:
        return "\\N"
    return value.strftime(support.TS_FMT) if isinstance(value, datetime) else str(value)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """테스트가 실제 데이터 대신 임시 폴더를 읽게 하고, 읽은 내용이 다른 테스트에 남지 않게 함"""
    def clear():
        for f in vars(support).values():
            if hasattr(f, "cache_clear") and f is not support.ddl:
                f.cache_clear()

    monkeypatch.setattr(support, "DATA_DIR", tmp_path)
    monkeypatch.setattr(support, "CACHE_DIR", tmp_path / ".cache")
    monkeypatch.setattr(support, "REPORTS", [])      # 검증용 측정값이 실제 측정값 요약에 섞이지 않게
    clear()
    yield tmp_path
    clear()


@pytest.mark.parametrize("test_id, data, rule, case, expected", list(read_cases()))
def test_verify(test_id, data, rule, case, expected, data_dir):
    if data["now"] != support.NOW:
        pytest.skip(f"SCENARIO_NOW가 yaml의 now({data['now']})와 다름")
    for table, rows in build_rows(data, case).items():
        lines = [",".join(COLUMNS[table])] + [",".join(to_text(r.get(c)) for c in COLUMNS[table]) for r in rows]
        (data_dir / f"{table}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    target = next(f for name, f in vars(s0).items() if name.startswith(f"test_{test_id}_"))
    try:
        target()
        actual, reason = "valid", ""
    except AssertionError as e:
        if "대상 0건" in str(e):      # 데이터를 잘못 만들어 생긴 실패는 invalid로 치지 않음
            raise
        actual, reason = "invalid", f"\n{e}"
    assert actual == expected, f"[{rule}] {case['note']} → 파일: {expected} / {test_id}의 판단: {actual}{reason}"
