// 초안 틀 잡기. 가이드 항목 + 말투 카드 + 경험 메모로 초안을 만들어요.
//
// - 가이드 뼈대: 코드로만 만들어요 (AI를 부르지 않아요). 블로거가 적은 메모 줄, 가이드가 정한 문구, 자리 표시, 빈칸(○○)만 들어가요.
// - AI 말투 초안: 서버(ai/draft.py)가 만들어요. 문장마다 어디서 왔는지 받아서, 메모에 없는 내용으로 보이는 문장은 노란색으로 보여 줘요.
// - 가이드에 생성형 AI 금지 항목이 있으면 AI 말투 초안을 꺼요. 뼈대는 줘요 (AI가 만든 글이 아니에요).
// - 경험은 대신 쓰지 않아요. 메모에 없는 것은 빈칸으로 두고, 블로거가 채워요.
// - 초안과 메모는 저장하지 않아요. 이 화면이 열려 있는 동안만 기억해요.
// - 네이버 화면에 자동으로 넣지 않아요. 블로거가 복사해서 직접 붙여 넣어요.
// - AI 기본법 제31조(투명성): AI 말투 초안 단추를 처음 누르면 생성형 AI로 만든다고 먼저 알려요(한 번 보면 기억).
//   AI가 만든 초안에는 화면에 늘 "AI로 만든 초안이에요"를 붙이고, 복사한 글에도 그 줄을 넣어요(블로거가 지울 수 있어요).
//   복사한 글의 줄은 협찬 문구가 맨 위면 그 바로 아래, 아니면 맨 위예요(협찬 문구는 첫 부분에 있어야 해서요). 뼈대는 AI가 아니라 붙이지 않아요.
// 상태(S)와 서버를 몰라요. 서버에 보내는 일과 복사, 무료·유료 틀은 받은 도구(tools)로만 해요.
'use strict';

