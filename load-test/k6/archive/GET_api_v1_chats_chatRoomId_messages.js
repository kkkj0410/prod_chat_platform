import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';
import { SharedArray } from 'k6/data';
import { Counter, Rate } from 'k6/metrics';
import { textSummary } from 'https://jslib.k6.io/k6-summary/0.0.2/index.js';

// =====================================================================
// 설정 (환경변수로 덮어쓰기 가능)
//   k6 run script.js
//   k6 run -e LEVELS=50,100,200 -e MEASURE_S=180 script.js
//   k6 run -e BASE_URL=http://localhost:8080 script.js
//   결과 파일: 기본 result-YYYYMMDD_HHmmss.log (자동), 이름 직접 지정: k6 run -e RESULT_FILE=my.log script.js
//   요청/응답 샘플 로그: k6 run --log-output=file=sample.log --log-format=raw script.js
//   샘플 로그 끄기:      k6 run -e SAMPLE_PER_VU=0 -e SAMPLE_RATE=0 script.js
// =====================================================================
const BASE_URL = __ENV.BASE_URL; // 서버 주소는 저장소에 적지 않는다. k6-script.ps1이 .env의 BASE_IP로 만들어 넘긴다
if (!BASE_URL) throw new Error('BASE_URL이 필요합니다. 예) k6 run -e BASE_URL=http://localhost:8080 <스크립트>');
const LOGIN_CSV = __ENV.LOGIN_CSV || '../out/login/login.csv'; // script.js 기준 상대경로
const PAGE_SIZE = parseInt(__ENV.SIZE || '10');
const RESULT_FILE = __ENV.RESULT_FILE || ''; // 비우면 result-YYYYMMDD_HHmmss.log 로 자동 생성 (시각 = 테스트 종료 시각)
const TIMEOUT = __ENV.TIMEOUT || '10s';

const RECENT_RATIO = 0.9;    // 최근 방 90% / 나머지 10%
const SCROLL_RATIO = 0.3;    // 이전 스크롤 30% / 최신 조회 70%
const SCROLL_CACHE_MAX = 50; // VU당 보관할 스크롤 커서 수

// ---- RPS 레벨 설정 ----
const START_RPS = parseInt(__ENV.START_RPS || '275');   // 시작 RPS
const STEP_RPS = parseInt(__ENV.STEP_RPS || '25');     // 레벨당 증가폭
const MAX_RPS = parseInt(__ENV.MAX_RPS || '500');     // 상한 (이 전에 서버가 죽으면 거기서 중단)

// START_RPS 이전까지 워밍업
const RAMPUP_S = parseInt(__ENV.RAMPUP_S || '300');                // 램프업 시간 (0이면 비활성)
const RAMPUP_FROM_RPS = parseInt(__ENV.RAMPUP_FROM_RPS || '10');  // 램프업 시작 RPS
const RAMPUP_HOLD_S = parseInt(__ENV.RAMPUP_HOLD_S || '0');       // START_RPS 도달 후 유지 시간 (선택)

// LEVELS를 직접 주면(예: -e LEVELS=25,50,100) 그 값을 우선 사용, 아니면 START~MAX를 STEP씩 자동 생성
const LEVELS = __ENV.LEVELS
    ? __ENV.LEVELS.split(',').map((s) => parseInt(s.trim()))
    : (() => {
        const arr = [];
        for (let r = START_RPS; r <= MAX_RPS; r += STEP_RPS) arr.push(r);
        return arr;
    })();

// 자동 중단 조건: 측정 구간의 HTTP 실패율(타임아웃/연결실패/4xx/5xx 포함)이 이 값을 넘으면 테스트 전체 중단
const STOP_ERR_RATE = parseFloat(__ENV.STOP_ERR_RATE || '0.1');
const ABORT_DELAY_S = parseInt(__ENV.ABORT_DELAY_S || '20'); // 측정 시작 후 이 시간이 지나야 중단 조건 평가 (초반 노이즈 방지)
const MAX_VUS = parseInt(__ENV.MAX_VUS || '2000');           // k6 머신 보호용 VU 상한
const WARMUP_S = parseInt(__ENV.WARMUP_S || '30');     // 측정 제외 구간 (커서 캐시/커넥션/서버 워밍업)
const MEASURE_S = parseInt(__ENV.MEASURE_S || '120');  // 실제 측정 구간
const COOLDOWN_S = parseInt(__ENV.COOLDOWN_S || '30'); // 다음 레벨 시작 전 무부하 구간 (gracefulStop 이상 권장)

