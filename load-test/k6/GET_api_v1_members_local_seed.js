import http from 'k6/http';
import { check, sleep } from 'k6';
import exec from 'k6/execution';
import { SharedArray } from 'k6/data';
import { Counter, Rate } from 'k6/metrics';
import { textSummary } from 'https://jslib.k6.io/k6-summary/0.0.2/index.js';

// =====================================================================
// GET /api/v1/members/local/{seed}  -  폐쇄형(closed model) 부하 테스트
//
// 핵심 지표 = goodput (초당 "정상 + 기준시간 이내" 완료 응답 수)
//   good     : HTTP 200 && body.code == "ok" && 응답시간 <= GOOD_MS
//   slow     : 정상 응답이지만 응답시간 > GOOD_MS (완료는 됐으나 기준 초과)
//   completed: HTTP 응답을 받은 모든 요청 (타임아웃/연결실패 제외)
//   goodput/s = good / 실제로 잰 시간 (끝까지 실행된 레벨은 MEASURE_S, 중단된 레벨은 중단될 때까지의 시간)
//
// 부하 방식: VU 레벨마다 constant-vus scenario를 순차 실행.
//   VU는 응답을 받아야 다음 요청을 보내므로, goodput은 서버가 낸 결과값이다.
//   레벨마다 [워밍업(측정 제외) → 측정 → 쿨다운]
//
// 사용자 선택: login.csv 전체 배열에서 랜덤 선택 (heavy/normal/light 비율 자동 반영)
// seed: 1페이지를 요청할 때마다 새 seed 생성 (화면 진입 시마다 seed 변경)
// 페이지: 정상 응답이고 hasNext가 true면 NEXT_PAGE_RATE 확률로 같은 회원·seed·필터의 다음 페이지를 요청한다
//   기본 0.3이면 요청 비율은 1페이지 70%, 2페이지 21%, 3페이지 6.3%, 4페이지 이상 2.7%
//   실패하면 다음 페이지로 가지 않으므로, 오류가 많은 레벨은 1페이지 비율이 더 높아진다
//
// 실행 예시
//   k6 run -e BASE_URL=http://localhost:8080 GET_api_v1_members_local_seed.js   (BASE_URL은 필수, 아래 예시에서는 생략)
//   k6 run -e LEVELS=10,50,100 -e MEASURE_S=60 GET_api_v1_members_local_seed.js
//   k6 run -e NO_FILTER_RATE=0.8 GET_api_v1_members_local_seed.js
//   k6 run -e NEXT_PAGE_RATE=0 GET_api_v1_members_local_seed.js        # 1페이지만
//   샘플 로그: k6 run --log-output=file=sample.log --log-format=json ...
//   샘플 로그 끄기: -e SAMPLE_PER_VU=0 -e SAMPLE_RATE=0
//
// 필터 분배 (화면 진입 기준. NO_FILTER_RATE 기본 0.7, NARROW_FILTER_RATE 기본 0.1):
//   70% → 필터 없음 (radiusKm=5, size=10 기본값만 적용)
//   20% → 넓은 필터: FILTER_PRESETS 5종의 비어있지 않은 모든 부분집합(31가지) 중 균등 랜덤 선택
//   10% → 좁은 필터: 운동 목표 1개 + 운동 스타일 1개 (42가지) 중 균등 랜덤 선택
//         통과하는 회원이 적어 300명을 채우려고 많은 회원을 확인하는 느린 경우를 재기 위함
// =====================================================================
const BASE_URL = __ENV.BASE_URL; // 서버 주소는 저장소에 적지 않는다. k6-script.ps1이 .env의 BASE_IP로 만들어 넘긴다
if (!BASE_URL) throw new Error('BASE_URL이 필요합니다. 예) k6 run -e BASE_URL=http://localhost:8080 <스크립트>');
const LOGIN_CSV = __ENV.LOGIN_CSV || '../out/login/login.csv'; // 이 스크립트 기준 상대경로
const RESULT_FILE = __ENV.RESULT_FILE || ''; // 비우면 result-members-local-{mode}-YYYYMMDD_HHmmss.log 자동 생성
const TIMEOUT = __ENV.TIMEOUT || '3s';

