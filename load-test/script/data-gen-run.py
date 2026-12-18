#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
부하 테스트 데이터 준비 통합 실행기
1. 로컬 3308 포트 SSH 터널링 자동 수립 (load-test/.ssh/stress.pem, BASE_IP, DB_URL)
2. member_data.py  (회원 500만 기준 합성 데이터 CSV 생성)
3. load.py  (localhost:3308 터널 통해 MySQL 고속 적재)
4. member_login.py (heavy/normal/light 계정 JWT 토큰 생성 -> login.csv)
5. 완료 후 터널 자동 안전 종료
"""
import argparse
import contextlib
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent  # load-test/script
LOAD_TEST_DIR = BASE_DIR.parent             # load-test
ENV_FILE = LOAD_TEST_DIR / ".env"
KEY_FILE = LOAD_TEST_DIR / ".ssh" / "stress.pem"
LOCAL_PORT = 3308

SCRIPTS = ["../data-gen/member_data.py","../data-gen/load.py", "../data-gen/member_login.py"]


def load_env(env_path: Path) -> dict[str, str]:
    env_vars = {}
    if not env_path.exists():
        return env_vars
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip().strip('"').strip("'")
    return env_vars


def is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


@contextlib.contextmanager
def ssh_tunnel(local_port: int = LOCAL_PORT, skip_tunnel: bool = False):
    if skip_tunnel:
        print("[SSH 터널] 터널링 옵션이 비활성화되었습니다 (--no-tunnel).")
        yield
        return

    if is_port_open("127.0.0.1", local_port):
        print(f"[SSH 터널] 로컬 포트 {local_port}이(가) 이미 열려 있습니다. 기존 연결을 재사용합니다.")
        yield
        return

    env_vars = load_env(ENV_FILE)
    base_ip = env_vars.get("BASE_IP")
    db_url = env_vars.get("DB_URL")

    if not base_ip or not db_url:
        raise ValueError(f".env 파일에서 BASE_IP 또는 DB_URL 설정을 찾을 수 없습니다: {ENV_FILE}")

    if not KEY_FILE.exists():
        raise FileNotFoundError(f"SSH 인증 키 파일을 찾을 수 없습니다: {KEY_FILE}")

    if ":" in db_url:
        db_host, db_port = db_url.split(":", 1)
    else:
        db_host, db_port = db_url, "3306"

    cmd = [
        "ssh",
        "-i", str(KEY_FILE),
        "-o", "StrictHostKeyChecking=no",
        "-o", "ExitOnForwardFailure=yes",
        "-L", f"{local_port}:{db_host}:{db_port}",
        f"ubuntu@{base_ip}",
        "-N",
    ]

    print(f"[SSH 터널] SSH 터널링을 시작합니다: 로컬 {local_port} -> {base_ip} 경유 -> {db_host}:{db_port}")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

    # 포트 바인딩 완료 대기 (최대 15초)
    timeout = 15.0
    start_time = time.time()
    opened = False

    while time.time() - start_time < timeout:
        if proc.poll() is not None:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"SSH 터널 프로세스가 비정상 종료되었습니다 (코드 {proc.returncode}):\n{err.strip()}")

        if is_port_open("127.0.0.1", local_port):
            opened = True
            break
        time.sleep(0.3)

    if not opened:
        proc.terminate()
        raise TimeoutError(f"로컬 포트 {local_port} SSH 터널 바인딩 대기 시간({timeout}초) 초과")

    print(f"[SSH 터널] 포트 {local_port} 터널 수립 완료.")

    try:
        yield
    finally:
        print(f"[SSH 터널] SSH 터널 프로세스를 종료합니다 (PID: {proc.pid})...")
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("[SSH 터널] 종료 완료.")


def main():
    parser = argparse.ArgumentParser(description="부하 테스트 데이터 생성, 적재 및 토큰 발급 파이프라인")
    parser.add_argument("--no-tunnel", action="store_true", help="SSH 터널링 자동 연결을 생략합니다.")
    args = parser.parse_args()

    child_env = os.environ.copy()
    child_env["DB_PORT"] = str(LOCAL_PORT)
    child_env["DB_HOST"] = "127.0.0.1"

    with ssh_tunnel(local_port=LOCAL_PORT, skip_tunnel=args.no_tunnel):
        for script in SCRIPTS:
            script_path = BASE_DIR / script
            print(f"\n[실행 시작] {script}")

            result = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=BASE_DIR,
                env=child_env,
            )

            if result.returncode != 0:
                print(f"[오류] {script} 실행 실패 (종료 코드: {result.returncode})")
                print("이후 파일은 실행하지 않고 중단합니다.")
                sys.exit(result.returncode)

            print(f"[실행 완료] {script}")

        print("\n모든 파일 실행 완료!")


if __name__ == "__main__":
    main()
