// 결과를 보여 주는 부분. 점검 결과(contracts/check-result 0.4)와 원고를 "교정지"로 그려요.
// 원고 글 위에 빨간 표시를 붙이고, 옆 여백에 짧은 메모를 달아요.
//
// - 상태(S)와 서버(Api)를 몰라요. 받은 결과와 원고만 그려요. 그래서 나중에 크롬 확장의 옆 패널로 옮길 때
//   이 파일을 그대로 쓸 수 있어요.

// 서버가 내는 글 방향 추천의 판 (packages/reader VERSION과 같이 올려요). 기기에 둔 다른 판 추천은 쓰지 않고 다시 받아요 (app.js openSaved. 2026-12-11: 옛 추천의 제목 잠금이 남았어요)
const READER_VERSION = '0.5';
// - 글은 글자(textContent)로만 넣어요. 서식(HTML)으로 넣지 않고, 사진을 불러오지 않아요.
'use strict';

// 화면에 넣을 것만 남겨요: 겹친 목록은 펴고, 없는 값(null, false)은 빼요. 이걸 거치지 않으면 "false"가 글자로 찍혀요.
const tidy = (...items) => items.flat(Infinity).filter(k => k != null && k !== false);
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...tidy(kids));
  return e;
};
const button = (label, cls, onclick, attrs = {}) => h('button', { type: 'button', class: cls, text: label, onclick, ...attrs });

// 가운데 뜨는 확인 창 하나 (2026-12-05). 할 일 고르기, 세부 항목 점검 동의, 제품 이름, AI 금지 경고, 금지 아닌 캠페인 확인, 열쇠 입력이 같이 써요.
// 브라우저의 <dialog>와 showModal()이라 배경이 어두워지고, Tab은 창 안에서만 돌고, Esc는 취소예요. Enter는 확인이에요.
// 화면을 다시 그려도(#main을 바꿔도) 살아 있게 body에 붙여요. 한 번에 하나만 떠요. 닫히면 연 단추로 초점을 돌려줘요 (id로 다시 찾아요).
// 글은 모두 h()의 text(textContent)로만 넣어요. 가이드 문장도 마찬가지예요.
// ok: { label, id, on() 누를 수 있는지, onOk() false를 돌려주면 창을 그대로 둬요 }, choices: [{ id, label, off, why }],
// cancel: 단추 이름 (null이면 취소 단추도 Esc도 없어요). 돌려주는 값: 확인이면 true, 고른 것이면 그 id, 취소면 false
function modal({ id, title, lines = [], body = [], ok = null, choices = [], cancel = '취소', cancelId = null, opener = null }) {
  const open = document.querySelector('dialog.modal');
  if (open) open.dispatchEvent(new Event('close'));         // 앞의 창은 취소로 닫아요
  const back = opener || (document.activeElement && document.activeElement.id) || '';
  return new Promise(resolve => {
    let value = false, ended = false;
    // 닫기: 단추로 닫으면 바로 정리해요 (close 이벤트는 늦게 올 수 있어요). Esc로 닫히면 close 이벤트에서 정리해요
    const end = () => {
      if (ended) return;
      ended = true;
      if (dlg.open) dlg.close();
      dlg.remove();
      const el = back && document.getElementById(back);
      if (el && !document.querySelector('dialog.modal[open]')) el.focus({ preventScroll: true });
      resolve(value);
    };
    const finish = v => { value = v; end(); };
    const sync = () => { if (okBtn) okBtn.disabled = !!ok.on && !ok.on(); };
    const okBtn = ok ? button(ok.label, 'primary', async () => {
      okBtn.disabled = true;
      const keep = ok.onOk ? await ok.onOk() : true;
      if (keep === false) return sync();
      finish(true);
    }, { id: ok.id }) : null;
    const dlg = h('dialog', { class: 'modal', id, 'aria-labelledby': `${id}-title` },
      h('h2', { id: `${id}-title`, text: title }),
      lines.filter(Boolean).map(text => h('p', { class: 'hint', text })),
      body,
      choices.length ? h('div', { class: 'modal-choices' }, choices.map(c => h('div', { class: 'modal-choice-row' },
        button(c.label, 'quiet modal-choice', () => finish(c.id), { id: c.id, disabled: !!c.off, 'aria-describedby': c.why ? `${c.id}-why` : null }),
        c.why ? h('p', { class: 'hint', id: `${c.id}-why`, text: c.why }) : null))) : null,
      okBtn || cancel ? h('div', { class: 'modal-row' }, okBtn,
        cancel ? button(cancel, 'quiet', () => finish(false), { id: cancelId || `${id}-cancel` }) : null) : null);
    dlg.addEventListener('input', sync);
    dlg.addEventListener('change', sync);
    dlg.addEventListener('cancel', e => { if (!cancel) e.preventDefault(); });
    dlg.addEventListener('keydown', e => {
      if (e.key !== 'Enter' || e.isComposing || !okBtn || ['TEXTAREA', 'BUTTON', 'A', 'SUMMARY'].includes(e.target.tagName)) return;
      e.preventDefault();
      if (!okBtn.disabled) okBtn.click();
    });
    dlg.addEventListener('close', end);
    document.body.append(dlg);
    sync();
    dlg.showModal();
    const first = [dlg.querySelector('input:not([type="checkbox"]):not(:disabled)'), dlg.querySelector('.modal-choice:not(:disabled)'),
      okBtn && !okBtn.disabled ? okBtn : null, dlg.querySelector('input:not(:disabled)'), dlg.querySelector('.modal-row .quiet')].find(Boolean);
    if (first) first.focus();
  });
}

// 화면 글자: 개발 용어(missing, hold) 대신 쉬운 말
const STATUS = { missing: '고칠 것', hold: '직접 확인할 것', kept: '잘 지킨 것' };
const ORDER = { missing: 0, hold: 1, kept: 2 };
const MARK_LINES = new Set(Object.values(MARK));
const keyOf = (kind, r) => `${kind}:${kind === 'condition' ? r.condition_id : r.rule_id}`;
const AI_NOTE = 'AI 참고';

// 근거 종류 (2026-12-01): 결과를 세 묶음으로 나눠 보여 줘요. 가이드를 지키는 일과 네이버·공정위가 밝힌 것, 우리가 정한 참고를 섞지 않으려고요
// 남은 예시 문장(p9, 2026-12-02)은 맨 앞 "AI 초안 예시" 묶음이에요: 가이드도 공식 안내도 아니고, 내 경험으로 바꿔야 하는 자리라서요
const BASIS_GROUPS = [['draft', 'AI 초안 예시'], ['guide', '가이드 항목'], ['official', '네이버·공정위가 밝힌 것'], ['ours', '참고 (우리 기준)']];
// 원칙 점검마다의 근거 이름표. 방향은 공식 안내에서 왔어도 숫자를 우리가 정한 것은 "우리 기준(숫자)"를 따로 붙여요.
// 숫자는 be/engine.py의 기준과 같아요 (fe/test_fe.py가 맞춰 봐요). p3의 배수는 서버 설정으로 바뀔 수 있어서 숫자를 적지 않아요
const BASIS_TAGS = {
  p1: ['공정위', '네이버 안내'], p2: ['공정위'], p3: ['네이버 안내', '우리 기준(반복 횟수)'], p4: ['네이버 안내', '우리 기준(3개)'],
  p5: ['네이버 안내', '우리 기준(30자)'], p6: ['체험단 가이드', '공정위'], p7: ['참고', '우리 기준'], p8: ['네이버 안내', '우리 기준(20자)'],
  p9: ['우리 기준(초안 예시)'], p10: ['네이버 안내', '우리 기준(키워드 3개)'], p11: ['공정위', '우리 기준'],
};
// 이름표들은 한 줄에 나란히 (없으면 줄도 없어요)
const tagRow = (...tags) => { const list = tidy(tags); return list.length ? h('span', { class: 'tags' }, list) : null; };
// 숫자를 우리가 정한 원칙 점검(이름표에 "우리 기준"이 있는 것: 키워드 반복, 바깥 링크, 사진 대비 글, 옮긴 곳, AI 활용 표시)은
// "참고 (우리 기준)" 묶음이에요 (2026-12-01 카티 결정). 판정은 그대로예요. 공식 안내는 이름표와 설명에 따로 적어요
const basisGroup = (kind, r) => kind === 'condition' ? 'guide' : r.rule_id === 'p9' ? 'draft'
  : (BASIS_TAGS[r.rule_id] || []).some(t => t.startsWith('우리 기준')) ? 'ours' : 'official';
const basisTags = (kind, r) => kind === 'principle' ? (BASIS_TAGS[r.rule_id] || ['네이버·공정위']) : [];
// 점검 결과 네 묶음 (2026-12-08 카티 결정): 서버 값은 그대로 두고 화면에서 나눠요. 점검 결과와 초안 점검이 같이 써요.
// missing → 고칠 것, 사진 조건(params.about이 photo, 장수를 정한 photo_count)의 hold → 사진에서 확인할 것, 가이드 조건이 아닌 우리 기준 알림 → 더 다듬기, 나머지 hold → 직접 확인할 것.
// 조건은 번호로 찾아요. 초안 점검의 항목에는 번호가 없어서 이름이 꼭 하나 맞는 조건만 써요 (둘 이상이면 직접 확인할 것).
// 공정위가 걸린 것(대가 숨기기 포함)은 우리 기준 숫자가 있어도 더 다듬기에 넣지 않아요
function checkGroup(r, conds = []) {
  if (r.status === 'missing') return 'fix';
  if (r.status !== 'hold') return null;
  const found = r.condition_id ? conds.filter(c => c.id === r.condition_id) : r.rule_id ? [] : conds.filter(c => c.label === r.label);
  if (found.length) return found.length === 1 && ((found[0].params || {}).about === 'photo' || found[0].type === 'photo_count') ? 'photo' : 'look';
  const tags = r.rule_id ? BASIS_TAGS[r.rule_id] || [] : [];
  if (tags.includes('공정위') || /공정위|대가/.test(r.note || '')) return 'look';
  return (r.rule_id ? tags.some(t => t.startsWith('우리 기준')) : /우리 기준/.test(r.note || '')) ? 'polish' : 'look';
}

