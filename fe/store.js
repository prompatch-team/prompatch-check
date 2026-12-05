// 이 기기 안의 저장소 한 곳. 크롬 확장에서는 확장 저장소(chrome.storage.local), 웹에서는 이 브라우저(localStorage)예요. 모양은 같아요.
//
// - 보관함(vault.js), 말투 카드(voice.js), 첫 사용 안내와 생성형 AI 안내를 봤는지, 시험 기간 이용 열쇠와 단계별 확인 시험 동의(app.js), 웹의 보관함 칸 열림·닫힘(app.js)은 이 파일로만 저장해요. 다른 파일은 저장소를 직접 만지지 않아요.
// - 서버로 보내는 코드가 없어요. 둘 다 이 기기 밖으로 나가지 않아요.
// - 웹의 저장소와 확장의 저장소는 서로 달라요. 같은 사람이어도 웹과 확장의 보관함이 따로 있어요 (옮기려면 내보내기·가져오기).
'use strict';

const Store = (() => {
  const ext = typeof chrome === 'object' && chrome.storage && chrome.storage.local ? chrome.storage.local : null;
  // keys: 이름 하나 또는 목록 → { 이름: 값 } (없는 이름은 빠져요)
  async function get(keys) {
    if (ext) return ext.get(keys);
    const out = {};
    for (const k of [].concat(keys)) {
      const raw = localStorage.getItem(k);
      if (raw === null) continue;
      try { out[k] = JSON.parse(raw); } catch { /* 깨진 값은 없는 것으로 봐요 */ }
    }
    return out;
  }
  // { 이름: 값 } → 저장. 값이 null이면 지워요
  async function set(values) {
    if (ext) return ext.set(values);
    for (const [k, v] of Object.entries(values)) {
      if (v === null || v === undefined) localStorage.removeItem(k);
      else localStorage.setItem(k, JSON.stringify(v));
    }
  }
  return { get, set, web: !ext };
})();
