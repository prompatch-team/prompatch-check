// 무료·유료 틀 (웹과 크롬 확장 같이 써요). 무엇이 유료 "점검 패스"에 들어가는지를 이 파일 한 곳에서 정해요.
//
// - 무료 체험 횟수 같은 숫자 값은 저장소에 두지 않아요. 확장은 make.py가 plan.private.json(.gitignore)을 읽어 config.js의
//   PROMPATCH_PLAN에 넣어요. 웹은 아직 없어서 제한 없음이에요. 파일이 없거나 값이 비면 제한 없음. 예시: extension/plan.example.json
//   TODO(카티): 로그인 단계에서 숫자는 서버 설정 파일(PROMPATCH_PLAN_FILE) 한 곳에서 /api/me로 받게 바꿔요.
// - 지금은 결제가 없어요. ENFORCE가 false라서 아무것도 잠그지 않고, 체험 횟수를 넘으면 "점검 패스" 안내만 보여 줘요.
//   나중에 로그인·결제를 붙이면 ENFORCE를 true로 바꾸고 paid를 채우면 돼요 (서버 쪽 확인도 그때 함께 넣어요).
// - 가이드 점검, 캠페인 보관함, 캘린더, 말투 카드, 가이드 뼈대는 무료예요. 여기서 막지 않아요.
// - 쓴 횟수는 이 기기 안(store.js)에 숫자로만 둬요. 로그인이 없는 동안은 확장을 지우거나 브라우저 저장소를 비우면 다시 0이 돼요.
'use strict';

const PromPatchPlan = (() => {
  const CONFIG = typeof PROMPATCH_PLAN === 'object' && PROMPATCH_PLAN || {};
  const FREE_AI_DRAFTS = Number.isInteger(CONFIG.free_ai_drafts) ? CONFIG.free_ai_drafts : null;   // 무료로 써 볼 수 있는 AI 말투 초안 수. null이면 제한 없음
  const PAID = ['ai_draft', 'ai_polish', 'ai_check'];     // 유료 기능: AI 말투 초안, 더 다듬기(AI가 한 번 더 고치기), AI로 확인하기
  const ENFORCE = false;                     // true면 체험이 끝난 유료 기능을 잠가요. 지금은 열어 둬요
  const KEY = 'pp.usage';
  const NOTICE = 'pp.aiNotice';              // AI 기본법: 생성형 AI 사전 안내를 본 적 있는지 (참·거짓 하나만)
  let noticeSeen = false;
  let used = 0;                              // 만든 AI 말투 초안 수
  const paid = false;                        // 결제가 붙으면 여기서 정해요

  async function load() {
    const got = await Store.get([KEY, NOTICE]);
    used = Number((got[KEY] || {}).ai_draft) || 0;
    noticeSeen = got[NOTICE] === true;
  }
  // 체험이 끝났는지 (유료 기능인데 결제 전이고, 무료 횟수를 다 썼을 때). 더 다듬기와 AI로 확인하기는 체험 횟수가 없어요
  const over = feature => PAID.includes(feature) && !paid && (feature !== 'ai_draft' || (FREE_AI_DRAFTS !== null && used >= FREE_AI_DRAFTS));
  // 지금 이 기능을 쓸 수 있는지
  const can = feature => !ENFORCE || !over(feature);
  async function seeAiNotice() {
    noticeSeen = true;
    await Store.set({ [NOTICE]: true });
  }
  async function spend(feature) {
    if (feature !== 'ai_draft') return;
    used += 1;
    await Store.set({ [KEY]: { ai_draft: used } });
  }

  return { seeAiNotice, aiNoticeSeen: () => noticeSeen, FREE_AI_DRAFTS, PAID, ENFORCE, load, over, can, spend, used: () => used, left: () => FREE_AI_DRAFTS === null ? null : Math.max(0, FREE_AI_DRAFTS - used) };
})();