// ---- 시나리오 설정 ----
const PAGE_SIZE = parseInt(__ENV.SIZE || '10');
const RADIUS_KM = parseInt(__ENV.RADIUS_KM || '5');
const NEXT_PAGE_RATE = parseFloat(__ENV.NEXT_PAGE_RATE || '0.3'); // 다음 페이지로 넘어갈 확률 (0 = 1페이지만)
const THINK_MS = parseInt(__ENV.THINK_MS || '0'); // 요청 사이 대기 (0 = 응답 즉시 다음 요청)

// ---- 필터 ----
const FILTER_PRESETS = {
    // 20대+30대 OR: 데이터의 ~86% 커버
    age: ['age=TWENTIES_EARLY', 'age=TWENTIES_MID', 'age=TWENTIES_LATE',
          'age=THIRTIES_EARLY', 'age=THIRTIES_MID', 'age=THIRTIES_LATE'],
    // 상위 3개 목표 OR: 데이터의 ~70% 커버
    goal: ['workoutGoal=WEIGHT_LOSS', 'workoutGoal=STRENGTH_GAIN', 'workoutGoal=HEALTH_MAINTENANCE'],
    // 4개 스타일 OR (★ 실측 미확보, 넓게 커버)
    style: ['workoutStyle=CARDIO', 'workoutStyle=STRENGTH', 'workoutStyle=TENSION', 'workoutStyle=BALANCE'],
    // 경력 하위 87% 범위 (OVER_SEVEN_YEARS 13% 제외 — 전범위는 필터 없는것과 동일)
    experience: ['minWorkoutExperience=JUST_STARTED', 'maxWorkoutExperience=FOUR_TO_SIX_YEARS'],
    // 신체 남(174±6σ)·여(161±5σ) 각 ±2σ 수준
    body: ['minHeight=155', 'maxHeight=190', 'minWeight=45', 'maxWeight=100'],
};
const NO_FILTER_RATE = parseFloat(__ENV.NO_FILTER_RATE || '0.7'); // 필터 없는 비율 (기본 70%)
const NARROW_FILTER_RATE = parseFloat(__ENV.NARROW_FILTER_RATE || '0.1'); // 좁은 필터 비율 (기본 10%). 나머지는 넓은 필터

// FILTER_PRESETS 5종의 비어있지 않은 모든 부분집합(2^5 - 1 = 31가지) 미리 생성
const FILTER_KEYS = Object.keys(FILTER_PRESETS);
const FILTER_COMBOS = [];
for (let mask = 1; mask < (1 << FILTER_KEYS.length); mask++) {
    const qs = [];
    FILTER_KEYS.forEach((k, i) => { if (mask & (1 << i)) qs.push(...FILTER_PRESETS[k]); });
    FILTER_COMBOS.push(qs);
}

// 좁은 필터에 쓰는 값: API의 enum 전체
const NARROW_GOALS = ['WEIGHT_LOSS', 'STRENGTH_GAIN', 'ENDURANCE', 'BODY_CORRECTION', 'STRESS_RELIEF', 'PERFORMANCE_GOAL', 'HEALTH_MAINTENANCE'];
const NARROW_STYLES = ['CARDIO', 'STRENGTH', 'TENSION', 'BALANCE', 'PERFORMANCE', 'PARTNER'];

function pickRandom(list) {
    return list[Math.floor(Math.random() * list.length)];
}

// 반환: { type: none | wide | narrow, qs }
function pickFilter() {
    const r = Math.random();
    if (r < NO_FILTER_RATE) return { type: 'none', qs: [] };
    if (r < NO_FILTER_RATE + NARROW_FILTER_RATE) {
        return { type: 'narrow', qs: [`workoutGoal=${pickRandom(NARROW_GOALS)}`, `workoutStyle=${pickRandom(NARROW_STYLES)}`] };
    }
    return { type: 'wide', qs: pickRandom(FILTER_COMBOS) };
}

// ---- VU 레벨 ----
const LEVELS = (__ENV.LEVELS || '10,25,50,100,150,200').split(',').map((s) => parseInt(s.trim()));
const WARMUP_S = parseInt(__ENV.WARMUP_S || '30');     // 측정 제외 구간 (커넥션/캐시 워밍업)
const MEASURE_S = parseInt(__ENV.MEASURE_S || '120');  // 실제 측정 구간
const COOLDOWN_S = parseInt(__ENV.COOLDOWN_S || '30'); // 다음 레벨 시작 전 무부하 구간
const GRACEFUL_STOP_S = parseInt(__ENV.GRACEFUL_STOP_S || '10'); // 종료 시 진행 중인 요청 대기 (TIMEOUT 이상 권장)