// 한 칸(고칠 것, 직접 확인할 것, 잘 지킨 것) 안에서 묶음마다: 묶음 이름 한 줄 + 그 묶음의 카드들. entries: [{ kind, r }], cards: 항목들 → 카드 목록
// first: 가이드 항목 묶음 맨 앞에 둘 카드 (가이드에서 읽지 못한 부분)
function byBasis(entries, cards, first = null) {
  return BASIS_GROUPS.flatMap(([key, name]) => {
    const mine = entries.filter(e => basisGroup(e.kind, e.r) === key), lead = key === 'guide' ? first : null;
    return mine.length || lead ? [h('li', { class: 'basis-head', 'data-basis': key }, h('h3', { text: name })), lead, ...cards(mine)] : [];
  });
}

// 카드에 보이는 말: 서버 문구(note)의 앞 1~3문장 = "무엇이 문제인지 + 어떻게 고치면 되는지".
// 고치는 법(…주세요, …보세요)이 나오는 문장까지 카드에 두고, 나머지는 "자세히"에 넣어요 (docs/plain-words.md)
const ACTION = /(주세요|보세요)$/;
function splitNote(note) {
  const parts = String(note || '').split(/(?<=[요다)])\.\s+/).map(s => s.replace(/\.$/, '').trim()).filter(Boolean);
  const j = parts.slice(0, 3).findIndex(s => ACTION.test(s));
  const n = j < 0 ? 1 : j + 1;
  return { head: parts.slice(0, n), rest: parts.slice(n) };
}

