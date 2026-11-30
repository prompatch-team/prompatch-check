// 서버와 만나는 곳은 이 파일 하나예요. 화면(app.js)은 Api.extract, Api.check, Api.judge, Api.feedback, Api.draft, Api.event만 불러요.
// 로그인·내 계정(account.js)은 Api.me, Api.consent, Api.logout, Api.deleteAccount, Api.loginUrl을, 관리자 화면(admin.js)은 Api.adminStats를, 결제 화면(billing.js)은 Api.billingStart·billingCancel·billingHistory를 불러요.
//
// - 서버에서 열었을 때(http, https): 우리 서버의 /api/ 주소만 불러요. 다른 곳으로는 아무것도 보내지 않아요.
//   가이드와 원고는 점검하려고 우리 서버로 보내고, 서버는 저장하지 않아요.
// - 파일로 열었을 때(index.html 더블클릭): 예시 모드예요. mock-data.js(엔진이 미리 계산한 예시)에서 골라 돌려주고,
//   아무 요청도 보내지 않아요.
'use strict';

const Api = (() => {
  const squash = s => s.replace(/\r\n?/g, '\n').replace(/[ \t]+$/gm, '').trim();
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const copy = v => JSON.parse(JSON.stringify(v));
  const live = location.protocol !== 'file:';
  // 크롬 확장(extension/)에서는 화면이 서버 밖에 있어서, 만들 때 정한 서버 주소를 앞에 붙여요. 웹에서는 빈 글자예요
  const SERVER = typeof PROMPATCH_SERVER === 'string' ? PROMPATCH_SERVER : '';

  // 우리 서버의 /api/ 아래로만 보내요. 주소는 여기 한 곳에서만 만들어요.
  // wait: 기다리는 시간(밀리초). 넘으면 멈추고 사람이 알아들을 말로 알려요
  // login: 로그인 쿠키를 실을지. 계정 주소와 유료 기능(AI 초안, AI로 확인하기)에만 실어요.
  // 점검 요청(가이드 읽기, 점검)에는 싣지 않아서, 서버는 누가 점검했는지 몰라요
  async function post(path, payload, wait = 90000, login = false) {
    let res;
    try {
      res = await fetch(SERVER + '/api/' + path, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
        credentials: login ? 'include' : 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', signal: AbortSignal.timeout(wait),
      });
    } catch (why) {
      if (why && why.name === 'TimeoutError') throw new Error('시간이 너무 오래 걸려서 멈췄어요. 다시 시도해 주세요.');
      throw Object.assign(new Error('서버에 닿지 못했어요. 인터넷 연결을 확인하고 다시 해 주세요.'), { offline: true });   // 장애 안내 띠는 이때만
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || '서버에서 문제가 생겼어요. 잠시 뒤에 다시 해 주세요.');
    return data;
  }

  return {
    mock: !live,
    scenarios: typeof MOCK === 'object' ? MOCK.scenarios.map(s => ({ id: s.id, name: s.name, guide: s.guide, request: copy(s.request) })) : [],

    // 가이드 원문 → { doc: 조건 목록, dropped: 버린 목록, form: 가이드 형식(레뷰 등, 모르면 null) }. 예시 모드에서는 예시 가이드만 알아봐요(모르면 null).
    // ai: false면 AI 없이 코드가 고정 칸에서 읽은 조건만 바로 받아요 (나눠 보여 주기 1단계). form: "바꾸기"로 고른 형식
    async extract(guide, { ai = true, form = null } = {}) {
      if (live) {
        const got = await post('extract', { guide, ai, ...(form ? { form } : {}) }, ai ? 90000 : 20000);
        return { doc: got.conditions, dropped: got.dropped, form: got.form || null, scenario: null };
      }
      const hit = MOCK.scenarios.find(s => squash(s.guide) === squash(guide));
      if (!hit) return null;
      if (ai) await new Promise(r => setTimeout(r, 60));      // AI가 읽는 데 걸리는 시간을 흉내 내요 (나눠 보여 주기를 볼 수 있게)
      const part = ai ? hit : hit.rules;
      return { doc: copy(part.doc), dropped: copy(part.dropped), form: form || hit.form || null, scenario: hit.id };
    },

    // 조건 목록 + 점검 요청 → { result, request, doc, exact }.
    // request와 doc은 이 결과를 계산한 것이에요. exact가 false면 "미리 계산한 예시 결과"라서
    // 고친 조건·숫자·붙여 넣은 원고가 반영되지 않은 거예요 (예시 모드에서만).
    async check(doc, request, scenarioId) {
      if (live) {
        const result = await post('check', { conditions: doc, request });
        return { result, request: copy(request), doc: copy(doc), exact: true };
      }
      const hit = MOCK.scenarios.find(s => s.id === scenarioId) || MOCK.scenarios[0];
      const part = same(doc, hit.rules.doc) ? hit.rules : hit;        // 1단계(코드가 읽은 조건만)인지 다 읽은 뒤인지
      return {
        result: copy(part.result),
        request: copy(hit.request),
        doc: copy(part.doc),
        exact: same(doc, part.doc) && same(request, hit.request),
      };
    },

    // 정성 조건(셀 수 없는 조건)만 AI로 판단한 점검 결과. 블로거가 켰을 때만 불러요 (원고 글이 AI 서비스로 가요).
    // 실패하면 Error("정성 판단은 잠시 뒤 다시 시도해 주세요." 등). 예시 모드에서는 AI가 없어서 null이에요.
    async judge(doc, request) {
      if (!live) return null;
      return post('judge', { conditions: doc, request }, 90000, true);     // 유료 기능이라 로그인 쿠키를 실어요 (서버가 계정으로 세요)
    },

    // 걸린 시간(숫자만): 첫 결과까지, 전체 결과까지. 서버 기록에 숫자로만 남아요. 실패해도 화면에는 알리지 않아요
    async timing({ first_ms, full_ms, ai }) {
      if (!live) return;
      try { await post('timing', { first_ms, full_ms, ai }, 5000); } catch { /* 숫자 기록이라 실패해도 그대로 둬요 */ }
    },

    // AI 말투 초안: 가이드 항목 + 초안 요청(메모, 말투 카드) → 초안 결과. 블로거가 "AI 말투 초안 만들기"를 눌렀을 때만 불러요.
    // 메모와 말투 카드가 AI 서비스로 가요. 내 글과 본인 글 원문은 보내지 않아요. 예시 모드에는 AI가 없어요
    async draft(doc, request) {
      if (!live) throw new Error('예시 모드에서는 AI 초안을 만들 수 없어요.');
      return post('draft', { conditions: doc, request }, 60000, true);     // 유료 기능이라 로그인 쿠키를 실어요 (서버가 계정으로 세요)
    },

    // 화면에서 일어난 일을 이름 하나로 보내요 (서버는 개수만 세요). 실패해도 화면에는 알리지 않아요
    async event(name) {
      if (!live) return;
      try { await post('event', { name }, 5000); } catch { /* 개수 기록이라 실패해도 그대로 둬요 */ }
    },

    // ── 로그인·내 계정 (be/auth.py, contracts/account-me.schema.json). 이 요청에만 로그인 쿠키를 실어요 ──
    // 내 계정: { logged_in, providers(켜진 로그인 방법), plan }. 예시 모드에는 로그인이 없어요
    async me() {
      if (!live) return { version: '0.1', logged_in: false, providers: [] };
      return post('me', {}, 10000, true);
    },
    // 가입 동의: { terms, privacy, age14 } 모두 true → { next: 돌아갈 주소 }
    async consent(agree) { return post('consent', agree, 10000, true); },
    async logout() { return post('logout', {}, 10000, true); },
    // 탈퇴: 서버의 계정을 바로 지워요
    async deleteAccount() { return post('account/delete', { confirm: true }, 10000, true); },
    // 결제 (be/billing.py, 토스 테스트 모드만. contracts/billing-start, billing-history)
    async billingStart(agree) { return post('billing/start', agree, 10000, true); },
    async billingCancel() { return post('billing/cancel', {}, 30000, true); },
    async billingHistory() { return post('billing/history', {}, 10000, true); },
    // 관리자 지표 (개수만, 관리자 계정만)
    async adminStats() { return post('admin/stats', {}, 10000, true); },
    // 카카오·구글 로그인 화면으로 가는 우리 서버 주소 (요청을 보내지 않아요. 링크로만 써요)
    loginUrl(provider, next = '/') { return `${SERVER}/auth/${encodeURIComponent(provider)}/start?next=${encodeURIComponent(next)}`; },

    // "판정이 틀렸어요": 동의한 경우에만 부르고, 조건 이름과 판정만 보내요. 원고 글과 note는 보내지 않아요.
    async feedback({ kind, id, label, status }) {
      const payload = { consent: true, kind, id, label, status };
      if (live) return post('feedback', payload);
      console.log('[판정이 틀렸어요]', payload);     // 예시 모드에서는 저장하지 않고 콘솔에만
      return { saved: false };
    },
  };
})();