// ---- 판정 기준 ----
const GOOD_MS = parseInt(__ENV.GOOD_MS || '1000'); // 이 시간 이내에 끝난 정상 응답만 goodput으로 집계
const STOP_ERR_RATE = parseFloat(__ENV.STOP_ERR_RATE || '0.1'); // 측정 구간 실패율이 이 값을 넘으면 전체 중단
const ABORT_DELAY_S = parseInt(__ENV.ABORT_DELAY_S || '20');    // 측정 시작 후 이 시간이 지나야 중단 조건 평가
const PLATEAU_GAIN = parseFloat(__ENV.PLATEAU_GAIN || '0.05');  // 이전 레벨 대비 goodput 증가율이 이 값 미만이면 정체로 표시

const TZ_OFFSET_H = parseFloat(__ENV.TZ_OFFSET_H || '9'); // 로그에 찍을 시각의 UTC 오프셋 (한국 = 9)

// 요청/응답 샘플 로그
const SAMPLE_PER_VU = parseInt(__ENV.SAMPLE_PER_VU || '2');       // VU마다 처음 N건은 무조건 기록
const SAMPLE_RATE = parseFloat(__ENV.SAMPLE_RATE || '0.0005');    // 이후 이 확률로 무작위 기록
const SAMPLE_BODY_MAX = parseInt(__ENV.SAMPLE_BODY_MAX || '800'); // 응답 본문 기록 최대 글자 수

// =====================================================================
// 시나리오: VU 레벨마다 독립 scenario (순차 실행)
// =====================================================================
const scenarios = {};
const thresholds = {};
const levelOffsets = {}; // 레벨별 시작 오프셋(초)
let startAt = 0;

const COUNTERS = ['good_responses', 'slow_responses', 'completed_responses'];
const PAGE_GROUPS = ['1', '2', '3', '4plus']; // 페이지별 집계 묶음 (page 태그 값)
const FILTER_TYPES = ['none', 'wide', 'narrow']; // 필터별 집계 묶음 (filter 태그 값)
const ERR_COUNTERS = ['err_timeout', 'err_conn_refused', 'err_conn_reset', 'err_eof', 'err_5xx', 'err_4xx', 'err_other'];

LEVELS.forEach((vus) => {
    const name = `vus_${vus}`;

    scenarios[name] = {
        executor: 'constant-vus',
        vus,
        duration: `${WARMUP_S + MEASURE_S}s`,
        startTime: `${startAt}s`,
        gracefulStop: `${GRACEFUL_STOP_S}s`,
    };
    levelOffsets[vus] = startAt;
    startAt += WARMUP_S + MEASURE_S + COOLDOWN_S;

    // threshold 선언 = 서브메트릭 생성 (handleSummary에서 레벨별로 꺼내 쓰기 위함)
    const m = `{scenario:${name},phase:measure}`;
    thresholds[`http_req_duration${m}`] = ['p(95)>=0'];
    thresholds[`http_reqs${m}`] = ['count>=0'];
    thresholds[`business_error_rate${m}`] = ['rate>=0'];
    thresholds[`http_req_failed${m}`] = [
        // 중단 조건: 실패율이 STOP_ERR_RATE를 넘으면 테스트 전체 중단
        { threshold: `rate<${STOP_ERR_RATE}`, abortOnFail: true, delayAbortEval: `${levelOffsets[vus] + WARMUP_S + ABORT_DELAY_S}s` },
    ];
    COUNTERS.concat(ERR_COUNTERS).forEach((n) => {
        thresholds[`${n}${m}`] = ['count>=0'];
    });
    PAGE_GROUPS.map((g) => `page:${g}`).concat(FILTER_TYPES.map((f) => `filter:${f}`)).forEach((tag) => {
        const pm = `{scenario:${name},phase:measure,${tag}}`;
        thresholds[`http_req_duration${pm}`] = ['p(95)>=0'];
        thresholds[`http_reqs${pm}`] = ['count>=0'];
        thresholds[`http_req_failed${pm}`] = ['rate>=0'];
        thresholds[`good_responses${pm}`] = ['count>=0'];
    });
});

export const options = {
    scenarios,
    thresholds,
    summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
};

