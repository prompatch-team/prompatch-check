// 내 말투 카드 (웹과 크롬 확장 같이 써요). 본인 글 몇 개에서 말투 특징만 뽑아 이 기기 안(store.js)에 둬요.
//
// 지키는 선 (extension/README.md의 "본인 글 말투 등록"):
// - 본인 블로그의 글 화면일 때만, "지금 보는 내 글 읽기"를 누를 때만 그 글을 읽어요. 남의 글 화면에서는 버튼이 꺼져 있어요.
// - 읽은 원문은 기기 밖으로 나가지 않아요. 이 파일과 fe/style.js에는 서버로 보내는 코드가 없어요.
// - 원문은 저장하지 않아요. 카드를 만들 때까지 메모리에만 두고, 만든 뒤 버려요. 저장하는 것은 말투 카드와 내 블로그 아이디뿐이에요.
// - 붙여 넣어 등록할 때는 주인을 확인할 수 없어서 "내가 쓴 글만 넣었어요" 확인을 받아요.
// - 웹은 네이버 화면을 읽을 수 없어서 붙여 넣기만 돼요. "지금 보는 내 글 읽기"와 탭 확인은 확장(chrome.tabs가 있을 때)에서만 켜져요.
// 이 칸은 스스로 다시 그려요 (fe/app.js의 상태를 만지지 않아요).
'use strict';

// 네이버 화면 안에서 도는 함수예요 (chrome.scripting이 그대로 옮겨 넣어요). 발행된 글(보기 화면)의 본문 서식만 돌려줘요. 읽기만 해요.
// doc은 시험에서만 넘겨요.
function grabPost(doc = document) {
  const body = doc.querySelector('.se-viewer .se-main-container');
  const title = doc.querySelector('.se-viewer .se-title-text');      // 제목 습관을 모으려고 (2026-12-02 저녁). 제목 글자는 카드에 남지 않아요
  return body ? { body: body.outerHTML, title: title ? title.textContent : '' } : null;
}

