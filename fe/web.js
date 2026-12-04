// 웹 화면의 틀 (2026-12-01 새 시안). 웹(index.html)만 이 파일을 불러와요. 크롬 확장 패널은 불러오지 않아서 예전 모양 그대로예요.
//
// - 위쪽 탭(캠페인 관리 · 데이터 · 설정), 왼쪽 메뉴, 가운데 캠페인 보관함 목록, 오른쪽 점검 카드를 그려요.
// - 새 기능은 없어요. 칸과 단추는 app.js가 만든 것을 받아서 자리만 잡고, 보관함 일은 vault.js에 맡겨요.
// - 그림 파일을 쓰지 않아요. 아이콘은 화면 안에 선으로 그려요 (바깥 주소를 불러오지 않아요).
// - 알림·프로필·로그인은 없어요. 서버로 보내는 코드와 저장소를 만지는 코드도 여기에 없어요.
'use strict';

const PromPatchWeb = (() => {
  let tab = 'campaign';        // campaign(캠페인 관리) | data(데이터) | settings(설정)
  let find = '', sort = 'new'; // 보관함 목록의 찾는 말과 차례 (이 화면이 열려 있는 동안만)
  let fold = null;             // 휴대폰에서 펼쳐 둔 칸: null(둘 다 접음) | side(메뉴) | shelf(보관함). PC에서는 늘 둘 다 보여요
  let shelfOpen = true;        // PC에서 가운데 보관함 목록 칸을 열어 뒀는지 (2026-12-02 카티 결정). 이 브라우저에 기억하는 일은 app.js가 store.js로 해요
  let pane = 'check';          // 점검 카드 위의 탭 (2026-12-02 카티 결정): check(점검하기) | draft(초안 만들기) | voice(내 말투). 가이드 칸은 탭끼리 같이 써요

  // 아이콘: 24칸 모눈에 선으로 (글자 색을 따라가요)
  const NS = document.querySelector('svg.wordmark').namespaceURI;      // 그림(SVG) 이름 공간. 머리의 로고에서 얻어요 (주소 글자를 코드에 적지 않아요)
  const PATHS = {
    layers: ['M12 3 3 8l9 5 9-5-9-5Z', 'm3 13 9 5 9-5'],
    database: ['M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Z', 'M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6', 'M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6'],
    sliders: ['M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1', 'M15 4v4M9 10v4M17 16v4'],
    plus: ['M12 5v14M5 12h14'],
    folder: ['M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z'],
    out: ['M12 4v11', 'm7 11 5 5 5-5', 'M5 20h14'],
    into: ['M12 16V5', 'm7 9 5-5 5 5', 'M5 20h14'],
    trash: ['M4 7h16', 'M9 7V4h6v3', 'M6 7l1 13h10l1-13', 'M10 11v6M14 11v6'],
    help: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z', 'M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7', 'M12 17h.01'],
    play: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z', 'm10 8.5 5 3.5-5 3.5Z'],
    external: ['M14 4h6v6', 'M20 4l-9 9', 'M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4'],
    search: ['M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z', 'm20 20-4-4'],
    doc: ['M7 3h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z', 'M14 3v5h5', 'M9 13h6M9 17h6'],
    pencil: ['M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19l-4 1Z', 'm14 7 3 3'],
    image: ['M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z', 'm4 16 4.5-4.5 4 4 2.5-2.5 5 5', 'M15 9h.01'],
    check: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z', 'm8 12 3 3 5-6'],
    chevron: ['m9 6 6 6-6 6'],
    puzzle: ['M9 4h3a2 2 0 1 1 4 0h3v5a2 2 0 1 0 0 4v6h-5a2 2 0 1 0-4 0H5v-5a2 2 0 1 1 0-4V4Z'],
    dots: ['M12 6h.01M12 12h.01M12 18h.01'],
  };
  function icon(name) {
    const svg = document.createElementNS(NS, 'svg');
    const attrs = { viewBox: '0 0 24 24', width: '20', height: '20', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.8',
      'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true', focusable: 'false', class: `ico ico-${name}` };
    for (const [k, v] of Object.entries(attrs)) svg.setAttribute(k, v);
    for (const d of PATHS[name]) {
      const path = document.createElementNS(NS, 'path');
      path.setAttribute('d', d);
      svg.append(path);
    }
    return svg;
  }
  const item = (name, label, onclick, attrs = {}) => h('button', { type: 'button', class: 'side-item', onclick, ...attrs }, icon(name), h('span', { text: label }));

  function go(id) {
    tab = id;
    show('input', 'page-title');
  }
  // 위쪽 탭. index.html의 <nav id="tabs">에 그려요. 탭 셋은 지금 있는 기능으로만 이어져요
  function tabs() {
    const nav = $('tabs');
    if (!nav) return;
    nav.replaceChildren(...[['campaign', '캠페인 관리', 'layers'], ['data', '데이터', 'database'], ['settings', '설정', 'sliders']].map(([id, label, name]) =>
      h('button', { type: 'button', class: `tab${tab === id ? ' on' : ''}`, 'aria-current': tab === id ? 'page' : null, 'data-tab': id, onclick: () => go(id) },
        icon(name), h('span', { text: label }))));
  }

  // 보관함의 파일 단추(vault.js가 만든 것)를 메뉴 모양으로: 아이콘을 붙여요. 하는 일은 그대로예요
  function menuOf(files) {
    for (const [id, name] of [['vault-export', 'out'], ['vault-import', 'into'], ['vault-clear', 'trash']]) {
      const b = files.querySelector(`#${id}`);
      if (b) { b.className = 'side-item'; b.prepend(icon(name)); }
    }
    return files;
  }
  // "칸 비우기" (점검 카드 안, 2026-12-02: 왼쪽 메뉴의 "새 캠페인 만들기"를 옮겼어요): 고른 캠페인을 내려놓고 가이드 칸과 내 글 칸(제목·본문·사진 수)을 비워요.
  // 보관함에서 캠페인을 지울 때(forgetSaved)는 내 글을 그대로 둬요
  function clearFields() {
    Object.assign(S, { draft: '', base: null, pasted: null, pasteInfo: null, info: null, scenario: null, extra: fresh() });
    if (typeof Draft === 'object') Draft.forget(true);        // 적던 경험 메모도 비워요
    forgetSaved(S.campaign);
    $('guide').focus();
  }
  // "사용 가이드": 첫 사용 안내를 다시 펼쳐요 (따로 만든 안내 쪽은 없어요)
  function openGuide() {
    S.onboarded = false;
    go('campaign');
    $('onboard').scrollIntoView({ block: 'center' });
  }
  // "예시로 해 보기": 미리 만들어 둔 예시 가이드 항목과 지어낸 글로 바로 결과를 보여 줘요. AI를 부르지 않아요 (app.js의 runSample)
  function trySample() {
    const s = (typeof MOCK === 'object' && MOCK.scenarios || [])[0];
    if (s) runSample(s);
  }

  // "캠페인 보관함": PC에서는 가운데 보관함 목록 칸을 열고 닫아요. 닫으면 점검 카드가 그만큼 넓어져요. 휴대폰에서는 위쪽 "보관함 N개" 단추와 같아요
  function toggleShelf(keep) {
    if (matchMedia('(max-width: 860px)').matches) return $('fold-shelf') && $('fold-shelf').click();
    shelfOpen = !shelfOpen;
    if (keep) keep(shelfOpen);
    show('input');
    const b = $('side-vault');
    if (b) b.focus({ preventScroll: true });
  }

  function side(p) {
    const files = VAULT.files();
    for (const id of ['vault-export', 'vault-import', 'vault-file']) { const x = files.querySelector(`#${id}`); if (x) x.remove(); }
    return h('aside', { class: 'web-side', id: 'side', 'aria-label': '캠페인 메뉴' },      // 결과 화면의 결과 칸(app.js의 .side)과 다른 이름이에요
      h('div', { class: 'side-menu' },
        item('folder', '캠페인 보관함', () => toggleShelf(p.keepShelf), { class: `side-item${shelfOpen ? ' on' : ''}`, id: 'side-vault',
          'aria-expanded': String(shelfOpen), 'aria-controls': 'vault' }),
        menuOf(files),
        h('hr'),
        item('help', '사용 가이드', openGuide, { id: 'onboard-open' }),
        item('play', '예시로 해 보기', trySample, { id: 'try-sample' })),
      // 예시 모드(파일로 연 화면)에는 받을 확장이 없어요
      Api.mock ? null : h('button', { type: 'button', class: 'side-ext', id: 'side-ext', 'aria-haspopup': 'dialog', 'aria-controls': 'get-ext',
        onclick: () => { const box = $('get-ext'); if (box) box.showModal(); } }, icon('puzzle'),
        h('span', {}, h('strong', { text: '크롬 확장 프로그램' }), h('small', { text: '글쓰기 화면 옆에서 바로 점검해요' })), icon('chevron')));
  }

  // 휴대폰에서만 보이는 단추 둘: 메뉴와 보관함을 펼치고 접어요 (2026-12-02 카티 결정: 가이드 | 내 글 칸과 점검하기를 먼저 보여 줘요)
  function toggles() {
    const set = which => {
      fold = fold === which ? null : which;
      const web = $('web');
      if (fold) web.dataset.open = fold; else delete web.dataset.open;
      for (const b of web.querySelectorAll('.web-toggles button')) b.setAttribute('aria-expanded', String(b.dataset.fold === fold));
    };
    const one = (which, name, label, controls) => h('button', { type: 'button', class: 'quiet', id: `fold-${which}`, 'data-fold': which, 'aria-expanded': String(fold === which),
      'aria-controls': controls, onclick: () => set(which) }, icon(name), h('span', { text: label }));
    return h('div', { class: 'web-toggles' }, one('side', 'sliders', '메뉴', 'side'), one('shelf', 'folder', `보관함 ${VAULT.all().length}개`, 'vault'));
  }

  // 가운데: 캠페인 보관함 목록. 이름으로 찾고, 차례를 바꾸고, 카드를 누르면 그 캠페인을 열어요
  const dotted = day => String(day || '').replace(/-/g, '.');
  function shelfList() {
    const all = VAULT.all(), q = find.trim().toLowerCase();
    if (!all.length) return h('p', { class: 'hint', id: 'vault-empty', text: '아직 저장한 캠페인이 없어요. 가이드를 붙여 넣고 "보관함에 저장"을 눌러 주세요.' });
    const hit = all.filter(c => !q || c.name.toLowerCase().includes(q));
    if (sort === 'new') hit.sort((a, b) => (a.savedAt < b.savedAt ? 1 : a.savedAt > b.savedAt ? -1 : 0));      // VAULT.all()은 마감 빠른 차례예요
    if (!hit.length) return h('p', { class: 'hint', id: 'vault-none', text: '찾는 캠페인이 없어요.' });
    return h('ul', { class: 'shelf-list', id: 'vault-list' }, hit.map(c => h('li', { class: `shelf-card${c.id === S.campaign ? ' on' : ''}`, 'data-campaign': c.id },
      button(c.name, 'link vault-name', () => openSaved(c), { 'aria-pressed': String(c.id === S.campaign) }),
      h('span', { class: 'shelf-day', text: [dotted(c.savedAt), c.deadline ? `마감 ${Calendar.dday(c.deadline)}` : '마감일 모름'].join(' · ') }),
      h('details', { class: 'shelf-more' },
        h('summary', { 'aria-label': `${c.name}: 마감일 고치기, 캘린더, 지우기` }, icon('dots')),
        VAULT.tools(c)))));
  }
  const redrawList = () => { const body = $('shelf-body'); if (body) body.replaceChildren(shelfList()); };
  function shelf() {
    const search = h('input', { type: 'search', id: 'vault-find', class: 'find-input', placeholder: '캠페인 검색', 'aria-label': '캠페인 검색', autocomplete: 'off' });
    search.value = find;
    search.addEventListener('input', () => { find = search.value; redrawList(); });
    const order = h('select', { id: 'vault-sort', 'aria-label': '보관함 차례' }, h('option', { value: 'new', text: '최신순' }), h('option', { value: 'due', text: '마감 빠른 순' }));
    order.value = sort;
    order.addEventListener('change', () => { sort = order.value; redrawList(); });
    return h('section', { class: 'shelf', id: 'vault', 'aria-labelledby': 'vault-label' },
      h('h2', { id: 'vault-label', text: '캠페인 보관함' }),
      h('p', { class: 'hint', text: '저장한 캠페인을 관리하세요.' }),
      h('label', { class: 'find' }, icon('search'), search),
      h('div', { class: 'shelf-bar' }, order, h('span', { class: 'hint', id: 'vault-count', text: `총 ${VAULT.all().length}개` })),
      h('div', { id: 'shelf-body' }, shelfList()),
      h('p', { class: 'hint shelf-note', text: VAULT.keepNote() }));
  }

  // 고른 캠페인의 머리: 이름, 마감일과 주요 항목, D-day. 마감일 고치기·캘린더·지우기는 보관함 카드의 점 셋에 있어요
  function campHead() {
    const c = S.campaign && VAULT.get(S.campaign);
    if (!c) return null;
    const dday = Calendar.dday(c.deadline);
    return h('div', { class: 'camp-head', id: 'camp-head' },
      h('div', {}, h('p', { class: 'camp-name', text: c.name }), h('p', { class: 'hint', text: VAULT.lineOf(c) })),
      dday ? h('p', { class: 'dday', id: 'dday' }, h('small', { text: '리뷰 마감까지' }), dday) : null);
  }

  // 글자 수 표시: 점검할 때 세는 법과 같게 세요 (가이드는 글자 단위 길이, 내 글은 한 글자씩)
  function counter(el, max, id, size) {
    const out = h('span', { class: 'count', id, 'aria-hidden': 'true' });
    const say = () => {
      const n = size(el.value);
      out.textContent = `${n.toLocaleString()} / ${max.toLocaleString()}`;
      out.classList.toggle('over', n > max);
    };
    el.addEventListener('input', say);
    el.addEventListener('paste', () => setTimeout(say));          // 붙여 넣기는 app.js가 칸을 채운 뒤에 세요
    say();
    return out;
  }
  const head = (name, id, title, help) => h('div', { class: 'w-head' }, h('span', { class: 'w-ico' }, icon(name)),
    h('div', {}, h('label', { class: 'w-title', id: `${id}-label`, for: id, text: title }), h('p', { class: 'hint', id: `${id}-help`, text: help })));

  // 사진 수: 블로거가 직접 적는 칸 (결과 화면의 "점검에 필요한 것"과 같은 값). 서식째 붙여 넣어서 이미 셌으면 그 수를 보여 줘요.
  // 비워 두면 모르는 것으로 둬요 (0으로 보내지 않아요)
  function photoField(draft) {
    const input = h('input', { type: 'number', id: 'post-photos', class: 'num-input', min: '0', inputmode: 'numeric', 'aria-describedby': 'post-photos-help' });
    const help = h('p', { class: 'hint', id: 'post-photos-help' });
    const sync = () => {
      const counted = !!S.base && S.draft === S.pasted && S.base.input_mode === 'html' && S.base.photo_count != null;
      input.disabled = counted;
      input.value = counted ? S.base.photo_count : (S.extra.photo ?? '');
      help.textContent = counted ? '붙여 넣은 글에서 센 수예요.' : '서식째 붙여 넣으면 세어 드려요. 비워 두면 결과 화면에서 물어봐요.';
    };
    input.addEventListener('input', () => {
      const n = input.value === '' ? NaN : Math.floor(Number(input.value));
      S.extra.photo = Number.isFinite(n) && n >= 0 ? n : null;
    });
    draft.addEventListener('paste', () => setTimeout(sync));
    draft.addEventListener('input', sync);
    sync();
    return h('div', { class: 'photo-field' }, icon('image'), h('label', { for: 'post-photos', text: '사진 수' }), input, h('span', { text: '장' }), help);
  }

  // 가이드 칸 바로 아래 "이 가이드로 초안 틀 잡기": 가이드 칸에 글이 있으면 보여요 (저장하지 않았어도). 누르면 초안 칸으로 내려가며 펼쳐요
  function draftGo(guide) {
    const go = h('button', { type: 'button', class: 'quiet draft-go', id: 'draft-go', hidden: !S.guide.trim(), onclick: () => openDraftArea() },
      icon('pencil'), h('span', { text: '이 가이드로 초안 틀 잡기' }));
    guide.addEventListener('input', () => { go.hidden = !guide.value.trim(); });
    return go;
  }

  // 점검 카드 위의 탭 (2026-12-02 카티 결정): 점검하기 | 초안 만들기 | 내 말투. 누르면 그 탭만 보이고 맨 위로 가요
  const PANES = [['check', '점검하기', 'check'], ['draft', '초안 만들기', 'pencil'], ['voice', '내 말투', 'sliders']];
  function setPane(id) {
    pane = id;
    show('input');
    const tab = $(`pane-${id}`);
    if (tab) tab.focus({ preventScroll: true });
  }
  const tabsRow = () => h('div', { class: 'panes', role: 'tablist', 'aria-label': '할 일 고르기' }, PANES.map(([id, label, name]) =>
    h('button', { type: 'button', role: 'tab', class: `pane-tab${pane === id ? ' on' : ''}`, id: `pane-${id}`, 'aria-selected': String(pane === id),
      onclick: () => setPane(id) }, icon(name), h('span', { text: label }))));
  const opened = box => { if (box && box.tagName === 'DETAILS') box.open = true; return box; };
  // 초안 탭: 가이드를 읽어 둔 캠페인이면 초안 칸을 펼쳐 보여 주고, 아니면 "AI 초안 만들기" 단추 하나.
  // 단추 하나로 가이드 읽기(보관함 저장)와 초안 만들기까지 이어서 해요 (처음 한 번은 생성형 AI 안내가 먼저 떠요. AI 금지 캠페인은 경고가 먼저)
  function draftStart(p) {
    if (p.draftBox && p.draftBox.id === 'draft-box') return opened(p.draftBox);
    const go = () => openDraftArea(() => { const b = $('draft-ai'); if (b) b.click(); });      // 초안 칸의 AI 단추와 같아요: 금지 캠페인은 경고, 확인 칸을 안 눌렀으면 그대로 (2026-12-04 밤)
    return [p.draftBox,                               // 가이드를 고쳐서 닫았으면 "가이드가 바뀌었어요" 한 줄
      h('section', { class: 'w-card draft-start', id: 'draft-start', 'aria-labelledby': 'draft-start-title' },
        h('h2', { class: 'w-title', id: 'draft-start-title', text: '이 가이드로 초안 만들기' }),
        h('p', { class: 'hint', text: '가이드에 맞춘 초안을 만들어요. 경험 부분은 [예시]로 채워 둬요. 내 경험으로 바꿔 써 주세요.' }),
        Draft.memoBox(),                              // 경험 메모 (선택). 초안 칸과 같은 메모를 써요 (2026-12-02 저녁)
        h('button', { type: 'button', class: 'primary', id: 'draft-start-go', onclick: go }, icon('pencil'), h('span', { text: 'AI 초안 만들기' })),
        h('p', { class: 'hint', text: '가이드를 읽어 보관함에 저장한 뒤 초안을 만들어요.' }),
        h('p', { class: 'hint', id: 'draft-ai-help', text: Draft.sentLine() }))];
  }

  // 가이드 칸: 점검하기 탭과 초안 만들기 탭이 같은 칸(p.guide)을 써요 (한 번 붙여 넣으면 두 탭 모두에서 보여요). 한 번에 한 탭만 그려요
  const guideCard = (p, below) => h('section', { class: 'w-card', 'aria-labelledby': 'guide-label' },
    head('doc', 'guide', '캠페인 가이드', '캠페인 페이지의 가이드를 처음부터 끝까지 붙여 넣으세요.'),
    h('div', { class: 'w-area' }, p.guide, counter(p.guide, MAX_GUIDE, 'guide-count', v => v.replace(/\r\n?/g, '\n').length)),
    h('p', { class: 'field-err', id: 'guide-err', role: 'alert', text: fieldError('guide') }),
    VAULT.saveRow(S.campaign),
    below);

  // 점검하기 탭: 가이드 | 내 글, 점검하기 줄
  function checkPane(p) {
    return [
      h('div', { class: 'pair' },
        guideCard(p, draftGo(p.guide)),
        h('section', { class: 'w-card', 'aria-labelledby': 'draft-label' },
          head('pencil', 'draft', '내 글', '블로그 글의 제목과 본문을 붙여 넣으세요.'),
          h('label', { class: 'w-label', for: 'post-title', text: '제목' }), p.title,
          h('p', { class: 'hint', id: 'post-title-help', text: '글쓰기 화면에서 복사하면 제목이 안 따라와요. 적어 주시면 제목도 봐요.' }),
          h('label', { class: 'w-label', for: 'draft', text: '본문' }),
          h('div', { class: 'w-area' }, p.draft, counter(p.draft, MAX_DRAFT, 'draft-count', v => Array.from(v).length)),
          p.read, p.draftErr,
          photoField(p.draft))),
      h('div', { class: 'go web-go' },
        h('button', { type: 'button', class: 'primary', id: 'check', onclick: () => start() }, icon('check'), h('span', { text: '점검하기' })),
        // 이 스위치는 내 글을 AI 서비스로 보내는 스위치예요. 무엇이 가는지를 스위치 옆에 꼭 적어요 (웹에서는 글만 가요. 사진은 확장에서만 가요)
        h('label', { class: 'opt use-ai', for: 'use-ai' }, p.useAi, h('span', {},
          h('strong', { text: '세부 항목까지 함께 점검하기' }), h('br'),
          '세기 어려운 항목을 AI로 확인해요. 켜면 내 글이 AI 서비스(Anthropic)로 전송돼요. 결과는 참고용이에요.',
          Api.mock ? h('em', { text: ' 예시 모드에서는 쓸 수 없어요.' }) : null)),
        // 점검 설정: 이 줄에서 바로 펼쳐요 (위쪽 "설정" 탭에도 같은 두 가지가 있어요)
        h('details', { class: 'settings web-settings', id: 'settings' },
          h('summary', {}, icon('sliders'), h('span', { text: '점검 설정' }), icon('chevron')), p.options),
        button('칸 비우기', 'link clear-fields', clearFields, { id: 'clear-fields' })),
      p.samples];
  }

  // 오른쪽: 점검 카드. p: app.js가 만든 칸과 조각들. 위쪽 탭으로 점검하기 | 초안 만들기 | 내 말투를 나눠요
  function work(p) {
    return h('div', { class: 'work', id: 'work' },
      h('div', { class: 'intro' },
        h('h1', { id: 'page-title', tabindex: '-1', text: '내 글, 캠페인 가이드에 맞게 작성됐을까요?' }),
        h('p', { class: 'lead', text: '캠페인 가이드와 내 글을 비교해 빠진 것과 고칠 곳을 확인하세요. 초안은 가이드에 맞춰 만들고, 경험 부분은 [예시]로 채워 둬요.' })),
      S.error && S.error.where === 'top' ? h('p', { class: 'form-error', id: 'form-error', role: 'alert', tabindex: '-1', text: S.error.text }) : null,
      p.onboard,
      campHead(),
      tabsRow(),
      pane === 'draft' ? h('div', { class: 'pair draft-pane', id: 'draft-area' }, guideCard(p, null), h('div', { class: 'draft-side' }, draftStart(p)))
        : pane === 'voice' ? h('div', { class: 'voice-pane', id: 'voice-area' }, opened(p.voice))
          : checkPane(p),
      p.ext);                                         // 크롬 확장 설치 창 (왼쪽 메뉴의 카드를 누르면 떠요)
  }

  // "데이터" 탭: 보관함과 말투 카드를 파일로 옮기거나 지워요 (지금 있는 기능 셋)
  function dataPage() {
    return h('div', { class: 'web-page', id: 'web-data' },
      h('h1', { id: 'page-title', tabindex: '-1', text: '데이터' }),
      h('p', { class: 'lead', text: '보관함과 말투 카드는 이 브라우저 안에만 있어요. 파일로 옮기거나 지울 수 있어요.' }),
      h('section', { class: 'w-card' },
        menuOf(VAULT.files()),
        h('p', { class: 'hint', text: VAULT.keepNote() }),
        h('p', { class: 'hint', text: '내보낸 파일에는 가이드 글이 들어 있어요. 다른 사람에게 보내지 마세요. 파일은 우리 서버로 가지 않아요.' })));
  }
  // "설정" 탭: 점검 설정 (지금 있는 두 가지)
  function settingsPage(p) {
    return h('div', { class: 'web-page', id: 'web-settings' },
      h('h1', { id: 'page-title', tabindex: '-1', text: '설정' }),
      h('p', { class: 'lead', text: '점검할 때 쓰는 설정이에요. 기본값 그대로 써도 돼요.' }),
      h('section', { class: 'w-card settings', id: 'settings' }, h('h2', { text: '점검 설정' }), p.options,
        button('캠페인 관리로 돌아가기', 'quiet', () => go('campaign'), { id: 'settings-back' })));
  }

  return {
    tabs, shelf, icon,
    tab: () => tab,
    pane(id) { if (id) pane = id; return pane; },
    shelf(open) { if (typeof open === 'boolean') shelfOpen = open; return shelfOpen; },      // app.js가 저장소에서 읽은 값을 넘겨요    // app.js의 openDraftArea가 "초안 만들기" 탭으로 옮길 때 써요
    // 처음 화면 (app.js의 viewInput이 불러요)
    input(p) {
      if (tab === 'data') return dataPage();
      if (tab === 'settings') return settingsPage(p);
      return h('div', { class: 'web', id: 'web', 'data-open': fold, 'data-shelf': shelfOpen ? null : 'closed' }, toggles(), side(p), shelf(), work(p));
    },
  };
})();