const TZ_OFFSET_H = parseFloat(__ENV.TZ_OFFSET_H || '9'); // 로그에 찍을 시각의 UTC 오프셋 (한국 = 9)

// 요청/응답 샘플 로그 (--log-output 으로 파일 저장, 아래 실행 예시 참고)
const SAMPLE_PER_VU = parseInt(__ENV.SAMPLE_PER_VU || '2');        // VU마다 처음 N건은 무조건 기록
const SAMPLE_RATE = parseFloat(__ENV.SAMPLE_RATE || '0.0005');     // 이후 이 확률로 무작위 기록 (0.0005 = 0.05%)
const SAMPLE_BODY_MAX = parseInt(__ENV.SAMPLE_BODY_MAX || '800');  // 응답 본문 기록 최대 글자 수

// SLO
const P95_MS = parseInt(__ENV.P95_MS || '500');
const P99_MS = parseInt(__ENV.P99_MS || '1000');

// =====================================================================
// 부하 시나리오: RPS 레벨마다 독립 scenario (순차 실행)
//   - 한 scenario 안에서 [워밍업 → 측정]을 이어서 수행 (같은 VU 재사용 → 커서 캐시 유지)
//   - 요청마다 phase 태그(warmup|measure)를 붙여 측정 구간만 집계
//   - 레벨 사이에 쿨다운(무부하)을 두어 이전 레벨의 영향 차단
// =====================================================================
const scenarios = {};
const thresholds = {};
let startAt = 0; // 누적 시작 시각(초)
const levelOffsets = {}; // 레벨별 시작 오프셋(초) - 요약의 타임라인 계산용

const RAMP_TOTAL_S = RAMPUP_S + RAMPUP_HOLD_S;
if (RAMP_TOTAL_S > 0 && LEVELS[0] > RAMPUP_FROM_RPS) {
    const target = LEVELS[0]; // 첫 레벨 = START_RPS
    const stages = [{ target, duration: `${RAMPUP_S}s` }];
    if (RAMPUP_HOLD_S > 0) stages.push({ target, duration: `${RAMPUP_HOLD_S}s` });

    scenarios['rampup'] = {
        executor: 'ramping-arrival-rate',
        startRate: RAMPUP_FROM_RPS,
        timeUnit: '1s',
        stages,
        startTime: '0s',
        preAllocatedVUs: Math.min(MAX_VUS, Math.max(50, Math.ceil(target * 0.5))),
        maxVUs: Math.min(MAX_VUS, Math.max(200, target * 4)),
        gracefulStop: '15s',
    };
    startAt += RAMP_TOTAL_S; // 이후 레벨들의 시작 시각을 램프업 길이만큼 뒤로 밀기
}


const errCounters = {
    timeout: new Counter('err_timeout'),
    refused: new Counter('err_conn_refused'),
    reset: new Counter('err_conn_reset'),
    eof: new Counter('err_eof'),
    s5xx: new Counter('err_5xx'),
    s4xx: new Counter('err_4xx'),
    other: new Counter('err_other'),
};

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