// =====================================================================
// 데이터 로드 (login.csv: tier,email,member_id,accessToken — member_login.py 생성)
// =====================================================================
const users = new SharedArray('users', () => {
    const lines = open(LOGIN_CSV).split(/\r?\n/).filter((l) => l.trim() !== '');
    lines.shift(); // header
    return lines.map((line) => {
        const cols = line.split(',');
        return { tier: cols[0], memberId: parseInt(cols[2]), token: cols[3] };
    });
});

const goodResponses = new Counter('good_responses');
const slowResponses = new Counter('slow_responses');
const completedResponses = new Counter('completed_responses');
const businessErrors = new Rate('business_error_rate');
const errCounters = {
    timeout: new Counter('err_timeout'),
    refused: new Counter('err_conn_refused'),
    reset: new Counter('err_conn_reset'),
    eof: new Counter('err_eof'),
    s5xx: new Counter('err_5xx'),
    s4xx: new Counter('err_4xx'),
    other: new Counter('err_other'),
};

let sampledCount = 0; // VU별 샘플 기록 횟수

// =====================================================================
// 유틸
// =====================================================================
function classifyError(res) {
    const e = (res.error || '').toLowerCase();
    if (res.status >= 500) return 's5xx';
    if (res.status >= 400) return 's4xx';
    if (e.includes('deadline') || e.includes('timeout')) return 'timeout';
    if (e.includes('refused')) return 'refused';
    if (e.includes('reset')) return 'reset';
    if (e.includes('eof')) return 'eof';
    return 'other'; // status 200인데 code != ok 같은 비즈니스 에러도 여기로 들어감
}

function parseBody(res) {
    try {
        return res.json();
    } catch (e) {
        return null;
    }
}

// warmup | measure | drain(duration 종료 후 마무리 중인 요청, 집계 제외)
function currentPhase() {
    const elapsedMs = Date.now() - exec.scenario.startTime;
    if (elapsedMs < WARMUP_S * 1000) return 'warmup';
    if (elapsedMs < (WARMUP_S + MEASURE_S) * 1000) return 'measure';
    return 'drain';
}

function pageGroup(page) {
    return page >= 4 ? '4plus' : String(page);
}

function generateSeed() {
    // Long 범위 및 JS 정수 정밀도(2^53) 이내: epoch(ms) * 1000 + 난수
    return Date.now() * 1000 + Math.floor(Math.random() * 1000);
}

function shouldSample() {
    if (sampledCount < SAMPLE_PER_VU) {
        sampledCount++;
        return true;
    }
    return SAMPLE_RATE > 0 && Math.random() < SAMPLE_RATE;
}

// 요청/응답 한 건을 JSON 한 줄로 기록 (토큰은 기록하지 않음)
function logSample(info) {
    const { phase, url, seed, page, res, body, ok, good } = info;
    const data = body && body.data;
    console.log(
        JSON.stringify({
            level: 'SAMPLE',
            ts: new Date().toISOString(),
            scenario: exec.scenario.name,
            vu: exec.vu.idInTest,
            phase,
            ok,
            good,
            request: { method: 'GET', url, seed, page },
            response: {
                status: res.status,
                error: res.error || null,
                durationMs: res.timings ? Math.round(res.timings.duration) : null,
                bodyCode: body ? body.code : null,
                pagination: data ? data.pagination : null,
                contentLength: data && Array.isArray(data.content) ? data.content.length : null,
                bodyPreview: res.body ? String(res.body).substring(0, SAMPLE_BODY_MAX) : null,
            },
        }),
    );
}

// 요청 1건 수행 + 지표 집계. 반환: { ok, hasNext }
function callApi(user, seed, page, phase, filter) {
    const qs = [`page=${page}`, `size=${PAGE_SIZE}`, `radiusKm=${RADIUS_KM}`].concat(filter.qs).join('&');
    const url = `${BASE_URL}/api/v1/members/local/${seed}?${qs}`;
    const sc = exec.scenario.name;
    const tags = { scenario: sc, phase, page: pageGroup(page), filter: filter.type };

    const res = http.get(url, {
        headers: { Authorization: `Bearer ${user.token}` },
        tags: { name: 'GET /api/v1/members/local/{seed}', phase, page: tags.page, filter: tags.filter },
        timeout: TIMEOUT,
    });

    const body = parseBody(res);
    const ok = check(
        res,
        {
            'status is 200': (r) => r.status === 200,
            'code is ok': () => body !== null && body.code === 'ok',
            'content is array': () => body !== null && body.data && Array.isArray(body.data.content),
        },
        { phase },
    );
    businessErrors.add(!ok, tags);

    if (res.status > 0) completedResponses.add(1, tags);

    let good = false;
    if (ok) {
        if (res.timings.duration <= GOOD_MS) {
            goodResponses.add(1, tags);
            good = true;
        } else {
            slowResponses.add(1, tags);
        }
    } else {
        errCounters[classifyError(res)].add(1, tags);
    }

    if (shouldSample()) logSample({ phase, url, seed, page, res, body, ok, good });

    const hasNext = ok && body.data.pagination ? !!body.data.pagination.hasNext : false;
    return { ok, hasNext };
}

