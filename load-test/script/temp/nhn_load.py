#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CSV를 로컬 → 서버(WAS) → NHN DB 순서로 적재한다.

1. 로컬에서 CSV를 zstd로 압축한다 (out/zst, 9.2GB → 약 1.2GB)
2. 32MB 조각으로 나눠 서버 임시 폴더에 올린다. 끊긴 조각은 끊긴 곳부터 이어서 보내고 md5를 확인한다
3. 다 올라온 테이블부터 서버의 server_load.py가 DB에 넣는다 (50만 행마다 커밋)
4. 모든 테이블의 행 수가 CSV와 같으면 서버 임시 폴더와 로컬 압축 파일을 지운다

실행 (load-test 폴더에서)
  uv run python script/temp/nhn_load.py                      # out/data의 7개 CSV 전부
  uv run python script/temp/nhn_load.py member address       # 테이블 지정
  uv run python script/temp/nhn_load.py --truncate member    # 지정한 테이블을 비우고 적재
  uv run python script/temp/nhn_load.py --stop               # 서버 적재를 멈추고 서버 임시 폴더 삭제

- 행이 있는 테이블에는 넣지 않는다. 다시 넣으려면 --truncate를 붙인다
- 중단한 뒤 같은 명령으로 다시 실행하면 전송은 이어서 진행한다
- 전송이 끝나면 PC가 꺼져도 서버에서 적재가 계속된다. 다시 실행하면 진행 중인 적재의 로그를 이어서 보여 준다
- 접속 정보는 load-test/.env(BASE_IP, DB_URL)와 .ssh/stress.pem을 쓴다. 서버에 zstd와 python3이 있어야 한다
"""
import argparse
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from compression import zstd
from pathlib import Path

import pymysql

HERE = Path(__file__).resolve().parent
LOAD_TEST_DIR = HERE.parent.parent
CSV_DIR = LOAD_TEST_DIR / "out" / "data"
ZST_DIR = LOAD_TEST_DIR / "out" / "zst"
REMOTE = "/tmp/fitview_nhn_load"
PIECE = 32 << 20
UPLOADS = 4                 # 동시에 올리는 연결 수
STALL_SEC = 60              # 이 시간 동안 전송이 없으면 끊고 다시 연결
DB_USER, DB_PASSWORD, DB_NAME = "root", "1234", "perf"
# 작은 파일부터 올려 적재를 빨리 시작한다
TABLES = ["chat_room", "member_image", "address", "image", "member", "chat_participant", "workout_partner_request"]

spec = importlib.util.spec_from_file_location("data_gen_run", HERE.parent / "data-gen-run.py")
data_gen_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(data_gen_run)       # .env 읽기 재사용


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


class Server:
    def __init__(self, ssh, secrets=()):
        self.ssh, self.secrets = ssh, secrets

    def hide(self, text):
        """접속 주소가 화면에 남지 않게 한다"""
        for s in self.secrets:
            text = text.replace(s, "***")
        return text

    def run(self, command, data=b"", tries=20, timeout=60):
        error = ""
        for i in range(tries):
            if i:
                time.sleep(5)
            try:
                r = subprocess.run(self.ssh + [command], input=data, capture_output=True, timeout=timeout)
                if r.returncode == 0:
                    return r.stdout.decode("utf-8").strip()
                error = r.stderr.decode("utf-8", "replace")[-300:]
            except subprocess.TimeoutExpired:
                error = "응답 시간 초과"
        raise RuntimeError(self.hide(f"서버 명령 실패: {error}"))

    def send(self, data, name):
        """data를 서버 파일로 보낸다. 끊기면 이미 올라간 크기부터 이어서 보낸다"""
        while True:
            offset = int(self.run(f"stat -c %s {REMOTE}/{name} 2>/dev/null || echo 0"))
            if offset >= len(data):
                return
            proc = subprocess.Popen(self.ssh + [f"dd of={REMOTE}/{name} bs=64K seek={offset} oflag=seek_bytes "
                                                f"conv=notrunc iflag=fullblock status=none"],
                                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            last, done = [time.time()], threading.Event()

            def watch():
                while not done.wait(5):
                    if time.time() - last[0] > STALL_SEC:
                        proc.kill()
                        return

            threading.Thread(target=watch, daemon=True).start()
            try:
                for i in range(offset, len(data), 65536):
                    proc.stdin.write(data[i:i + 65536])
                    proc.stdin.flush()
                    last[0] = time.time()
                proc.stdin.close()
                proc.wait(STALL_SEC)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                time.sleep(3)
            finally:
                done.set()


def compress(table):
    source, target = CSV_DIR / f"{table}.csv", ZST_DIR / f"{table}.csv.zst"
    if not target.exists() or target.stat().st_mtime < source.stat().st_mtime:
        part = target.with_suffix(".part")
        p = zstd.CompressionParameter
        options = {p.compression_level: 9, p.nb_workers: max(1, (os.cpu_count() or 2) // 2), p.checksum_flag: 1}
        with open(source, "rb") as i, zstd.open(part, "wb", options=options) as o:
            while block := i.read(8 << 20):
                o.write(block)
        part.replace(target)
    log("압축", table, f"{source.stat().st_size / 1e6:,.0f}MB → {target.stat().st_size / 1e6:,.0f}MB")
    return target


def upload(server, pool, table, path):
    started, size = time.time(), path.stat().st_size
    with open(path, "rb") as f:
        md5 = hashlib.file_digest(f, "md5").hexdigest()
    if server.run(f"cat {REMOTE}/{table}.ok 2>/dev/null || true") == md5:
        return log("이미 올라가 있음", table)

    def send_piece(index):
        with open(path, "rb") as f:
            f.seek(index * PIECE)
            server.send(f.read(PIECE), names[index])

    names = [f"{table}.{md5[:8]}.{i:04d}" for i in range((size + PIECE - 1) // PIECE)]
    futures = [pool.submit(send_piece, i) for i in range(len(names))]

    def finish():
        for f in futures:
            f.result()
        target = f"{REMOTE}/{table}.csv.zst"
        pieces = " ".join(f"{REMOTE}/{n}" for n in names)
        got = server.run(f"cat {pieces} > {target} && md5sum {target}", timeout=180).split()[0]
        if got != md5:
            raise RuntimeError(f"{table}: 올린 파일이 원본과 다름")
        server.run(f"rm {pieces}; echo {md5} > {REMOTE}/{table}.tmp && mv {REMOTE}/{table}.tmp {REMOTE}/{table}.ok", tries=5)
        log("전송 완료", table, f"{size / 1e6:,.0f}MB {time.time() - started:.0f}초")

    return finish


RUNNING = f'test -f {REMOTE}/pid && kill -0 "$(cat {REMOTE}/pid)" 2>/dev/null'


def is_running(server):
    return server.run(f"if {RUNNING}; then echo yes; else echo no; fi") == "yes"


def start_loader(server, host, port, tables):
    """server_load.py, PyMySQL, 접속 정보를 올리고 PC와 무관하게 돌도록 실행한다"""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        package = Path(pymysql.__file__).parent
        for f in package.rglob("*.py"):
            tar.add(f, "pymysql/" + f.relative_to(package).as_posix())
        tar.add(HERE / "server_load.py", "server_load.py")
    server.run(f"tar xzf - -C {REMOTE}", buffer.getvalue())
    conf = {"host": host, "port": port, "user": DB_USER, "password": DB_PASSWORD, "db": DB_NAME, "tables": tables}
    server.run(f"umask 077; cat > {REMOTE}/conf.json", json.dumps(conf).encode())
    server.run(f"cd {REMOTE} && {{ setsid nohup python3 -u server_load.py > log.txt 2>&1 < /dev/null & echo $! > pid; }} && sleep 2", tries=1)


def stop(server):
    server.run(f"if {RUNNING}; then kill $(cat {REMOTE}/pid); sleep 2; fi; rm -rf {REMOTE}")
    log("서버 적재를 멈추고 임시 폴더를 지웠습니다. DB에 이미 커밋된 행은 남아 있습니다")


def follow(server):
    """서버 로그를 끝날 때까지 이어서 보여 주고 전체 줄을 돌려준다"""
    shown = 0
    while True:
        try:
            alive = is_running(server)          # 로그보다 먼저 확인해야 마지막 줄을 놓치지 않는다
            lines = server.run(f"cat {REMOTE}/log.txt").splitlines()
        except RuntimeError as e:
            log(e, "- 계속 다시 시도")
            continue
        for line in lines[shown:]:
            print("  [서버]", server.hide(line), flush=True)
        shown = len(lines)
        if not alive:
            return lines
        time.sleep(20)


def truncate(tables):
    with data_gen_run.ssh_tunnel(3318):
        conn = pymysql.connect(host="127.0.0.1", port=3318, user=DB_USER, password=DB_PASSWORD, database=DB_NAME)
        cur = conn.cursor()
        cur.execute("SET SESSION foreign_key_checks=0")
        for t in tables:
            cur.execute(f"TRUNCATE TABLE `{t}`")
            log("비움", t)
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="CSV를 로컬 → 서버 → NHN DB로 적재")
    parser.add_argument("tables", nargs="*", help="테이블 이름 (생략하면 7개 전부)")
    parser.add_argument("--truncate", action="store_true", help="적재할 테이블을 먼저 비운다")
    parser.add_argument("--stop", action="store_true", help="서버 적재를 멈추고 서버 임시 폴더를 지운다")
    args = parser.parse_args()
    unknown = set(args.tables) - set(TABLES)
    if unknown:
        sys.exit(f"알 수 없는 테이블: {sorted(unknown)}")
    tables = [t for t in TABLES if not args.tables or t in args.tables]
    missing = [] if args.stop else [t for t in tables if not (CSV_DIR / f"{t}.csv").exists()]
    if missing:
        sys.exit(f"CSV 없음: {missing}")

    env = data_gen_run.load_env(data_gen_run.ENV_FILE)
    host, _, port = env["DB_URL"].partition(":")
    server = Server(["ssh", "-i", str(data_gen_run.KEY_FILE), "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes",
                     "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3",
                     f"ubuntu@{env['BASE_IP']}"], (env["BASE_IP"], host))
    if args.stop:
        return stop(server)
    transfer(server, host, int(port or 3306), tables, args.truncate)


def transfer(server, host, port, tables, empty_first=False):
    server.run(f"mkdir -p -m 700 {REMOTE}")
    if is_running(server):
        log("서버에서 이미 적재 중입니다. 전송이 남아 있으면 이어서 보냅니다")
        tables = json.loads(server.run(f"cat {REMOTE}/conf.json"))["tables"]
    else:
        if empty_first:
            truncate(tables)
        start_loader(server, host, port, tables)

    ZST_DIR.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(UPLOADS) as pool, ThreadPoolExecutor(1) as follower:
        lines = follower.submit(follow, server)
        try:
            finishers = [upload(server, pool, t, compress(t)) for t in tables]
            for finish in filter(None, finishers):
                finish()
        except BaseException as e:          # 서버 로그를 기다리는 스레드 때문에 멈춰 있지 않도록 바로 끝낸다
            log("전송 중단:", repr(e), "- 같은 명령으로 다시 실행하면 이어서 보냅니다")
            os._exit(1)
        log("전송이 모두 끝났습니다. 이제 PC를 꺼도 서버에서 적재가 계속됩니다")
        lines = lines.result()

    done = {line.split()[2] for line in lines if line.split()[1:2] == ["완료"]}
    if done != set(tables):
        sys.exit(f"완료하지 못한 테이블: {sorted(set(tables) - done)}. 서버 폴더({REMOTE})와 {ZST_DIR}는 남겨 둡니다")
    server.run(f"rm -r {REMOTE}")
    for t in tables:
        (ZST_DIR / f"{t}.csv.zst").unlink()
    log("모두 완료. 서버 임시 폴더와 로컬 압축 파일을 지웠습니다")


if __name__ == "__main__":
    main()
