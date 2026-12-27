#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
load-test/out/data/member.csv 의 활성 회원(heavy/normal/light 이메일)으로 영구 accessToken(JWT, HS256)을 직접 생성하고,
load-test/out/data/chat_room.csv, chat_participant.csv 로 회원별 채팅방 목록(최근 TOP_K개 / 나머지)을 만들어
load-test/out/login/login.csv 한 파일에 저장한다. (경로는 이 파일 위치 기준이라 실행 위치와 무관)
[보관] 채팅 조회 API(archive k6 스크립트)용. chat_message_data.py 출력 기준이며, 회원 기준 데이터에는 member_login.py 사용.
실행: python chat_message_login.py  (인자 없음, 아래 설정만 수정)
의존성: 표준 라이브러리만 사용
"""
import base64
import csv
import hashlib
import hmac
import json
import os
import random
import re
import time

# =====================================================================
# 설정 (여기만 바꾸세요)
# =====================================================================
TRAFFIC = 2000
RATIO = {"heavy": 5, "normal": 25, "light": 70}

# 서명 키는 load-test/.env의 JWT_SECRET에서 읽는다
SECRET_IS_BASE64 = True         # 서버가 Base64 디코딩한 바이트로 서명함

# 만료 방식
#  "none": exp claim 자체를 넣지 않음 (완전 영구)
#  "far" : 100년 뒤 exp (extractExpirationFrom NPE 방지)
EXPIRE_MODE = "far"
FAR_YEARS = 100

_LOAD_TEST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")   # data-gen/archive → load-test
DATA_DIR = os.path.join(_LOAD_TEST_DIR, "out", "data")                            # 데이터 생성기 출력 위치
MEMBER_CSV = os.path.join(DATA_DIR, "member.csv")
CHAT_ROOM_CSV = os.path.join(DATA_DIR, "chat_room.csv")
CHAT_PART_CSV = os.path.join(DATA_DIR, "chat_participant.csv")
TOP_K = 3                       # 최근 방 개수 (last_message_at 내림차순 상위 K개)
EMAIL_DOMAIN = "email.com"
PICK_MODE = "random"            # "random"(권장) / "sequential"
SEED = 42

OUT_DIR = os.path.join(_LOAD_TEST_DIR, "out", "login")
OUT_FILE = os.path.join(OUT_DIR, "login.csv")
# =====================================================================

EMAIL_RE = re.compile(r"^(heavy|normal|light)(\d+)@" + re.escape(EMAIL_DOMAIN) + r"$")


def read_jwt_secret() -> str:
    """load-test/.env의 JWT_SECRET (서버의 jwt.secret과 같은 값)"""
    with open(os.path.join(_LOAD_TEST_DIR, ".env"), encoding="utf-8-sig") as f:
        for line in f:
            m = re.match(r"\s*JWT_SECRET\s*=\s*(.+?)\s*$", line)
            if m:
                return m[1].strip("\"'")
    raise SystemExit("load-test/.env에 JWT_SECRET이 없습니다.")


def decode_secret(s: str) -> bytes:
    """Java Base64.getDecoder() 처럼 '=' 패딩이 없어도 디코딩한다."""
    s = s.strip()
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def make_access_token(member_id, role, key: bytes, now: int) -> str:
    header = {"typ": "JWT", "alg": "HS256"}
    payload = {"sub": str(member_id), "role": role, "typ": "access", "iat": now}   # 서버와 같은 claim 순서
    if EXPIRE_MODE == "far":
        payload["exp"] = now + FAR_YEARS * 365 * 86400
    h = b64url(json.dumps(header, separators=(",", ":")).encode())
    p = b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(key, f"{h}.{p}".encode(), hashlib.sha256).digest()
    return f"{h}.{p}.{b64url(sig)}"


def split_by_ratio(total, ratio):
    s = sum(ratio.values())
    raw = {k: total * v / s for k, v in ratio.items()}
    cnt = {k: int(v) for k, v in raw.items()}
    left = total - sum(cnt.values())
    for k in sorted(raw, key=lambda k: raw[k] - cnt[k], reverse=True)[:left]:
        cnt[k] += 1
    return cnt


def load_members():
    """member.csv 에서 heavyN/normalN/lightN 이메일 회원만 읽는다."""
    by_tier = {t: [] for t in RATIO}
    with open(MEMBER_CSV, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            m = EMAIL_RE.match(row["email"])
            if not m:
                continue
            by_tier[m.group(1)].append((int(m.group(2)), int(row["member_id"]), row["email"], row.get("role") or "USER"))
    for t in by_tier:
        by_tier[t].sort()
    return by_tier


def load_rooms():
    """회원별 [(last_message_at, chat_room_id), ...] 를 최근 순으로 반환한다.
    last_message_at 이 NULL(\\N)인 방(메시지 0건)은 제외한다."""
    last = {}
    with open(CHAT_ROOM_CSV, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["last_message_at"] != "\\N":
                last[int(r["chat_room_id"])] = r["last_message_at"]   # 'YYYY-MM-DD HH:MM:SS' → 문자열 비교로 정렬 가능
    rooms = {}
    with open(CHAT_PART_CSV, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rid = int(r["chat_room_id"])
            if rid in last:
                rooms.setdefault(int(r["member_id"]), []).append((last[rid], rid))
    for mid in rooms:
        rooms[mid].sort(reverse=True)           # 최근 순, 동률이면 방 ID 큰 순
    return rooms


def decode_payload(token):
    p = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))


def main():
    if SEED is not None:
        random.seed(SEED)
    secret = read_jwt_secret()
    key = decode_secret(secret) if SECRET_IS_BASE64 else secret.encode("utf-8")

    counts = split_by_ratio(TRAFFIC, RATIO)
    print(f"트래픽 {TRAFFIC:,} → 계정 배분 {counts}")
    pool = load_members()
    print("member.csv 보유 계정: " + ", ".join(f"{t} {len(v):,}" for t, v in pool.items()))

    rooms = load_rooms()
    pool = {t: [a for a in v if a[1] in rooms] for t, v in pool.items()}   # a[1] = member_id, 방 있는 계정만
    print("방 있는 계정:        " + ", ".join(f"{t} {len(v):,}" for t, v in pool.items()))

    now = int(time.time())
    rows = []
    for tier in RATIO:
        n, accs = counts[tier], pool[tier]
        if n > len(accs):
            raise SystemExit(f"[오류] {tier}: 필요 {n} > 보유 {len(accs)}")
        picked = accs[:n] if PICK_MODE == "sequential" else sorted(random.sample(accs, n))
        for seq, mid, email, role in picked:
            rl = rooms[mid]
            recent = "|".join(str(rid) for _, rid in rl[:TOP_K])
            other = "|".join(str(rid) for _, rid in rl[TOP_K:])
            rows.append((tier, email, mid, make_access_token(mid, role, key, now), recent, other))

    os.makedirs(OUT_DIR, exist_ok=True)          # ./login 없으면 생성
    with open(OUT_FILE, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tier", "email", "member_id", "accessToken", "recent_rooms", "other_rooms"])
        w.writerows(rows)
    print(f"\n저장: {OUT_FILE} ({len(rows):,}건)")

    print("\n=== 검증 ===")
    for t in RATIO:
        got = sum(1 for r in rows if r[0] == t)
        print(f"  {t:<7s} 목표 {counts[t]:>5,} / 생성 {got:>5,} {'OK' if got == counts[t] else '<-- 불일치'}")
    no_other = sum(1 for r in rows if not r[5])
    print(f"  other_rooms 비어 있는 계정: {no_other:,} / {len(rows):,} ({no_other / max(len(rows), 1):.1%})")
    print("  샘플 payload:", decode_payload(rows[0][3]))


if __name__ == "__main__":
    main()