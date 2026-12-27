#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
member_data.py 가 만든 load-test/out/data/member.csv 에서 heavy/normal/light 활성 회원을 비율대로 골라
영구 accessToken(JWT, HS256)을 발급하고 load-test/out/login/login.csv 에 저장한다.
- 출력 컬럼: tier,email,member_id,accessToken
- 채팅방 목록(recent_rooms / other_rooms)은 만들지 않는다.
  (chat_room / chat_participant, 500만 기준 약 2,200만 행을 메모리에 올리던 로직 제거.
   채팅 조회용 방 목록이 필요하면 archive/chat_message_login.py 사용)
- member.csv 를 한 줄씩 읽으며 등급별 저수지 샘플링(reservoir sampling)으로 필요한 계정 수만 보관 → 메모리는 TRAFFIC 에 비례.
- 경로는 이 파일 위치 기준이라 실행 위치와 무관.
실행: python member_login.py  (인자 없음, 아래 설정만 수정)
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

_LOAD_TEST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MEMBER_CSV = os.path.join(_LOAD_TEST_DIR, "out", "data", "member.csv")
EMAIL_DOMAIN = "email.com"
PICK_MODE = "random"            # "random"(권장, 등급 내 균등 무작위) / "sequential"(등급 내 활동량 상위 순)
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


def pick_accounts(counts):
    """member.csv 를 스트리밍하며 등급별로 counts[tier] 개만 남긴다. 반환: ({tier: [(seq, member_id, email, role)]}, {tier: 보유 수})"""
    picked = {t: [] for t in RATIO}
    seen = {t: 0 for t in RATIO}
    with open(MEMBER_CSV, encoding="utf-8", newline="") as f:
        rd = csv.reader(f)
        head = next(rd)
        ie, im, ir = head.index("email"), head.index("member_id"), head.index("role")
        for row in rd:
            m = EMAIL_RE.match(row[ie])
            if not m:
                continue
            t, seq = m.group(1), int(m.group(2))
            seen[t] += 1
            n, bucket = counts[t], picked[t]
            acc = (seq, int(row[im]), row[ie], row[ir] if row[ir] not in ("", "\\N") else "USER")
            if PICK_MODE == "sequential":
                if seq <= n:                        # seq = 등급 내 활동량 순위 (1부터 연속)
                    bucket.append(acc)
            elif len(bucket) < n:
                bucket.append(acc)
            else:
                j = random.randrange(seen[t])       # 저수지 샘플링: 지금까지 본 계정 중 균등 확률 유지
                if j < n:
                    bucket[j] = acc
    for t in picked:
        picked[t].sort()
    return picked, seen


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
    t0 = time.time()
    picked, seen = pick_accounts(counts)
    print("member.csv 보유 계정: " + ", ".join(f"{t} {seen[t]:,}" for t in RATIO) + f"  ({time.time() - t0:.1f}초)")

    now = int(time.time())
    rows = []
    for tier in RATIO:
        if len(picked[tier]) < counts[tier]:
            raise SystemExit(f"[오류] {tier}: 필요 {counts[tier]} > 보유 {len(picked[tier])}")
        for seq, mid, email, role in picked[tier]:
            rows.append((tier, email, mid, make_access_token(mid, role, key, now)))

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tier", "email", "member_id", "accessToken"])
        w.writerows(rows)
    print(f"\n저장: {os.path.normpath(OUT_FILE)} ({len(rows):,}건)")

    print("\n=== 검증 ===")
    for t in RATIO:
        got = sum(1 for r in rows if r[0] == t)
        print(f"  {t:<7s} 목표 {counts[t]:>5,} / 생성 {got:>5,} {'OK' if got == counts[t] else '<-- 불일치'}")
    print("  샘플 payload:", decode_payload(rows[0][3]))


if __name__ == "__main__":
    main()
