# run_all.py
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent  # 이 파일이 있는 폴더 기준
SCRIPTS = ["../data-gen/data.py", "../data-gen/load.py", "../data-gen/login.py"]


def main():
    for script in SCRIPTS:
        script_path = BASE_DIR / script
        print(f"[실행 시작] {script}")

        # subprocess.run은 해당 파일이 끝날 때까지 대기함
        result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=BASE_DIR,
        )

        if result.returncode != 0:
            print(f"[오류] {script} 실행 실패 (종료 코드: {result.returncode})")
            print("이후 파일은 실행하지 않고 중단합니다.")
            sys.exit(result.returncode)

        print(f"[실행 완료] {script}\n")

    print("모든 파일 실행 완료")


if __name__ == "__main__":
    main()