const Draft = (() => {
  const BLANK = '○○(직접 적어 주세요)';
  const FIXED_DISCLOSURE = '본 포스팅은 업체로부터 제품 또는 서비스를 제공받아 작성했습니다.';     // fe/app.js의 협찬 문구 예시와 같아요
  // 가이드의 생성형 AI 금지 문장 (be/engine.py의 AI_BAN과 같은 규칙)
  const AI_BAN = /(생성형\s*)?AI.{0,25}(금지|불가|사용하지|쓰지|이용하지)/i;
  const UNSURE = '메모에 없는 내용이에요. 맞는지 확인해 주세요';
  const AI_NOTICE = '이 기능은 생성형 AI(Claude)로 초안을 만들어요.';
  const AI_MARK = 'AI로 만든 초안이에요.';
  const MEMO = [['what', '써 본 것 · 먹은 것', '한 줄에 하나씩 적어 주세요. 예: 라떼와 당근케이크를 먹음'],
    ['good', '좋았던 점', '예: 라떼가 고소했음'], ['bad', '아쉬운 점', '예: 케이크는 조금 달았음'],
    ['photo', '사진 차례와 한 줄 설명', '올릴 차례대로, 한 줄에 사진 하나. 예: 창가 자리']];
  // 화면이 열려 있는 동안만 기억해요: 적은 메모, 만든 초안(뼈대 또는 AI), 진행 글자, 점검 패스 안내를 보여 줬는지
  let notes = { what: '', good: '', bad: '', photo: '' }, made = null, busy = '', error = '', asked = '', noticed = false, aiAsk = false;

  const params = c => c.params || {};
  const of = (doc, type) => doc.conditions.filter(c => c.type === type && c.countable !== false);
  const text = (t, from) => ({ kind: 'text', text: t, parts: [{ text: t, from: [from], unsure: null }] });
  const place = (kind, t) => ({ kind, text: t, parts: [] });

  // 가이드에 생성형 AI 금지가 있는지. 읽은 항목에서 찾고, 가이드 글에서도 한 번 더 찾아요
  // (가이드의 나머지를 못 읽어서 항목이 덜 뽑힌 캠페인에서도 AI 말투 초안을 꺼야 해서요)
  function banned(doc, guide = '') {
    return doc.conditions.some(c => [c.label, params(c).question, params(c).what, (c.guide_quote || {}).text, ...(c.extra_quotes || []).map(q => q.text)]
      .some(t => typeof t === 'string' && AI_BAN.test(t))) || String(guide).split('\n').some(line => AI_BAN.test(line));
  }
  // 적은 메모 → 번호 붙인 줄 목록 (ai/draft.py의 clean_memo와 같은 모양)
  function memoOf(n) {
    const out = [];
    for (const [kind] of MEMO) for (const line of String(n[kind] || '').split('\n').map(s => s.replace(/\s+/g, ' ').trim()).filter(Boolean)) {
      out.push({ id: `m${out.length + 1}`, kind, text: line });
    }
    return out;
  }

  // 가이드 뼈대: 문단 차례, 사진·키워드·문구 자리, 빈칸. 문장은 쓰지 않아요
  function skeleton(doc, card, memo) {
    const blocks = [];
    const lines = kind => memo.filter(m => m.kind === kind);
    const disclosure = doc.conditions.find(c => c.type === 'disclosure');
    if (disclosure) blocks.push(text((params(disclosure).phrase || '').trim() || FIXED_DISCLOSURE, 'guide'));
    if (card && card.opening) blocks.push(text(card.opening, 'style'));
    // 키워드 자리: 가이드 횟수만큼. "하나를 골라"면 첫 키워드로 잡아요 (블로거가 바꿀 수 있어요)
    const slots = [];
    for (const c of of(doc, 'keyword_count')) {
      const p = params(c), words = (p.keywords || []).filter(Boolean), n = Number.isInteger(p.min) ? p.min : 1;
      for (const w of p.pick === 'each' ? words : words.slice(0, 1)) for (let i = 0; i < n; i++) slots.push(w);
    }
    const slot = () => (slots.length ? text(`${slots.shift()} ${BLANK}`, 'blank') : null);
    blocks.push(slot() || text(BLANK, 'blank'));                       // 첫 문단: 무엇을, 왜
    for (const m of lines('what')) blocks.push(text(m.text, m.id));
    const photos = lines('photo'), want = Math.max(photos.length, ...of(doc, 'photo_count').map(c => params(c).min || 0), 0);
    const good = lines('good'), bad = lines('bad');
    for (let i = 0; i < want; i++) {
      blocks.push(place('photo', photos[i] ? `[사진 ${i + 1}: ${photos[i].text}]` : `[사진 ${i + 1}]`));
      if (i % 2 === 1 || i === want - 1) {                             // 사진 두 장마다 글 한 덩어리
        const m = good.shift() || bad.shift();
        blocks.push(m ? text(m.text, m.id) : slot() || text(BLANK, 'blank'));
      }
    }
    for (const m of [...good, ...bad]) blocks.push(text(m.text, m.id));
    for (let s = slot(); s; s = slot()) blocks.push(s);
    for (const c of of(doc, 'required_phrase')) if (params(c).phrase) blocks.push(text(params(c).phrase, 'guide'));
    if (of(doc, 'video_count').length) blocks.push(place('video', '[동영상]'));
    for (const c of of(doc, 'link')) blocks.push(params(c).url ? place('link', params(c).url) : text(`링크 ${BLANK}`, 'blank'));
    if (of(doc, 'map').length) blocks.push(place('map', '[지도]'));
    const tags = [...new Set(of(doc, 'hashtag').flatMap(c => (params(c).pick === 'any' ? (params(c).tags || []).slice(0, 1) : params(c).tags || [])))];
    if (tags.length) blocks.push(text(tags.join(' '), 'guide'));
    if (card && card.closing) blocks.push(text(card.closing, 'style'));
    const titleWord = ((of(doc, 'title_keyword')[0] || {}).params || {}).keywords;
    const title = titleWord && titleWord.length ? `${titleWord[0]} ${BLANK}` : BLANK;
    const draft = { title, title_unsure: null, blocks, unsure: 0 };
    draft.blanks = count(draft);
    return draft;
  }
  const textOf = draft => draft.blocks.map(b => b.text).join('\n\n');
  // AI 초안을 복사할 글: "AI로 만든 초안이에요" 줄을 협찬 문구가 맨 위면 그 바로 아래, 아니면 맨 위에 넣어요
  function aiTextOf(doc, draft) {
    const phrases = [FIXED_DISCLOSURE, ...doc.conditions.filter(c => c.type === 'disclosure').map(c => (params(c).phrase || '').trim()).filter(Boolean)];
    const first = draft.blocks[0];
    const at = first && phrases.some(p => first.text.includes(p)) ? 1 : 0;
    return [...draft.blocks.slice(0, at).map(b => b.text), AI_MARK, ...draft.blocks.slice(at).map(b => b.text)].join('\n\n');
  }
  const count = draft => (`${draft.title}\n${textOf(draft)}`.match(/○○/g) || []).length;

  // "가이드 항목 N개 중 M개 반영 · 남은 일: 빈칸 K개, 글 X자 더, 사진 올린 뒤 다시 점검" (초안 결과의 progress로)
  function progressLine(p) {
    const left = [p.blanks ? `빈칸 ${p.blanks}개` : '', p.chars_short ? `글 ${p.chars_short.toLocaleString()}자 더` : '', p.photos ? '사진 올린 뒤 다시 점검' : '']
      .filter(Boolean);
    return `가이드 항목 ${p.items}개 중 ${p.kept}개 반영 · 남은 일: ${left.join(', ') || '없음'}`;
  }
  // 서버에 보낼 초안 요청 (contracts/draft-request 0.5)
  const requestOf = (card, memo, more = {}) => ({ version: '0.5', memo: memo.map(m => ({ kind: m.kind, text: m.text })), style_card: card || null, ...more });

  // 초안 글: 문장을 글자로만 넣어요. 메모에 없는 내용으로 본 문장은 노란색(mark)으로
  function body(draft) {
    return h('div', { class: 'draft-text', id: 'draft-text' }, draft.blocks.map(b => h('p', { class: `draft-block ${b.kind}` },
      b.parts.length ? b.parts.map((p, i) => [i ? ' ' : null, p.unsure ? h('mark', { class: 'unsure', title: UNSURE, 'data-unsure': p.unsure, text: p.text }) : p.text])
        : b.text)));
  }

  // 화면 (크롬 확장의 처음 화면, 캠페인을 골랐을 때)
  // tools: { copy(text, button, done), draft(request) → 초안 결과, event(name), plan(무료·유료 틀, 없으면 null), guide(가이드 글) }
  function view(doc, card, tools) {
    const ban = banned(doc, tools.guide), plan = tools.plan;
    const redraw = () => { const old = document.getElementById('draft-box'); if (old) { const fresh = view(doc, card, tools); fresh.open = true; old.replaceWith(fresh); } };
    const fields = MEMO.map(([kind, label, hint]) => {
      const area = h('textarea', { id: `memo-${kind}`, class: 'paper-input memo-input', spellcheck: 'false', placeholder: hint });
      area.value = notes[kind];
      area.addEventListener('input', () => { notes[kind] = area.value; });
      return h('div', { class: 'need' }, h('label', { for: `memo-${kind}`, text: label }), area);
    });
    const makeSkeleton = () => { made = { kind: 'skeleton', draft: skeleton(doc, card, memoOf(notes)) }; error = ''; tools.event('skeleton_make'); redraw(); };
    // AI 말투 초안: AI를 한 번 불러요. 가이드 항목 가운데 셀 수 있는 것은 서버의 코드가 채워요
    // 생성형 AI 사전 안내를 기억하는 곳은 기능 틀(plan)이에요. 기억할 수 없는 화면에서는 안내를 띄우지 않아요(초안 단추도 plan과 함께 나와요)
    const remembers = !!plan && typeof plan.seeAiNotice === 'function';
    const makeAi = async () => {
      const memo = memoOf(notes);
      if (!memo.length) { error = '겪은 일을 한 줄이라도 적어 주세요.'; return redraw(); }
      if (remembers && !plan.aiNoticeSeen()) { aiAsk = true; error = ''; return redraw(); }
      aiAsk = false;
      error = '';
      busy = '메모를 읽고 초안을 쓰고 있어요. 조금 걸려요.';
      redraw();
      try {
        made = { kind: 'ai', draft: await tools.draft(requestOf(card, memo)), memo, polished: false };
        if (plan) await plan.spend('ai_draft');
        tools.event('draft_make');
      } catch (why) {
        error = why.message;
      }
      busy = '';
      redraw();
    };
    // "더 다듬기": 누를 때만 AI를 한 번 더 불러요 (2026-11-29 카티 결정. 전에는 초안을 만들 때 저절로 불렀어요). 유료 기능 목록에 있어요
    const polish = async () => {
      const d0 = made.draft;
      error = '';
      busy = '가이드에 맞게 한 번 더 다듬고 있어요.';
      redraw();
      try {
        made = { ...made, draft: await tools.draft(requestOf(card, made.memo, { fix: d0.fix, previous: { title: d0.title, blocks: d0.blocks } })), polished: true };
      } catch (why) {
        error = why.message;                               // 처음 초안은 그대로 보여 줘요
      }
      busy = '';
      redraw();
    };
    const login = !!plan && plan.needsLogin('ai_draft');                // 서버가 잠그는 중인데 로그인 안 했어요
    const over = !login && !!plan && plan.over('ai_draft'), locked = !!plan && !plan.can('ai_draft');
    if (over && !noticed) { noticed = true; tools.event('pass_notice_show'); }
    const notify = button('유료 출시 알림 받기', 'quiet', () => {
      tools.event('pass_notify_click');                    // 누른 수만 세요. 이메일은 받지 않아요
      asked = '고마워요. 아직 준비 중이에요. 이메일은 받지 않아서, 관심 있다는 것만 숫자로 세었어요.';
      redraw();
    }, { id: 'pass-notify' });
    const pass = over && h('div', { class: 'banner pass', id: 'pass-notice' },
      h('p', { text: `무료로 써 볼 수 있는 AI 말투 초안 ${plan.FREE_AI_DRAFTS}번을 다 썼어요.` }),
      h('p', { text: '"점검 패스"는 AI 말투 초안과 AI로 확인하기를 계속 쓰는 유료 이용권이에요. 아직 준비 중이에요.' }),
      locked ? null : h('p', { text: '지금은 시험 기간이라 계속 쓸 수 있어요.' }),
      notify,
      asked && h('p', { class: 'hint', id: 'pass-asked', role: 'status', text: asked }));
    // 처음 누를 때만: 생성형 AI로 만든다고 먼저 알리고, "알겠어요"를 누르면 기억한 뒤 초안을 만들어요
    const ask = aiAsk && h('div', { class: 'banner', id: 'ai-notice', role: 'status' },
      h('p', { text: AI_NOTICE }),
      h('p', { text: '메모와 말투 카드가 AI 서비스(Anthropic)로 가요.' }),
      button('알겠어요', 'quiet', async () => { await plan.seeAiNotice(); makeAi(); }, { id: 'ai-notice-ok' }));
    const d = made && made.draft;
    const out = d && h('div', { class: 'draft-out', id: 'draft-out', 'data-kind': made.kind },
      made.kind === 'ai' ? h('p', { class: 'banner', id: 'draft-ai-mark', text: AI_MARK }) : null,
      h('p', { class: 'banner', text: '초안이에요. 내 경험으로 다듬어 올려 주세요.' }),
      made.kind === 'ai' ? h('p', { class: 'draft-progress', id: 'draft-progress', text: progressLine(d.progress) }) : null,
      d.unsure ? h('p', { class: 'hint', id: 'draft-unsure' }, h('mark', { class: 'unsure', text: '노란색' }), ` ${d.unsure}곳은 ${UNSURE}.`) : null,
      h('p', { class: 'draft-title', id: 'draft-title' }, '제목: ', d.title_unsure ? h('mark', { class: 'unsure', title: UNSURE, text: d.title }) : d.title),
      body(d),
      (() => {
        const btn = button(d.blanks ? `복사 (빈칸 ${d.blanks}개)` : '복사', 'quiet', () => { tools.event('draft_copy'); tools.copy(made.kind === 'ai' ? aiTextOf(doc, d) : textOf(d), btn, '복사했어요'); }, { id: 'draft-copy' });
        return btn;
      })(),
      made.kind === 'ai' && !made.polished && d.fix.length ? h('div', { class: 'draft-polish' },
        button('더 다듬기', 'quiet', polish, { id: 'draft-polish', disabled: !!busy || (!!plan && !plan.can('ai_polish')) }),
        h('p', { class: 'hint', text: `가이드와 덜 맞는 곳 ${d.fix.length}가지를 AI가 한 번 더 고쳐요. 누를 때만 메모와 초안이 AI 서비스로 가요.` })) : null,
      h('p', { class: 'hint', text: '빈칸(○○)과 사진 자리 표시는 글을 채운 뒤 지워 주세요. 다 쓰고 "점검하기"로 한 번 더 확인해요.' }));
    return h('details', { class: 'fold draft-box', id: 'draft-box' },
      h('summary', { text: '초안 틀 잡기' }),
      h('p', { class: 'hint', text: '겪은 일을 짧게 적으면 가이드에 맞춘 초안을 만들어요. 경험은 대신 쓰지 않아요. 메모에 없는 것은 빈칸으로 둬요.' }),
      ban ? h('p', { class: 'banner', id: 'draft-ban', text: '이 캠페인은 AI 사용이 금지돼 있어요. 뼈대와 점검만 드려요. 뼈대는 AI 없이 정해진 틀로 만들어요.' }) : null,
      fields,
      login ? h('p', { class: 'banner', id: 'draft-login', text: 'AI 말투 초안은 로그인한 뒤에 쓸 수 있어요. 오른쪽 위 "로그인"을 눌러 주세요. 가이드 뼈대는 로그인 없이 돼요.' }) : null,
      pass,
      h('div', { class: 'draft-actions' },
        button('가이드 뼈대 만들기', 'quiet', makeSkeleton, { id: 'draft-make', disabled: !!busy }),
        ban ? null : button('AI 말투 초안 만들기', 'quiet', makeAi, { id: 'draft-ai', disabled: !!busy || locked })),
      ban ? null : h('p', { class: 'hint', id: 'draft-ai-help',
        text: `AI 말투 초안을 만들면 메모와 말투 카드가 AI 서비스(Anthropic)로 전송돼요. 내 글은 보내지 않아요.${plan && !over && plan.left() != null ? ` 무료로 ${plan.left()}번 더 써 볼 수 있어요.` : ''}` }),   // left()가 null이면 제한 없음
      ask,
      busy && h('p', { class: 'banner reading', id: 'draft-busy', role: 'status', text: busy }),
      error && h('p', { class: 'field-err', id: 'draft-fail', role: 'alert', text: error }),
      out);
  }

  return { BLANK, AI_MARK, banned, memoOf, skeleton, textOf, aiTextOf, progressLine, requestOf, view, forget() { made = null; error = ''; busy = ''; aiAsk = false; } };
})();
