// 점검 패스 결제 화면 (billing.html). 토스페이먼츠 테스트 모드만이에요.
//
// - 서버와는 api.js로만 만나요 (Api.billingStart, Api.billingCancel, Api.billingHistory).
// - 금액은 서버가 정해요. 이 화면은 서버가 준 값으로 토스 카드 등록창(requestBillingAuth)만 열어요.
// - 카드 등록이 끝나면 토스가 우리 서버(/billing/success)로 돌려보내고, 서버가 첫 달을 결제한 뒤 이 화면으로 다시 와요.
// - 해지: 다음 결제를 멈추고, 결제한 기간 끝까지 점검 패스를 써요.
'use strict';

(async () => {
  const box = document.getElementById('billing');
  const result = new URLSearchParams(location.search).get('result');
  const code = new URLSearchParams(location.search).get('code') || '';
  const day = iso => (iso ? iso.slice(0, 10) : '');
  const won = n => `${Number(n).toLocaleString('ko-KR')}원`;
  const STATUS = { active: '쓰고 있어요', canceled: '해지했어요. 기간 끝까지 쓸 수 있어요', ended: '기간이 끝났어요', charging: '결제하고 있어요' };
  const PAY = { paid: '결제됨', failed: '결제 안 됨', refunded: '환불됨' };
  const MSG = { ok: '점검 패스를 시작했어요.', login: '로그인한 뒤에 다시 해 주세요.',
    checking: '결제가 됐는지 확인하고 있어요. 2~3분 뒤에 이 화면을 다시 열어 주세요. 두 번 결제되지 않아요.',
    fail: `결제하지 못했어요. 카드를 확인하고 다시 해 주세요.${code ? ` (${code})` : ''}` };
  let note = MSG[result] || '';
  let enforced = false;                       // 서버가 유료 기능을 잠그는 중인지 (/api/me). 환불 규정 링크를 보일지 정해요
  try { enforced = !!(await Api.me()).enforce; } catch { /* 모르면 숨겨요 */ }

  async function draw() {
    let got;
    try {
      got = await Api.billingHistory();
    } catch (why) {
      box.replaceChildren(h('p', { class: 'form-error', role: 'alert', text: why.message }),
        h('a', { class: 'link', href: 'index.html', text: '처음 화면에서 로그인하기' }));
      return;
    }
    const sub = got.subscription;
    const agree = h('input', { type: 'checkbox', id: 'billing-agree' });
    const start = async () => {
      if (!agree.checked) { note = '결제·자동 갱신·환불 규정에 동의해 주세요.'; return draw(); }
      try {
        const s = await Api.billingStart({ agree: true });
        // TossPayments는 billing.html이 불러온 토스 스크립트예요 (테스트 클라이언트 키만)
        await TossPayments(s.client_key).payment({ customerKey: s.customer_key })
          .requestBillingAuth({ method: 'CARD', successUrl: s.success_url, failUrl: s.fail_url });
      } catch (why) {
        note = why.message || '결제 창을 열지 못했어요.';
        draw();
      }
    };
    const cancel = async () => {
      if (!window.confirm('해지할까요? 다음 결제가 멈추고, 기간 끝까지는 쓸 수 있어요.')) return;
      try {
        const r = await Api.billingCancel();
        note = `해지했어요. ${day(r.until)}까지 점검 패스를 쓸 수 있어요.`;
      } catch (why) {
        note = why.message;
      }
      draw();
    };
    const canStart = got.available && got.plan === 'free' && (!sub || sub.status === 'ended');
    box.replaceChildren(...tidy(
      note && h('p', { class: result === 'fail' ? 'form-error' : 'banner', role: 'status', id: 'billing-note', text: note }),
      h('h2', { text: '지금' }),
      h('p', { id: 'billing-plan', text: got.plan === 'pass' ? '점검 패스를 쓰고 있어요.' : '무료로 쓰고 있어요.' }),
      sub && h('ul', { class: 'plain', id: 'billing-sub' },
        h('li', { text: `구독: ${STATUS[sub.status] || sub.status}` }),
        sub.card_hint && h('li', { text: `카드: ${sub.card_hint}` }),
        sub.current_period_end && h('li', { text: `${sub.status === 'active' ? '다음 결제일' : '쓸 수 있는 날'}: ${day(sub.current_period_end)}` })),
      sub && sub.status === 'active' && button('해지하기', 'quiet', cancel, { id: 'billing-cancel' }),
      canStart && h('div', { class: 'signup', id: 'billing-start-box' },
        h('p', { text: `월 ${won(got.price_krw)}. 매달 같은 날 자동으로 결제되고, 언제든 해지할 수 있어요.` }),
        h('p', { class: 'hint', text: '지금은 테스트 모드라 첫 달만 결제되고, 한 달 뒤 무료로 돌아가요.' }),
        h('label', { class: 'opt', for: 'billing-agree' }, agree,
          // 환불 규정은 법률 검토 전 초안이라, 잠금(enforce) 전에는 링크 없이 글자만 (TODO(카티): 검토 뒤 늘 링크)
          h('span', {}, enforced ? h('a', { class: 'link', href: 'refund.html', target: '_blank', rel: 'noopener', text: '결제·자동 갱신·환불 규정(초안)' })
            : '결제·자동 갱신·환불 규정', '에 동의해요 (필수)')),
        button('점검 패스 시작하기', 'primary', start, { id: 'billing-start' })),
      !got.available && got.plan === 'free' && h('p', { class: 'hint', id: 'billing-off', text: '결제는 아직 준비 중이에요.' }),
      h('h2', { text: '결제 내역' }),
      got.payments.length ? h('table', { class: 'admin-table', id: 'billing-list' }, h('tbody', {}, got.payments.map(p => h('tr', {},
        h('th', { scope: 'row', text: day(p.approved_at || p.created_at) }),
        h('td', { text: `${won(p.amount)} · ${PAY[p.status] || p.status}` }),
        h('td', {}, p.receipt_url ? h('a', { class: 'link', href: p.receipt_url, target: '_blank', rel: 'noopener noreferrer', text: '영수증' }) : '')))))
        : h('p', { class: 'hint', text: '아직 결제한 적이 없어요.' })));
  }
  draw();
})();