// 같은 말인지: 앞 문장에서 괄호 속·숫자·띄어쓰기·문장 부호를 빼고 비교해요 (거의 같은 말도 묶어요). 차례는 처음 나온 대로.
// 점검 결과와 초안 결과의 "직접 볼 것"이 같이 써요 (2026-12-06). entries: [{ r }]
const noteKey = r => (splitNote(r.note).head[0] || r.label).replace(/\([^)]*\)/g, '').replace(/[\d\s.,·:!?"'“”‘’]/g, '');
function sameNote(entries) {
  const lists = new Map();
  for (const e of entries) { const k = noteKey(e.r); if (!lists.has(k)) lists.set(k, []); lists.get(k).push(e); }
  return [...lists.values()];
}

// 번호표 (2026-12-06 카티 결정): 글과 카드 양쪽에 같은 번호를 붙이고, 누르면 서로의 자리로 가서 한 번 반짝여요.
// 고칠 것은 빨간 동그라미 숫자, 추천(제목·미리보기 첫 두 줄·대표 사진)은 먹색 네모 글자 가·나·다예요. 색을 못 봐도 모양과 글자로 나뉘어요.
// 이 화면 안의 글에서만 움직여요. 확장에서도 패널 안의 글만이고, 네이버 글쓰기 화면은 움직이지도 고치지도 않아요
const REC = { title: '가', first_lines: '나', cover_photo: '다' };
const REC_NAME = { title: '제목', first_lines: '미리보기 첫 두 줄', cover_photo: '대표 사진' };
const numBadge = n => h('button', { type: 'button', class: 'n', 'data-n': String(n), 'aria-label': `고칠 것 ${n}번 카드 보기`, text: String(n) });
const recBadge = (key, to) => h('button', { type: 'button', class: 'n rec', 'data-rec': key,
  'aria-label': to === 'card' ? `추천 ${REC[key]} · ${REC_NAME[key]} 보기` : `추천 ${REC[key]} · 글에서 ${REC_NAME[key]} 자리 보기`, text: REC[key] });
// 추천을 이을 수 있는 자리: 추천에 그 칸이 있고, 내 글에도 그 자리가 있을 때만 (대표 사진은 첫 사진 자리)
function recPlaces(request, r) {
  const c = (r && r.click) || {};
  const has = k => { const s = c[k]; return !!s && !!(s.locked || (k === 'first_lines' ? (s.lines || []).length : s.text)); };
  const lines = String(request.draft_text || '').split('\n').map(l => l.trim());
  return new Set([has('title') ? 'title' : null, has('first_lines') && lines.some(Boolean) ? 'first_lines' : null,
    has('cover_photo') && lines.includes(MARK.photo) ? 'cover_photo' : null].filter(Boolean));
}
const calmNow = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
// 그 자리로 가서 한 번 반짝이고 초점을 옮겨요 (움직임을 줄인 설정이면 테두리만. style.css의 .flash)
function flashAt(el, focus = el) {
  if (!el) return;
  document.querySelectorAll('.flash').forEach(x => x.classList.remove('flash'));
  el.scrollIntoView({ block: 'center', behavior: calmNow() ? 'auto' : 'smooth' });
  el.classList.add('flash');
  focus.focus({ preventScroll: true });
}
// 묶음 칩 (2026-12-07 카티 결정): 요약 숫자가 칩이고, 칩을 누르면 그 묶음만 보여요. 묶음은 모두 화면에 있고 고르지 않은 것은 hidden이에요.
// GROUP: 화면마다 지금 고른 묶음 (늦게 온 응답으로 다시 그려도 그대로예요). chips: [{ id, label, cls }]. 없는 묶음을 골라 뒀으면 첫 칩으로 돌아가요
const GROUP = { result: 'fix', draft: '' };
const groupNow = (view, chips) => (chips.some(c => c.id === GROUP[view]) ? GROUP[view] : (GROUP[view] = chips[0] ? chips[0].id : ''));
function groupChips(view, label, chips) {
  const now = groupNow(view, chips);
  return h('div', { class: 'group-chips', id: `${view}-groups`, role: 'group', 'aria-label': label }, chips.map(c =>
    h('button', { type: 'button', class: `group-chip${c.cls ? ` ${c.cls}` : ''}`, 'data-group': c.id, 'aria-pressed': String(c.id === now),
      'aria-controls': `group-${c.id}`, onclick: () => showGroup(view, c.id) }, c.label)));
}
const groupPanel = (view, name, ...kids) => h('div', { class: 'group-panel', id: `group-${name}`, 'data-panel': name, hidden: GROUP[view] !== name }, kids);
// 화면을 다시 그리지 않고 hidden과 칩의 눌림만 바꿔요 (펼쳐 둔 카드가 그대로 있어요)
function showGroup(view, name) {
  GROUP[view] = name;
  for (const p of document.querySelectorAll('#side [data-panel]')) p.hidden = p.dataset.panel !== name;
  for (const b of document.querySelectorAll(`#${view}-groups .group-chip`)) b.setAttribute('aria-pressed', String(b.dataset.group === name));
  // 고른 묶음의 머리가 화면 밖이나 아래 막대 밑이면 보이는 자리로 가요 (이미 보이면 움직이지 않아요)
  // 머리: 묶음의 첫 칸. 첫 칸이 긴 목록(section)이면 그 제목만 봐요 (목록 전체를 맞추면 칩이 화면 밖으로 밀려요)
  const panel = document.querySelector(`#side [data-panel="${name}"]`), first = panel && panel.firstElementChild;
  const title = first && first.matches('section') && first.querySelector('h2, h3');
  const head = title && title.getClientRects().length ? title : first || panel;
  // 멀리 있으면(좁은 초안 화면: 칩은 초안 위, 묶음은 초안 아래) 묶음의 머리를 화면 위쪽에 맞춰요
  const box = head && head.getBoundingClientRect();
  if (head) head.scrollIntoView({ block: box.top > innerHeight || box.bottom < 0 ? 'start' : 'nearest' });
}
// 가려진 묶음 안의 자리로 가기 전에 그 묶음을 먼저 보여 주고, 접힌 칸을 펴요 (글의 번호표·글자표, 아래 띠의 "목록", 초안의 번호표가 같이 써요)
function reveal(el) {
  const panel = el.closest('[data-panel]'), chips = panel && panel.hidden && document.querySelector('#main .group-chips');
  if (chips) showGroup(chips.id.replace(/-groups$/, ''), panel.dataset.panel);
  for (let d = el.parentElement.closest('details'); d; d = d.parentElement.closest('details')) d.open = true;
}
let stayPut = false;      // 글의 번호표나 아래 띠에서 카드로 갈 때는 글을 다시 움직이지 않아요
// 카드로 가요: 접힌 칸을 펴고 카드를 펼쳐요. 펼치면 그 카드가 골라져요 (noteCard의 toggle)
function showCard(li) {
  if (!li) return;
  reveal(li);
  const fold = li.querySelector(':scope > details.card-fold'), pick = li.querySelector('.card-actions > .pick');
  if (fold && !fold.open) { stayPut = !!pick; fold.open = true; }
  else if (pick && !li.classList.contains('on')) { stayPut = true; pick.click(); }
  li.scrollIntoView({ block: 'nearest', behavior: calmNow() ? 'auto' : 'smooth' });
  const head = fold ? fold.querySelector(':scope > summary') : li.querySelector('button');
  if (head) head.focus({ preventScroll: true });
}
// 글의 번호표·글자표를 눌렀을 때 (proofSheet의 onclick)
function badgeClick(e) {
  const b = e.target.closest('button.n');
  if (!b) return;
  if (!b.dataset.rec) return showCard(document.querySelector(`#side [data-n="${b.dataset.n}"]`));
  const li = document.querySelector(`#reader-card [data-slot="${b.dataset.rec}"]`);
  if (!li) return;
  reveal(li.firstElementChild || li);
  flashAt(li, li.querySelector('button.n') || li);
}
// 추천 칸의 글자표를 눌렀을 때: 글의 그 자리로
const toPlace = key => { const b = document.querySelector(`#manuscript button.n[data-rec="${key}"]`); flashAt(b); };

// 글을 코드 포인트로 잘라, 표시(mark)와 메모 번호표와 사진 자리 줄을 글자 노드로 만들어요.
// layers: [{ spans, cls, n }] — n이 있으면 그 표시의 자리마다 번호표를 붙여요 (2026-12-06. 전에는 첫 자리에만 작은 숫자).
function paint(text, field, layers) {
  const chars = Array.from(text);
  const ranges = [];
  if (field === 'body') {
    let pos = 0;
    for (const line of text.split('\n')) {
      const n = Array.from(line).length;
      if (MARK_LINES.has(line.trim())) ranges.push({ start: pos, end: pos + n, cls: 'media' });
      pos += n + 1;
    }
  }
  for (const layer of layers) {
    const mine = layer.spans.filter(s => (s.field || 'body') === field);
    mine.forEach(s => ranges.push({ start: Math.max(0, s.start), end: Math.min(chars.length, s.end), cls: layer.cls,
      n: layer.n }));
  }
  const cuts = [...new Set([0, chars.length, ...ranges.flatMap(r => [r.start, r.end])])].sort((a, b) => a - b);
  const out = [];
  for (let i = 0; i < cuts.length - 1; i++) {
    const a = cuts[i], b = cuts[i + 1], piece = chars.slice(a, b).join('');
    for (const r of ranges) {
      if (r.n && r.start === a) out.push(numBadge(r.n));
    }
    const cover = ranges.filter(r => r.start <= a && b <= r.end);
    if (!cover.length) out.push(piece);
    else if (cover.some(r => r.cls === 'media')) out.push(h('span', { class: 'media', text: piece }));
    else out.push(h('mark', { class: [...new Set(cover.map(r => r.cls))].join(' '), text: piece }));
  }
  return out;
}

// 교정지 한 장: 제목 줄과 본문. notes는 고칠 곳 메모(번호와 위치), picked는 고른 항목(그 자리를 더 진하게).
// tips는 펼쳐 둔 "도움이 될 팁"이에요. 번호 없이 차분한 색(m-tip)으로만 표시해요.
// recs: 추천과 이을 자리 (recPlaces). 제목 앞에 가, 글 첫머리에 나, 첫 사진 자리 앞에 다를 붙여요
function proofSheet(request, notes, picked, tips = [], recs = null) {
  const layers = notes.map(({ r, n }) => ({ spans: r.draft_spans, cls: 'm-miss', n }));
  tips.forEach((t, i) => layers.push({ spans: t.draft_spans, cls: `m-tip tip-${i}` }));
  if (picked) layers.push({ spans: picked.draft_spans, cls: `on m-${picked.status}` });
  const rec = key => (recs && recs.has(key) ? recBadge(key, 'card') : null);
  const body = paint(request.draft_text, 'body', layers);
  const photo = rec('cover_photo') ? body.findIndex(k => k.nodeType === 1 && k.classList.contains('media') && k.textContent.trim() === MARK.photo) : -1;
  if (photo >= 0) body.splice(photo, 0, rec('cover_photo'));
  return h('article', { class: 'sheet', id: 'manuscript', 'aria-label': '내 글', onclick: badgeClick },
    h('h2', { class: 'ms-title', id: 'ms-title' }, rec('title'),
      request.title ? paint(request.title, 'title', layers) : h('span', { class: 'unknown', text: '제목을 몰라요' })),
    h('div', { class: 'manuscript', id: 'ms-body' }, rec('first_lines'), body));
}

// 자세히 안의 숫자 줄. 카드 문장에 이미 "가이드 N"이 있으면 다시 쓰지 않아요
const SAY_UNIT = { 회: '번' };
const numbersOf = (r, head) => r.expected != null && !head.some(s => s.includes('가이드'))
  ? `지금 ${r.actual == null ? '모름' : r.actual.toLocaleString() + (SAY_UNIT[r.unit] || r.unit || '')} · 가이드 ${r.expected.toLocaleString()}${SAY_UNIT[r.unit] || r.unit || ''}`
  : null;

// AI 참고 항목의 근거 문장: AI가 내 글에서 짚은 자리(draft_spans)의 글자예요. 서버는 자리만 주고, 글자는 이 브라우저에 있는 내 글에서 꺼내요
function evidenceOf(r, request) {
  if (!request || !String(r.note || '').startsWith(AI_NOTE)) return '';
  const s = r.draft_spans.find(s => (s.field || 'body') === 'body');
  return s ? Array.from(request.draft_text).slice(s.start, s.end).join('').trim().slice(0, 200) : '';
}

// 카드 한 장: 무엇이 문제인지 한 문장 + 어떻게 고치면 되는지 한 문장 + 버튼("글에서 보기", "가이드에서 보기").
// 근거·숫자·"가이드 숫자 고치기"·"결과가 이상해요"는 "자세히" 안에 넣어요.
// n: 내 글의 번호, whole: 글 전체에 대한 것(번호 대신 "글 전체"), quote: 가이드 문장, tips: 이 항목에 붙는 팁 목록
// fold (2026-12-05): 항목 이름과 한 줄만 먼저 보이고, 나머지는 눌러서 펼쳐요. plain: 같은 말을 묶은 칸 안이라 한 줄을 다시 쓰지 않아요
// 카드 머리를 눌러 펼치면 바로 글의 그 자리로 가요 (2026-12-06. 전에는 펼친 뒤 "글에서 보기"를 한 번 더 눌렀어요).
// 글에 자리가 없는 항목(글 전체)은 펼치면 가이드의 그 문장을 보여 줘요. "글에서 보기"는 글의 번호표로 초점도 옮겨요 (키보드로 오가기)
function noteCard(kind, r, { n = null, whole = false, onPick = null, foot = null, changed = false, cls = 'note-card', edit = null,
  edited = false, hint = null, quote = '', tips = null, evidence = '', fold = false, plain = false } = {}) {
  const ai = String(r.note || '').startsWith(AI_NOTE);
  const { head, rest } = splitNote(r.note);
  const numbers = numbersOf(r, head);
  const guide = quote ? h('p', { class: 'guide-quote', hidden: true }, h('q', { text: quote })) : null;
  const extra = [head.length > 1 ? h('span', { class: 'line', text: head.slice(1).join('. ') }) : null,
    hint ? h('span', { class: 'count-note ai-hint', text: hint }) : null,
    tagRow(ai && h('span', { class: 'tag', text: 'AI 참고' }),
      basisTags(kind, r).map(t => h('span', { class: t.startsWith('우리 기준') ? 'tag ours' : 'tag', text: t })),
      edited && h('span', { class: 'tag edited', text: '고쳤어요' }),
      changed && h('span', { class: 'tag changed', text: '지난번과 달라졌어요' }))];
  const main = h('div', { class: 'card-main' },
    n ? h('span', { class: 'num', text: String(n), title: `내 글의 ${n}번 자리` })
      : whole ? h('span', { class: 'num whole', text: '글 전체', title: '글 전체에 대한 것이에요' }) : null,
    h('div', { class: 'card-text' },
      h('span', { class: 'label', text: r.label }),
      plain ? null : h('strong', { class: 'say', text: head[0] || r.label }),
      fold ? null : extra));
  const attrs = { class: `${cls} ${r.status}`, 'data-key': keyOf(kind, r), 'data-n': n ? String(n) : null };
  const jump = onPick && r.draft_spans.length ? onPick : null;
  const toText = () => {
    const stay = stayPut;                                // showCard가 대신 누른 것이면 초점은 카드에 둬요
    jump();
    const b = !stay && n && document.querySelector(`#manuscript button.n[data-n="${n}"]`);
    if (b) b.focus({ preventScroll: true });
  };
  const guideBtn = guide ? button('가이드에서 보기', 'link', () => {
    guide.hidden = !guide.hidden;
    guideBtn.setAttribute('aria-expanded', String(!guide.hidden));
  }, { 'aria-expanded': 'false', 'data-guide': keyOf(kind, r) }) : null;
  const opened = e => {
    if (!e.currentTarget.open) return;
    if (jump) jump();
    else if (guide && guide.hidden && r.status === 'missing') guideBtn.click();
  };
  // 카드에 붙은 팁의 "자세히"는 카드의 "자세히" 안으로 옮겨요 (2026-12-06. 펼친 카드에 "자세히"가 둘이면 헷갈려요)
  const tipRest = tips ? [...tips.querySelectorAll('.tip-more')].flatMap(d => { d.remove(); return [...d.children].filter(c => c.tagName !== 'SUMMARY'); }) : [];
  const inside = [fold ? h('div', { class: 'card-text card-extra' }, extra) : null,
    jump || guide ? h('div', { class: 'card-actions' },
      jump ? button('글에서 보기', 'link pick', toText, { 'aria-pressed': 'false' }) : null,
      guideBtn) : null,
    guide,
    tips,
    h('details', { class: 'more' },
      h('summary', { text: '자세히' }),
      numbers && h('p', { class: 'numbers', text: numbers }),
      rest.length ? h('p', { class: 'note', text: rest.join('. ') }) : null,
      tipRest,
      evidence ? h('p', { class: 'note evidence' }, 'AI가 본 문장: ', h('q', { text: evidence })) : null,
      r.draft_spans.length ? h('p', { class: 'where', text: `글에서 ${r.draft_spans.length}곳` }) : null,
      r.basis ? h('p', { class: 'basis', text: `근거: ${r.basis}` }) : null,
      edit ? h('div', { class: 'card-tools' }, edit) : null,
      foot)];
  return fold ? h('li', attrs, h('details', { class: 'card-fold', ontoggle: opened }, h('summary', {}, main), inside)) : h('li', attrs, main, inside);
}

// 팁 한 줄 (점검 결과의 tips). 판정이 아니라서 고칠 것 개수에 넣지 않아요. 관련 항목 카드 바로 밑에 작게 붙여요.
// 틀은 글자로만 보여 주고 복사 단추를 두지 않아요. 문장은 블로거가 직접 써요. onShow(i): 내 글에 자리를 연한 색으로 표시
function tipItem(t, i, onShow, onApply = null, onTitle = null) {
  const parts = splitNote(t.note);
  const all = [...parts.head, ...parts.rest];
  const say = all.slice(0, all[1] && all[1].length <= 25 ? 2 : 1);
  const rest = all.slice(say.length);
  return h('li', { class: 'tip', 'data-tip': t.tip_id },
    h('span', { class: 'tag tip-tag', text: t.group && t.group !== 'guide' ? '조언' : '팁' }),
    h('span', { class: 'tip-say', text: say.join('. ') }),
    (t.templates || []).length ? h('ul', { class: 'tip-frames', 'aria-label': '짧은 틀' }, t.templates.map(f => h('li', { text: f }))) : null,
    t.draft_spans.length ? button('자리 보기', 'link', () => onShow(i), { 'data-tip-show': t.tip_id }) : null,
    suggestBox(t, onApply, onTitle),
    // 근거 급(A·C)은 "자세히" 안에 달아요 (2026-12-06 카티 결정. 전에는 카드 첫 줄에 있었어요)
    rest.length || t.grade ? h('details', { class: 'more tip-more' }, h('summary', { text: '자세히' }),
      rest.length ? h('p', { class: 'note', text: rest.join('. ') }) : null,
      t.grade ? h('p', { class: 'note grade-line' }, '근거: ', h('span', { class: 'tag grade-tag', 'data-grade': t.grade, text: GRADE[t.grade] })) : null) : null);
}

// 관련 항목이 없는 팁만 결과 아래에 "더 잘 쓰는 팁"으로 모아요. items: [[팁, 번호]]
function looseTips(items, onShow) {
  if (!items.length) return null;
  return h('section', { class: 'list tips', id: 'tips', 'aria-labelledby': 'tips-title' },
    h('h2', { id: 'tips-title', text: `더 잘 쓰는 팁 ${items.length}개` }),
    h('p', { class: 'hint', text: '꼭 고칠 필요는 없어요. 고칠 것 개수에는 넣지 않았어요.' }),
    h('ul', { class: 'tip-list' }, items.map(([t, i]) => tipItem(t, i, onShow))));
}

// 팁의 자리로 움직여요 (자리 표시를 켠 뒤)
function showTip(i) {
  const first = document.querySelector(`#manuscript mark.tip-${i}`);
  const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (first) first.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
}

// 고른 항목을 표시하고 내 글에서 그 자리로 움직여요.
function markPicked(key) {
  for (const li of document.querySelectorAll('[data-key]')) {
    const on = li.dataset.key === key;
    li.classList.toggle('on', on);
    const pick = li.querySelector('.card-actions > .pick');
    if (pick) pick.setAttribute('aria-pressed', String(on));
  }
  const stay = stayPut;
  stayPut = false;
  const first = document.querySelector('#manuscript mark.on');
  if (!first || stay) return;
  const calm = calmNow();
  const box = first.getBoundingClientRect();
  if (box.top < 80 || box.bottom > window.innerHeight - 40) first.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
}

// 7-2: 키워드를 누르면 네이버 화면을 새 탭으로 열어요. 링크만 만들어요.
// 우리 서버도 이 화면도 네이버에 요청하지 않고, 결과를 가져오거나 저장·가공하지 않아요.
const NAVER_SEARCH = 'https://search.naver.com/search.naver?query=';
const NAVER_DATALAB = 'https://datalab.naver.com/keyword/trendSearch.naver';     // 키워드를 미리 채운 주소는 확인 못 해서 첫 화면만
const KEYWORD_LINKS_MAX = 10;

function keywordLinks(doc) {
  const words = [...new Set(doc.conditions
    .filter(c => c.countable && (c.type === 'title_keyword' || c.type === 'keyword_count'))
    .flatMap(c => (c.params && c.params.keywords) || [])
    .map(k => String(k).trim()).filter(Boolean))].slice(0, KEYWORD_LINKS_MAX);
  if (!words.length) return null;
  const out = (href, text, attrs = {}) => h('a', { href, target: '_blank', rel: 'noopener noreferrer', class: 'out', text, ...attrs });
  return h('details', { class: 'fold', id: 'keyword-links' },
    h('summary', { text: '네이버에서 키워드 직접 보기' }),
    h('p', { class: 'hint', text: '키워드를 누르면 네이버 검색 결과가 새 탭으로 열려요. 이 서비스는 검색 결과를 가져오거나 저장하지 않아요.' }),
    h('ul', { class: 'kw-list' }, words.map(k => h('li', {}, out(NAVER_SEARCH + encodeURIComponent(k), k, { 'data-keyword': k })))),
    h('p', { class: 'hint' }, '검색량 흐름은 ', out(NAVER_DATALAB, '네이버 데이터랩 검색어트렌드', { id: 'datalab-link' }),
      '에서 키워드를 직접 넣어 보세요. 상댓값이라 실제 검색 횟수와 달라요.'));
}

// 결과 화면 "추천" 칸의 조언 (2026-12-02 밤 카티 결정, 2026-12-05 추천 칸으로): 업계 조언이에요. 판정이 아니라서 고칠 것 개수에 넣지 않아요.
// 카드는 내 글에서 짚을 곳이 있을 때만 서버가 줘요(tips의 group). 일반 조언은 묶음마다 한 줄로만 둬요
const ADVICE_LINE = '업계에서 많이 권하는 방법이에요. 효과가 확인된 건 아니에요.';
const GRADE = { A: 'A · 네이버 안내', C: 'C · 업계 글' };
const ADVICE = [['search', '검색에 잘 뜨게', '흔히 권하는 것: 제목 앞쪽 키워드, 소제목, 짧은 문단.'],
                ['click', '더 많이 눌리게', '흔히 권하는 것: 첫 줄에 결론, 첫 사진은 대표 사진.']];
const isAdvice = t => t.group === 'search' || t.group === 'click';

// 묶음마다 먼저 펼칠 차례 (2026-12-02 밤 카티 결정: 두세 개만 펼치고 나머지와 일반 조언은 접어요. 화면이 길어지지 않게)
const ADVICE_FIRST = ['title_pick', 'title_front', 'first_lines', 'cover_photo', 'heads', 'title_number', 'paragraphs'];
const ADVICE_OPEN = 2;
const adviceRank = t => { const r = ADVICE_FIRST.indexOf(t.kind); return r < 0 ? ADVICE_FIRST.length : r; };

// "이렇게 바꿔 볼 수도 있어요" (조언의 suggest). 자동으로 바꾸지 않고, 누를 때만 onApply(팁, 단추)
function suggestBox(t, onApply, onTitle = null) {
  const s = t.suggest;
  if (!s || !s.text) return null;
  // 제목 추천 (2026-12-02 밤): 틀은 복사만 해요. "추천 제목 받기"를 누를 때만 AI가 내 글에 맞는 제목 하나를 줘요 (AI 금지 캠페인에서는 먼저 경고해요)
  if (t.kind === 'title_pick') {
    const text = h('p', { class: 'suggest-text', id: 'title-pick-text', text: s.text });
    const hint = h('p', { class: 'hint', id: 'title-pick-hint', text: '제목 틀 (○○는 내 글에 맞게 채워요)' });
    const copy = onApply ? button('복사하기', 'quiet', e => onApply({ ...t, suggest: { ...s, text: text.textContent } }, e.currentTarget), { id: 'title-pick-copy' }) : null;
    // 누르면 확인 창이 하나씩 떠요 (2026-12-05): 제품 이름 → AI 금지 캠페인이면 금지로 본 가이드 문장과 경고, 아니면 "가이드에 AI 사용 금지가 없는지 확인했어요"
    const ask = onTitle ? button('추천 제목 받기', 'quiet', async e => {
      const btn = e.currentTarget;
      if (onTitle.confirm && !await onTitle.confirm()) return;
      btn.disabled = true;
      hint.textContent = '내 글에 맞는 제목을 받고 있어요';
      try {
        const got = await onTitle();
        // 제목과 같이 온 note는 직접 볼 것 한 줄이에요 (제목 낱말 반복. 2026-12-06 밤 카티 결정: 반복이 있어도 제목은 그대로 줘요)
        if (got && got.title) { text.textContent = got.title; hint.textContent = got.note ? `추천 제목 · 직접 볼 것: ${got.note}` : '추천 제목 (복사해서 쓰세요)'; btn.remove(); }
        else { hint.textContent = (got && got.note) || '제목을 받지 못했어요'; btn.disabled = false; }
      } catch (err) { hint.textContent = err.message || '제목을 받지 못했어요'; btn.disabled = false; }
    }, { id: 'title-pick-ask' }) : null;
    return h('div', { class: 'suggest', 'data-suggest': 'title_pick' }, hint, text, copy, ask,
      onTitle ? h('p', { class: 'hint', text: '누르면 내 글과 가이드를 AI로 보내 제목 하나를 받아요. 저장하지 않아요.' }) : null);
  }
  return h('div', { class: 'suggest', 'data-suggest': s.field },
    h('p', { class: 'hint', text: '이렇게 바꿔 볼 수도 있어요' }),
    h('p', { class: 'suggest-text', text: s.text }),
    onApply ? button(s.field === 'title' ? '이 제목으로 바꾸기' : '이 줄 넣기', 'quiet', e => onApply(t, e.currentTarget), { 'data-apply': t.tip_id || t.kind }) : null);
}

// 글 방향 추천 카드 (독자 엔진 첫 판, #155): 결과의 "추천" 칸 맨 위예요. 서버의 스위치가 켜졌을 때만 생겨요.
// 판정이 아니라서 고칠 것에 넣지 않아요. 가이드가 정한 자리는 추천하지 않고 가이드대로 쓰라고만 해요. 모두 복사만 해요
// onReader: 누르면 추천을 받는 함수 (+ confirm 확인 창, got, copy). app.js의 aiReader가 만들어요
// 안에서 쓰는 이름(가설·성립·임시·못 세움·추정)은 화면에 쓰지 않아요 (#162, docs/plain-words.md)
// 검색어가 모자란 것은 꼬리표가 아니라 아래 키워드 안내 한 줄(READER_WORDS_HINT)이 말해요 (2026-12-08 카티 결정: 같은 말을 두 번 하지 않아요)
// 출처 꼬리표(가이드·내 메모·짐작 등)와 가설 앞의 맞음 꼬리표는 어느 화면에서도 쓰지 않아요 (2026-12-10)
const READER_SLOTS = [['title', '제목'], ['first_lines', '미리보기 첫 두 줄'], ['cover_photo', '대표 사진']];
// 읽을 사람 한 줄 (2026-12-10): 상황(situation)은 사람 앞에 붙는 꾸밈말이에요 (packages/reader의 지시문과 가설 문장이 이렇게 이어요).
// 사람과 같은 낱말을 되풀이하면 꾸밈말을 빼요 (packages/reader와 같아요). 꾸밈말 꼴이 아니면(문장 끝꼴 등) "사람 (상황)"으로 둬요
// ponytail: 꾸밈말인지는 끝 글자 받침(ㄴ·ㄹ)만 봐요. "연말"처럼 ㄴ·ㄹ로 끝나는 이름씨도 앞에 붙어요
const whoWords = s => (String(s).match(/[가-힣A-Za-z0-9]{2,}/g) || []).map(w => (w.length > 2 ? w.replace(/(으로|에서|이랑|에게|까지|부터|은|는|이|가|을|를|의|에|도|와|과|로|랑)$/, '') : w));
const READERS_WANT = 3;                     // 주 독자 한 명과 곁 독자 두 명 (2026-12-12 카티 결정)
function readerWho(x) {
  const who = String(x.who || '').trim(), sit = String(x.situation || '').trim().replace(/[.!?。]+$/, '');
  if (!sit || whoWords(sit).some(w => whoWords(who).includes(w))) return who;
  const c = sit.charCodeAt(sit.length - 1) - 0xAC00;
  return c >= 0 && c < 11172 && [4, 8].includes(c % 28) ? `${sit} ${who}` : `${who} (${sit})`;
}
// 미리보기 첫 두 줄 (2026-12-10): 초안 결과 화면에서는 지금 초안(메모로 다듬은 것도)을 따라가요. 받은 추천은 고치지 않고 그릴 때만 바꿔요.
// 협찬 줄(guide·fixed)은 코드가 넣은 그대로, AI 줄(guess) 자리만 같은 수만큼 초안의 첫 문장으로 채워요.
// 초안의 협찬 줄(fixed)·인사(style)·소제목(head)은 건너뛰어요 (초안은 인사 다음 첫 문단을 미리보기 줄로 시작해요. packages/draft의 CLICK_RULE)
function previewLines(lines, d) {
  const n = lines.filter(x => x.from === 'guess').length;
  if (!d || !n) return lines;
  const said = (d.blocks || []).filter(b => b.kind === 'text' && !b.fixed).flatMap(b => b.parts || [])
    .filter(p => !(p.from || []).some(f => f === 'style' || f === 'head')).map(p => p.text.trim()).filter(Boolean).slice(0, n);
  return said.length ? [...lines.filter(x => x.from !== 'guess'), ...said.map(text => ({ text, from: 'guess' }))] : lines;
}
// 미리보기를 복사할 때는 [예시] 표시를 빼요 (2026-12-10). 화면에서는 노란색 그대로예요
const previewCopy = lines => lines.map(x => x.text.replace(/\[예시\]\s*/g, '').trim()).join('\n');
// 추천 제목 셋 (2026-12-06 밤 카티 결정): 하나를 고르고 제목 칸에서 바로 고쳐요. 고르지 않으면 첫째예요.
// 고칠 자리(가이드에 없는 기간·횟수·숫자, 지어낸 느낌 말)는 예시 문장과 같은 노랑으로 표시하고 "실제와 다르면 고쳐 주세요"를 붙여요.
// 고칠 자리는 글귀로 들고 다녀요: 제목을 고쳐서 그 글귀가 없어지면 표시도 없어져요
const TITLE_FIX = '실제와 다르면 고쳐 주세요.';
const bareTitle = t => String(t || '').replace(/^\[예시\]\s*/, '');
const titleMarks = (text, marks) => [...new Set(marks || [])].filter(p => p && text.includes(p));
// 독자 엔진 결과의 추천 제목 → [{ text, marks: [글귀] }]. 가이드가 제목을 정했거나 옛 추천(0.2)이면 비어 있어요
const titlesOf = r => { const c = r && r.click; return c && c.title && !c.title.locked && Array.isArray(c.titles)
  ? c.titles.map(t => ({ text: t.text, marks: (t.marks || []).map(m => t.text.slice(m.start, m.end)) })) : []; };
function markedText(text, marks) {
  const spans = titleMarks(text, marks).map(p => [text.indexOf(p), p.length]).sort((a, b) => a[0] - b[0]);
  const out = [];
  let at = 0;
  for (const [i, n] of spans) {
    if (i < at) continue;
    if (i > at) out.push(text.slice(at, i));
    out.push(h('mark', { class: 'example', text: text.slice(i, i + n) }));
    at = i + n;
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}
// id: 칸 이름의 앞머리, titles: 고를 제목들(없으면 제목 칸만), now: { text, marks } 지금 제목,
// at: { change(text, marks, picked) 고르거나 고쳤을 때, copy(text, button, done), fresh(text) 다시 만든 카드의 "새로" 표시 (없어도 돼요) }
function titlePicker(id, titles, now, at) {
  let marks = now.marks || [];
  const input = h('input', { type: 'text', id: `${id}-text`, class: 'title-input', autocomplete: 'off', maxlength: '100', 'aria-describedby': `${id}-fix` });
  input.value = now.text;
  const fix = h('p', { class: 'hint title-fix', id: `${id}-fix` });
  const say = () => {
    const left = titleMarks(input.value, marks);
    fix.replaceChildren(...left.flatMap(p => [h('mark', { class: 'example', text: p }), ' ']), left.length ? TITLE_FIX : '');
    fix.hidden = !left.length;
  };
  say();
  input.addEventListener('input', say);
  input.addEventListener('change', () => at.change(input.value.trim(), titleMarks(input.value, marks), false));
  const picks = titles.length ? h('fieldset', { class: 'title-picks', id: `${id}-picks` },
    h('legend', { text: `추천 제목 ${titles.length}개 · 하나를 골라요` }),
    titles.map((t, i) => {
      const radio = h('input', { type: 'radio', name: `${id}-pick`, id: `${id}-pick-${i}`, checked: t.text === now.text });
      radio.addEventListener('change', () => {
        input.value = t.text;
        marks = t.marks;
        say();
        at.change(t.text, t.marks, true);
        const again = document.getElementById(radio.id);      // 화면을 다시 그렸으면 고른 칸으로 초점을 되돌려요
        if (again && again !== radio) again.focus();
      });
      return h('label', { for: radio.id }, radio, h('span', {}, at.fresh ? at.fresh(t.text) : null, markedText(t.text, t.marks)));
    })) : null;
  return h('div', { class: 'title-pick', id: `${id}-pick` },
    h('div', { class: 'title-line' }, input, button('제목 복사', 'quiet', e => at.copy(input.value.trim(), e.currentTarget, '복사했어요'), { id: `${id}-copy` })),
    fix, picks);
}
// 점검 결과의 추천 카드에서 고르거나 고친 제목 (그 추천 결과에만 붙여 둬요. 다시 보기를 하면 새 추천의 첫째로 옮겨요: app.js의 keepTitle)
const TITLE_NOW = new WeakMap();
// 고르거나 고친 추천 제목을 코드로 다시 본 결과 (2026-12-07 카티 결정): 제목 칸 아래에만 보여 줘요.
// 블로거가 적은 제목과 내 글 점검 결과("고칠 것" 개수)는 바꾸지 않아요. left가 없으면(아직 고르지 않았거나 못 받았으면) 아무 줄도 없어요
const titleSeen = left => (!left ? [] : !left.length ? [h('p', { class: 'hint', text: '제목 쪽만 다시 봤어요. 걸린 것이 없어요.' })]
  : [h('p', { class: 'hint', text: '이 제목으로 보면:' }),
    ...left.map(i => h('p', { class: 'hint title-left', 'data-code': i.code, text: `${i.status === 'missing' ? '고칠 것' : '직접 볼 것'} · ${i.label}: ${i.note}` }))]);
// PromReader(독자 유형, 2026-12-05): 유형 이름과 축 이름은 서버가 보내요 (이름표는 서버 한 곳). 옛 추천(0.1)에는 없어서 그 줄 없이 그려요
// 결과 칸 맨 위 (2026-12-05 카티 결정): 네 글자와 쉬운 이름, 네 축의 이름으로 만든 한 줄. 누르면 축마다 까닭 한 줄씩 펼쳐요.
// 서버가 설명 한 줄을 따로 주지 않아서 한 줄은 받은 축 이름으로만 만들어요 (새 낱말을 짓지 않아요)
// 이름 다시 붙이기 (2026-12-06 카티 결정): 이 기기에 저장된 추천은 받을 때의 글자와 이름 그대로예요. 서버가 health 답에 같이 준 이름표(지금 이름)로,
// 축의 안쪽 값(axis·side)을 보고 네 글자·축 이름·유형 이름을 다시 붙여요. AI를 부르지 않고 저장된 것도 고치지 않아요.
// 이름표가 없거나(예시 모드, 서버에 못 닿음) 모르는 값이 하나라도 있으면 받은 그대로 둬요. 축마다 까닭 문장(say)은 받을 때의 문장 그대로예요
// names: 서버가 준 이름표 (app.js가 넘겨요. 이 파일은 서버를 몰라요)
function renamed(t, names) {
  if (!t || !names || !names.axes || !Array.isArray(t.axes)) return t;
  const now = a => { const x = names.axes[a.axis], s = x && x.sides && x.sides[a.side]; return s ? { title: x.title, letter: s.letter, label: s.label } : null; };
  const found = t.axes.map(now);
  const order = (names.order || []).map(k => t.axes.findIndex(a => a.axis === k));
  if (found.some(x => !x) || order.length !== t.axes.length || order.includes(-1)) return t;
  return { ...t, code: order.map(i => found[i].letter).join(''), name: (names.types || {})[order.map(i => t.axes[i].side).join('.')] || t.name,
    axes: t.axes.map((a, i) => ({ ...a, title: found[i].title, label: found[i].label })) };
}
// 캐릭터 그림 (2026-12-06 카티 결정): 이 서버에 둔 16장뿐이에요. 글자가 16가지 꼴일 때만 주소를 만들어요 (붙여 넣은 글의 그림 주소와 상관없어요).
// 꾸밈이라 대체 글은 비워요 (이름이 바로 옆에 글자로 있어요). 못 불러오면 그림 자리를 없애고 글자만 보여 줘요
const READER_CODE = /^[QT][GP][VM][JB]$/;
function readerFace(code) {
  if (!READER_CODE.test(String(code))) return null;
  const face = h('img', { class: 'reader-face', src: `assets/promreader/${code}.png`, alt: '', width: '64', height: '64', decoding: 'async' });
  face.addEventListener('error', () => face.remove());
  return face;
}
const typeLine = t => {
  const at = k => (t.axes.find(a => a.axis === k) || {}).label;
  return [at('read'), at('time'), at('value')].filter(Boolean).join(' · ') + (at('shape') ? ` · 글 꼴: ${at('shape')}` : '');
};
// PromReader 띠 (2026-12-06 카티 결정): 처음에는 이 한 줄만 보여요 (캐릭터, "이 글을 읽을 사람", 쉬운 이름, 네 기준 이름 한 줄). 누르면 inner가 펼쳐져요.
// 2026-12-08 카티 결정: 네 글자 코드는 화면에 쓰지 않아요 (캐릭터 그림을 고르는 데만 써요). 기준마다 붙은 까닭과 가이드 문장은 "자세히" 안이에요 (readerAxes)
const readerType = (t, inner = [], open = false) => h('details', { class: 'reader-type-fold', id: 'reader-type-fold', open: open ? '' : null },
  h('summary', { class: 'reader-strip' }, readerFace(t.code),
    h('span', { class: 'reader-strip-text' },
      h('small', { class: 'reader-kicker', text: '이 글을 읽을 사람' }),
      h('span', { class: 'reader-type', id: 'reader-type' }, h('strong', { text: t.name })),
      h('small', { class: 'reader-type-line', id: 'reader-type-line', text: typeLine(t) }))),
  inner);
const readerAxes = (t, fresh = () => null) => [h('h3', { text: '유형을 이렇게 본 까닭' }),
  h('ul', { class: 'reader-list', id: 'reader-axes' }, t.axes.map(a => h('li', { 'data-axis': a.axis }, fresh(a), h('strong', { text: `${a.title}: ` }), a.label,
    h('small', { class: 'why', text: ` ${a.say}` }), a.quote ? h('p', { class: 'hint', text: `가이드 문장: ${a.quote}` }) : null)))];
// 카드 맨 위의 작은 이름 "글 방향 추천": 띠가 있으면 띠가 그 일을 해서 빼요 (옛 추천에는 띠가 없어요)
const readerHead = r => (r && r.promreader ? null : h('p', { class: 'hint', text: '글 방향 추천' }));
// brief: 초안 결과 화면 (2026-12-10). 글 꼴은 꼬리표 없는 한 줄만 두고, 찍을 사진과 블록 목록은 빼요 (초안에 이미 들어가 있어요)
function readerShape(t, brief = false) {
  const size = t.size;
  if (brief) return [h('h3', { text: '글 꼴' }), h('p', { class: 'hint', id: 'reader-size', text: `전체 ${size.chars.toLocaleString()}자쯤 · 사진 ${size.photos}장` })];
  const sizeLine = `전체 ${size.chars.toLocaleString()}자쯤${size.chars_from === 'guide' ? ' (가이드보다 조금 넘게)' : ' (어림)'}`
    + ` · 사진 ${size.photos}장${size.photos_from === 'guide' ? '' : ' (어림)'}`;
  return [
    t.shots.length ? [h('h3', { text: '찍을 사진' }), h('ul', { class: 'reader-list', id: 'reader-shots' }, t.shots.map(s => h('li', {}, `${s.scene} (${s.count}장)`)))] : null,
    t.notes.length ? h('ul', { class: 'reader-list hint', id: 'reader-shot-notes' }, t.notes.map(n => h('li', { text: n }))) : null,
    h('h3', { text: '글 꼴' }), h('p', { class: 'hint', id: 'reader-size', text: sizeLine }),
    t.order_locked ? null : [h('ol', { class: 'reader-list', id: 'reader-layout' }, t.layout.map(b => h('li', {}, b.part,
        h('small', { class: 'why', text: [b.chars ? ` ${b.chars}자쯤` : '', b.photos ? ` 사진 ${b.photos}장` : '', b.locked ? ' 가이드대로' : ''].join('') })))),
      h('p', { class: 'hint', text: '글자 수는 어림이에요. 꼭 맞추지 않아도 돼요.' })],
  ];
}
// 글 차례 안내 한 줄 (2026-12-08 카티 결정): 가이드가 차례를 정했으면 그 말만 한 번, 아니면 차례를 화살표로 이어 한 줄. 차례마다의 까닭은 "자세히" 안이에요
const ORDER_LOCKED = '가이드가 글 차례를 정했어요. 가이드대로 써요.';
const orderLine = (t, end) => (t && t.order_locked) || end.locked
  ? h('p', { class: 'hint', id: 'reader-order-line', text: (t && t.order_locked) || !end.note ? ORDER_LOCKED : end.note })
  : end.order.length ? h('p', { class: 'hint', id: 'reader-order-line', text: `글 차례: ${end.order.map(x => x.part).join(' → ')}` }) : null;
const READER_WORDS_HINT = '키워드를 적으면 검색어도 추천해 드려요';
// 단계별 확인 시험 (2026-12-05): 시험 기간 이용 열쇠가 있는 블로거에게만 카드 묶음마다 "좋아요"와 "다시 만들기"가 생겨요.
// 단추가 어느 칸 것인지 보이게 단계마다 네모 칸으로 두르고 머리에 엔진 번호와 이름을 붙여요. 단추는 칸 맨 아래예요 (2026-12-11 카티 결정).
// 검색어는 코드가 정해서 칸도 번호도 단추도 없어요
// 열쇠가 없거나 참여하지 않기로 했으면 steps가 null이라 카드가 전과 같아요. 까닭에는 글칸이 없어요 (글은 받지 않아요)
// 까닭은 단계마다 3~4개예요 (2026-12-11 감자님: 다섯 개가 산만하고 "기타"를 눌러야 하나 고민됐어요). 서버(packages/reader/reader.py의 STAGE_REASONS)와 같은 코드·말이에요
const STEP_OTHER = ['other', '딱 맞는 까닭이 없어요'];
const STEP_ENGINES = { click: [1, '첫 화면'], type: [2, '독자 유형'], who: [3, '읽을 사람'], why: [4, '고를 이유'], order: [5, '끝까지 읽히는 글 차례'] };
const STEP_REASONS = {
  who: [['fit', '읽을 사람이 달라요'], ['guide', '가이드와 달라요'], STEP_OTHER],
  why: [['plain', '이유가 너무 뻔해요'], ['fit', '내 경험과 달라요'], ['guide', '가이드와 달라요'], STEP_OTHER],
  click: [['title', '제목이 아쉬워요'], ['preview', '미리보기가 아쉬워요'], ['guide', '가이드와 달라요'], STEP_OTHER],
  order: [['awkward', '차례가 어색해요'], ['guide', '가이드와 달라요'], STEP_OTHER],
  type: [['fit', '나와 안 맞아요'], ['guide', '가이드와 달라요'], STEP_OTHER],
};
// 다시 받은 추천 → 그 앞 추천 (2026-12-11 감자님: 무엇이 달라졌는지 보이게). 지난번과 다른 항목에 "새로"를 붙여요.
// 화면을 다시 그려도 같은 추천이면 남고, 기기에는 저장하지 않아요 (보관함에서 다시 열면 없어요)
const REDONE = new WeakMap();
const NEW_TAG = () => [h('span', { class: 'tag changed new', text: '새로' }), ' '];
// 서버(apps/api/server.py의 redo_job)가 다시 만들기로 받는 추천 판(packages/reader/reader.py의 VERSION)일 때만 단추를 그려요
// skip: 이 화면에서 빼는 까닭 코드 (초안 결과에서는 미리보기 줄이 초안을 따라가서 preview를 빼요. 2026-12-11)
function stepBar(steps, stage, r, redraw, skip = []) {
  if (!steps || !steps.on() || r.version !== READER_VERSION) return null;
  // 좋아요를 누른 단계는 단추 자리에 한 줄만 보여요. 다시 만들 수 없어요 (2026-12-11 카티 결정)
  if (steps.liked(stage)) return h('div', { class: 'step-bar', 'data-step': stage }, h('small', { class: 'hint step-liked', text: '좋아요를 눌렀어요' }));
  const msg = h('small', { class: 'hint step-msg' });
  const like = button('좋아요', 'quiet', async e => {
    const b = e.currentTarget;
    b.disabled = true;
    try { await steps.like(stage); redraw(r, b); } catch (err) { msg.textContent = err.message; b.disabled = false; }
  }, { 'data-like': stage });
  const left = steps.left(stage);
  const reasons = h('div', { class: 'step-reasons', hidden: true }, h('small', { class: 'hint', text: '어디가 아쉬웠나요?' }),
    STEP_REASONS[stage].filter(([key]) => !skip.includes(key)).map(([key, text]) => button(text, 'quiet', async e => {
      const el = e.currentTarget;
      reasons.hidden = true;
      msg.textContent = '다시 만들고 있어요';
      try { const got = await steps.redo(stage, key); REDONE.set(got, r); redraw(got, el); } catch (err) { msg.textContent = err.message; }
    }, { 'data-reason': key })));
  const again = button(left === null ? '다시 만들기' : `다시 만들기 (남은 ${left}번)`, 'quiet', () => { reasons.hidden = !reasons.hidden; },
    { 'data-redo': stage, disabled: left !== null && left <= 0 });
  return h('div', { class: 'step-bar', 'data-step': stage }, like, again, reasons, msg);
}
function stepConsent(steps, redraw, r) {
  if (!steps || !steps.asking()) return null;
  const msg = h('small', { class: 'hint' });
  return h('div', { class: 'step-consent', id: 'step-consent' },
    h('p', { text: '단계별 확인 시험에 참여할까요?' }),
    h('p', { class: 'hint', text: '카드마다 좋아요와 다시 만들기를 누를 수 있어요.' }),
    h('p', { class: 'hint', text: '참가 번호, 단계, 누른 일, 고른 까닭, 시각만 남겨요.' }),
    h('p', { class: 'hint', text: '이용 열쇠, 가이드, 글, AI가 쓴 글은 남기지 않아요.' }),
    h('p', { class: 'hint', text: '다시 만들기를 누르면 가이드와 지금 추천이 AI로 가요.' }),
    button('동의하고 참여해요', 'quiet', async e => {
      const el = e.currentTarget;
      try { await steps.join(); redraw(r, el); } catch (err) { msg.textContent = err.message; }
    }, { id: 'step-join' }),
    button('참여하지 않아요', 'quiet', async e => { const el = e.currentTarget; await steps.decline(); redraw(r, el); }, { id: 'step-no' }), msg);
}
// 메모 반영해서 다시 보기 (2026-12-12 카티 결정. app.js의 readerOwn): 접힌 띠 밖, 카드 맨 위예요. 보여 줄 것이 없으면 칸이 없어요.
// 고를 이유에 이 가게만의 말이 없으면(서버의 reasons_thin) 한 줄 적는 칸(안 적어도 되는 칸이에요), 첫 초안 뒤에 메모나 내 글이 들어오면 단추예요
function readerOwnBox(own, r) {
  if (!own || r.version !== READER_VERSION) return null;
  const ask = !!r.reasons_thin;
  if (!ask && !own.made() && !own.said()) return null;
  const say = h('p', { class: 'hint', id: 'reader-own-said', role: 'status', tabindex: '-1', text: own.said() });
  const go = said => async e => {
    const b = e.currentTarget, text = said ? said() : '';
    if (said && !text) { say.textContent = '적은 말이 없어요.'; return; }
    b.disabled = true;
    say.textContent = '다시 보고 있어요.';
    try { await own.run(text); } catch (err) { say.textContent = err.message; b.disabled = false; }
  };
  const input = h('input', { type: 'text', id: 'reader-own-text', class: 'paper-input', maxlength: '100', autocomplete: 'off', 'aria-describedby': 'reader-own-why' });
  const shop = ((r.promreader || {}).industry || {}).meet === 'visit';
  return h('div', { class: 'reader-own', id: 'reader-own' },
    ask ? h('div', { id: 'reader-own-ask' },
      h('label', { for: 'reader-own-text', text: shop ? '이 가게 대표 메뉴나 특징 한 줄 (선택)' : '이 제품의 특징 한 줄 (선택)' }),
      h('p', { class: 'hint', id: 'reader-own-why', text: '적으면 추천이 더 정확해져요.' }), input,
      button('적은 말로 다시 보기', 'quiet', go(() => input.value.trim()), { id: 'reader-own-go' }),
      h('p', { class: 'hint', text: own.made() ? '적은 말과 가이드, 메모와 점검한 내 글이 AI로 가요.' : '적은 말과 가이드가 AI로 가요.' })) : null,
    h('div', { id: 'reader-own-again', hidden: !own.ready() },
      button('메모 반영해서 다시 보기', 'quiet', go(null), { id: 'reader-own-memo' }),
      h('p', { class: 'hint', text: '가이드, 메모와 점검한 내 글이 AI로 가요.' })), say,
    own.next() ? h('p', { class: 'hint', id: 'reader-own-next', text: '새 이유는 초안을 다시 만들 때 들어가요.' }) : null);      // 2026-12-13 카티 결정
}
// open: 초안 결과 화면이에요 (2026-12-10: 찍을 사진·블록 목록·글 차례 한 줄을 빼고 글 꼴은 한 줄). 단계별 확인 중이면 어느 화면에서나 띠와 "자세히"를 펼쳐 둬요
// places: 내 글과 이을 수 있는 칸 (recPlaces. 점검 결과에서만). 그 칸 앞에 글자표 가·나·다를 붙이고, 누르면 글의 자리로 가요 (2026-12-06)
// names: PromReader 이름표 (renamed). 저장된 옛 추천에 지금 이름을 다시 붙여요
// draft: 초안 결과 화면의 지금 초안 (미리보기 첫 두 줄이 따라가요. 2026-12-10). 점검 결과에서는 null이에요
function readerResult(r, copy, steps = null, open = false, places = null, names = null, checkTitle = null, draft = null, own = null) {
  const redraw = (got, el) => {                             // 다시 만든 카드를 그 자리에 다시 그려요 (시험 중이면 띠와 "자세히"가 펼쳐진 채로 그려져요)
    const card = el.closest('#reader-card');
    card.replaceChildren(...tidy(readerHead(got), readerResult(got, copy, steps, open, places, names, checkTitle, draft, own)));
  };
  const bar = stage => stepBar(steps, stage, r, redraw, draft ? ['preview'] : []);
  // 단계 하나의 부분: 시험 중(단추가 있음)이면 네모 칸, 아니면 전과 같은 제목과 목록이에요
  const part = (stage, heading, list) => {
    const b = bar(stage);
    if (!b) return list ? [heading, list] : null;
    const [n, name] = STEP_ENGINES[stage];
    return h('section', { class: 'step-box', 'data-box': stage, 'aria-label': `엔진 ${n} · ${name}` },
      h('h3', { class: 'step-box-head', text: `엔진 ${n} · ${name}` }), list, b);
  };
  const testing = !!(steps && steps.on());
  const line = text => h('li', { text });
  // 다시 만든 카드면 앞 추천과 견줘서 지난번에 없던 항목에 "새로"를 붙여요 (2026-12-11)
  const was = REDONE.get(r) || null, wasClick = (was && was.click) || {};
  const before = { title: [wasClick.title && wasClick.title.text], titles: was ? titlesOf(was).map(t => t.text) : [],
    cover_photo: [wasClick.cover_photo && wasClick.cover_photo.text], lines: previewLines((wasClick.first_lines || {}).lines || [], draft).map(x => x.text),
    who: was ? was.readers.map(readerWho) : [], why: was ? was.reasons.map(x => x.text) : [], order: was ? was.read_to_end.order.map(x => x.part) : [],
    axes: was && was.promreader ? renamed(was.promreader, names).axes.map(a => `${a.axis}:${a.label}`) : [] };
  const fresh = (text, list) => (was && !list.includes(text) ? NEW_TAG() : null);
  const freshLine = (text, list) => h('li', {}, fresh(text, list), text);
  const rec = key => (places && places.has(key) ? [recBadge(key, 'text'), ' '] : null);
  const slot = ([key, name]) => {
    const s = r.click[key];
    if (!s) return null;                                     // 옛 추천(0.1)에는 미리보기 첫 두 줄이 없어요
    if (key === 'first_lines') return previewRow(s, name);
    // 제목이 잠겼는지는 서버 값(click.title.locked, 점검기의 title_lock)만 봐요. 화면이 따로 판단하지 않아요 (2026-12-10).
    // 초안 결과에서 잠겼으면 초안의 제목(가이드가 정한 제목)을 보여 줘요
    if (s.locked && key === 'title' && draft && draft.title) return h('li', { 'data-slot': key }, rec(key), h('strong', { text: `${name}: ` }), bareTitle(draft.title),
      h('p', { class: 'hint', text: s.note || '가이드대로 써요.' }));
    if (s.locked) return h('li', { 'data-slot': key }, rec(key), h('strong', { text: `${name}: ` }), s.note || '가이드대로 써요.');
    // 추천 제목 셋 (2026-12-06 밤): 점검 결과에서는 여기서 고르고 고쳐서 복사해요. 초안 결과에서는 셋을 보여 주기만 하고 고르기는 초안의 제목 칸에서 해요 (2026-12-10)
    // 초안을 만든 뒤 이 단계를 다시 만들었으면 초안의 제목 칸은 그대로라서(2026-12-11) 새 제목은 복사해서 써요
    if (key === 'title' && open && titlesOf(r).length) {
      const apart = !!(draft && draft.title_picks) && draft.title_picks.map(t => t.text).join('\n') !== titlesOf(r).map(t => t.text).join('\n');
      return h('li', { 'data-slot': key }, rec(key), h('strong', { text: `${name}:` }),
        titlesOf(r).map(t => h('p', { class: 'reader-line' }, fresh(t.text, before.titles), markedText(t.text, t.marks),
          apart ? [' ', button('복사하기', 'quiet', e => copy(t.text, e.currentTarget, '복사했어요'), { 'data-copy': 'title' })] : null)),
        h('p', { class: 'hint', text: apart ? '새로 받은 제목이에요. 초안 제목은 그대로예요.' : '초안의 제목 칸에서 골라요.' }));
    }
    const picks = key === 'title' && !open ? titlesOf(r) : [];
    if (picks.length) {
      // 고르거나 고치면 그 제목만 코드로 다시 봐요 (2026-12-07. AI로 가지 않아요). 처음 보이는 첫째는 고른 것이 아니라서 보지 않아요.
      // 못 받았거나 그 사이 제목을 또 바꿨으면 그대로 둬요. 기다리는 동안 화면을 다시 그렸으면 새로 그린 칸에 적어요
      const now = TITLE_NOW.get(r.click) || picks[0];
      const seen = h('div', { class: 'title-seen', id: 'reader-title-seen', role: 'status' }, titleSeen(now.left));
      const change = async (text, marks) => {
        TITLE_NOW.set(r.click, { text, marks });
        seen.replaceChildren();
        const left = text && checkTitle ? await checkTitle(text) : null;
        const cur = TITLE_NOW.get(r.click);
        if (!left || cur.text !== text) return;
        TITLE_NOW.set(r.click, { ...cur, left });
        (document.getElementById('reader-title-seen') || seen).replaceChildren(...titleSeen(left));
      };
      return h('li', { 'data-slot': key }, rec(key), h('label', { for: 'reader-title-text' }, h('strong', { text: `${name}` })), ' ',
        titlePicker('reader-title', picks, now, { copy, change, fresh: text => fresh(text, before.titles) }), seen);
    }
    if (!s.text) return null;
    const text = s.text.startsWith('[예시]') ? h('mark', { class: 'example', text: s.text }) : s.text;
    return h('li', { 'data-slot': key }, rec(key), h('strong', { text: `${name}: ` }), fresh(s.text, before[key] || []), text, ' ',
      key === 'cover_photo' ? null : button('복사하기', 'quiet', e => copy(s.text, e.currentTarget, '복사했어요'), { 'data-copy': key }),
      s.note ? h('p', { class: 'hint', text: s.note }) : null);
  };
  // 미리보기 첫 두 줄 (2026-12-05): 협찬 줄은 코드가 넣은 그대로, AI 줄은 [예시]면 노란색이에요. 복사는 두 줄 모두 ([예시] 표시는 빼요. 2026-12-10)
  const previewRow = (s, name) => {
    if (s.locked) return h('li', { 'data-slot': 'first_lines' }, rec('first_lines'), h('strong', { text: `${name}: ` }), s.note || '가이드대로 써요.');
    const lines = previewLines(s.lines, draft);
    if (!lines.length) return null;
    return h('li', { 'data-slot': 'first_lines' }, rec('first_lines'), h('strong', { text: `${name}:` }),
      lines.map(x => h('p', { class: 'reader-line', 'data-from': x.from }, fresh(x.text, before.lines), x.text.startsWith('[예시]') ? h('mark', { class: 'example', text: x.text }) : x.text)),
      button('복사하기', 'quiet', e => copy(previewCopy(lines), e.currentTarget, '복사했어요'), { 'data-copy': 'first_lines' }),
      s.note ? h('p', { class: 'hint', text: s.note }) : null);
  };
  const end = r.read_to_end;
  const who = r.readers[0], why = r.reasons[0];
  const t = renamed(r.promreader || null, names);
  // 2026-12-08 카티 결정: 띠를 펼치면 바로 보이는 것은 가설 두 문장, 첫 화면(추천 제목·미리보기·대표 사진), 찍을 사진, 글 꼴의 숫자, 글 차례 한 줄, 직접 확인할 것이에요.
  // 기준마다의 까닭·가이드 문장, 읽을 사람·고를 이유 목록, 검색어, 차례마다의 까닭은 "자세히" 안이에요. 비어 있는 칸은 그리지 않아요.
  // 가설 문장이 없는 옛 추천은 읽을 사람과 고를 이유를 한 줄로 보여 줘요. 띠가 없는 옛 추천은 띠 없이 같은 차례예요.
  // open(초안 결과 화면, 2026-12-06 카티 결정): 가설과 "참고용 추천" 한 줄만 띠 아래에 펼쳐 두고 나머지는 띠 안이에요
  const note = h('p', { class: 'hint', id: 'reader-note', text: '참고용 추천이에요. 가이드가 먼저예요.' });
  const said = r.hypothesis.sentence || (who && who.who
    ? [`읽을 사람: ${readerWho(who)}`, why && why.text ? `고를 이유: ${why.text}` : ''].filter(Boolean).join(' · ')
    : '글 방향을 아직 못 잡았어요.');
  const lead = [
    h('p', { class: 'reader-hypo', id: 'reader-hypo', text: said }),
    !r.search.words.length || (r.hypothesis.links && r.hypothesis.links.search === 'unknown')
      ? h('p', { class: 'hint', id: 'reader-words-hint', text: READER_WORDS_HINT }) : null];
  const slots = READER_SLOTS.map(slot).filter(Boolean);
  const out = !!(open && t);
  // 동의를 아직 묻는 중이면 동의 묻기를 카드 맨 위에 두고 띠를 펼쳐 둬요 (2026-12-10: 접힌 띠 안에 있어서 안 보였어요). 참여 안 함·열쇠 없음은 그대로예요
  const consent = stepConsent(steps, redraw, r);
  const rest = [
    ...(out ? [] : lead),
    part('click', h('h3', { text: '첫 화면' }), slots.length ? h('ul', { class: 'reader-list', id: 'reader-click', onclick: e => { const b = e.target.closest('button.n.rec'); if (b) toPlace(b.dataset.rec); } },
      slots) : null),
    t ? readerShape(t, open) : null,
    open ? null : orderLine(t, end),
    r.to_check.length ? [h('h3', { text: '직접 확인할 것' }), h('p', { class: 'hint', text: '가이드에 없어서 비워 둔 것이에요.' }),
      h('ul', { class: 'reader-list', id: 'reader-check' }, r.to_check.map(x => h('li', { text: x })))] : null,
    h('details', { class: 'more reader-more', id: 'reader-more', open: testing || was ? '' : null }, h('summary', { text: '자세히' }), ...tidy(
      t ? part('type', ...readerAxes(t, a => fresh(`${a.axis}:${a.label}`, before.axes))) : null,
      r.failed ? h('p', { class: 'hint', id: 'reader-failed', text: `한 번 더 받아도 남은 것: ${r.failed}` }) : null,
      part('who', h('h3', { text: '읽을 사람' }), r.readers.length ? h('ul', { class: 'reader-list', id: 'reader-who' }, [
        ...r.readers.map((x, i) => h('li', {}, fresh(readerWho(x), before.who), h('strong', { text: i ? '곁 독자: ' : '주 독자: ' }), readerWho(x))),
        r.readers.length < READERS_WANT ? h('li', { class: 'hint', id: 'reader-who-few', text: '더 찾지 못했어요' }) : null]) : null),
      part('why', h('h3', { text: '고를 이유' }), r.reasons.length ? h('ul', { class: 'reader-list', id: 'reader-why' }, r.reasons.map(x => freshLine(x.text, before.why))) : null),
      r.search.words.length ? [h('h3', { text: '검색어' }), h('ul', { class: 'reader-list', id: 'reader-words' }, r.search.words.map(x => line(x.word)))] : null,
      part('order', h('h3', { text: '끝까지 읽히는 글 차례' }), !end.locked && end.order.length
        ? h('ol', { class: 'reader-list', id: 'reader-order' }, end.order.map(x => h('li', {}, fresh(x.part, before.order), x.part, h('small', { class: 'why', text: ` ${x.why}` })))) : null))),
    ...(out ? [] : [note]),
  ];
  return [consent, readerOwnBox(own, r), ...(t ? [readerType(t, rest, testing || !!consent || !!was), ...(out ? [...lead, note] : [])] : rest)];
}
function readerCard(onReader) {
  const box = h('div', { class: 'suggest reader-card', id: 'reader-card' });
  const done = onReader.got();
  const places = () => (onReader.places ? onReader.places() : null);
  const names = () => (onReader.names ? onReader.names() : null);
  if (done) { box.append(...tidy(readerHead(done), readerResult(done, onReader.copy, onReader.steps, onReader.open, places(), names(), onReader.checkTitle, onReader.draft ? onReader.draft() : null, onReader.own || null))); return box; }
  // 단추 없이 자동으로 받아요 (2026-12-06 밤 카티 결정). 받는 중이거나 못 받았을 때는 한 줄만 보여요. 아직 부르지 않았으면 카드가 없어요
  const at = onReader.state ? onReader.state() : null;
  if (!at) return null;
  box.append(h('p', { class: 'hint', id: 'reader-hint', role: 'status', text: at.text }));
  return box;
}

// "더 많이 눌리게" 묶음은 화면에서 숨겨요 (2026-12-05 카티 결정: 클릭률 서브 엔진으로 옮길 후보). 서버 카드와 아래 코드는 그대로 둬요.
// 제목 추천 카드는 "추천 제목 받기"(AI)가 달려 있어서 숨기지 않고 묶음 밖에 따로 보여 줘요
const ADVICE_HIDDEN = ['click'];
// 추천 칸 (2026-12-05): 글 방향 추천(PromReader)은 결과 칸 맨 위로 옮겼어요. 여기는 "검색에 잘 뜨게"를 한 줄로 접어 둬요.
// 펼치면 두 개만 먼저 보이고 나머지와 일반 조언 한 줄은 한 번 더 접혀 있어요. 고칠 것 개수에는 넣지 않아요
// items: [[팁, 번호]] (번호는 원고의 자리 표시와 같아요)
function adviceGroups(items, onShow, onApply = null, onTitle = null) {
  const pick = items.filter(([t]) => t.kind === 'title_pick');
  return [...ADVICE.filter(([key]) => !ADVICE_HIDDEN.includes(key)).map(([key, name, general]) => {
    const mine = items.filter(([t]) => t.group === key).sort((a, b) => adviceRank(a[0]) - adviceRank(b[0]));
    const open = mine.slice(0, ADVICE_OPEN), more = mine.slice(ADVICE_OPEN);
    return h('details', { class: 'advice', id: `advice-${key}` },
      h('summary', { id: `advice-${key}-title`, text: mine.length ? `${name} ${mine.length}개` : name }),
      h('p', { class: 'hint', text: ADVICE_LINE }),
      open.length ? h('ul', { class: 'tip-list' }, open.map(([t, i]) => tipItem(t, i, onShow, onApply, onTitle)))
        : h('p', { class: 'clean', text: '내 글에서 짚을 곳은 없어요.' }),
      h('details', { class: 'more advice-more', id: `advice-${key}-more` },
        h('summary', { text: more.length ? `조언 ${more.length}개 더` : '흔히 권하는 것' }),
        more.length ? h('ul', { class: 'tip-list' }, more.map(([t, i]) => tipItem(t, i, onShow, onApply, onTitle))) : null,
        h('p', { class: 'hint general', text: general })));
  // 제목 추천 카드도 한 줄로 접어 둬요 (2026-12-06 카티 결정: 추천은 한 줄 요약만 보이게)
  }), pick.length ? h('details', { class: 'advice', id: 'advice-title' },
    h('summary', { id: 'advice-title-title', text: `제목 추천 ${pick.length}개` }),
    h('ul', { class: 'tip-list', id: 'title-pick' }, pick.map(([t, i]) => tipItem(t, i, onShow, onApply, onTitle)))) : null];
}

// 키워드 보기 (2026-12-02 밤): 가이드 키워드와 내가 적은 키워드가 제목·본문·소제목·태그에 몇 번 있는지. 세기만 해요.
// 바깥 데이터(검색량 등)는 쓰지 않고, 이 키워드를 넣으라는 추천도 아니에요. 적은 키워드는 저장하지 않아요
// fill (2026-12-05): 가이드에 키워드가 없을 때 칸에 미리 채워 둘 제품 이름. 점검 요청에는 "다시 세기"를 눌러야 들어가요 (채우기만으로 결과가 바뀌지 않아요)
const MY_KEYWORDS_MAX = 10;
const MY_KEYWORDS_FILLED = '제품 이름을 채워 뒀어요. 다시 세기를 누르면 세어요.';
function keywordView(view, mine, onCount, fill = '') {
  const filled = !mine && !!fill;
  const input = h('input', { type: 'text', id: 'my-keywords', value: filled ? fill : mine, placeholder: '쉼표로 나눠 적어요', autocomplete: 'off' });
  const rows = (view && view.rows) || [];
  return h('details', { class: 'fold', id: 'keyword-view', open: rows.length ? '' : null },
    h('summary', { text: '키워드 보기' }),
    h('p', { class: 'hint', text: '센 숫자만 보여 줘요. 넣으라는 추천은 아니에요.' }),
    rows.length ? h('table', { class: 'kw-table' },
      h('thead', {}, h('tr', {}, ['키워드', '제목', '본문', '소제목', '태그'].map(t => h('th', { scope: 'col', text: t })))),
      h('tbody', {}, rows.map(r => h('tr', { 'data-word': r.word },
        h('th', { scope: 'row' }, r.word, r.source === 'mine' ? h('small', { text: ' 내 키워드' }) : null),
        ...[r.title, r.body, r.heads, r.tags].map(n => h('td', { text: String(n) })))))) : null,
    view && view.unused.length ? h('p', { class: 'line', id: 'kw-unused', text: `소제목·태그에 아직 없는 가이드 말: ${view.unused.join(', ')}` }) : null,
    h('label', { for: 'my-keywords', text: `더 넣고 싶은 키워드 (${MY_KEYWORDS_MAX}개까지)` }),
    h('div', { class: 'row-input' }, input, button('다시 세기', 'quiet', () => onCount(input.value), { id: 'count-mine' })),
    filled ? h('p', { class: 'hint', id: 'my-keywords-from', text: MY_KEYWORDS_FILLED }) : null,
    h('p', { class: 'hint', text: '적은 키워드는 저장하지 않아요.' }));
}
