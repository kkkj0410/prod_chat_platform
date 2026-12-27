#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
시나리오 ↔ 테스트 추적 매트릭스 생성기

docs/load-test/scenario.md 의 조건 문장에 달린 테스트 ID 태그(`[T0-01]`)와
docs/load-test/scenario-tests.md 의 테스트 표를 읽어, 조건마다 대응 테스트를 한 표로 펼친
load-test/out/trace-matrix/trace-matrix-YYYYMMDD_HHMMSS.md 를 만든다 (자동 생성, 직접 수정 금지).
AI 분석은 같은 타임스탬프로 docs/load-test/trace-matrix-analysis/analysis-YYYYMMDD_HHMMSS.md 에 작성한다
(절차: docs/load-test/scenario-verification.md).

출력 구성
  1. 조건 → 테스트 매트릭스 (시나리오 절 순서, 조건 원문 + 테스트 ID·검증 내용·판정)
  2. 테스트가 없는 시나리오 조건 (태그 없는 조건 문장)
  3. 시나리오 태그가 없는 테스트 (DDL 근거 또는 근거 없음)
  4. 존재하지 않는 테스트를 가리키는 태그 (오류)
  5. 테스트 생략 조건 (`[생략]` 태그: 사람이 테스트하지 않기로 정한 조건, 2번에서 제외)

실행: python load-test/script/trace_matrix.py   (인자 없음, 실행 위치 무관, 표준 라이브러리만 사용)
종료 코드: 4번(존재하지 않는 태그, 생략인데 테스트 태그 있음)이 있으면 1
          분석 파일이 없는 이전 매트릭스가 있으면 새 매트릭스를 만들지 않고 2

[강제 규칙] 매트릭스를 만들면 반드시 같은 타임스탬프의 AI 분석 파일을 작성한다.
  분석 파일이 없는 매트릭스가 out/trace-matrix 에 남아 있으면 이 스크립트는 실행을 거부한다.
  (분석 없이 매트릭스만 다시 만들어 빈틈이 보고되지 않는 일을 막기 위함)
