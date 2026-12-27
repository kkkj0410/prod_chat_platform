"""결과표 모양이 같은 SQL의 틀과 기준 시각. 완성된 SQL은 결과 문서의 '사용한 쿼리'에서 볼 수 있다."""

NOW = "TIMESTAMP '2026-11-16 12:00:00'"      # 생성기 --now 기본값
START = "TIMESTAMP '2026-08-18 12:00:00'"    # NOW − 90일


def ratio(source, buckets, first_column="구간"):
    """전체 중 조건별 비율. buckets: [(이름, 시나리오, 조건)]. 테이블을 한 번만 읽고 임시 테이블을 쓰지 않는다"""
    counts = ",\n".join(f"           COUNT(CASE WHEN {condition} THEN 1 END) AS c{i}"
                        for i, (_, _, condition) in enumerate(buckets, 1))
    rows = "\nUNION ALL ".join(
        f"SELECT '{label}' AS `{first_column}`, '{target}' AS `시나리오`, "
        f"ROUND(100.0 * c{i} / total, 2) AS `실제 %`, c{i} AS `건수` FROM counted"
        for i, (label, target, _) in enumerate(buckets, 1))
    return f"WITH counted AS (\n    SELECT COUNT(*) AS total,\n{counts}\n    {source}\n)\n{rows}"


def checks(source, items):
    """확인 항목별 건수. items: [(이름, 시나리오, 집계식)]"""
    counts = ",\n           ".join(f"{expression} AS c{i}" for i, (_, _, expression) in enumerate(items, 1))
    rows = "\nUNION ALL ".join(
        f"SELECT '{label}' AS `확인 항목`, '{target}' AS `시나리오`, c{i} AS `실제` FROM counted"
        for i, (label, target, _) in enumerate(items, 1))
    return f"WITH counted AS (\n    SELECT {counts}\n    {source}\n)\n{rows}"


def violations(condition):
    return f"COUNT(CASE WHEN {condition} THEN 1 END)"


def delay(source, start, end, buckets):
    """start부터 end까지 걸린 시간의 분포. buckets: [(이름, 시나리오, 몇 시간까지)]"""
    seconds = f"TIMESTAMPDIFF(SECOND, {start}, {end})"
    conditions, low = [("부모보다 이름", "없어야 함", f"{end} < {start}")], None
    for label, target, hours in buckets:
        lower = f"{end} >= {start}" if low is None else f"{seconds} > {low} * 3600"
        conditions.append((label, target, f"{lower} AND {seconds} <= {hours} * 3600"))
        low = hours
    return ratio(source, conditions + [(f"{low}시간 초과", "없어야 함", f"{seconds} > {low} * 3600")])


def value_ratio(table, column, buckets, first_column):
    """문자열 컬럼의 값별 비율. buckets: [(이름, 시나리오, [값])]. 목록에 없는 값은 '그 외'로 모은다

    테이블 전체를 읽는 데는 보조 인덱스보다 테이블이 빠르므로 NO_INDEX로 고정한다.
    행마다 문자열을 여러 번 비교하면 느리므로, 값별로 한 번 묶은(바이너리 비교) 뒤 비율을 구한다
    """
    known = ", ".join(f"'{value}'" for _, _, values in buckets for value in values)
    conditions = [(label, target, "value IN ({})".format(", ".join(f"'{v}'" for v in values)))
                  for label, target, values in buckets]
    conditions.append(("그 외", "없어야 함", f"value IS NULL OR value NOT IN ({known})"))
    counts = ",\n".join(f"           CAST(SUM(CASE WHEN {condition} THEN n ELSE 0 END) AS SIGNED) AS c{i}"
                        for i, (_, _, condition) in enumerate(conditions, 1))
    rows = "\nUNION ALL ".join(
        f"SELECT '{label}' AS `{first_column}`, '{target}' AS `시나리오`, "
        f"ROUND(100.0 * c{i} / total, 2) AS `실제 %`, c{i} AS `건수` FROM counted"
        for i, (label, target, _) in enumerate(conditions, 1))
    return (f"WITH counted AS (\n    SELECT SUM(n) AS total,\n{counts}\n"
            f"    FROM (SELECT /*+ NO_INDEX({table}) */ ANY_VALUE({column}) AS value, COUNT(*) AS n FROM {table} GROUP BY CAST({column} AS BINARY)) g\n)\n{rows}")


ACTIVE = "signup_at IS NOT NULL AND deleted_at IS NULL"      # 활성 회원


def top_share(table, column, shares, everyone, verb):
    """건수가 많은 상위 회원이 차지하는 비중. shares: [(상위 %, 시나리오)], everyone: 전체 회원 수를 구하는 식

    회원 수백만 명을 줄 세우지 않고, 건수가 같은 회원끼리 묶어(수백 행) 위에서부터 누적한다
    """
    rows = "\nUNION ALL ".join(
        f"SELECT '상위 {percent}% 회원이 {verb}' AS `확인 항목`, '{target}' AS `시나리오`, CONCAT(ROUND(100.0 * SUM("
        f"n * GREATEST(0, LEAST(members, CEIL(everyone * {percent} / 100) - before_members))) / SUM(n * members), 2), '%') AS `실제` FROM ranked"
        for percent, target in shares)
    return f"""\
WITH same_count AS (
    SELECT n, COUNT(*) AS members
    FROM (SELECT COUNT(*) AS n FROM {table} GROUP BY {column}) x
    GROUP BY n
), ranked AS (
    SELECT n, members, SUM(members) OVER (ORDER BY n DESC) - members AS before_members, {everyone} AS everyone
    FROM same_count
)
{rows}
UNION ALL SELECT '한 회원의 가장 많은 건수', '-', MAX(n) FROM ranked"""


def rank_correlation(name, source):
    """활성 회원마다 두 건수(a, b)의 순위 상관(스피어만). source: member_id, a, b를 회원별로 합칠 SELECT

    건수 조합이 같은 회원끼리 묶은 뒤 계산하므로 회원을 줄 세우지 않는다. 같은 건수는 평균 순위를 쓴다
    """
    return f"""\
WITH pair AS (
    SELECT a, b, COUNT(*) AS c
    FROM (SELECT SUM(a) AS a, SUM(b) AS b
          FROM (SELECT member_id, 1 AS active, 0 AS a, 0 AS b FROM member WHERE {ACTIVE}
                UNION ALL
                {source}) u
          GROUP BY member_id
          HAVING SUM(active) = 1) x
    GROUP BY a, b
), rank_a AS (
    SELECT a, SUM(SUM(c)) OVER (ORDER BY a) - SUM(c) / 2 AS r FROM pair GROUP BY a
), rank_b AS (
    SELECT b, SUM(SUM(c)) OVER (ORDER BY b) - SUM(c) / 2 AS r FROM pair GROUP BY b
), moment AS (
    SELECT SUM(c) AS n, SUM(c * (x.r + 0e0)) AS sx, SUM(c * (y.r + 0e0)) AS sy, SUM(c * (x.r + 0e0) * y.r) AS sxy,
           SUM(c * (x.r + 0e0) * x.r) AS sxx, SUM(c * (y.r + 0e0) * y.r) AS syy
    FROM pair JOIN rank_a x USING (a) JOIN rank_b y USING (b)
)
SELECT '{name}' AS `순위 상관`, '0보다 큼' AS `시나리오`,
       ROUND((sxy / n - sx / n * sy / n) / SQRT((sxx / n - sx / n * sx / n) * (syy / n - sy / n * sy / n)), 3) AS `실제`
FROM moment"""