LEVELS.forEach((rps) => {
    const name = `rps_${rps}`;


    scenarios[name] = {
        executor: 'constant-arrival-rate',
        rate: rps,
        timeUnit: '1s',
        duration: `${WARMUP_S + MEASURE_S}s`,
        startTime: `${startAt}s`,
        preAllocatedVUs: Math.min(MAX_VUS, Math.max(50, Math.ceil(rps * 0.5))),
        maxVUs: Math.min(MAX_VUS, Math.max(200, rps * 4)),
        gracefulStop: '15s',
    };
    levelOffsets[rps] = startAt;
    startAt += WARMUP_S + MEASURE_S + COOLDOWN_S;

    // threshold 선언 = 서브메트릭 생성 (handleSummary에서 레벨별로 꺼내 쓰기 위함)
    const m = `{scenario:${name},phase:measure}`;
    thresholds[`http_req_duration${m}`] = [`p(95)<${P95_MS}`, `p(99)<${P99_MS}`];
    thresholds[`http_req_failed${m}`] = [
        'rate<0.01', // SLO 판정용 (실패해도 계속 진행)
        // 중단 조건: 실패율이 STOP_ERR_RATE를 넘으면 테스트 전체 중단
        { threshold: `rate<${STOP_ERR_RATE}`, abortOnFail: true, delayAbortEval: `${levelOffsets[rps] + WARMUP_S + ABORT_DELAY_S}s` },
    ];
    thresholds[`business_error_rate${m}`] = ['rate<0.01'];
    thresholds[`http_reqs${m}`] = ['count>=0']; // 항상 통과 (서브메트릭 생성용)
    thresholds[`http_req_duration{scenario:${name},phase:measure,req_type:latest}`] = ['p(95)>=0'];
    thresholds[`http_req_duration{scenario:${name},phase:measure,req_type:scroll}`] = ['p(95)>=0'];

    ['err_timeout', 'err_conn_refused', 'err_conn_reset', 'err_eof', 'err_5xx', 'err_4xx', 'err_other'].forEach((n) => {
        thresholds[`${n}{scenario:${name},phase:measure}`] = ['count>=0'];
    });


    // 목표 RPS 미달 감지 (워밍업 포함, scenario 단위)
    thresholds[`dropped_iterations{scenario:${name}}`] = ['count<100'];
});

export const options = {
    scenarios,
    thresholds,
    summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
};

// =====================================================================
// 데이터 로드 (login.csv: tier,email,member_id,accessToken,recent_rooms,other_rooms)
// =====================================================================
const users = new SharedArray('users', () => {
    const lines = open(LOGIN_CSV).split(/\r?\n/).filter((l) => l.trim() !== '');
    lines.shift(); // header
    return lines.map((line) => {
        const [tier, email, memberId, token, recent, other] = line.split(',');
        return {
            tier,
            memberId,
            token,
            recent: recent ? recent.split('|').filter(Boolean) : [],
            other: other ? other.split('|').filter(Boolean) : [],
        };
    });
});

const businessErrors = new Rate('business_error_rate');
const scrollFallbacks = new Counter('scroll_fallback_to_latest');

// VU별 스크롤 커서 캐시: { token, roomId, cursor }
// (scenario마다 VU가 따로 생성되므로 레벨 간에 공유되지 않음)
const scrollCache = [];
let sampledCount = 0; // VU별 샘플 기록 횟수


// =====================================================================
// 유틸
// =====================================================================
function pick(arr) {
    return arr[Math.floor(Math.random() * arr.length)];
}

function pickRoom(user) {
    const useRecent = Math.random() < RECENT_RATIO || user.other.length === 0;
    return useRecent ? pick(user.recent) : pick(user.other);
}

// 현재 iteration이 측정 구간인지 판단 (scenario 시작 시각 기준 경과 시간)
function currentPhase() {

    if (exec.scenario.name === 'rampup') return 'rampup';

    const elapsedMs = Date.now() - exec.scenario.startTime;
    return elapsedMs >= WARMUP_S * 1000 ? 'measure' : 'warmup';
}

function request(token, roomId, params, reqType, phase) {
    const qs = Object.keys(params)
        .map((k) => `${k}=${encodeURIComponent(params[k])}`)
        .join('&');
    const url = `${BASE_URL}/api/v1/chats/${roomId}/messages?${qs}`;

    const res = http.get(url, {
        headers: { Authorization: `Bearer ${token}` },
        tags: {
            name: 'GET /api/v1/chats/{chatRoomId}/messages',
            req_type: reqType,
            phase,
        },
        timeout: TIMEOUT,
    });

    return { res, reqInfo: { method: 'GET', url, roomId, params } };
}

function parseBody(res) {
    try {
        return res.json();
    } catch (e) {
        return null;
    }
}

// 샘플링 여부: VU마다 처음 N건은 무조건, 이후는 확률적으로
function shouldSample() {
    if (sampledCount < SAMPLE_PER_VU) {
        sampledCount++;
        return true;
    }
    return SAMPLE_RATE > 0 && Math.random() < SAMPLE_RATE;
}

