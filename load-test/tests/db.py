"""테스트 공통: 로컬 DB(localhost:LOCAL_PORT, 스키마 perf) 접속과 쿼리 실행. LOCAL_PORT는 load-test/.env 에서 읽는다."""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pymysql

LOAD_TEST_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = LOAD_TEST_DIR / ".env"
QUERY_DIR = LOAD_TEST_DIR / "out" / "query"
SCHEMA = "perf"
WORKERS = 3                                  # 동시에 실행할 쿼리 수
SESSION = {                                  # 이 접속에만 적용되는 설정 (서버 전역 설정은 바꾸지 않음)
    "join_buffer_size": 512 * 1024 ** 2,     # 해시 조인이 디스크로 넘치지 않게
    "tmp_table_size": 512 * 1024 ** 2,       # 기본 16MB로는 GROUP BY 중간 결과가 디스크 임시 테이블로 넘어감
    "max_heap_table_size": 512 * 1024 ** 2,
}


def local_port():
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "LOCAL_PORT":
            return int(value.split("#")[0].strip().strip("\"'"))
    raise SystemExit(f"LOCAL_PORT가 없습니다: {ENV_FILE}")


def connect():
    conn = pymysql.connect(host="localhost", port=local_port(), user="root", password="1234", database=SCHEMA,
                           charset="utf8mb4", autocommit=True, connect_timeout=15)
    with conn.cursor() as cur:
        for name, value in SESSION.items():
            cur.execute(f"SET SESSION {name} = {value}")
    return conn


def run_one(sql):
    """{sql, columns, rows} 또는 {sql, error}"""
    start = time.time()
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            result = {"columns": [d[0] for d in cur.description],
                      "rows": [[v if v is None or isinstance(v, int) else str(v) for v in row] for row in cur.fetchall()]}
    except pymysql.MySQLError as e:
        result = {"error": str(e)}
    finally:
        conn.close()
    print(f"  {time.time() - start:5.1f}초  {' '.join(sql.split())[:90]}", flush=True)
    return {"sql": sql, **result}


def run(name, queries):
    """{테스트 ID: [(제목, [SQL])]}를 실행해 out/query/<name>_<시각>.json 으로 저장하고 (경로, 모두 성공했는지)를 돌려준다.

    여러 테스트가 같은 SQL을 쓰면 한 번만 실행한다.
    """
    unique = list(dict.fromkeys(sql for items in queries.values() for _, sqls in items for sql in sqls))
    with ThreadPoolExecutor(WORKERS) as pool:
        results = dict(zip(unique, pool.map(run_one, unique)))
    now = datetime.now()
    data = {
        "name": name,
        "queried_at": f"{now:%Y-%m-%d %H:%M:%S}",
        "tests": {test_id: [{"title": title, "results": [results[sql] for sql in sqls]} for title, sqls in items]
                  for test_id, items in queries.items()},
    }
    QUERY_DIR.mkdir(parents=True, exist_ok=True)
    path = QUERY_DIR / f"{name}_{now:%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path, not any("error" in r for r in results.values())
