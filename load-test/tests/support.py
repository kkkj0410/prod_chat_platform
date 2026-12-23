"""시나리오 검증 테스트 공통 기반 (`docs/load-test/scenario-tests.md`).

- 대상 CSV: 환경변수 SCENARIO_DATA_DIR (기본 load-test/out/data). 헤더 포함, NULL = \\N, 불리언 = 0/1.
- 기준 시각: 환경변수 SCENARIO_NOW (기본 2026-11-16 12:00:00, 생성기 --now 기본값과 같아야 함).
- load(): 테이블을 처음 읽을 때 CSV 전체를 pyarrow로 한 번 읽어 <데이터 폴더>/.cache/<테이블>.parquet 로 저장하고,
  이후에는 컬럼 조합과 상관없이 parquet에서 필요한 컬럼만 꺼냅니다. CSV 크기·수정 시각이 바뀌면 다시 만듭니다.
  iter_chunks()는 CSV를 CHUNK 행 단위로 직접 읽습니다.
- 판정 규칙(공통 규칙 '판정 종류'):
  - 비율: 목표 5% 이상은 ±2%p, 5% 미만은 목표 × 0.7~1.3
  - 산출: 실패시키지 않고 report()로 값만 남김 (pytest 종료 시 요약 출력)
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Iterator, Mapping

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pac
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]  # 저장소 루트
DATA_DIR = Path(os.environ.get("SCENARIO_DATA_DIR", ROOT / "load-test" / "out" / "data"))
SCHEMA = ROOT / "docs" / "load-test" / "schema.sql"
NOW = pd.Timestamp(os.environ.get("SCENARIO_NOW", "2026-11-16 12:00:00"))
D_DAYS = 90
START = NOW - pd.Timedelta(days=D_DAYS)
CHUNK = int(os.environ.get("SCENARIO_CHUNK", 1_000_000))

DAY = pd.Timedelta(days=1)
HOUR = pd.Timedelta(hours=1)
TS_FMT = "%Y-%m-%d %H:%M:%S"
NOW_STR = NOW.strftime(TS_FMT)
START_STR = START.strftime(TS_FMT)


# ── CSV 읽기 ────────────────────────────────────────────────────────────────

def csv_path(table: str) -> Path:
    p = DATA_DIR / f"{table}.csv"
    if not p.exists():
        raise AssertionError(f"CSV 없음: {p} (공통 규칙 '전체 행 전제': 모든 테이블이 있어야 함)")
    return p


def iter_chunks(table: str, cols: Iterable[str], dtype: Mapping[str, str] | None = None) -> Iterator[pd.DataFrame]:
    """필요한 컬럼만 CHUNK 행씩 읽음. 값은 \\N만 NULL로 보고 빈 문자열은 그대로 둠."""
    yield from pd.read_csv(
        csv_path(table), usecols=list(cols), chunksize=CHUNK, dtype=dtype,
        na_values=["\\N"], keep_default_na=False, low_memory=False,
    )


CACHE_DIR = DATA_DIR / ".cache"      # load.py는 데이터 폴더 바로 아래 *.csv만 적재하므로 하위 폴더는 영향 없음
CACHE_VERSION = "1"                  # 캐시 형식을 바꾸면 올려서 기존 parquet를 무효화


def _table(table: str, cols: tuple[str, ...]) -> pa.Table:
    """테이블의 필요한 컬럼 (parquet 캐시 우선, 없거나 낡았으면 CSV 전체를 한 번 읽어 캐시 생성)"""
    src = csv_path(table)
    st = src.stat()
    key = f"{CACHE_VERSION}:{st.st_size}:{st.st_mtime_ns}".encode()
    cache = CACHE_DIR / f"{table}.parquet"
    if cache.exists():
        try:
            pf = pq.ParquetFile(cache)
            if (pf.schema_arrow.metadata or {}).get(b"csv_key") == key:
                return pf.read(columns=list(cols))
        except Exception:                # 깨진 캐시는 다시 만듦
            pass
    tb = pacsv.read_csv(src, convert_options=pacsv.ConvertOptions(
        null_values=["\\N"], strings_can_be_null=True, quoted_strings_can_be_null=False))
    tb = tb.replace_schema_metadata({b"csv_key": key})
    CACHE_DIR.mkdir(exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    pq.write_table(tb, tmp)
    os.replace(tmp, cache)               # 중간에 끊겨도 깨진 캐시가 남지 않게
    return tb.select(list(cols))


@lru_cache(maxsize=None)
def load(table: str, cols: tuple[str, ...], dates: tuple[str, ...] = (), cats: tuple[str, ...] = ()) -> pd.DataFrame:
    """필요한 컬럼만 담은 DataFrame (세션 캐시, 호출한 쪽에서 수정 금지).

    dates: datetime64[us]로 변환, cats: category로 변환 (메모리 절약)
    값은 \\N만 NULL로 보고 빈 문자열은 그대로 둠 (iter_chunks와 같은 규칙)
    """
    tb = _table(table, cols)
    for i, f in enumerate(tb.schema):
        c = tb.column(i)
        if f.name in dates:
            if pa.types.is_string(f.type):
                c = pac.strptime(c, format=TS_FMT, unit="s")
            elif not pa.types.is_timestamp(f.type):      # 전부 NULL(null 타입)·날짜만 있는 컬럼
                c = c.cast(pa.timestamp("s"))
        elif f.name in cats:
            c = c.cast(pa.string()).dictionary_encode()
        elif pa.types.is_timestamp(f.type):
            # pyarrow가 스스로 날짜로 추론한 컬럼은 원문 문자열로 (pandas read_csv와 같게).
            # parquet는 초 단위를 밀리초로 저장하므로 초 단위로 되돌린 뒤 문자열로 ('.000' 방지)
            c = c.cast(pa.timestamp("s")).cast(pa.string())
        elif pa.types.is_date(f.type):
            c = c.cast(pa.string())
        tb = tb.set_column(i, f.name, c)
    out = tb.to_pandas()
    for f in tb.schema:
        if pa.types.is_null(f.type):     # 값이 전부 NULL인 컬럼: pandas read_csv처럼 float NaN
            out[f.name] = np.full(len(out), np.nan)
    for d in dates:
        out[d] = out[d].astype("datetime64[us]")
    return out[list(cols)]


# ── member 상태 ─────────────────────────────────────────────────────────────
# 용어(공통 규칙): 활성 = signup_at 있고 deleted_at NULL / 미완료 = signup_at NULL / 탈퇴 = deleted_at 있음
#               가입 완료 = 활성 + 탈퇴

ACTIVE, INCOMPLETE, WITHDRAWN = "활성", "미완료", "탈퇴"


def member_status(signup_at: pd.Series, deleted_at: pd.Series) -> pd.Series:
    st = np.where(deleted_at.notna(), WITHDRAWN, np.where(signup_at.isna(), INCOMPLETE, ACTIVE))
    return pd.Series(st, index=signup_at.index)


@lru_cache(maxsize=None)
def members() -> pd.DataFrame:
    """member_id, signup_at(datetime), status. member_id 오름차순 인덱스 아님."""
    m = load("member", ("member_id", "signup_at", "deleted_at"), dates=("signup_at",))
    return pd.DataFrame({
        "member_id": m["member_id"].to_numpy(),
        "signup_at": m["signup_at"].to_numpy(),
        "status": pd.Categorical(member_status(m["signup_at"], m["deleted_at"])),
    })


def ids_with_status(*statuses: str) -> pd.Index:
    m = members()
    return pd.Index(m.loc[m["status"].isin(statuses), "member_id"])


def signed_up_ids() -> pd.Index:
    """가입 완료 = 활성 + 탈퇴"""
    return ids_with_status(ACTIVE, WITHDRAWN)


# ── DDL ────────────────────────────────────────────────────────────────────

_COL_RE = re.compile(r"^\s*`(?P<col>[^`]+)`\s+(?P<type>\S+)\s+(?P<null>NOT NULL|NULL)\b")


@lru_cache(maxsize=None)
def ddl() -> dict[str, list[tuple[str, str, bool]]]:
    """schema.sql → {table: [(column, type 소문자, nullable)]}. 가상 컬럼(_로 시작)은 제외."""
    tables: dict[str, list[tuple[str, str, bool]]] = {}
    cur = None
    for line in SCHEMA.read_text(encoding="utf-8").splitlines():
        if m := re.match(r"\s*CREATE TABLE `([^`]+)`", line):
            cur = tables.setdefault(m.group(1), [])
        elif cur is not None and (m := _COL_RE.match(line)) and not m.group("col").startswith("_"):
            cur.append((m.group("col"), m.group("type").lower(), m.group("null") == "NULL"))
    return tables


# ── 판정 ───────────────────────────────────────────────────────────────────

def ratio_bounds(target_pct: float) -> tuple[float, float]:
    """공통 규칙: 목표 5% 이상은 ±2%p, 5% 미만은 목표 × 0.7~1.3"""
    if target_pct >= 5:
        return target_pct - 2, target_pct + 2
    return target_pct * 0.7, target_pct * 1.3


def check_ratio(name: str, counts: pd.Series | Mapping, target_pct: Mapping[str, float]) -> list[str]:
    """counts(라벨→건수)의 비중을 목표와 비교. 반환: 실패 메시지 목록(빈 목록이면 통과).

    목표에 없는 라벨이 있으면 그 자체로 실패입니다. 측정표는 report()에도 남깁니다.
    """
    counts = pd.Series(counts, dtype="float64")
    total = counts.sum()
    if total == 0:
        return [f"{name}: 대상 0건"]
    fails, rows = [], []
    for label, tgt in target_pct.items():
        act = counts.get(label, 0.0) / total * 100
        lo, hi = ratio_bounds(tgt)
        ok = lo <= act <= hi
        rows.append(f"  {label!s:<24} 실측 {act:6.2f}%  목표 {tgt:g}% (허용 {lo:.2f}~{hi:.2f}) {'OK' if ok else 'FAIL'}")
        if not ok:
            fails.append(f"{name}: {label} {act:.2f}% (허용 {lo:.2f}~{hi:.2f}%)")
    for label in counts[counts > 0].index.difference(pd.Index(list(target_pct))):
        act = counts[label] / total * 100
        rows.append(f"  {label!s:<24} 실측 {act:6.2f}%  목표 없음 FAIL")
        fails.append(f"{name}: 목표에 없는 값 {label!r} {act:.2f}%")
    report(name, f"분모 {int(total):,}\n" + "\n".join(rows))
    return fails


def bucket(values: pd.Series, edges: list, labels: list[str]) -> pd.Series:
    """(edges[i], edges[i+1]] 구간 라벨 건수. 첫 구간은 왼쪽 끝 포함."""
    return pd.cut(values, bins=edges, labels=labels, include_lowest=True).value_counts()


def tod_bucket(ts: pd.Series) -> pd.Series:
    """§0 시간대: 평일 18~24시 / 평일 9~18시 / 주말 12~24시 / 기타 (주말 = 토·일)"""
    h, weekend = ts.dt.hour, ts.dt.dayofweek >= 5
    return pd.Series(np.select(
        [~weekend & (h >= 18), ~weekend & (h >= 9) & (h < 18), weekend & (h >= 12)],
        ["평일 18~24시", "평일 9~18시", "주말 12~24시"], "기타"), index=ts.index)


def age_at_now(birthday: pd.Series) -> pd.Series:
    """NOW 시점 만 나이"""
    before_bday = (birthday.dt.month > NOW.month) | ((birthday.dt.month == NOW.month) & (birthday.dt.day > NOW.day))
    return NOW.year - birthday.dt.year - before_bday.astype(int)


def violations(name: str, mask: pd.Series, sample: pd.DataFrame | None = None, n: int = 5) -> list[str]:
    """불변식 위반 건수 메시지 (위반 0건이면 빈 목록). sample을 주면 위반 행 일부를 붙임."""
    cnt = int(np.asarray(mask).sum())
    if cnt == 0:
        return []
    msg = f"{name}: 위반 {cnt:,}건"
    if sample is not None:
        msg += "\n" + sample[np.asarray(mask)].head(n).to_string()
    return [msg]


# ── 산출 리포트 ─────────────────────────────────────────────────────────────

REPORTS: list[tuple[str, str]] = []


def report(name: str, text: str) -> None:
    """산출값·측정표를 남김. conftest가 pytest 종료 시 요약 섹션으로 출력."""
    REPORTS.append((name, text))


# ── 공통 엔티티 로더 (여러 절에서 공유) ─────────────────────────────────────

@lru_cache(maxsize=None)
def partner_requests() -> pd.DataFrame:
    return load("workout_partner_request",
                ("workout_partner_request_id", "from_member_id", "to_member_id", "status", "requested_at",
                 "responded_at", "content"),
                dates=("requested_at", "responded_at"), cats=("status", "content"))


@lru_cache(maxsize=None)
def rooms() -> pd.DataFrame:
    """chat_room_id, created_at, one(작은 member_id), two(큰 member_id). 참여자가 2명이 아닌 방은 one/two NaN."""
    room = load("chat_room", ("chat_room_id", "created_at"), dates=("created_at",))
    cp = load("chat_participant", ("chat_room_id", "member_id"))
    g = cp.groupby("chat_room_id")["member_id"].agg(["min", "max", "count"])
    g = g.astype({"min": "float64", "max": "float64"})
    g.loc[g["count"] != 2, ["min", "max"]] = np.nan
    return room.join(g[["min", "max"]].rename(columns={"min": "one", "max": "two"}), on="chat_room_id")


@lru_cache(maxsize=None)
def workout_requests() -> pd.DataFrame:
    """workout_request + 소속 방(chat_message_id → chat_message.chat_room_id, 메시지가 없으면 -1)"""
    wr = load("workout_request",
              ("workout_request_id", "chat_message_id", "from_member_id", "to_member_id", "status", "location",
               "requested_at", "scheduled_at"),
              dates=("requested_at", "scheduled_at"), cats=("status",))
    mi = message_index()
    ok = (wr["chat_message_id"] > 0) & (wr["chat_message_id"] < len(mi["room"]))
    room = np.full(len(wr), -1, dtype=np.int64)
    room[ok.to_numpy()] = mi["room"][wr.loc[ok, "chat_message_id"].to_numpy()]
    room[room == 0] = -1
    return wr.assign(chat_room_id=room)


@lru_cache(maxsize=None)
def histories() -> pd.DataFrame:
    """workout_history + 해당 요청의 scheduled_at"""
    h = load("workout_history",
             ("workout_history_id", "chat_room_id", "workout_request_id", "member_one_id", "member_two_id",
              "completed_at"),
             dates=("completed_at",))
    sched = workout_requests().set_index("workout_request_id")["scheduled_at"]
    return h.assign(scheduled_at=h["workout_request_id"].map(sched))


@lru_cache(maxsize=None)
def reviews() -> pd.DataFrame:
    return load("review",
                ("review_id", "from_member_id", "to_member_id", "workout_history_id", "is_private", "type", "score",
                 "content", "posted_at"),
                dates=("posted_at",), cats=("type",))


# ── chat_message 색인 (메시지 수억 건 대응, 사용자 결정 2026-12-23: 메모리 사용) ──
# chat_message_id를 인덱스로 하는 numpy 배열. 없는 id는 type 0.

MSG_TYPE = {"TEXT": 1, "WORKOUT_REQUEST": 2, "NOTICE": 3}  # 그 외 값은 4
START_SEC = int(START.value // 10**9)


def to_sec(s: pd.Series) -> np.ndarray:
    """'YYYY-MM-DD HH:MM:SS' 문자열/datetime → START 기준 초(int64). NULL은 사용하지 말 것."""
    return pd.to_datetime(s, format=TS_FMT).to_numpy().astype("datetime64[s]").astype(np.int64) - START_SEC


@lru_cache(maxsize=None)
def message_index() -> dict[str, np.ndarray]:
    """room(int32), sender(int32, NULL=-1), sent(int32, START 기준 초), type(int8)"""
    size = 1 << 20
    room = np.zeros(size, np.int32)
    sender = np.full(size, -1, np.int32)
    sent = np.zeros(size, np.int32)
    typ = np.zeros(size, np.int8)
    max_id = 0
    for c in iter_chunks("chat_message", ("chat_message_id", "chat_room_id", "member_id", "type", "sent_at"),
                         dtype={"type": "category"}):
        ids = c["chat_message_id"].to_numpy(np.int64)
        hi = int(ids.max())
        if hi >= size:
            new = max(hi + 1, size * 2)
            room, sent, typ = (np.resize(a, new) for a in (room, sent, typ))
            room[size:] = 0
            sent[size:] = 0
            typ[size:] = 0
            sender = np.concatenate([sender, np.full(new - size, -1, np.int32)])
            size = new
        room[ids] = c["chat_room_id"].to_numpy(np.int32)
        sender[ids] = c["member_id"].fillna(-1).to_numpy(np.int32)
        sent[ids] = to_sec(c["sent_at"]).astype(np.int32)
        typ[ids] = c["type"].astype(str).map(MSG_TYPE).fillna(4).to_numpy(np.int8)
        max_id = max(max_id, hi)
    n = max_id + 1
    return {"room": room[:n], "sender": sender[:n], "sent": sent[:n], "type": typ[:n]}


@lru_cache(maxsize=None)
def room_arrays() -> dict[str, np.ndarray]:
    """chat_room_id 인덱스 배열: one/two(참여자, 없으면 -1), created(START 기준 초), exists(bool)"""
    r = rooms()
    # 메시지가 존재하지 않는 방을 가리켜도 인덱스 오류가 나지 않도록 메시지의 방 id까지 덮음 (참조 오류는 T8-03 소관)
    n = max(int(r["chat_room_id"].max()) if len(r) else 0, int(message_index()["room"].max())) + 1
    ids = r["chat_room_id"].to_numpy()
    out = {"one": np.full(n, -1, np.int64), "two": np.full(n, -1, np.int64),
           "created": np.zeros(n, np.int64), "exists": np.zeros(n, bool)}
    out["one"][ids] = r["one"].fillna(-1).to_numpy(np.int64)
    out["two"][ids] = r["two"].fillna(-1).to_numpy(np.int64)
    out["created"][ids] = to_sec(r["created_at"])
    out["exists"][ids] = True
    return out


@lru_cache(maxsize=None)
def room_text_counts() -> pd.Series:
    """방별 TEXT 건수 (chat_room 전체, 0건 포함)"""
    mi = message_index()
    ra = room_arrays()
    text_rooms = mi["room"][mi["type"] == MSG_TYPE["TEXT"]]
    cnt = np.bincount(text_rooms, minlength=len(ra["exists"]))[: len(ra["exists"])]
    ids = rooms()["chat_room_id"].to_numpy()
    return pd.Series(cnt[ids], index=ids)


def top_share(counts: pd.Series, frac: float) -> float:
    """건수 상위 frac 비율 대상이 전체에서 차지하는 비중(%)"""
    v = np.sort(counts.to_numpy())[::-1]
    k = max(1, int(np.ceil(len(v) * frac)))
    return float(v[:k].sum() / v.sum() * 100) if v.sum() else 0.0


def spearman(a: pd.Series, b: pd.Series) -> float:
    """순위 상관 (scipy 없이: 평균 순위 후 피어슨)"""
    return float(a.rank().corr(b.rank()))


def in_range(name: str, value: float, lo: float, hi: float) -> list[str]:
    """시나리오가 범위를 직접 준 항목 (예: 30~35%)"""
    report(name, f"실측 {value:.2f} (허용 {lo:g}~{hi:g})")
    return [] if lo <= value <= hi else [f"{name}: {value:.2f} (허용 {lo:g}~{hi:g})"]


def recent_half_growth(name: str, daily: pd.Series) -> list[str]:
    """'최근일수록 증가' (사용자 결정 2026-12-23 완화 기준): 최근 45일 일평균 > 앞쪽 45일 일평균. daily 인덱스는 날짜."""
    idx = pd.to_datetime(daily.index)
    cut = NOW - pd.Timedelta(days=D_DAYS // 2)
    old, new = daily[idx < cut].mean(), daily[idx >= cut].mean()
    report(name, f"앞쪽 45일 일평균 {old:,.1f} → 최근 45일 일평균 {new:,.1f}")
    return [] if new > old else [f"{name}: 최근 45일 일평균 {new:,.1f} ≤ 앞쪽 {old:,.1f}"]
