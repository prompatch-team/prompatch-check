// 초안 틀 잡기. 가이드 항목 + (있으면) 말투 카드로 블로거가 고쳐 쓸 초안을 만들어요 (2026-12-02 카티 결정: 메모 칸 없음).
//
// - AI 말투 초안: 서버(ai/draft.py)가 만들어요. 경험·느낌·평가 문장은 블로거가 고쳐 쓸 예시예요. "[예시] "로 시작하고 노란색으로 보여요.
//   [예시] 표시는 서버의 코드가 붙여요 (가이드 안내 문장과 말투 카드의 인사·마무리만 빼고 모두). 복사한 글에도 남아요.
// - 가이드 뼈대: 코드로만 만들어요 (AI를 부르지 않아요). 가이드에 생성형 AI 금지 항목이 있는 캠페인에서만 보여 줘요 (2026-12-02 카티 결정).
//   그때는 AI 말투 초안을 꺼요. 뼈대에는 가이드가 정한 문구, 자리 표시, 빈칸(○○)만 들어가요.
// - 메모가 없거나 모자라면 고쳐 쓸 예시를 [예시]로 표시해 제안하고, 블로거가 자기 경험으로 바꿔 쓰게 해요.
//   남은 예시 문장은 초안 점검에서 "고칠 것"으로 보여 주고(서버의 p9), 복사할 때도 한 줄 알려요.
// - 경험 메모 (없어도 돼요, 2026-12-02 저녁 카티 결정): "내 경험·느낌 메모 (선택)" 칸은 접혀 있다가 누르면 펼쳐져요. 적으면 초안이 그 경험을 살려 쓰고,
//   메모와 맞는 문장은 [예시] 없이 나와요 (맞는지는 서버의 코드가 메모와 대조해서 정해요). 적었을 때만 메모도 AI 서비스로 가요. 안 적으면 지금과 같아요.
// - 초안과 메모는 저장하지 않아요. 이 화면이 열려 있는 동안만 기억해요.
// - 네이버 화면에 자동으로 넣지 않아요. 블로거가 복사해서 직접 붙여 넣어요.
// - AI 기본법 제31조(투명성): AI 말투 초안 단추를 처음 누르면 생성형 AI로 만든다고 먼저 알려요(한 번 보면 기억).
//   AI가 만든 초안에는 화면에 늘 "AI로 만든 초안이에요"를 붙여요. 복사한 글에는 그 줄을 넣지 않고(2026-12-01 카티 결정: 그대로 올리면
//   발행 글에 남아요), 복사 단추를 누를 때 "AI로 만든 초안을 복사했어요. 내 경험으로 고쳐 쓴 뒤 올려 주세요."라고 알려요. 뼈대는 AI가 아니라 알리지 않아요.
// 상태(S)와 서버를 몰라요. 서버에 보내는 일과 복사, 생성형 AI 안내를 봤는지 기억하는 일은 받은 도구(tools)로만 해요.
// 로그인·유료 틀은 없어요 (2026-12-01에 되살리면서 뺐어요. 사용량은 서버가 IP 한도로 막아요).
'use strict';