function think() {
    if (THINK_MS > 0) sleep(THINK_MS / 1000);
}

// =====================================================================
// 1 iteration: 화면 진입 1번. 전체 users에서 랜덤 선택, 새 seed로 1페이지부터 호출
//   - login.csv의 heavy/normal/light 비율이 화면 진입 횟수에 그대로 반영됨
//   - 정상 응답이고 hasNext가 true일 때만 NEXT_PAGE_RATE 확률로 다음 페이지 호출
// =====================================================================
export default function () {
    const user = users[Math.floor(Math.random() * users.length)];
    const seed = generateSeed();
    const filter = pickFilter();

    for (let page = 1; ; page++) {
        const phase = currentPhase();
        if (phase === 'drain') return;
        const { ok, hasNext } = callApi(user, seed, page, phase, filter);
        think();
        if (!ok || !hasNext || Math.random() >= NEXT_PAGE_RATE) return;
    }
}

// =====================================================================
// 테스트 종료 후 결과 저장
//   - stdout        : VU 레벨별 goodput 표 + k6 기본 요약
//   - result-*.log  : 위와 동일한 전체 결과 (RESULT_FILE로 이름 직접 지정 가능)
// =====================================================================

// "metric{a:b,c:d}" 형태의 키 중, 태그 집합이 정확히 일치하는 서브메트릭을 찾는다.
function findMetric(data, base, tags) {
    const want = Object.keys(tags);
    for (const key of Object.keys(data.metrics)) {
        const i = key.indexOf('{');
        if (i < 0 || key.slice(0, i) !== base) continue;
        const map = {};
        key.slice(i + 1, key.lastIndexOf('}')).split(',').forEach((p) => {
            const j = p.indexOf(':');
            if (j > 0) map[p.slice(0, j)] = p.slice(j + 1);
        });
        const got = Object.keys(map);
        if (got.length === want.length && want.every((k) => map[k] === tags[k])) {
            return data.metrics[key];
        }
    }
    return null;
}

// k6 버전에 따라 values 래핑 여부가 달라 둘 다 처리
function val(metric, key) {
    if (!metric) return null;
    const v = metric.values ? metric.values : metric;
    return v[key] !== undefined ? v[key] : null;
}

function fmt(v, digits = 2) {
    return v === null || v === undefined || Number.isNaN(Number(v)) ? 'N/A' : Number(v).toFixed(digits);
}

function fmtTime(ms) {
    return new Date(ms + TZ_OFFSET_H * 3600 * 1000).toISOString().replace('T', ' ').slice(0, 19);
}

function pct(v, digits = 2) {
    return v === null || v === undefined ? 'N/A' : fmt(v * 100, digits);
}

function thresholdLines(data, ranSet) {
    const lines = [];
    Object.keys(data.metrics).forEach((name) => {
        const th = data.metrics[name].thresholds;
        if (!th) return;
        const mm = name.match(/scenario:(vus_\d+)/);
        if (mm && ranSet && !ranSet.has(mm[1])) return; // 실행되지 않은 레벨은 제외
        Object.keys(th).forEach((expr) => {
            if (expr === 'count>=0' || expr === 'p(95)>=0' || expr === 'rate>=0') return; // 서브메트릭 생성용 더미
            lines.push(`  [${th[expr].ok ? 'PASS' : 'FAIL'}] ${name}: ${expr}`);
        });
    });
    return lines;
}

