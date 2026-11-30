// 관리자 지표 화면 (admin.html). 개수만 보여 줘요. 서버가 관리자 계정인지 확인해요 (be/auth.py의 admin_stats).
'use strict';

(async () => {
  const box = document.getElementById('admin');
  const NAMES = { check: '점검', check_fix: '고칠 것이 1개 이상 나온 점검', extract: '가이드 읽기(AI)', judge: 'AI로 확인하기', draft: 'AI 초안',
    draft_polish: '더 다듬기', signup: '가입', login: '로그인', account_deleted: '탈퇴', 'ui:campaign_first': '첫 캠페인을 점검한 기기',
    'ui:campaign_second': '두 번째 캠페인까지 점검한 기기', 'ui:draft_copy': '초안 복사', 'ui:skeleton_make': '가이드 뼈대',
    'ui:pass_notice_show': '점검 패스 안내를 본 수', 'ui:pass_notify_click': '유료 출시 알림 받기를 누른 수', 'ui:draft_make': '초안 만들기(화면)' };
  const RATIOS = { check_fix: '고칠 것이 나온 점검 비율', reuse: '두 번째 캠페인까지 쓴 비율 (우리 기준)', notify: '안내를 보고 알림 받기를 누른 비율', copy: '초안을 복사한 비율' };
  const pct = v => (v == null ? '아직 없어요' : `${Math.round(v * 1000) / 10}%`);
  let got;
  try {
    got = await Api.adminStats();
  } catch (why) {
    box.replaceChildren(h('p', { class: 'form-error', role: 'alert', text: why.message }));
    return;
  }
  const row = (a, b) => h('tr', {}, h('th', { scope: 'row', text: a }), h('td', { text: b }));
  box.replaceChildren(
    h('p', { class: 'hint', text: `${got.since}부터` }),
    h('h2', { text: '발표 숫자' }),
    h('table', { class: 'admin-table' }, h('tbody', {}, Object.entries(RATIOS).map(([k, label]) => row(label, pct(got.ratios[k]))))),
    h('h2', { text: '합계' }),
    h('table', { class: 'admin-table' }, h('tbody', {}, Object.entries(got.total).sort().map(([k, n]) => row(NAMES[k] || k, n.toLocaleString('ko-KR'))))));
})();