const Draft = (() => {
  const BLANK = '○○(직접 적어 주세요)';
  const FIXED_DISCLOSURE = '본 포스팅은 업체로부터 제품 또는 서비스를 제공받아 작성했습니다.';     // fe/app.js의 협찬 문구 예시와 같아요
  // 가이드가 생성형 AI를 막는지는 조건 목록의 ai_ban 칸으로만 알아요 (2026-12-03). 판단은 가이드를 읽는 서버 코드 한 곳(ai/extract.py)에서 해요.
  // 칸이 없는 옛 저장 캠페인은 화면이 채우지 않아요 (2026-12-04): AI 초안·제목을 청할 때 서버가 가이드 글로 판단하고, 금지면 그 칸을 돌려줘요
  const BAN_NO_QUOTE = '금지로 본 문장은 못 찾았어요. 가이드를 직접 봐 주세요.';     // 걸린 문장 없이 금지로 온 캠페인
  const EXAMPLE_MARK = '[예시] ';      // 예시 문장의 맨 앞 (ai/draft.py의 EXAMPLE_MARK)
  const EXAMPLE_NOTE = '내 경험으로 바꿔 쓸 예시 문장이에요';
  const KEYWORD_KEEP = '굵은 글자는 가이드 키워드예요. 바꿔 쓸 때도 남겨 주세요.';     // [예시] 안에 키워드가 있을 때 (2026-12-02 저녁)
  // 협찬을 알리는 말 (ai/draft.py의 SPONSOR_WORDS와 같아요). 가이드 문구에 하나라도 있으면 가이드 문구 한 줄만 넣어요
  const SPONSOR_WORDS = /제공\s*받|지원\s*받|협찬|원고료|소정|무상|후원|대가|광고|파트너스|수수료/;
  const AI_NOTICE = '이 기능은 생성형 AI(Claude)로 초안을 만들어요.';
  const AI_MARK = 'AI로 만든 초안이에요.';
  const AI_COPIED = 'AI로 만든 초안을 복사했어요. 내 경험으로 고쳐 쓴 뒤 올려 주세요.';       // AI 초안을 복사할 때 띄우는 안내
  const examplesLeft = n => `예시 문장이 ${n}곳 남아 있어요. 내 경험으로 바꿔 주세요.`;      // 복사할 때 (be/engine.py의 p9와 같은 말)
  // 화면이 열려 있는 동안만 기억해요: 만든 초안(뼈대 또는 AI), 진행 글자, 생성형 AI 안내를 보여 줬는지
  let made = null, busy = '', error = '', aiAsk = false;
  let memo = '', memoOpen = false;     // 적은 경험 메모와 메모 칸을 펼쳤는지 (저장하지 않아요)
  // 가이드 확인 칸 (2026-12-04 카티 결정): AI 금지로 잡히지 않은 캠페인에서도, AI 초안·추천 제목을 만들기 전에 블로거가 가이드를 봤다고 눌러요.
  // 우리 판단이 금지를 놓칠 수 있어서예요. 이 캠페인을 보는 동안만 기억하고 저장하지 않아요 (다른 가이드·캠페인으로 가면 다시 눌러요)
  let banOk = false;
  const BAN_OK = '가이드에 AI 사용 금지가 없는지 확인했어요';
  // AI 금지 캠페인의 경고 (2026-12-04 밤 카티 결정): 금지로 잡힌 캠페인도 AI 초안·추천 제목을 막지 않아요. 단추를 누르면 금지로 본 가이드 문장과 함께
  // 먼저 경고하고, "알겠습니다"를 눌러야 만들어요. 누른 것은 이 캠페인을 보는 동안만 기억하고 저장하지 않아요 (다른 가이드·캠페인으로 가면 다시 물어요)
  let banAck = false, banAsk = false;
  const BAN_WARN = '이 캠페인은 가이드가 AI 사용을 막고 있어요.';
  const BAN_WARN_MORE = 'AI로 만든 글은 가이드에 어긋날 수 있어요. 그래도 만들려면 눌러 주세요.';
  const MEMO_MAX = 1000;               // contracts/draft-request의 memo 한도
  const hasMemo = () => !!memo.trim();
  const memoPart = () => (hasMemo() ? { memo: Array.from(memo.trim()).slice(0, MEMO_MAX).join('') } : {});
  // 무엇이 AI 서비스로 가는지: 메모를 적었을 때만 메모도 간다고 말해요
  const sentLine = () => (hasMemo() ? 'AI 말투 초안을 만들면 가이드 항목과 말투 카드, 적은 메모가 AI 서비스(Anthropic)로 전송돼요. 내 글은 보내지 않아요.'
    : 'AI 말투 초안을 만들면 가이드 항목과 말투 카드가 AI 서비스(Anthropic)로 전송돼요. 내 글은 보내지 않아요.');
  // 협찬 문구 자리 (2026-12-01, ai/draft.py의 fill_fixed와 같은 규칙): 첫 부분에 분명한 표현으로. 가이드가 맨 아래라고 했으면 맨 아래에도 넣어요
  const CLEAR_TERMS = ['제공받', '지원받', '협찬', '원고료', '소정의', '파트너스 활동'];       // be/phrases.py의 DISCLOSURE_TERMS와 같아요
  const BOTTOM_WORDS = /맨\s*(아래|밑|끝)|최?하단|마지막(?!으로)|말미|끝\s*부분|(글|본문|포스팅|원고)\s*끝/;      // be/engine.py의 BOTTOM_WORDS
  const TOP_WORDS = /맨\s*(위|앞)|최?상단|첫\s*(부분|문단|줄|머리)|서두|도입/;                                // be/engine.py의 TOP_WORDS
  const SUBHEAD = '소제목: ';        // 뼈대의 소제목 자리 (뒤에 빈칸이 붙어요. 소제목은 블로거가 지어요)

  const params = c => c.params || {};
  const of = (doc, type) => doc.conditions.filter(c => c.type === type && c.countable !== false);
  const text = (t, from) => ({ kind: 'text', text: t, parts: [{ text: t, from: [from], example: false }] });
  const place = (kind, t) => ({ kind, text: t, parts: [] });

  // 가이드가 생성형 AI를 막는지: 조건 목록의 ai_ban 칸만 읽어요. 여기서 판단하지 않아요
  const banned = doc => !!(doc && doc.ai_ban && doc.ai_ban.banned === true);
  // 금지로 본 까닭 (결정 21): 걸린 가이드 문장
  function banReason(doc) {
    const q = banned(doc) ? (doc.ai_ban.quotes || []).find(x => x && typeof x.text === 'string' && x.text.trim()) : null;
    return !banned(doc) ? '' : q ? `금지로 본 까닭: "${q.text.trim()}"` : BAN_NO_QUOTE;
  }
  // 협찬 문구 줄 → { top: 첫 문단에 넣을 줄들, bottom: 맨 아래에 넣을 줄(없으면 null) }
  function disclosureLines(doc) {
    const c = doc.conditions.find(x => x.type === 'disclosure'), p = c ? params(c) : {};
    const flat = s => String(s || '').replace(/\s+/g, '');
    const asked = String(p.phrase || '').trim();
    const said = c ? [(c.guide_quote || {}).text, ...(c.extra_quotes || []).map(q => q.text), p.after].filter(t => typeof t === 'string').join(' ') : '';
    const low = !!c && !!c.countable && p.position !== 'top' && BOTTOM_WORDS.test(said) && !TOP_WORDS.test(said);
    // '체험단'뿐인 문구는 분명한 표현이 아니에요. 그때만 고정 문구를 위에 한 줄 더 넣어요 (2026-12-02 저녁)
    const top = asked && (CLEAR_TERMS.some(t => flat(asked).includes(flat(t))) || SPONSOR_WORDS.test(asked)) ? asked : FIXED_DISCLOSURE;
    return { top: asked && asked !== top && !low ? [top, asked] : [top], bottom: low ? asked || top : null };
  }

  // 가이드 뼈대: 문단 차례, 사진·키워드·문구 자리, 소제목 자리, 빈칸. 문장은 쓰지 않아요 (AI 사용 금지 캠페인에서만 보여 줘요)
  // 소제목 자리 둘(써 본 모습과 좋았던 점 앞, 아쉬운 점 앞)과 한 줄짜리 짧은 문단으로 나눠요
  function skeleton(doc, card) {
    const blocks = [];
    const sponsor = disclosureLines(doc), head = () => text(`${SUBHEAD}${BLANK}`, 'blank');
    blocks.push({ kind: 'text', text: sponsor.top.join('\n'), parts: sponsor.top.map(t => ({ text: t, from: ['guide'], example: false })) });
    if (card && card.opening) blocks.push(text(card.opening, 'style'));
    // 키워드 자리: 가이드 횟수만큼. "하나를 골라"면 첫 키워드로 잡아요 (블로거가 바꿀 수 있어요)
    const slots = [];
    for (const c of of(doc, 'keyword_count')) {
      const p = params(c), words = (p.keywords || []).filter(Boolean), n = Number.isInteger(p.min) ? p.min : 1;
      for (const w of p.pick === 'each' ? words : words.slice(0, 1)) for (let i = 0; i < n; i++) slots.push(w);
    }
    const slot = () => (slots.length ? text(`${slots.shift()} ${BLANK}`, 'blank') : null);
    // 키워드 자리를 넣을 때: 바로 앞 글 문단에 같은 키워드가 있으면 빈칸 문단을 하나 사이에 둬요 (점검의 "같은 키워드 반복"에 걸리지 않게)
    const put = b => {
      const isSlot = b.text !== BLANK && b.text.endsWith(` ${BLANK}`) && !b.text.startsWith(SUBHEAD);
      const prev = [...blocks].reverse().find(x => x.kind === 'text');
      if (isSlot && prev && prev.text.includes(b.text.slice(0, -BLANK.length - 1))) blocks.push(text(BLANK, 'blank'));
      blocks.push(b);
    };
    blocks.push(slot() || text(BLANK, 'blank'));                       // 첫 문단: 무엇을, 왜
    const want = Math.max(...of(doc, 'photo_count').map(c => params(c).min || 0), 0);
    blocks.push(head());
    for (let i = 0; i < want; i++) {
      blocks.push(place('photo', `[사진 ${i + 1}]`));
      if (i % 2 === 1 || i === want - 1) put(slot() || text(BLANK, 'blank'));      // 사진 두 장마다 글 한 덩어리
    }
    if (!want) put(slot() || text(BLANK, 'blank'));
    blocks.push(head());                                                // 아쉬운 점은 따로 한 덩어리로
    blocks.push(text(BLANK, 'blank'));
    for (let s = slot(); s; s = slot()) put(s);
    for (const c of of(doc, 'required_phrase')) if (params(c).phrase) blocks.push(text(params(c).phrase, 'guide'));
    if (of(doc, 'video_count').length) blocks.push(place('video', '[동영상]'));
    for (const c of of(doc, 'link')) blocks.push(params(c).url ? place('link', params(c).url) : text(`링크 ${BLANK}`, 'blank'));
    if (of(doc, 'map').length) blocks.push(place('map', '[지도]'));
    const tags = [...new Set(of(doc, 'hashtag').flatMap(c => (params(c).pick === 'any' ? (params(c).tags || []).slice(0, 1) : params(c).tags || [])))];
    if (tags.length) blocks.push(text(tags.join(' '), 'guide'));
    if (card && card.closing) blocks.push(text(card.closing, 'style'));
    if (sponsor.bottom) blocks.push(text(sponsor.bottom, 'guide'));       // 맨 아래 협찬 문구는 마무리 인사보다도 뒤에 (점검기가 맨 아래로 보는 자리)
    const titleWord = ((of(doc, 'title_keyword')[0] || {}).params || {}).keywords;
    const title = titleWord && titleWord.length ? `${titleWord[0]} ${BLANK}` : BLANK;
    const draft = { title, blocks, examples: 0 };
    draft.blanks = count(draft);
    return draft;
  }
  const textOf = draft => draft.blocks.map(b => b.text).join('\n\n');
  const titleText = t => String(t).startsWith(EXAMPLE_MARK) ? h('mark', { class: 'example', title: EXAMPLE_NOTE, text: t }) : t;
  const count = draft => (`${draft.title}\n${textOf(draft)}`.match(/○○/g) || []).length;

  // "가이드 항목 N개 중 M개 반영 · 남은 일: 예시 문장 K곳 바꾸기, 글 X자 더, 사진 올린 뒤 다시 점검" (초안 결과의 progress로)
  function progressLine(p) {
    const left = [p.examples ? `예시 문장 ${p.examples}곳 바꾸기` : '', p.chars_short ? `글 ${p.chars_short.toLocaleString()}자 더` : '',
      p.photos ? '사진 올린 뒤 다시 점검' : ''].filter(Boolean);
    return `가이드 항목 ${p.items}개 중 ${p.kept}개 반영 · 남은 일: ${left.join(', ') || '없음'}`;
  }
  // 서버에 보낼 초안 요청 (contracts/draft-request 0.6: 메모 없이 말투 카드와, 고치기일 때만 fix·previous)
  const requestOf = (card, more = {}) => ({ version: '0.6', style_card: card || null, ...more });

  // 가이드 키워드 (키워드 횟수 항목의 낱말. 긴 것부터 찾아요)
  const keywordsOf = doc => [...new Set(of(doc, 'keyword_count').flatMap(c => params(c).keywords || []).filter(w => typeof w === 'string' && w.trim()))]
    .sort((a, b) => b.length - a.length);
  // 예시 문장 하나: 노란색(mark), 그 안의 가이드 키워드는 굵게 (2026-12-02 저녁: 바꿔 쓰다 키워드를 지우지 않게)
  function exampleMark(text, words) {
    const at = words.length ? text.split(new RegExp(`(${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`)) : [text];
    return h('mark', { class: 'example', title: EXAMPLE_NOTE }, at.map(s => words.includes(s) ? h('strong', { class: 'keyword', text: s }) : s));
  }
  const keywordInExample = (draft, words) => draft.blocks.some(b => b.parts.some(p => p.example && words.some(w => p.text.includes(w))));

  // 초안 글: 문장을 글자로만 넣어요. 예시 문장은 노란색(mark)으로 ("[예시] " 글자도 그대로 보여요)
  function body(draft, words = []) {
    return h('div', { class: 'draft-text', id: 'draft-text' }, draft.blocks.map(b => h('p', { class: `draft-block ${b.kind}` },
      b.parts.length ? b.parts.map((p, i) => [i ? ' ' : null, p.example ? exampleMark(p.text, words) : p.text])
        : b.text)));
  }

  // 금지 캠페인의 경고 하나를 만들어요: 안내, 금지로 본 가이드 문장, "알겠습니다" (초안 칸과 추천 제목 칸이 같이 써요)
  function banWarn(doc, id, onOk) {
    return h('div', { class: 'banner', id, role: 'alert' },
      h('p', { text: BAN_WARN }), h('p', { text: banReason(doc) }), h('p', { text: BAN_WARN_MORE }),
      button('알겠습니다', 'quiet', () => { banAck = true; onOk(); }, { id: `${id}-ok` }));
  }

  // 확인 칸 하나를 만들어요. 누르면 onChange로 알려서 옆의 AI 단추를 켜고 꺼요 (초안 칸과 추천 제목 칸이 같이 써요)
  function banOkBox(id, onChange) {
    const box = h('input', { type: 'checkbox', id });
    box.checked = banOk;
    box.addEventListener('change', () => { banOk = box.checked; onChange(); });
    return h('label', { class: 'opt', for: id }, box, h('span', { text: BAN_OK }));
  }

  // 화면 (웹의 "초안 만들기" 탭, 크롬 확장의 처음 화면)
  // tools: { copy(text, button, done), draft(request) → 초안 결과, event(name), notice({ seen(), see() } 생성형 AI 안내를 봤는지. 없으면 null), guide(가이드 글) }
  function view(doc, card, tools) {
    const ban = banned(doc), notice = tools.notice;
    const redraw = () => { const old = document.getElementById('draft-box'); if (old) { const fresh = view(doc, card, tools); fresh.open = true; old.replaceWith(fresh); } };
    const makeSkeleton = () => { made = { kind: 'skeleton', draft: skeleton(doc, card) }; error = ''; tools.event('skeleton_make'); redraw(); };
    // AI 말투 초안: AI를 한 번 불러요. 가이드 항목 가운데 셀 수 있는 것은 서버의 코드가 채워요
    // 생성형 AI 사전 안내(AI 기본법): 처음 누를 때 한 번 보여 주고, 봤다는 것만 이 기기에 기억해요 (기억하는 곳은 받은 도구)
    const remembers = !!notice;
    const makeAi = async () => {
      if (!ban && !banOk) return;                         // 가이드 확인 칸을 누르기 전에는 AI를 부르지 않아요
      if (ban && !banAck) { banAsk = true; error = ''; return redraw(); }      // 금지 캠페인: 경고를 보고 "알겠습니다"를 눌러야 불러요
      banAsk = false;
      if (remembers && !notice.seen()) { aiAsk = true; error = ''; return redraw(); }
      aiAsk = false;
      error = '';
      busy = '가이드에 맞춰 초안을 쓰고 있어요. 조금 걸려요.';
      redraw();
      try {
        made = { kind: 'ai', draft: await tools.draft(requestOf(card, memoPart())), polished: false };
        tools.event('draft_make');
      } catch (why) {
        error = why.message;
      }
      busy = '';
      redraw();
    };
    // "더 다듬기": 누를 때만 AI를 한 번 더 불러요 (2026-11-29 카티 결정. 전에는 초안을 만들 때 저절로 불렀어요)
    const polish = async () => {
      const d0 = made.draft;
      error = '';
      busy = '가이드에 맞게 한 번 더 다듬고 있어요.';
      redraw();
      try {
        made = { ...made, draft: await tools.draft(requestOf(card, { ...memoPart(), fix: d0.fix, previous: { title: d0.title, blocks: d0.blocks } })), polished: true };
      } catch (why) {
        error = why.message;                               // 처음 초안은 그대로 보여 줘요
      }
      busy = '';
      redraw();
    };
    // 처음 누를 때만: 생성형 AI로 만든다고 먼저 알리고, "알겠어요"를 누르면 기억한 뒤 초안을 만들어요
    const ask = aiAsk && h('div', { class: 'banner', id: 'ai-notice', role: 'status' },
      h('p', { text: AI_NOTICE }),
      h('p', { text: hasMemo() ? '가이드 항목과 말투 카드, 적은 메모가 AI 서비스(Anthropic)로 가요.' : '가이드 항목과 말투 카드가 AI 서비스(Anthropic)로 가요.' }),
      button('알겠어요', 'quiet', async () => { await notice.see(); makeAi(); }, { id: 'ai-notice-ok' }));
    const warn = ban && banAsk && !banAck && banWarn(doc, 'ban-warn', makeAi);
    const d = made && made.draft;
    // 초안을 점검기로 본 결과 (초안 결과의 left): 잘 지킨 것이 아닌 항목만 보여 줘요. 다 됐다는 표시는 쓰지 않아요
    const left = (d && d.left) || [], n = status => left.filter(x => x.status === status).length;
    const checked = made && made.kind === 'ai' && Array.isArray(d.left) ? h('details', { class: 'fold draft-check', id: 'draft-check', open: n('missing') > 0 },
      h('summary', { text: `초안을 점검한 결과 · 고칠 것 ${n('missing')} · 직접 볼 것 ${n('hold')}` }),
      // 숫자를 우리가 정한 항목에는 결과 화면과 같은 이름표를 붙여요 (results.js의 묶음 규칙. 개수는 결과 화면처럼 상태로 세요)
      left.length ? h('ul', { class: 'draft-left' }, left.map(x => h('li', { 'data-status': x.status, 'data-rule': x.rule_id || null },
        h('strong', { text: `${x.status === 'missing' ? '고칠 것' : '직접 볼 것'} · ${x.label}` }),
        x.rule_id && typeof basisGroup === 'function' && basisGroup('principle', x) === 'ours' ? h('span', { class: 'hint', text: ' · 참고 (우리 기준)' }) : null,
        h('br'), x.note)))
        : h('p', { class: 'hint', text: '고칠 것과 직접 볼 것이 없어요.' }),
      h('p', { class: 'hint', text: '초안을 그대로 점검한 결과예요. 글을 채운 뒤 "점검하기"로 한 번 더 확인해 주세요.' })) : null;
    const out = d && h('div', { class: 'draft-out', id: 'draft-out', 'data-kind': made.kind },
      made.kind === 'ai' ? h('p', { class: 'banner', id: 'draft-ai-mark', text: AI_MARK }) : null,
      h('p', { class: 'banner', text: made.kind === 'ai' ? '노란색 [예시] 문장은 내 경험으로 바꿔 써 주세요.' : '초안이에요. 내 경험으로 채워 올려 주세요.' }),
      made.kind === 'ai' ? h('p', { class: 'draft-progress', id: 'draft-progress', text: progressLine(d.progress) }) : null,
      h('p', { class: 'draft-title', id: 'draft-title' }, '제목: ', titleText(d.title)),
      body(d, keywordsOf(doc)),
      keywordInExample(d, keywordsOf(doc)) ? h('p', { class: 'hint', id: 'draft-keyword-keep', text: KEYWORD_KEEP }) : null,
      (() => {
        // 복사하는 글은 초안 그대로예요 ("[예시]" 표시도 남아서 올리기 전에 눈에 띄어요. AI 표시 줄은 넣지 않아요).
        // AI 초안이면 복사한 뒤 안내를 단추 아래에 띄우고, 예시 문장이 남았으면 한 줄 더 알려요
        const said = h('p', { class: 'hint', id: 'draft-copied', role: 'status' });
        const still = h('p', { class: 'hint', id: 'draft-copied-examples', role: 'status' });
        const btn = button(d.blanks ? `복사 (빈칸 ${d.blanks}개)` : '복사', 'quiet', () => {
          tools.event('draft_copy');
          tools.copy(textOf(d), btn, '복사했어요');
          if (made.kind === 'ai') said.textContent = AI_COPIED;
          if (d.examples) still.textContent = examplesLeft(d.examples);
        }, { id: 'draft-copy' });
        return [btn, said, still];
      })(),
      checked,
      // 초안 아래 조언 (2026-12-02 밤): 초안을 점검한 결과의 조언 카드. 제안 제목은 누르면 위 제목과 바꿔요(이 화면 안에서만)
      made.kind === 'ai' && (d.advice || []).length ? h('details', { class: 'fold draft-advice', id: 'draft-advice' },
        h('summary', { text: `더 많이 눌리게·검색에 잘 뜨게 조언 ${d.advice.length}개` }),
        h('p', { class: 'hint', text: typeof ADVICE_LINE === 'string' ? ADVICE_LINE : '' }),
        h('ul', { class: 'tip-list' }, d.advice.map(a => h('li', { class: 'tip', 'data-advice': a.kind },
          h('strong', { text: a.label }), ' ', h('span', { class: 'hint', text: a.grade === 'A' ? 'A · 네이버 안내' : 'C · 업계 글' }), h('br'), a.note,
          typeof suggestBox === 'function' ? suggestBox(a, (t, btn) => {
            if (t.suggest.field === 'title') { made = { ...made, draft: { ...d, title: t.suggest.text } }; redraw(); }
            else tools.copy(t.suggest.text, btn, '복사했어요');
          }) : null)))) : null,
      made.kind === 'skeleton' ? h('p', { class: 'hint', id: 'draft-shape', text: '소제목 자리와 짧은 문단으로 나눠 뒀어요. 소제목은 직접 지어 주세요.' }) : null,
      made.kind === 'ai' && !made.polished && d.fix.length ? h('div', { class: 'draft-polish' },
        button('더 다듬기', 'quiet', polish, { id: 'draft-polish', disabled: !!busy }),
        h('p', { class: 'hint', text: `가이드와 덜 맞는 곳 ${d.fix.length}가지를 AI가 한 번 더 고쳐요. 누를 때만 초안${hasMemo() ? '과 메모' : ''}가 AI 서비스로 가요.` })) : null,
      h('p', { class: 'hint', text: made.kind === 'ai' ? '[예시] 문장은 내 경험으로 바꾸고, 사진 자리 표시는 사진을 넣은 뒤 지워 주세요. 다 쓰고 "점검하기"로 한 번 더 확인해요.'
        : '빈칸(○○)과 사진 자리 표시는 글을 채운 뒤 지워 주세요. 다 쓰고 "점검하기"로 한 번 더 확인해요.' }));
    return h('details', { class: 'fold draft-box', id: 'draft-box' },
      h('summary', { text: ban ? '초안 틀 잡기 · 이 캠페인은 AI 사용이 금지돼 있어요' : '초안 틀 잡기' }),     // 펼치기 전에 미리 알려요
      ban ? h('p', { class: 'banner', id: 'draft-ban', text: `${BAN_WARN} 뼈대는 AI 없이 정해진 틀로 만들어요.` })
        : h('p', { class: 'hint', text: '가이드에 맞춘 초안을 만들어요. 경험 부분은 [예시]로 채워 둬요. 내 경험으로 바꿔 써 주세요.' }),
      ban ? h('p', { class: 'hint', id: 'draft-ban-why', text: banReason(doc) }) : null,
      memoBox(),
      ban ? null : banOkBox('draft-ban-ok', () => { const b = document.getElementById('draft-ai'); if (b) b.disabled = !!busy || !banOk; }),
      h('div', { class: 'draft-actions' },
        // 뼈대는 AI 사용 금지 캠페인에서만 (2026-12-02 카티 결정). AI 초안 단추는 금지 캠페인에도 있고, 누르면 먼저 경고해요 (2026-12-04 밤)
        ban ? button('가이드 뼈대 만들기', 'quiet', makeSkeleton, { id: 'draft-make', disabled: !!busy }) : null,
        button('AI 말투 초안 만들기', ban ? 'quiet' : 'primary', makeAi, { id: 'draft-ai', disabled: !!busy || (!ban && !banOk) })),
      h('p', { class: 'hint', id: 'draft-ai-help', text: sentLine() }),
      warn,
      ask,
      busy && h('p', { class: 'banner reading', id: 'draft-busy', role: 'status', text: busy }),
      error && h('p', { class: 'field-err', id: 'draft-fail', role: 'alert', text: error }),
      out);
  }

  // "내 경험·느낌 메모 (선택)": 처음엔 접혀 있고, 누르면 펼쳐져요. 막 적어도 되는 칸 하나
  function memoBox() {
    const area = h('textarea', { id: 'draft-memo-text', class: 'paper-input memo-input', spellcheck: 'false', maxlength: String(MEMO_MAX),
      'aria-describedby': 'draft-memo-help', placeholder: '맛있었음, 직원 친절, 주차 불편' });
    area.value = memo;
    area.addEventListener('input', () => { memo = area.value; memoOpen = true; const help = document.getElementById('draft-ai-help'); if (help) help.textContent = sentLine(); });
    const box = h('details', { class: 'draft-memo', id: 'draft-memo', open: memoOpen },
      h('summary', { text: '내 경험·느낌 메모 (선택)' }),
      h('p', { class: 'hint', id: 'draft-memo-help', text: '"맛있었음, 직원 친절, 주차 불편" 정도로 짧게 적어도 돼요. 적은 경험은 [예시] 없이 초안에 살려 써요.' }),
      area);
    box.addEventListener('toggle', () => { memoOpen = box.open; });
    return box;
  }

  return { BLANK, EXAMPLE_MARK, AI_MARK, AI_COPIED, SUBHEAD, MEMO_MAX, banned, banReason, BAN_OK, banOkBox, banOk: () => banOk, BAN_WARN, banWarn, banAck: () => banAck, skeleton, disclosureLines, textOf, progressLine, requestOf, view, memoBox, sentLine,
    // forget(): 다른 가이드·캠페인으로 가면 초안을 잊어요. 적던 메모는 남겨요 (가이드를 읽어 보관함에 넣을 때도 불려서요). all이면 메모도 비워요 ("칸 비우기")
    examplesLeft, forget(all = false) { made = null; error = ''; busy = ''; aiAsk = false; banOk = false; banAck = false; banAsk = false; if (all) { memo = ''; memoOpen = false; } } };
})();