export function handleSummary(data) {
    const runMs = data.state && data.state.testRunDurationMs ? data.state.testRunDurationMs : 0;
    const endMs = Date.now();
    const startMs = endMs - runMs;

    const statusOf = (vus) => {
        const off = levelOffsets[vus] * 1000;
        const measureEnd = off + (WARMUP_S + MEASURE_S) * 1000;
        if (runMs <= off) return 'NOT RUN';
        if (runMs < measureEnd) return 'ABORTED (partial)';
        return 'COMPLETE';
    };
    // 실제로 측정한 시간(초). 워밍업 중에 중단되면 0
    const measuredS = (vus) => {
        const s = runMs / 1000 - levelOffsets[vus] - WARMUP_S;
        return Math.min(Math.max(s, 0), MEASURE_S);
    };
    // 실행된 레벨만 표에 출력 — 자동 중단된 뒤의 레벨은 제외
    const ranLevels = LEVELS.filter((vus) => statusOf(vus) !== 'NOT RUN');
    const ranSet = new Set(ranLevels.map((vus) => `vus_${vus}`));

    const timeline = ranLevels.map((vus) => {
        const off = levelOffsets[vus] * 1000;
        const warmEnd = off + WARMUP_S * 1000;
        const measureEnd = warmEnd + MEASURE_S * 1000;
        return [vus, fmtTime(startMs + off), fmtTime(startMs + warmEnd), fmtTime(startMs + measureEnd), statusOf(vus)].join(' | ');
    });

    const goodputOf = {}; // 레벨별 goodput/s (COMPLETE 레벨만)

    const rows = ranLevels.map((vus) => {
        const sc = `vus_${vus}`;
        const base = { scenario: sc, phase: 'measure' };
        const dur = findMetric(data, 'http_req_duration', base);
        const reqs = findMetric(data, 'http_reqs', base);
        const failed = findMetric(data, 'http_req_failed', base);
        const biz = findMetric(data, 'business_error_rate', base);
        const cnt = (n) => val(findMetric(data, n, base), 'count') || 0;

        const good = cnt('good_responses');
        const slow = cnt('slow_responses');
        const completed = cnt('completed_responses');
        const status = statusOf(vus);
        const measured = measuredS(vus);
        const perSec = (n) => (measured > 0 ? n / measured : null);
        const goodput = perSec(good);
        if (status === 'COMPLETE') goodputOf[vus] = goodput;

        return {
            vus,
            status: status === 'COMPLETE' ? 'OK' : 'ABORTED',
            goodput_per_s: fmt(goodput, 1),
            completed_per_s: fmt(perSec(completed), 1),
            good,
            slow_over_good_ms: slow,
            good_pct: completed > 0 ? fmt((good / completed) * 100, 2) : 'N/A',
            requests: val(reqs, 'count') || 0,
            avg_ms: fmt(val(dur, 'avg'), 1),
            p50_ms: fmt(val(dur, 'med'), 1),
            p95_ms: fmt(val(dur, 'p(95)'), 1),
            p99_ms: fmt(val(dur, 'p(99)'), 1),
            max_ms: fmt(val(dur, 'max'), 1),
            http_err_pct: pct(val(failed, 'rate')),
            biz_err_pct: pct(val(biz, 'rate')),
            err_timeout: cnt('err_timeout'),
            err_refused: cnt('err_conn_refused'),
            err_reset: cnt('err_conn_reset'),
            err_eof: cnt('err_eof'),
            err_5xx: cnt('err_5xx'),
            err_4xx: cnt('err_4xx'),
            err_other: cnt('err_other'),
            measured_s: fmt(measured, 1),
        };
    });

    // 페이지별, 필터별 결과 (요청이 없는 묶음은 제외)
    const groupLines = (tagName, groups) => {
        const out = [];
        ranLevels.forEach((vus) => {
            const base = { scenario: `vus_${vus}`, phase: 'measure' };
            const total = val(findMetric(data, 'http_reqs', base), 'count') || 0;
            groups.forEach((g) => {
                const tags = Object.assign({ [tagName]: g }, base);
                const count = val(findMetric(data, 'http_reqs', tags), 'count') || 0;
                if (count === 0) return;
                const dur = findMetric(data, 'http_req_duration', tags);
                out.push([
                    vus,
                    g === '4plus' ? '4+' : g,
                    count,
                    pct(count / total, 1),
                    val(findMetric(data, 'good_responses', tags), 'count') || 0,
                    fmt(val(dur, 'avg'), 1),
                    fmt(val(dur, 'med'), 1),
                    fmt(val(dur, 'p(95)'), 1),
                    pct(val(findMetric(data, 'http_req_failed', tags), 'rate')),
                ].join(' | '));
            });
        });
        return out;
    };

    // peak goodput / 정체 구간
    const doneLevels = ranLevels.filter((vus) => goodputOf[vus] !== undefined);
    let peakVus = null;
    doneLevels.forEach((vus) => {
        if (peakVus === null || goodputOf[vus] > goodputOf[peakVus]) peakVus = vus;
    });
    let plateauAt = null;
    for (let i = 1; i < doneLevels.length; i++) {
        const prev = goodputOf[doneLevels[i - 1]];
        const cur = goodputOf[doneLevels[i]];
        if (prev > 0 && (cur - prev) / prev < PLATEAU_GAIN) {
            plateauAt = doneLevels[i];
            break;
        }
    }
    const lastLevel = ranLevels.length ? ranLevels[ranLevels.length - 1] : null;
    const abortedAt = lastLevel !== null && statusOf(lastLevel) === 'ABORTED (partial)' ? lastLevel : null;

    const header = [
        'vus', 'status', 'goodput/s', 'completed/s', 'good', `slow(>${GOOD_MS}ms)`, 'good%', 'requests',
        'avg(ms)', 'p50(ms)', 'p95(ms)', 'p99(ms)', 'max(ms)', 'http_err%', 'biz_err%',
        'err_timeout', 'err_refused', 'err_reset', 'err_eof', 'err_5xx', 'err_4xx', 'err_other', 'measured(s)',
    ].join(' | ');

    const lines = rows.map((r) => Object.values(r).join(' | '));
    const table = [
        '=========== RESULT BY VUS (measure phase only, closed model) ===========',
        `base_url=${BASE_URL}  no_filter_rate=${NO_FILTER_RATE}  narrow_filter_rate=${NARROW_FILTER_RATE}  wide_filter_combos=${FILTER_COMBOS.length}  size=${PAGE_SIZE}  radiusKm=${RADIUS_KM}  next_page_rate=${NEXT_PAGE_RATE}`,
        `users=${users.length}  think=${THINK_MS}ms  timeout=${TIMEOUT}`,
        `warmup=${WARMUP_S}s  measure=${MEASURE_S}s  cooldown=${COOLDOWN_S}s`,
        `goodput = (HTTP 200 && code=ok && duration<=${GOOD_MS}ms) responses / measured(s)`,
        header,
        ...lines,
        '',
        'by page (measure phase only)',
        'vus | page | requests | share% | good | avg(ms) | p50(ms) | p95(ms) | http_err%',
        ...groupLines('page', PAGE_GROUPS),
        '',
        'by filter (measure phase only)',
        'vus | filter | requests | share% | good | avg(ms) | p50(ms) | p95(ms) | http_err%',
        ...groupLines('filter', FILTER_TYPES),
        '',
        `levels planned=${LEVELS.length} (${LEVELS.join(',')})  executed=${ranLevels.length}`,
        `peak_goodput : ${peakVus === null ? 'N/A' : fmt(goodputOf[peakVus], 1) + '/s at ' + peakVus + ' VUs'}`,
        `plateau_from : ${plateauAt === null ? 'not detected' : plateauAt + ' VUs (goodput gain < ' + PLATEAU_GAIN * 100 + '% vs previous level)'}`,
        `stopped_at   : ${abortedAt === null ? 'ran to the end (no abort)' : abortedAt + ' VUs (http_req_failed rate >= ' + STOP_ERR_RATE + ' 또는 수동 중단)'}`,
        '',
        `timeline (UTC${TZ_OFFSET_H >= 0 ? '+' : ''}${TZ_OFFSET_H}, 오차 ±2s)`,
        `test_start : ${fmtTime(startMs)}`,
        `test_end   : ${fmtTime(endMs)}  (run ${fmt(runMs / 1000, 1)}s)`,
        'vus | level_start | measure_start | measure_end | status',
        ...timeline,
        '',
        'thresholds:',
        ...thresholdLines(data, ranSet),
        '========================================================================',
        '',
    ].join('\n');

    const report = `finished_at: ${new Date().toISOString()}\n` + table + '\n' + textSummary(data, { indent: ' ', enableColors: false });

    // 파일명: result-members-local-YYYYMMDD_HHmmss.log (TZ_OFFSET_H 기준 시각)
    const stamp = fmtTime(endMs).replace(/[-:]/g, '').replace(' ', '_');
    const resultFile = RESULT_FILE || `result-members-local-${stamp}.log`;

    return {
        stdout: '\n' + report + `\n[saved] ${resultFile}\n`,
        [resultFile]: report,
    };
}