"""
import io
import os
import re
import sys
import time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DOCS = os.path.join(ROOT, "docs", "load-test")
SCENARIO = os.path.join(DOCS, "scenario.md")
TESTS = os.path.join(DOCS, "scenario-tests.md")
OUT_DIR = os.path.join(ROOT, "load-test", "out", "trace-matrix")
ANALYSIS_DIR = os.path.join(DOCS, "trace-matrix-analysis")
MATRIX_RE = re.compile(r"^trace-matrix-(\d{8}_\d{6})\.md$")

TAG_RE = re.compile(r"\s*`\[(T\d-\d\d)\]`")
SKIP_RE = re.compile(r"\s*`\[생략\]`")   # 사람이 테스트하지 않기로 정한 조건
TEST_ROW_RE = re.compile(r"^\|\s*(T\d-\d\d)\s*\|")
SEP_RE = re.compile(r"^\|\s*:?-{3,}")
SUBHEAD_RE = re.compile(r"^\*\*([^*]+)\*\*$")


def read(path):
    with io.open(path, encoding="utf-8-sig") as f:
        return f.read().split("\n")


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def esc(s):
    return s.replace("|", "\\|")


def plain(s):
    """조건 원문에서 마크다운 강조만 걷어낸다 (내용은 그대로)."""
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", s).strip()


def label(c):
    """매트릭스에 보일 조건 문구: [소제목] 원문"""
    return esc((f"[{c['sub']}] " if c["sub"] else "") + c["text"])


def load_tests():
    tests = {}
    for line in read(TESTS):
        if TEST_ROW_RE.match(line):
            c = cells(line)
            # 뒤쪽 해석 표에 같은 ID가 다시 나와도 테스트 표의 첫 행을 쓴다
            tests.setdefault(c[0], dict(basis=c[1], content="|".join(c[2:-1]), judge=c[-1]))
    return tests


def load_conditions():
    """scenario.md 본문의 조건 단위(불릿·표 데이터 행·단독 문단)를 순서대로 반환."""
    lines = read(SCENARIO)
    # 머리말(인용 블록)과 첫 구분선까지는 건너뛴다
    start = next(i for i, l in enumerate(lines) if l.strip() == "---") + 1
    conds, sec, sub, header = [], "", "", None
    for i in range(start, len(lines)):
        raw = lines[i].rstrip()
        s = raw.strip()
        if not s or s == "---" or s.startswith(">"):
            header = None if not s.startswith("|") else header
            continue
        if s.startswith("#"):
            sec, sub, header = s.lstrip("#").strip(), "", None
            continue
        tags = TAG_RE.findall(s)
        skip = bool(SKIP_RE.search(s))
        body = SKIP_RE.sub("", TAG_RE.sub("", s)).rstrip()
        if s.startswith("|"):
            if SEP_RE.match(s):
                continue
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if SEP_RE.match(nxt):                     # 표 머리행
                header = cells(body)
                continue
            c = cells(body)
            text = " / ".join(f"{h}: {v}" for h, v in zip(header, c)) if header else " / ".join(c)
        else:
            header = None
            m = SUBHEAD_RE.match(body)
            if m and not tags and not skip:                        # 단독 굵은 글씨 = 소제목
                sub = m.group(1)
                continue
            text = body.lstrip("-").strip()
        conds.append(dict(line=i + 1, sec=sec, sub=sub, text=plain(text), tags=tags, skip=skip))
    return conds


def unanalyzed():
    """분석 파일(analysis-<ts>.md)이 없는 기존 매트릭스 타임스탬프 목록"""
    if not os.path.isdir(OUT_DIR):
        return []
    ts = [m.group(1) for m in map(MATRIX_RE.match, sorted(os.listdir(OUT_DIR))) if m]
    return [t for t in ts if not os.path.exists(os.path.join(ANALYSIS_DIR, f"analysis-{t}.md"))]


def main():
    missing = unanalyzed()
    if missing:
        print("[거부] 분석 파일이 없는 매트릭스가 있어 새 매트릭스를 만들지 않습니다.")
        for t in missing:
            print(f"  load-test/out/trace-matrix/trace-matrix-{t}.md → docs/load-test/trace-matrix-analysis/analysis-{t}.md 없음")
        print("  해당 분석 파일을 먼저 작성하세요 (절차: docs/load-test/scenario-verification.md 4단계).")
        return 2
    tests = load_tests()
    conds = load_conditions()
    tagged = {t for c in conds for t in c["tags"]}
    unknown = sorted({(t, c["line"]) for c in conds for t in c["tags"] if t not in tests})
    untested = [c for c in conds if not c["tags"] and not c["skip"]]
    skipped = [c for c in conds if c["skip"]]          # [생략]: 검사 대상에서 제외
    unknown += sorted({("생략인데 테스트 태그 있음", c["line"]) for c in skipped if c["tags"]})
    orphan = [t for t in tests if t not in tagged]

    ts = time.strftime("%Y%m%d_%H%M%S")
    out = os.path.join(OUT_DIR, f"trace-matrix-{ts}.md")
    o = [f"# 시나리오 ↔ 테스트 추적 매트릭스 ({ts})", "",
         "> **자동 생성 파일입니다. 직접 수정하지 마세요.** 원본: `scenario.md`(조건·태그), `scenario-tests.md`(테스트)",
         "> 재생성: `python load-test/script/trace_matrix.py`",
         f"> AI 분석 파일: `docs/load-test/trace-matrix-analysis/analysis-{ts}.md`", "",
         f"조건 {len(conds)}개 중 테스트 연결 {len(conds) - len(untested) - len(skipped)}개, 생략 {len(skipped)}개 / 테스트 {len(tests)}개 중 시나리오 연결 {len(tests) - len(orphan)}개", "",
         "---", "", "## 1. 조건 → 테스트", ""]
    cur = None
    for c in conds:
        if not c["tags"]:
            continue
        if c["sec"] != cur:
            cur = c["sec"]
            o += ["", f"### {cur}", "", "| 줄 | 시나리오 조건 | 테스트 | 검증 내용 | 판정 |", "| :--- | :--- | :--- | :--- | :--- |"]
        cond = label(c)
        for k, t in enumerate(c["tags"]):
            tt = tests.get(t, dict(content="**(존재하지 않는 테스트)**", judge=""))
            o.append(f"| {c['line'] if k == 0 else ''} | {cond if k == 0 else '〃'} | {t} | {esc(tt['content'])} | {esc(tt['judge'])} |")

    o += ["", "---", "", "## 2. 테스트가 없는 시나리오 조건", ""]
    if untested:
        o += ["| 줄 | 절 | 시나리오 조건 |", "| :--- | :--- | :--- |"]
        o += [f"| {c['line']} | {esc(c['sec'])} | {label(c)} |" for c in untested]
    else:
        o.append("없음")

    o += ["", "---", "", "## 3. 시나리오 태그가 없는 테스트", ""]
    if orphan:
        o += ["| 테스트 | 근거 | 검증 내용 |", "| :--- | :--- | :--- |"]
        o += [f"| {t} | {esc(tests[t]['basis'])} | {esc(tests[t]['content'])} |" for t in orphan]
    else:
        o.append("없음")

    o += ["", "---", "", "## 4. 존재하지 않는 테스트를 가리키는 태그", ""]
    o += [f"- `scenario.md:{ln}` → `[{t}]`" for t, ln in unknown] if unknown else ["없음"]

    o += ["", "---", "", "## 5. 테스트 생략 조건 (`[생략]`, 사람 결정)", ""]
    if skipped:
        o += ["| 줄 | 절 | 시나리오 조건 |", "| :--- | :--- | :--- |"]
        o += [f"| {c['line']} | {esc(c['sec'])} | {label(c)} |" for c in skipped]
    else:
        o.append("없음")

    os.makedirs(OUT_DIR, exist_ok=True)
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(o) + "\n")
    print(f"저장: {os.path.relpath(out, ROOT)}")
    print(f"[필수] 분석 파일 작성: docs/load-test/trace-matrix-analysis/analysis-{ts}.md")
    print("       작성 전에는 이 스크립트를 다시 실행할 수 없습니다.")
    print(f"  조건 {len(conds)} (테스트 없음 {len(untested)}, 생략 {len(skipped)}) / 테스트 {len(tests)} (태그 없음 {len(orphan)}) / 잘못된 태그 {len(unknown)}")
    return 1 if unknown else 0


if __name__ == "__main__":
    sys.exit(main())