// 요청/응답 한 건을 JSON 한 줄로 기록 (토큰은 기록하지 않음)
function logSample(info) {
    const { phase, reqType, reqInfo, res, body, ok, hasNext, cursor, cacheAction } = info;
    const data = body && body.data;
    console.log(
        JSON.stringify({
            level: 'SAMPLE',
            ts: new Date().toISOString(),
            scenario: exec.scenario.name,
            vu: exec.vu.idInTest,
            phase,
            reqType,
            ok,
            request: reqInfo, // method, url, roomId, params
            response: {
                status: res.status,
                error: res.error || null,
                durationMs: res.timings ? Math.round(res.timings.duration) : null,
                bodyCode: body ? body.code : null,
                bodyKeys: body ? Object.keys(body) : null,                         // 최상위 필드명
                dataKeys: data && typeof data === 'object' ? Object.keys(data) : null, // data 안의 필드명
                pagination: data ? data.pagination : null,                          // 페이징 정보 원본
                contentLength: data && Array.isArray(data.content) ? data.content.length : null,
                bodyPreview: res.body ? String(res.body).substring(0, SAMPLE_BODY_MAX) : null,
            },
            parsed: { hasNext, cursor }, // 스크립트가 읽어낸 값
            scrollCacheSize: scrollCache.length,
            cacheAction, // 이 응답으로 커서 캐시가 어떻게 바뀌었는지
        }),
    );
}

// =====================================================================
// 시나리오: 1 iteration = 1 request (→ iteration rate == RPS)
// =====================================================================
export default function () {
    const phase = currentPhase();
    const tags = { phase };

    // 난수를 한 번만 뽑아 분기와 fallback 카운트가 일치하도록 함
    const wantScroll = Math.random() < SCROLL_RATIO;
    const doScroll = wantScroll && scrollCache.length > 0;

    if (wantScroll && !doScroll) {
        scrollFallbacks.add(1, tags); // 커서가 없어 최신 조회로 대체됨
    }

    let res;
    let reqInfo;
    let reqType;
    let entry = null;
    let entryIdx = -1;
    let user = null;
    let roomId = null;

    if (doScroll) {
        // ② 이전 스크롤: 이전 응답에서 얻은 커서로 과거 방향 조회
        reqType = 'scroll';
        entryIdx = Math.floor(Math.random() * scrollCache.length);
        entry = scrollCache[entryIdx];
        roomId = entry.roomId;
        ({ res, reqInfo } = request(
            entry.token,
            entry.roomId,
            { size: PAGE_SIZE, direction: 'DESC', lastMessageAt: entry.cursor },
            reqType,
            phase,
        ));
    } else {
        // ① 최신 조회
        reqType = 'latest';
        user = pick(users);
        roomId = pickRoom(user);
        ({ res, reqInfo } = request(user.token, roomId, { size: PAGE_SIZE, direction: 'DESC' }, reqType, phase));
    }

    const body = parseBody(res);
    const ok = check(
        res,
        {
            'status is 200': (r) => r.status === 200,
            'code is ok': () => body !== null && body.code === 'ok',
        },
        tags,
    );
    businessErrors.add(!ok, tags);

    if (!ok) {
        errCounters[classifyError(res)].add(1, { scenario: exec.scenario.name, phase });
    }

    const sample = shouldSample();
    let cacheAction = 'none';

    if (!ok || !body || !body.data) {
        // 4xx면 해당 커서는 더 쓸 수 없으므로 제거
        if (entry && res.status >= 400 && res.status < 500) {
            scrollCache.splice(entryIdx, 1);
            cacheAction = 'cursor_removed(4xx)';
        }
        if (sample) logSample({ phase, reqType, reqInfo, res, body, ok, hasNext: null, cursor: null, cacheAction });
        return;
    }

    const hasNext = body.data.pagination ? body.data.pagination.hasNext : false;
    const cursor = body.data.pagination ? body.data.pagination.lastCursorAt : null;

    if (entry) {
        // 스크롤 이어가기: 다음 페이지가 있으면 커서 갱신, 아니면 제거
        if (hasNext && cursor) {
            entry.cursor = cursor;
            cacheAction = 'cursor_updated';
        } else {
            scrollCache.splice(entryIdx, 1);
            cacheAction = 'cursor_removed(no_next)';
        }
    } else if (hasNext && cursor) {
        // 최신 조회 결과를 스크롤 후보로 저장
        if (scrollCache.length >= SCROLL_CACHE_MAX) scrollCache.shift();
        scrollCache.push({ token: user.token, roomId, cursor });
        cacheAction = 'cursor_pushed';
    } else {
        cacheAction = 'not_pushed(hasNext_false_or_no_cursor)';
    }

    if (sample) logSample({ phase, reqType, reqInfo, res, body, ok, hasNext, cursor, cacheAction });
}