const PromPatchVoice = (() => {
  const KEY = 'pp.style', ME = 'pp.me';
  const GOOD = 3, MAX = 5;            // 글 3개부터 권해요. 5개까지 받아요 (1개로도 만들 수 있지만 덜 정확해요)
  let card = null, mine = null;       // 말투 카드, 내 블로그 아이디
  let texts = [], titles = [];        // 읽은 본인 글과 그 제목(있으면). 메모리에만 있고, 카드를 만들면 비워요
  let here = { can: false, why: '' }; // 지금 탭에서 "지금 보는 내 글 읽기"를 쓸 수 있는지
  let note = '', agreed = false;
  const TABS = typeof chrome === 'object' && chrome.tabs && chrome.scripting ? chrome.tabs : null;   // 확장에서만 있어요

  // 네이버 블로그 주소 → 블로그 아이디 (못 알아보면 null). 주소만 봐요. 페이지는 읽지 않아요
  // 확인 못 한 것: 글쓰기 화면과 글 화면의 실제 주소 모양 (README의 "아직 확인하지 못한 것")
  function blogIdOf(url) {
    let u;
    try { u = new URL(url); } catch { return null; }
    if (u.hostname !== 'blog.naver.com') return null;
    const id = u.searchParams.get('blogId') || (u.pathname.split('/').filter(Boolean)[0] || '');
    return id && !id.includes('.') ? id.toLowerCase() : null;
  }
  const isPost = url => { try { const u = new URL(url); return !!u.searchParams.get('logNo') || /^\/[^/]+\/\d+\/?$/.test(u.pathname); } catch { return false; } };
  // 이 주소의 탭에서 본인 글을 읽어도 되는지 → { can, why }
  function state(url, me) {
    if (!me) return { can: false, why: '글쓰기 화면에서 먼저 한 번 "점검하기"를 눌러 주세요. 그래야 내 블로그를 알아봐요.' };
    const id = blogIdOf(url);
    if (!id || !isPost(url)) return { can: false, why: '내 블로그의 글 하나를 연 탭에서 눌러 주세요.' };
    if (id !== me) return { can: false, why: '다른 사람의 글이에요. 내 블로그 글에서만 등록할 수 있어요.' };
    return { can: true, why: '지금 보는 글은 내 블로그 글이에요.' };
  }

  const currentTab = async () => (await chrome.tabs.query({ active: true, currentWindow: true }))[0] || {};
  async function refresh() {
    if (!TABS) return;
    let url = '';
    try { url = (await currentTab()).url || ''; } catch { /* 주소를 볼 수 없는 탭 */ }
    const next = state(url, mine);
    if (next.can !== here.can || next.why !== here.why) { here = next; redraw(); }
  }
  function redraw() {
    const old = document.getElementById('voice');
    if (old) { const open = old.open; const fresh = view(); fresh.open = open; old.replaceWith(fresh); }
  }

  async function load() {
    const got = await Store.get([KEY, ME]);
    card = got[KEY] || null;
    mine = (got[ME] || {}).blogId || null;
    await refresh();
  }
  // 글쓰기 화면을 읽는 데 성공한 탭의 주소에서 내 블로그 아이디를 기억해요 (글쓰기 화면은 주인만 열 수 있어요). 기기 안에만 둬요
  async function rememberMe(url) {
    const id = blogIdOf(url);
    if (!id || id === mine) return;
    mine = id;
    await Store.set({ [ME]: { blogId: id } });
    await refresh();
  }

  // 보기 화면에서 복사한 글의 머리(카테고리·제목·프로파일·작성자·"URL 복사" 줄)와 [출처] 꼬리 줄을 빼요 (2026-12-02 저녁:
  // 카테고리 줄이 글마다 같아서 말투 카드의 "인사"로 잡혔어요). 머리는 글 맨 위 12줄 안에서만 찾아요
  const VIEW_LINES = new Set(['프로파일', '프로필', 'URL 복사 이웃추가', '본문 기타 기능', '이웃추가', '이웃추가본문 기타 기능']);
  function bodyOnly(text) {
    const lines = String(text || '').split('\n'), flat = l => l.split(/\s+/).filter(Boolean).join(' ');
    const head = lines.slice(0, 12).reduce((at, l, i) => (VIEW_LINES.has(flat(l)) || Reader.AUTHOR_DATE.test(flat(l)) ? i : at), -1);
    return lines.slice(head + 1).filter(l => !(flat(l).startsWith('[출처]') && l.includes('|작성자'))).join('\n');
  }
  function add(text, title = '') {
    text = bodyOnly(text);
    if (texts.length >= MAX) { note = `글은 ${MAX}개까지 받아요. "말투 카드 만들기"를 눌러 주세요.`; return redraw(); }
    if (!Style.measure(text).sentences) { note = '글에서 문장을 찾지 못했어요.'; return redraw(); }
    texts.push(text);
    titles.push(String(title || '').trim());            // 글과 같은 차례로 (제목이 없으면 빈 글자. 본문으로 키워드를 가려내요)
    note = `글 ${texts.length}개를 읽었어요.${texts.length < GOOD ? ` ${GOOD}개부터 더 정확해요.` : ''}`;
    redraw();
  }
  // "지금 보는 내 글 읽기": 누른 지금 한 번 더 주소를 확인하고, 본인 글일 때만 읽어요
  async function readHere() {
    let tab, frames;
    try {
      tab = await currentTab();
      here = state(tab.url || '', mine);
      if (!here.can) { note = here.why; return redraw(); }
      frames = await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: grabPost });
    } catch {
      note = '이 탭의 글은 읽지 못했어요. 글을 복사해서 아래 칸에 붙여 넣어 주세요.';
      return redraw();
    }
    const found = frames.map(f => f.result).find(Boolean);
    const got = found ? Reader.fromPaste(found.body, '') : null;
    if (!got || got.error) { note = '이 글은 읽지 못했어요. 글을 복사해서 아래 칸에 붙여 넣어 주세요.'; return redraw(); }
    add(got.request.draft_text, found.title || got.request.title);
  }
  async function make() {
    const made = Style.card(texts, titles);
    texts = [];                                           // 원문은 여기서 버려요
    titles = [];
    if (!made) { note = '글에서 문장을 찾지 못했어요.'; return redraw(); }
    card = made;
    note = '말투 카드를 만들었어요. 읽은 글은 버렸어요.';
    await Store.set({ [KEY]: card });
    redraw();
  }
  async function drop() {
    card = null;
    texts = [];
    titles = [];
    note = '';
    await Store.set({ [KEY]: null });
    redraw();
  }

  // 카드 고치기: 블로거가 보고 고칠 수 있게, 숫자와 짧은 글자 칸으로 보여 줘요
  const NUMBERS = [['sentence_length', 'median', '문장 길이 (글자)'], ['marks', 'emoji_per_100', '이모지 (문장 100개에 몇 번)'],
    ['marks', 'laugh_per_100', 'ㅋㅋ·ㅎㅎ (문장 100개에 몇 번)'], ['marks', 'exclaim_per_100', '느낌표 (문장 100개에 몇 번)']];
  function editor() {
    const field = (id, label, value, attrs = {}) => {
      const input = h('input', { id, type: 'text', autocomplete: 'off', ...attrs });
      input.value = value;
      return [input, h('div', { class: 'need' }, h('label', { for: id, text: label }), input)];
    };
    const [ends, endsRow] = field('voice-endings', '어미 버릇 (쉼표로 나눠요)', card.endings.map(e => e.form).join(', '));
    const [phrases, phrasesRow] = field('voice-phrases', `자주 쓰는 표현 (쉼표로 나눠요, 하나에 ${Style.PHRASE}자까지)`, card.phrases.join(', '));
    const [emoji, emojiRow] = field('voice-emoji', '자주 쓰는 이모지', card.marks.favorite_emoji.join(' '));
    const [opening, openingRow] = field('voice-opening', '인사', card.opening, { maxlength: String(Style.LINE) });
    const [closing, closingRow] = field('voice-closing', '마무리', card.closing, { maxlength: String(Style.LINE) });
    const numbers = NUMBERS.map(([group, key, label]) => [group, key, ...field(`voice-${key}`, label, card[group][key], { type: 'number', min: '0', inputmode: 'numeric' })]);
    const save = async () => {
      const split = (v, by) => v.split(by).map(s => s.trim()).filter(Boolean);
      const next = JSON.parse(JSON.stringify(card));
      const forms = split(ends.value, ',');
      next.endings = forms.map(f => card.endings.find(e => e.form === f) || { form: f, share: 0.1 });
      next.phrases = split(phrases.value, ',');
      next.marks.favorite_emoji = split(emoji.value, /[\s,]+/);
      next.opening = opening.value;
      next.closing = closing.value;
      for (const [group, key, input] of numbers) next[group][key] = input.value;
      card = Style.clean(next);
      note = '고친 대로 저장했어요.';
      await Store.set({ [KEY]: card });
      redraw();
    };
    return h('div', { class: 'edit-box', id: 'voice-edit' }, endsRow, phrasesRow, emojiRow, openingRow, closingRow, numbers.map(n => n[3]),
      h('div', { class: 'edit-actions' }, button('고친 대로 저장', 'quiet', save, { id: 'voice-save' })));      // 지우기는 카드 머리에 (voice-drop)
  }
  const summary = () => [`글 ${card.made_from}개로 만들었어요`, card.endings.length ? `어미 ${card.endings.slice(0, 3).map(e => e.form).join('·')}` : '',
    `문장 ${card.sentence_length.median}자쯤`, card.marks.emoji_per_100 ? '이모지 씀' : '이모지 안 씀'].filter(Boolean).join(' · ');
  // 카드를 한눈에: 지금 카드에 있는 항목을 갈래 다섯으로 묶어 작은 칩으로 보여 줘요 (2026-12-02 카티 결정. 값이 없는 칩은 "없음")
  const per100 = n => (n ? `문장 100개에 ${n}번` : '안 씀');
  function groups() {
    const m = card.marks || {}, pct = e => `${e.form} ${Math.round(e.share * 100)}%`;
    return [
      ['끝맺음', [...card.endings.slice(0, 3).map(pct), ...(card.tails || []).slice(0, 2).map(e => `끝 글자 ${pct(e)}`),
        m.period_per_100 == null ? '' : `마침표 ${per100(m.period_per_100)}`]],
      ['자주 쓰는 인사·마무리', [card.opening ? `인사: ${card.opening}` : '', card.closing ? `마무리: ${card.closing}` : '']],
      ['이모지·웃음 습관', [`이모지 ${per100(m.emoji_per_100)}`, ...(m.favorite_emoji || []),
        m.emoji_body_per_100 == null ? '' : `본문 이모지 ${per100(m.emoji_body_per_100)}`, `ㅋㅋ·ㅎㅎ ${per100(m.laugh_per_100)}`, `느낌표 ${per100(m.exclaim_per_100)}`]],
      ['문장 길이·문단', [`한 문장 ${card.sentence_length.median}자쯤`, (card.paragraph || {}).sentences_median ? `한 문단 ${card.paragraph.sentences_median}문장쯤` : '',
        (card.between_photos || {}).chars_median ? `사진 사이 ${card.between_photos.chars_median}자쯤` : '']],
      ['자주 쓰는 표현', card.phrases || []],
      ['제목 습관', titleChips()],
      ['태그 습관', tagChips()],
    ].map(([name, chips]) => [name, chips.filter(Boolean)]);
  }
  // 제목 습관 칩 (2026-12-02 저녁). 대가를 받지 않았다는 끝맺음(내돈내산 등)은 모아도 협찬 글에는 안 쓴다고 같이 적어요
  function titleChips() {
    const t = card.title;
    if (!t) return ['제목 습관을 찾지 못했어요. 제목이 있는 글로 만들면 초안 제목이 내 스타일로 나와요'];
    const often = v => (v || 0) >= 0.5;
    const got = [t.length ? `길이 ${t.length.min}~${t.length.max}자` : '',
      often(t.bracket) ? `대괄호 [ ]로 시작${(t.bracket_kinds || []).length ? ` (${t.bracket_kinds.join('·')})` : ''}` : '',
      (t.order || []).length ? `차례 ${t.order.join(' → ')}` : '',
      t.keywords ? `키워드 ${t.keywords}개 이어 붙임` : '', often(t.keyword_front) ? '키워드를 앞에' : '',
      often(t.paren_end) ? '끝에 괄호' : '', often(t.exclaim) ? '느낌표' : '', often(t.question) ? '물음표' : '',
      ...t.separators.map(s => `구분 기호 ${s}`),
      ...t.tails.map(w => (/내\s*돈\s*내\s*산/.test(w) ? `끝맺음 "${w}" (협찬 글에는 안 써요)` : `끝맺음 "${w}"`)), t.emoji >= 0.5 ? '이모지 씀' : ''].filter(Boolean);
    return [...(got.length ? got : ['눈에 띄는 습관 없음']), `제목 ${t.made_from}개에서`];      // 모은 습관이 없을 때 숫자만 덩그러니 두지 않아요
  }
  // 태그 습관 칩 (2026-12-02 밤). 초안의 태그 줄이 이 수와 모양을 따라요. 가이드 필수 태그가 먼저예요
  function tagChips() {
    const t = card.tags;
    if (!t) return ['태그 습관을 찾지 못했어요. 태그가 있는 글로 만들면 초안 태그가 내 습관을 따라요'];
    return [`보통 ${t.count}개`, t.long >= 0.5 ? '낱말을 이어 붙인 긴 태그' : '짧은 낱말 태그', t.end >= 0.5 ? '글 끝에 모아 씀' : '글 사이에 씀',
      `태그 있는 글 ${t.made_from}개에서`];
  }
  function cardView() {
    const again = () => { note = '내 글을 위 칸에 다시 붙여 넣으면 새 카드로 바꿔요.'; redraw(); const p = document.getElementById('voice-paste'); if (p) p.focus(); };
    return h('section', { class: 'voice-card', id: 'voice-card', 'aria-labelledby': 'voice-card-title' },
      h('div', { class: 'voice-card-head' },
        h('div', {}, h('h3', { id: 'voice-card-title', text: '내 말투 카드' }), h('p', { class: 'hint', id: 'voice-summary', text: summary() })),
        h('div', { class: 'voice-card-tools' }, button('다시 만들기', 'link', again, { id: 'voice-again' }), button('지우기', 'link', drop, { id: 'voice-drop' }))),
      h('div', { class: 'voice-groups' }, groups().map(([name, chips]) => h('div', { class: 'voice-group' },
        h('p', { class: 'voice-group-name', text: name }),
        h('ul', { class: 'chips' }, (chips.length ? chips : ['없음']).map(text => h('li', { class: 'chip', text })))))),
      h('details', { class: 'voice-fix' }, h('summary', { text: '카드 고치기' }), editor()));
  }

  function view() {
    const paste = h('textarea', { id: 'voice-paste', class: 'paper-input voice-paste', spellcheck: 'false', 'aria-label': '내 글 붙여 넣기',
      placeholder: '내 블로그 글 하나를 복사해서 여기에 붙여 넣으세요. 붙여 넣은 글은 화면에 보이지 않고, 말투만 세요.' });
    paste.addEventListener('paste', e => {
      e.preventDefault();                                  // 붙여 넣은 서식을 화면에 넣지 않고 분석만 해요
      if (!agreed) { note = '먼저 "내가 쓴 글만 넣었어요"에 표시해 주세요.'; return redraw(); }
      const got = Reader.fromPaste(e.clipboardData.getData('text/html'), e.clipboardData.getData('text/plain'));
      if (got.error) { note = got.error; return redraw(); }
      add(got.request.draft_text, got.request.title);
    });
    const agree = h('input', { type: 'checkbox', id: 'voice-agree' });
    agree.checked = agreed;
    agree.addEventListener('change', () => { agreed = agree.checked; });
    // 맨 위에 붙여 넣는 칸, 표시, 만들기 단추 (2026-12-02 카티 결정: 탭을 열자마자 바로 붙여 넣게). 설명은 아래로 짧게, 나머지는 "자세히"에
    return h('details', { class: 'fold voice', id: 'voice' },
      h('summary', { text: card ? '내 말투 카드' : '내 말투 카드 만들기' }),
      h('div', { class: 'voice-add' },
        TABS ? button('지금 보는 내 글 읽기', 'quiet', readHere, { id: 'voice-read', disabled: !here.can }) : null,
        TABS ? h('p', { class: 'hint', id: 'voice-here', text: here.why }) : null,
        paste,
        h('label', { class: 'opt', for: 'voice-agree' }, agree, h('span', { text: '내가 쓴 글만 넣었어요' })),
        h('div', { class: 'voice-go' },
          button('말투 카드 만들기', 'primary', make, { id: 'voice-make', disabled: !texts.length }),
          h('p', { class: 'hint', id: 'voice-note', role: 'status', text: note }))),
      card ? cardView() : null,
      h('p', { class: 'hint voice-about', text: `내 글 ${GOOD}~${MAX}개에서 말투만 세어 카드로 만들어요. 초안을 이 말투로 써요.` }),
      h('details', { class: 'voice-more' }, h('summary', { text: '자세히' }),
        h('p', { class: 'hint', text: '붙여 넣은 글은 화면에 보이지 않고, 이 기기 밖으로 나가지 않아요. 카드를 만든 뒤 버려요. 이 브라우저에는 카드만 남아요.' }),
        h('p', { class: 'hint', text: TABS ? '방법은 둘이에요. 내 블로그 글을 연 탭에서 "지금 보는 내 글 읽기"를 누르거나, 글을 복사해 붙여 넣어요.'
          : '내 블로그 글을 복사해서 위 칸에 붙여 넣어요. 글 하나씩 넣고, 다 넣으면 "말투 카드 만들기"를 눌러요.' }),
        h('p', { class: 'hint', text: '글을 보기 화면에서 복사하면 제목도 함께 와서 제목 습관을 모아요. 제목 글자는 카드에 남지 않아요.' }),
        // 웹은 파일로 내보내기·모두 지우기를 가려서 이 줄이 없어요 (2026-12-04)
        Store.web ? null : h('p', { class: 'hint', text: '보관함 파일로 내보내기에 말투 카드도 함께 들어가요.' })));
  }

  // 다른 탭으로 가거나 주소가 바뀌면 버튼을 다시 켜고 꺼요. 탭의 주소만 봐요 (페이지는 누를 때만 읽어요)
  if (TABS) {
    chrome.tabs.onActivated.addListener(() => { refresh(); });
    chrome.tabs.onUpdated.addListener((id, change) => { if (change.url || change.status === 'complete') refresh(); });
  }

  return { load, rememberMe, view, state, blogIdOf, get: () => card, pending: () => texts.length };
})();
