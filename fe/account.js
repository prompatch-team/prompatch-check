// 로그인·내 계정 화면 (웹과 크롬 확장 같이 써요). 서버와는 api.js(Api.me 등)로만 만나요.
//
// - 로그인 단추는 카카오·구글 로그인 화면으로 가는 링크예요. 확장에서는 웹 로그인을 새 탭으로 열고, 돌아오면 같은 계정으로 보여요.
// - 점검은 로그인 없이 돼요. 로그인은 AI 기능(초안, 더 다듬기, AI로 확인하기)을 계정으로 세려고 해요.
// - 탈퇴: 서버의 계정을 바로 지우고, 고르면(기본 켬) 이 기기의 보관함과 말투 카드도 지워요.
// - 가입 동의 화면(signup.html)에서는 이용약관, 개인정보 안내, 만 14세 이상 세 가지를 받아요.
// - 로그인 단추는 서버에 키가 있을 때만 보여요. TODO(카티): 카카오·구글 키 (docs/work/kartee-todo.md 4, 5번)
'use strict';

const Account = (() => {
  const NAMES = { kakao: '카카오로 계속하기', google: '구글로 계속하기', fake: '가짜 로그인 (내 PC 시험용)' };
  const inExtension = typeof PROMPATCH_SERVER === 'string';
  let me = null, note = '', offline = false;       // offline: 서버에 닿지 못함 (주소 설정이 틀려 거절된 것과 구별해요)

  async function load({ quiet = false } = {}) {
    const before = JSON.stringify(me);
    try { me = await Api.me(); offline = false; } catch (why) { me = null; offline = !!(why && why.offline); }
    draftDocs();
    // 창으로 돌아올 때(quiet)는 계정이 바뀐 경우에만 다시 그려요. 붙여 넣으러 오갈 때 펼친 칸과 글쓰기 자리를 지키려고요
    if (quiet && JSON.stringify(me) === before) return;
    draw();
    // 무료·유료 판정은 서버 것을 따라요 (plan.js). 처음 화면도 다시 그려서 초안 단추를 맞춰요
    if (typeof PromPatchPlan === 'object') {
      PromPatchPlan.useServer(me);
      if (typeof render === 'function') render();
    }
    await bar();
    const price = document.getElementById('pass-price');
    if (price && me) price.textContent = me.price_krw ? `월 ${me.price_krw.toLocaleString('ko-KR')}원` : '가격은 아직 정하지 않았어요.';
  }
  function draw() {
    const slot = document.getElementById('account');
    if (slot) slot.replaceChildren(...tidy(view()));
  }

  async function logout() {
    try { await Api.logout(); note = ''; } catch (why) { note = why.message; }
    await load();
  }
  async function leave(wipe) {
    if (!window.confirm('탈퇴할까요? 계정이 바로 지워지고 되돌릴 수 없어요.')) return;
    try {
      await Api.deleteAccount();
    } catch (why) {
      note = why.message;
      return draw();
    }
    if (wipe && typeof PromPatchVault === 'object') await PromPatchVault.wipe();
    note = wipe ? '탈퇴했어요. 이 기기의 보관함과 말투 카드도 지웠어요.' : '탈퇴했어요.';
    await load();
  }

  // 화면 맨 위 띠: 서비스 공지(서버 설정 파일), 또는 서버에 닿지 못했을 때의 장애 안내. 글자로만 넣어요
  const SEEN = 'pp.notice-closed';
  async function bar() {
    const old = document.getElementById('notice-bar');
    let show = null;
    if (me && me.notice) {
      const closed = typeof Store === 'object' ? (await Store.get(SEEN))[SEEN] : null;
      if (closed !== me.notice.id) show = { ...me.notice, closable: true };
    } else if (!me && offline && !Api.mock) {
      show = { id: 'down', level: 'warn', closable: false,
        text: '지금 서버에 닿지 못했어요. 점검과 AI 기능은 잠시 뒤에 다시 해 주세요. 보관함과 말투 카드는 이 기기에 그대로 있어요.' };
    }
    if (!show) { if (old) old.remove(); return; }
    const close = async () => {
      if (typeof Store === 'object') await Store.set({ [SEEN]: show.id });
      document.getElementById('notice-bar').remove();
    };
    const fresh = h('div', { class: `notice-bar ${show.level}`, id: 'notice-bar', role: show.level === 'warn' ? 'alert' : 'status', 'data-notice': show.id },
      h('p', { text: show.text }), show.closable ? button('닫기', 'link', close, { id: 'notice-close' }) : null);
    if (old) old.replaceWith(fresh);
    else document.body.prepend(fresh);
  }

  function view() {
    if (!me) return [];
    if (!me.logged_in) {
      // 카카오·구글 단추는 늘 보여요. 서버에 키가 있으면 눌러지고, 없으면(또는 예시 모드면) "준비 중"으로 흐리게 (2026-11-30)
      const back = inExtension ? '/' : location.pathname + location.search;
      const shown = ['kakao', 'google', ...me.providers.filter(p => p === 'fake')];
      const off = shown.some(p => !me.providers.includes(p));
      return [h('details', { class: 'account-menu', id: 'account-menu' }, h('summary', { text: '로그인' }),
        h('div', { class: 'account-box' },
          h('p', { class: 'hint', text: 'AI 초안은 로그인한 뒤에 쓸 수 있어요. 점검은 로그인 없이 돼요.' }),
          shown.map(p => me.providers.includes(p)
            ? h('a', { class: `login login-${p}`, href: Api.loginUrl(p, back), text: NAMES[p] || p,
              ...(inExtension ? { target: '_blank', rel: 'noopener' } : {}) })
            : h('button', { type: 'button', class: `login login-${p}`, disabled: true, 'aria-disabled': 'true', text: `${NAMES[p]} (준비 중)` })),
          off ? h('p', { class: 'hint', id: 'login-off', text: Api.mock ? '예시 모드에서는 로그인할 수 없어요.' : '흐린 단추는 아직 준비 중이에요.' }) : null,
          h('p', { class: 'hint', text: '이름·이메일은 받지 않아요. 회원 번호를 알아볼 수 있는 값만 둬요.' }),
          note ? h('p', { class: 'hint', role: 'status', text: note }) : null))];
    }
    const wipe = h('input', { type: 'checkbox', id: 'wipe-device' });
    wipe.checked = true;
    return [h('details', { class: 'account-menu', id: 'account-menu' }, h('summary', { text: '내 계정' }),
      h('div', { class: 'account-box' },
        h('p', { id: 'account-plan', text: me.plan === 'pass' ? '점검 패스를 쓰고 있어요.'
          : me.trial_left != null ? `무료로 쓰고 있어요. AI 초안 ${me.trial_left}번 더 써 볼 수 있어요.` : '무료로 쓰고 있어요.' }),
        h('a', { class: 'link', href: `${inExtension ? PROMPATCH_SERVER : ''}/pass.html`, ...(inExtension ? { target: '_blank', rel: 'noopener' } : {}), text: '무료와 점검 패스' }),
        h('a', { class: 'link', href: `${inExtension ? PROMPATCH_SERVER : ''}/billing.html`, ...(inExtension ? { target: '_blank', rel: 'noopener' } : {}), text: '결제 내역' }),
        me.admin ? h('a', { class: 'link', href: `${inExtension ? PROMPATCH_SERVER : ''}/admin.html`, ...(inExtension ? { target: '_blank', rel: 'noopener' } : {}), text: '관리자 지표' }) : null,
        button('로그아웃', 'link', logout, { id: 'logout' }),
        h('div', { class: 'account-leave' },
          h('label', { class: 'opt', for: 'wipe-device' }, wipe, h('span', { text: '이 기기의 보관함과 말투 카드도 지우기' })),
          button('탈퇴하기', 'link', () => leave(wipe.checked), { id: 'account-delete' })),
        h('p', { class: 'hint', id: 'account-id', text: `계정 번호: ${me.account} (문의할 때 알려 주세요)` }),
        h('p', { class: 'hint', role: 'status', id: 'account-note', text: note })))];
  }

  // 이용약관·환불 규정은 법률 검토 전 초안이라, 서버가 유료 기능을 잠그기(enforce) 전에는 링크를 숨겨요 (data-draft-doc)
  // TODO(카티): 법률 검토가 끝나면 늘 보이게 바꿔요 (kartee-todo 12번)
  function draftDocs() {
    for (const el of document.querySelectorAll('[data-draft-doc]')) el.hidden = !(me && me.enforce);
  }

  // 가입 동의 화면
  async function signup(form) {
    const err = document.getElementById('signup-error');
    try { me = await Api.me(); } catch { me = null; }
    draftDocs();
    form.addEventListener('submit', async e => {
      e.preventDefault();
      const askTerms = !!(me && me.enforce);
      const agree = { terms: askTerms ? form.terms.checked : false, privacy: form.privacy.checked, age14: form.age14.checked };
      if ((askTerms && !agree.terms) || !agree.privacy || !agree.age14) { err.textContent = '필수 항목에 모두 표시해 주세요.'; return; }
      try {
        const got = await Api.consent(agree);
        location.href = got.next || '/';
      } catch (why) {
        err.textContent = why.message;
      }
    });
  }

  const form = document.getElementById('signup');
  if (form) signup(form);
  else {
    load();
    // 확장: 새 탭에서 로그인하고 돌아오면 다시 물어봐요
    window.addEventListener('focus', () => { load({ quiet: true }); });
  }
  return { load, get: () => me };
})();