// =====================================================================
// 테스트 종료 후 결과 저장
//   - stdout        : RPS별 표 + k6 기본 요약 (콘솔)
//   - result-시간.log : 위와 동일한 전체 결과 (RESULT_FILE로 이름 직접 지정 가능)
// =====================================================================

// "metric{a:b,c:d}" 형태의 키 중, 태그 집합이 정확히 일치하는 서브메트릭을 찾는다.
// (태그 순서가 달라도 매칭되도록 파싱해서 비교)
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

function pct(v, digits = 3) {
    return v === null || v === undefined ? 'N/A' : fmt(v * 100, digits);
}

function thresholdLines(data, ranSet) {
    const lines = [];
    Object.keys(data.metrics).forEach((name) => {
        const th = data.metrics[name].thresholds;
        if (!th) return;
        const mm = name.match(/scenario:(rps_\d+)/);
        if (mm && ranSet && !ranSet.has(mm[1])) return; // 실행되지 않은 레벨은 제외
        Object.keys(th).forEach((expr) => {
            // 서브메트릭 생성용 더미 threshold는 출력에서 제외
            if (expr === 'count>=0' || expr === 'p(95)>=0') return;
            lines.push(`  [${th[expr].ok ? 'PASS' : 'FAIL'}] ${name}: ${expr}`);
        });
    });
    return lines;
}

