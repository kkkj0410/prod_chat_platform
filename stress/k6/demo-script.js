import http from 'k6/http';
import { check } from 'k6';
import { SharedArray } from 'k6/data';
import { Counter, Rate } from 'k6/metrics';

// =====================================================================
// 설정 (환경변수로 덮어쓰기 가능)
//   k6 run -e BASE_URL=http://localhost:8080 demo-demo-script2.js
// =====================================================================
const BASE_URL = __ENV.BASE_URL || 'http://133.186.152.116';
const LOGIN_CSV = __ENV.LOGIN_CSV || '../login/login.csv'; // demo-demo-script2.js 기준 상대경로
const PAGE_SIZE = parseInt(__ENV.SIZE || '10');

const RECENT_RATIO = 0.9;       // 최근 방(TOP_K) 90% / 나머지 10%
const SCROLL_RATIO = 0.3;       // 이전 스크롤 30% / 최신 조회 70%
const SCROLL_CACHE_MAX = 50;    // VU당 보관할 스크롤 커서 수

// =====================================================================
// 부하 시나리오: 10 → 1000 RPS 점진 증가
// =====================================================================
export const options = {
    scenarios: {
        chat_messages: {
            executor: 'ramping-arrival-rate',
            startRate: 10,
            timeUnit: '1s',
            preAllocatedVUs: 300,
            maxVUs: 2000,
            stages: [
                { target: 10, duration: '1m' },    // 워밍업
                { target: 100, duration: '2m' },
                { target: 100, duration: '1m' },
                { target: 250, duration: '2m' },
                { target: 250, duration: '1m' },
                { target: 500, duration: '2m' },
                { target: 500, duration: '1m' },
                { target: 750, duration: '2m' },
                { target: 750, duration: '1m' },
                { target: 1000, duration: '2m' },
                { target: 1000, duration: '3m' },  // 최대 부하 유지
                { target: 0, duration: '1m' },     // 쿨다운
            ],
        },
    },
    thresholds: {
        http_req_failed: ['rate<0.01'],
        http_req_duration: ['p(95)<500', 'p(99)<1000'],
        'http_req_duration{req_type:latest}': ['p(95)<500'],
        'http_req_duration{req_type:scroll}': ['p(95)<500'],
        business_error_rate: ['rate<0.01'],
        dropped_iterations: ['count<100'], // VU 부족/서버 지연으로 목표 RPS 미달 감지
    },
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
const scrollCache = [];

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

// 응답에서 가장 오래된 메시지의 sentAt 추출 (direction=DESC 이므로 마지막 요소)
function extractOldestSentAt(content) {
    if (!content || content.length === 0) return null;
    const last = content[content.length - 1];
    return last.sentAt || (last.lastChatMessage && last.lastChatMessage.sentAt) || null;
}

function request(token, roomId, params, reqType) {
    const qs = Object.keys(params)
        .map((k) => `${k}=${encodeURIComponent(params[k])}`)
        .join('&');
    const url = `${BASE_URL}/api/v1/chats/${roomId}/messages?${qs}`;
    return http.get(url, {
        headers: { Authorization: `Bearer ${token}` },
        tags: { name: 'GET /api/v1/chats/{chatRoomId}/messages', req_type: reqType },
    });
}

function parseBody(res) {
    try {
        return res.json();
    } catch (e) {
        return null;
    }
}

// =====================================================================
// 시나리오: 1 iteration = 1 request (→ iteration rate == RPS)
// =====================================================================
export default function () {
    const doScroll = Math.random() < SCROLL_RATIO && scrollCache.length > 0;

    if (Math.random() < SCROLL_RATIO && scrollCache.length === 0) {
        scrollFallbacks.add(1); // 커서가 없어 최신 조회로 대체됨
    }

    let res;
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
        res = request(
            entry.token,
            entry.roomId,
            { size: PAGE_SIZE, direction: 'DESC', lastMessageAt: entry.cursor },
            reqType,
        );
    } else {
        // ① 최신 조회
        reqType = 'latest';
        user = pick(users);
        roomId = pickRoom(user);
        res = request(user.token, roomId, { size: PAGE_SIZE, direction: 'DESC' }, reqType);
    }

    const body = parseBody(res);
    const ok = check(res, {
        'status is 200': (r) => r.status === 200,
        'code is ok': () => body !== null && body.code === 'ok',
    });
    businessErrors.add(!ok);

    if (!ok || !body || !body.data) {
        if (entry && res.status >= 400 && res.status < 500) scrollCache.splice(entryIdx, 1);
        return;
    }

    const content = body.data.content || [];
    const hasNext = body.data.pagination ? body.data.pagination.hasNext : false;
    const cursor = body.data.pagination ? body.data.pagination.cursorAt : null;

    if (entry) {
        // 스크롤 이어가기: 다음 페이지가 있으면 커서 갱신, 아니면 제거
        if (hasNext && cursor) {
            entry.cursor = cursor;
        } else {
            scrollCache.splice(entryIdx, 1);
        }
    } else if (hasNext && cursor) {
        // 최신 조회 결과를 스크롤 후보로 저장
        if (scrollCache.length >= SCROLL_CACHE_MAX) scrollCache.shift();
        scrollCache.push({ token: user.token, roomId, cursor });
    }
}