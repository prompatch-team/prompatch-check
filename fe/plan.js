// 무료·유료 틀 (웹과 크롬 확장 같이 써요). 무엇이 유료 "점검 패스"에 들어가는지를 이 파일 한 곳에서 정해요.
//
// - 숫자 값(무료 체험 수, 가격)은 저장소에 두지 않아요. 서버 설정 파일(PROMPATCH_PLAN_FILE)에서 /api/me로 받아요.
//   서버에 닿기 전·로그인 전 확장에서는 make.py가 plan.private.json(.gitignore)에서 구운 값을 써요. 비면 제한 없음.
// - 로그인하면 숫자와 잠금은 서버가 정해요 (/api/me의 enforce, free_ai_drafts, trial_left, plan). 여기서는 보여 주기만 해요.
//   서버도 같은 판정으로 한 번 더 막아요(be/plan.py). 화면에서만 막지 않아요.
// - 로그인 안 했을 때: 서버가 잠그는 중(enforce)이면 "로그인한 뒤에" 안내, 아니면 지금처럼 이 기기에서 세고 안내만 보여 줘요.
// - 가이드 점검, 캠페인 보관함, 캘린더, 말투 카드, 가이드 뼈대는 무료예요. 여기서 막지 않아요.
// - 로그인 전에 쓴 횟수는 이 기기 안(store.js)에 숫자로만 둬요 (확장을 지우면 0). 로그인하면 서버가 계정으로 세요.
'use strict';

const PromPatchPlan = (() => {
  const CONFIG = typeof PROMPATCH_PLAN === 'object' && PROMPATCH_PLAN || {};
  const LOCAL_FREE = Number.isInteger(CONFIG.free_ai_drafts) ? CONFIG.free_ai_drafts : null;   // 로그인 전 이 기기의 체험 수 (확장 설정). null이면 제한 없음
  const PAID = ['ai_draft', 'ai_polish', 'ai_check'];     // 유료 기능: AI 말투 초안, 더 다듬기(AI가 한 번 더 고치기), AI로 확인하기
  const KEY = 'pp.usage';
  const NOTICE = 'pp.aiNotice';              // AI 기본법: 생성형 AI 사전 안내를 본 적 있는지 (참·거짓 하나만)
  let noticeSeen = false;
  let used = 0;                              // 로그인 전 이 기기에서 만든 AI 말투 초안 수
  let server = null;                         // /api/me 결과 (contracts/account-me). 없으면 서버에 닿지 못한 것
  const mine = () => !!(server && server.logged_in);
  const enforce = () => !!(server && server.enforce);
  const free = () => (server ? server.free_ai_drafts : LOCAL_FREE);

  async function load() {
    const got = await Store.get([KEY, NOTICE]);
    used = Number((got[KEY] || {}).ai_draft) || 0;
    noticeSeen = got[NOTICE] === true;
  }
  // account.js가 /api/me를 받을 때마다 불러요
  function useServer(me) { server = me && typeof me.version === 'string' && Array.isArray(me.providers) ? me : null; }   // 모양이 다르면 서버 것이 아니에요
  // 남은 무료 AI 초안 수. null이면 제한 없음(또는 점검 패스)
  function left() {
    if (mine()) return server.trial_left == null ? null : server.trial_left;
    return free() === null ? null : Math.max(0, free() - used);
  }
  // 체험이 끝났는지 (유료 기능인데 결제 전이고, 무료 횟수를 다 썼을 때). 더 다듬기와 AI로 확인하기는 체험 횟수가 없어요
  function over(feature) {
    if (!PAID.includes(feature) || (mine() && server.plan === 'pass')) return false;
    if (feature !== 'ai_draft') return enforce();
    return left() !== null && left() <= 0;
  }
  // 로그인해야 쓸 수 있는지 (서버가 잠그는 중인데 로그인 안 했을 때)
  const needsLogin = feature => PAID.includes(feature) && enforce() && !mine();
  // 지금 이 기능을 쓸 수 있는지
  const can = feature => !enforce() || (!needsLogin(feature) && !over(feature));
  async function seeAiNotice() {
    noticeSeen = true;
    await Store.set({ [NOTICE]: true });
  }
  async function spend(feature) {
    if (feature !== 'ai_draft') return;
    if (mine()) {                              // 서버가 이미 셌어요. 화면의 숫자만 맞춰요
      if (server.trial_left) server.trial_left -= 1;
      return;
    }
    used += 1;
    await Store.set({ [KEY]: { ai_draft: used } });
  }

  return { seeAiNotice, aiNoticeSeen: () => noticeSeen, PAID, load, useServer, over, can, needsLogin, spend, left, used: () => used,
    get FREE_AI_DRAFTS() { return free(); }, get ENFORCE() { return enforce(); } };
})();