export function handleSummary(data) {
    // 테스트 시작 시각 = 요약 시점 - 실행 시간 (실측 대비 1~2초 오차 가능)
    const runMs = data.state && data.state.testRunDurationMs ? data.state.testRunDurationMs : 0;
    const endMs = Date.now();
    const startMs = endMs - runMs;

    const statusOf = (rps) => {
        const off = levelOffsets[rps] * 1000;
        const measureEnd = off + (WARMUP_S + MEASURE_S) * 1000;
        if (runMs <= off) return 'NOT RUN';
        if (runMs < measureEnd) return 'ABORTED (partial)';
        return 'COMPLETE';
    };
    // 실행된 레벨(시작은 한 레벨)만 표에 출력 — 자동 중단된 뒤의 레벨은 제외
    const ranLevels = LEVELS.filter((rps) => statusOf(rps) !== 'NOT RUN');
    const ranSet = new Set(ranLevels.map((rps) => `rps_${rps}`));
    const okMap = {}; // 레벨별 SLO 충족 여부

    const timeline = ranLevels.map((rps) => {
        const off = levelOffsets[rps] * 1000;
        const warmEnd = off + WARMUP_S * 1000;
        const measureEnd = warmEnd + MEASURE_S * 1000;
        return [rps, fmtTime(startMs + off), fmtTime(startMs + warmEnd), fmtTime(startMs + measureEnd), statusOf(rps)].join(' | ');
    });

    const rows = ranLevels.map((rps) => {
        const sc = `rps_${rps}`;
        const base = { scenario: sc, phase: 'measure' };
        const dur = findMetric(data, 'http_req_duration', base);
        const durLatest = findMetric(data, 'http_req_duration', { ...base, req_type: 'latest' });
        const durScroll = findMetric(data, 'http_req_duration', { ...base, req_type: 'scroll' });
        const reqs = findMetric(data, 'http_reqs', base);
        const failed = findMetric(data, 'http_req_failed', base);
        const biz = findMetric(data, 'business_error_rate', base);
        const dropped = findMetric(data, 'dropped_iterations', { scenario: sc });

        const ec = (n) => val(findMetric(data, n, base), 'count') || 0;

        const cnt = val(reqs, 'count') || 0;
        okMap[rps] =
            statusOf(rps) === 'COMPLETE' &&
            val(dur, 'p(95)') !== null && val(dur, 'p(95)') < P95_MS &&
            val(dur, 'p(99)') !== null && val(dur, 'p(99)') < P99_MS &&
            (val(failed, 'rate') || 0) < 0.01 &&
            (val(biz, 'rate') || 0) < 0.01;
        return {
            target_rps: rps,
            actual_rps: fmt(cnt / MEASURE_S, 1), // 측정 구간 요청 수 / 측정 시간
            requests: cnt,
            avg_ms: fmt(val(dur, 'avg'), 1),
            p95_ms: fmt(val(dur, 'p(95)'), 1),
            p99_ms: fmt(val(dur, 'p(99)'), 1),
            max_ms: fmt(val(dur, 'max'), 1),
            latest_p95_ms: fmt(val(durLatest, 'p(95)'), 1),
            latest_p99_ms: fmt(val(durLatest, 'p(99)'), 1),
            scroll_p95_ms: fmt(val(durScroll, 'p(95)'), 1),
            scroll_p99_ms: fmt(val(durScroll, 'p(99)'), 1),
            http_err_pct: pct(val(failed, 'rate')),
            biz_err_pct: pct(val(biz, 'rate')),

            err_timeout: ec('err_timeout'),
            err_refused: ec('err_conn_refused'),
            err_reset: ec('err_conn_reset'),
            err_eof: ec('err_eof'),
            err_5xx: ec('err_5xx'),
            err_4xx: ec('err_4xx'),
            err_other: ec('err_other'),

            dropped: val(dropped, 'count') || 0,
        };
    });

    const okLevels = ranLevels.filter((rps) => okMap[rps]);
    const lastOk = okLevels.length ? Math.max(...okLevels) : null;
    const lastLevel = ranLevels.length ? ranLevels[ranLevels.length - 1] : null;
    const abortedAt = lastLevel !== null && statusOf(lastLevel) === 'ABORTED (partial)' ? lastLevel : null;

    const header = [
        'target_rps', 'actual_rps', 'requests', 'avg(ms)', 'p95(ms)', 'p99(ms)', 'max(ms)',
        'latest_p95', 'latest_p99', 'scroll_p95', 'scroll_p99', 'http_err%', 'biz_err%',
        'err_timeout', 'err_refused', 'err_reset', 'err_eof', 'err_5xx', 'err_4xx', 'err_other',
        'dropped',
    ].join(' | ');

    const lines = rows.map((r) => Object.values(r).join(' | '));
    const table = [
        '=========== RESULT BY RPS (measure phase only) ===========',
        `base_url=${BASE_URL}  warmup=${WARMUP_S}s  measure=${MEASURE_S}s  cooldown=${COOLDOWN_S}s`,
        header,
        ...lines,
        '',
        `levels planned=${LEVELS.length} (${LEVELS[0]}~${LEVELS[LEVELS.length - 1]}, step ${STEP_RPS})  executed=${ranLevels.length}`,
        `last_level_meeting_SLO : ${lastOk === null ? 'N/A' : lastOk + ' RPS'}  (p95<${P95_MS}ms, p99<${P99_MS}ms, err<1%)`,
        `stopped_at             : ${abortedAt === null ? 'ran to the end (no abort)' : abortedAt + ' RPS (http_req_failed rate >= ' + STOP_ERR_RATE + ' 또는 수동 중단)'}`,
        '',
        `timeline (UTC${TZ_OFFSET_H >= 0 ? '+' : ''}${TZ_OFFSET_H}, 오차 ±2s)`,
        `test_start : ${fmtTime(startMs)}`,
        `test_end   : ${fmtTime(endMs)}  (run ${fmt(runMs / 1000, 1)}s)`,
        'target_rps | level_start | measure_start | measure_end | status',
        ...timeline,
        '',
        'thresholds:',
        ...thresholdLines(data, ranSet),
        '===========================================================',
        '',
    ].join('\n');

    const report = `finished_at: ${new Date().toISOString()}\n` + table + '\n' + textSummary(data, { indent: ' ', enableColors: false });

    // 파일명: result-YYYYMMDD_HHmmss.log (TZ_OFFSET_H 기준 시각)
    const stamp = fmtTime(endMs).replace(/[-:]/g, '').replace(' ', '_');
    const resultFile = RESULT_FILE || `result-${stamp}.log`;

    return {
        stdout: '\n' + report + `\n[saved] ${resultFile}\n`,
        [resultFile]: report,
    };
}