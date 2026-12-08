// 웹 화면의 틀 (2026-12-01 새 시안 + 피그마 에디터 개편). 웹(index.html)만 이 파일을 불러와요. 크롬 확장 패널은 불러오지 않아서 예전 모양 그대로예요.
//
// - 에디터 2열 카드(캠페인 가이드 | 내 글), 접힌 내 말투 카드, 하단 액션 2개(가이드 지켰는지 점검하기 / 초안 만들기)를 그려요.
// - 보관함 서랍과 왼쪽 메뉴는 필요할 때 열어 쓸 수 있게 두고, 기본 화면은 작성에 집중하도록 넓게 써요.
// - 그림 파일을 쓰지 않아요. 아이콘은 화면 안에 선으로 그려요 (바깥 주소를 불러오지 않아요).
// - 알림·프로필·로그인은 없어요. 서버로 보내는 코드와 저장소를 만지는 코드도 여기에 없어요.
'use strict';

const PromPatchWeb = (() => {
  let tab = 'campaign';        // campaign(캠페인 관리) | data(데이터, 지금은 가려요)
  let find = '';               // 보관함 목록의 찾는 말 (이 화면이 열려 있는 동안만)
  let fold = null;             // 휴대폰에서 펼쳐 둔 칸: null(둘 다 접음) | side(메뉴) | shelf(보관함). PC에서는 늘 둘 다 보여요
  let shelfOpen = false;       // 피그마 워크스페이스 기본: 에디터 2열에 집중하고, 보관함 서랍은 필요할 때 열어요 (app.js가 #vault를 참조하므로 DOM에는 유지)

  // 아이콘: 24칸 모눈에 선으로 (글자 색을 따라가요)
  const NS = document.querySelector('svg.brand-symbol, svg.wordmark')?.namespaceURI || 'http://www.w3.org/2000/svg';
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
  // 위쪽 탭. index.html의 <nav id="tabs">에 그려요. 탭은 지금 있는 기능으로만 이어져요.
  function tabs() {
    const nav = $('tabs');
    if (!nav) return;
    nav.replaceChildren(...[['campaign', '캠페인 관리', 'layers']].map(([id, label, name]) =>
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
  // "칸 비우기": 고른 캠페인을 내려놓고 가이드 칸과 내 글 칸(제목·본문·사진 수)을 비워요.
  function clearFields() {
    Object.assign(S, { draft: '', base: null, pasted: null, pasteInfo: null, info: null, scenario: null, extra: fresh() });
    if (typeof Draft === 'object') Draft.forget();
    forgetSaved(S.campaign);
    $('guide').focus();
  }
  // "사용 가이드": 첫 사용 안내를 다시 펼쳐요
  function openGuide() {
    S.onboarded = false;
    go('campaign');
    $('onboard').scrollIntoView({ block: 'center' });
  }
  // "캠페인 보관함": PC에서는 보관함 서랍을 열고 닫아요. 휴대폰에서는 위쪽 "보관함 N개" 단추와 같아요
  function toggleShelf(keep) {
    if (matchMedia('(max-width: 860px)').matches) return $('fold-shelf') && $('fold-shelf').click();
    shelfOpen = !shelfOpen;
    if (keep) keep(shelfOpen);
    const y = window.scrollY;
    render();
    window.scrollTo(0, y);
    const b = $('editor-vault-toggle') || $('side-vault');
    if (b) b.focus({ preventScroll: true });
  }

  // 왼쪽 메뉴 (보관함 서랍을 열었을 때 함께 표시)
  function side(p) {
    return h('aside', { class: 'web-side', id: 'side', 'aria-label': '캠페인 메뉴' },
      h('div', { class: 'side-menu' },
        item('folder', '캠페인 보관함', () => toggleShelf(p.keepShelf), { class: `side-item${shelfOpen ? ' on' : ''}`, id: 'side-vault',
          'aria-expanded': String(shelfOpen), 'aria-controls': 'vault' }),
        ONBOARD_HIDDEN ? null : [h('hr'), item('help', '사용 가이드', openGuide, { id: 'onboard-open' })]),
      Api.mock ? null : h('button', { type: 'button', class: 'side-ext', id: 'side-ext', 'aria-haspopup': 'dialog', 'aria-controls': 'get-ext',
        onclick: () => { const box = $('get-ext'); if (box) box.showModal(); } }, icon('puzzle'),
        h('span', {}, h('strong', { text: '크롬 확장 프로그램' }), h('small', { text: '글쓰기 화면 옆에서 바로 점검해요' })), icon('chevron')));
  }

  // 휴대폰에서만 보이는 단추 둘: 메뉴와 보관함을 펼치고 접어요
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

  // 캠페인 보관함 목록. 이름으로 찾고, 카드를 누르면 그 캠페인을 열어요.
  const dotted = day => String(day || '').replace(/-/g, '.');
  function shelfList() {
    const all = VAULT.all(), q = find.trim().toLowerCase();
    if (!all.length) return h('p', { class: 'hint', id: 'vault-empty', text: '아직 저장한 캠페인이 없어요. 가이드를 붙여 넣고 "보관함에 저장"을 눌러 주세요.' });
    const hit = all.filter(c => !q || c.name.toLowerCase().includes(q));
    if (!hit.length) return h('p', { class: 'hint', id: 'vault-none', text: '찾는 캠페인이 없어요.' });
    return h('ul', { class: 'shelf-list', id: 'vault-list' }, hit.map(c => h('li', { class: `shelf-card${c.id === S.campaign ? ' on' : ''}`, 'data-campaign': c.id },
      button(c.name, 'link vault-name', () => openSaved(c, true), { 'aria-pressed': String(c.id === S.campaign) }),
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
    return h('section', { class: 'shelf', id: 'vault', 'aria-labelledby': 'vault-label' },
      h('h2', { id: 'vault-label', text: '캠페인 보관함' }),
      VAULT.all().length ? [h('label', { class: 'find' }, icon('search'), search),
        h('div', { class: 'shelf-bar' }, h('span', { class: 'hint', id: 'vault-count', text: `총 ${VAULT.all().length}개` }))] : null,
      h('div', { id: 'shelf-body' }, shelfList()),
      h('p', { class: 'hint shelf-note', text: VAULT.keepNote() }));
  }

  // 에디터 상단 헤더: 대시보드 복귀, 편집 중인 캠페인 제목/마감일, 보관함 서랍 토글, 칸 비우기
  function editorHead(p) {
    const c = S.campaign && VAULT.get(S.campaign);
    const guideTitle = String(S.guide || '').split(/\r?\n/).map(line => line.trim()).find(line => line && !/^[-*#\s]+$/.test(line));
    const titleText = (c && c.name) || (guideTitle || '').replace(/^#{1,6}\s*/, '').replace(/[\[\]]/g, '').trim() || '새 캠페인 가이드';
    const dday = c && c.deadline ? Calendar.dday(c.deadline) : '';
    const dueText = c && c.deadline ? `· ${Calendar.say(c.deadline)} 마감` : '· 마감일 미정';
    return h('div', { class: 'editor-head', id: 'camp-head' },
      h('div', { class: 'editor-head-left' },
        button('← 대시보드', 'link editor-back', showDashboard, { id: 'editor-back' }),
        h('span', { class: 'editor-badge', text: '편집 중인 캠페인' }),
        h('h1', { id: 'page-title', class: 'editor-title', tabindex: '-1', text: titleText }),
        h('span', { class: 'editor-due', text: dueText }),
        dday ? h('span', { class: 'editor-dday', id: 'dday', text: dday }) : null),
      h('div', { class: 'editor-head-actions' },
        button(shelfOpen ? '보관함 닫기' : `보관함 (${VAULT.all().length})`, 'quiet editor-vault-btn', () => toggleShelf(p.keepShelf),
          { id: 'editor-vault-toggle', 'aria-expanded': String(shelfOpen), 'aria-controls': 'vault' }),
        Api.mock ? null : button('크롬 확장', 'quiet editor-ext-btn', () => { const box = $('get-ext'); if (box) box.showModal(); }, { id: 'editor-ext-btn' }),
        button('칸 비우기', 'link clear-fields', clearFields, { id: 'clear-fields' })));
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
    el.addEventListener('paste', () => setTimeout(say));
    say();
    return out;
  }
  const head = (name, id, title, must) => h('div', { class: `w-head${must ? ' must' : ''}` }, h('span', { class: 'w-ico' }, icon(name)),
    h('label', { class: 'w-title', id: `${id}-label`, for: id, text: title }));

  // 사진 수: 블로거가 직접 적는 칸
  function photoField(draft) {
    const input = h('input', { type: 'number', id: 'post-photos', class: 'num-input', min: '0', inputmode: 'numeric', 'aria-describedby': 'post-photos-help' });
    const help = h('p', { class: 'hint', id: 'post-photos-help' });
    const sync = () => {
      const counted = !!S.base && S.draft === S.pasted && S.base.input_mode === 'html' && S.base.photo_count != null;
      input.disabled = counted;
      input.value = counted ? S.base.photo_count : (S.extra.photo ?? '');
      help.textContent = counted ? '붙여 넣은 글에서 센 수예요.' : '비워 두면 결과 화면에서 물어봐요.';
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

  // 가이드 칸 (꼭 넣는 칸)
  const guideCard = p => h('section', { class: 'w-card', 'aria-labelledby': 'guide-label' },
    head('doc', 'guide', '캠페인 가이드', true),
    h('div', { class: 'w-area' }, p.guide, counter(p.guide, MAX_GUIDE, 'guide-count', v => v.replace(/\r\n?/g, '\n').length)),
    h('p', { class: 'field-err', id: 'guide-err', role: 'alert', text: fieldError('guide') }),
    VAULT.saveRow(S.campaign));

  function validateGuide() {
    S.error = null;
    if (!S.guide.trim()) { fail('가이드를 붙여 넣어 주세요.', 'guide'); return false; }
    if (S.guide.replace(/\r\n?/g, '\n').length > MAX_GUIDE) {
      fail(`가이드가 너무 길어요. ${MAX_GUIDE.toLocaleString()}자까지 점검할 수 있어요.`, 'guide');
      return false;
    }
    return true;
  }

  // 한 흐름: 가이드 | 내 글(2열), 쌓인 말투 카드(아코디언), 하단 액션 2개(가이드 지켰는지 점검하기 / 초안 만들기)
  function flow(p) {
    const inspectBtn = h('button', {
      type: 'button',
      class: 'primary ws-inspect-btn',
      id: 'check',
      'aria-describedby': 'inspect-helper-text',
      onclick: () => {
        if (!validateGuide()) return;
        if (!S.draft.trim()) return fail('내 글이 없어서 점검은 할 수 없어요. 글을 넣으면 켜져요.', 'draft');
        if (typeof askCheck === 'function') return askCheck();
        return choose();
      },
    }, icon('check'), h('span', { text: '가이드 지켰는지 점검하기' }));

    const inspectHelp = h('p', { class: 'hint action-help', id: 'inspect-helper-text' });
    const syncInspect = () => {
      const hasDraft = p.draft.value.trim().length > 0;
      inspectBtn.disabled = !hasDraft;
      inspectHelp.textContent = hasDraft
        ? '내 글이 준비됐어요. 가이드를 잘 지켰는지 바로 점검해요.'
        : '내 글이 없어서 점검은 할 수 없어요. 글을 넣으면 켜져요.';
    };
    p.draft.addEventListener('input', syncInspect);
    p.draft.addEventListener('paste', () => setTimeout(syncInspect));
    syncInspect();

    const draftBtn = h('button', {
      type: 'button',
      class: 'primary ws-draft-btn',
      id: 'make-draft-btn',
      'aria-describedby': 'draft-helper-text',
      onclick: () => {
        if (!validateGuide()) return;
        if (typeof makeDraft === 'function') return makeDraft();
        return choose();
      },
    }, h('span', { text: '초안 만들기' }));

    p.guide.addEventListener('input', () => {
      if (S.campaign) return;
      const line = p.guide.value.split(/\r?\n/).map(s => s.trim()).find(s => s && !/^[-*#\s]+$/.test(s));
      const titleEl = $('page-title');
      if (titleEl) titleEl.textContent = (line || '').replace(/^#{1,6}\s*/, '').replace(/[\[\]]/g, '').trim() || '새 캠페인 가이드';
    });

    return [
      h('div', { class: 'pair' },
        guideCard(p),
        h('section', { class: 'w-card', 'aria-labelledby': 'draft-label' },
          head('pencil', 'draft', '내 글', false),
          h('div', { class: 'w-row' }, h('label', { class: 'w-label', for: 'post-title', text: '제목' }), p.title),
          h('p', { class: 'hint', id: 'post-title-help', text: '복사할 때 제목은 안 따라와요. 적으면 같이 봐요.' }),
          h('div', { class: 'w-area' }, p.draft, counter(p.draft, MAX_DRAFT, 'draft-count', v => Array.from(v).length)),
          p.read, p.draftErr,
          photoField(p.draft))),
      p.voice,
      h('div', { class: 'go web-go ws-action-bar' },
        h('div', { class: 'ws-action-item' }, inspectBtn, inspectHelp),
        h('div', { class: 'ws-action-item' }, draftBtn,
          h('p', { class: 'hint action-help', id: 'draft-helper-text', text: '가이드에 맞춘 초안을 AI로 만들어요.' })))];
  }

  // 작업 영역
  function work(p) {
    return h('div', { class: 'work', id: 'work' },
      editorHead(p),
      S.error && S.error.where === 'top' ? h('p', { class: 'form-error', id: 'form-error', role: 'alert', tabindex: '-1', text: S.error.text }) : null,
      p.onboard,
      p.draftBox,
      flow(p),
      p.ext);
  }

  // "데이터" 탭: 보관함과 말투 카드를 파일로 옮기거나 지워요
  function dataPage() {
    return h('div', { class: 'web-page', id: 'web-data' },
      h('h1', { id: 'page-title', tabindex: '-1', text: '데이터' }),
      h('p', { class: 'lead', text: '보관함과 말투 카드는 이 브라우저 안에만 있어요. 파일로 옮기거나 지울 수 있어요.' }),
      h('section', { class: 'w-card' },
        menuOf(VAULT.files()),
        h('p', { class: 'hint', text: VAULT.keepNote() }),
        h('p', { class: 'hint', text: '내보낸 파일에는 가이드 글과 만든 초안, 메모가 들어 있어요. 다른 사람에게 보내지 마세요. 파일은 우리 서버로 가지 않아요.' })));
  }

  // 초안이 아직 없을 때 ("빠른 초안 작성" 진입 시): 가짜 초안 대신 실제 백엔드 생성으로 이어지는 빠른 가이드 입력 카드
  function draftEmpty() {
    const sample = typeof Api === 'object' && Api.scenarios ? Api.scenarios[0] : null;
    const err = h('p', { class: 'field-err', id: 'quick-draft-err', role: 'alert',
      text: Api.mock ? '현재 예시 모드예요. 실제 AI 초안을 만들려면 백엔드 서버 주소로 사이트를 열어 주세요.' : '' });
    const area = h('textarea', {
      id: 'quick-draft-guide',
      class: 'paper-input quick-draft-textarea',
      rows: '8',
      maxlength: String(MAX_GUIDE),
      spellcheck: 'false',
      placeholder: '체험단 캠페인 가이드를 붙여 넣으면 바로 AI 초안을 만들어요.',
    });
    area.value = S.guide || '';
    area.addEventListener('input', () => {
      S.guide = area.value;
      S.formPick = null;
      err.textContent = '';
    });

    const fillSample = sample ? button('샘플 가이드 채우기', 'quiet', () => {
      resetComposer();
      S.view = 'draft';
      S.guide = sample.guide || '';
      area.value = S.guide;
      err.textContent = Api.mock ? '예시 가이드를 채웠어요. 백엔드 서버 주소로 열면 실제 AI 초안을 만들어요.' : '';
      area.focus();
    }, { id: 'quick-draft-sample' }) : null;

    const createBtn = button('AI 초안 만들기', 'primary ws-draft-btn', () => {
      if (Api.mock) {
        err.textContent = '예시 모드에서는 AI 초안을 만들 수 없어요. 백엔드 서버 주소로 열어 주세요.';
        return;
      }
      if (!area.value.trim()) {
        err.textContent = '먼저 캠페인 가이드를 입력하거나 샘플 가이드를 채워 주세요.';
        area.focus();
        return;
      }
      if (area.value.replace(/\r\n?/g, '\n').length > MAX_GUIDE) {
        err.textContent = `가이드는 ${MAX_GUIDE.toLocaleString()}자까지 입력할 수 있어요.`;
        area.focus();
        return;
      }
      S.guide = area.value;
      if (typeof makeDraft === 'function') return makeDraft();
    }, { id: 'quick-draft-go' });

    return h('div', { class: 'draft-stack' },
      h('section', { class: 'draft-box quick-draft-box', id: 'draft-box', 'aria-labelledby': 'draft-box-title' },
        h('div', { class: 'draft-box-head' },
          h('h2', { id: 'draft-box-title', text: '초안' }),
          h('p', { class: 'ai-mark', id: 'draft-ai-mark', text: 'AI 초안 준비' })),
        h('p', { class: 'hint quick-draft-lead', text: '가이드를 입력하고 “AI 초안 만들기”를 누르면 말투 카드를 반영한 초안과 바꿀 곳·사진 자리가 여기에 생성돼요.' }),
        area,
        err,
        h('div', { class: 'quick-draft-actions' }, fillSample, createBtn)));
  }

  function draftCheckEmpty() {
    let cur = 'examples';
    const tabsInfo = [
      ['examples', '바꿀 곳', '생성된 초안에서 내 경험으로 바꿔 쓸 [예시] 문단과 문장 수가 여기에 표시돼요.'],
      ['photos', '사진 자리', '가이드 조건과 본문 흐름에 맞춰 추천된 사진 삽입 위치가 순서대로 표시돼요.'],
      ['manual', '직접 볼 것', '가이드 필수 조건 중 작성 후 눈으로 직접 확인해야 할 체크리스트가 표시돼요.'],
      ['recommend', '추천', '이 글을 읽을 독자 유형(PromReader)과 추천 글 방향이 표시돼요.'],
    ];
    const panel = h('div', { class: 'rtab-panel', id: 'draft-result-panel', role: 'tabpanel' });
    const tabBar = h('div', { class: 'draft-result-tabs', role: 'tablist', 'aria-label': '초안 확인 항목' });
    const paint = () => {
      const hit = tabsInfo.find(x => x[0] === cur) || tabsInfo[0];
      tabBar.replaceChildren(...tabsInfo.map(([key, label]) =>
        button(label, `result-filter-tab${cur === key ? ' active' : ''}`, () => { cur = key; paint(); },
          { role: 'tab', 'aria-selected': String(cur === key) })));
      panel.replaceChildren(
        h('h2', { id: 'draft-check-title', text: hit[1] }),
        h('p', { class: 'hint', text: hit[2] }));
    };
    paint();
    return h('section', { class: 'side-group draft-check', id: 'draft-check', 'aria-label': '초안 확인 결과 미리보기' },
      tabBar,
      panel,
      h('p', { class: 'hint', text: '초안을 생성하면 실제 분석 결과로 바로 채워져요.' }));
  }

  return {
    tabs, icon,
    shelfView: shelf,
    draftEmpty,
    draftCheckEmpty,
    tab: () => tab,
    shelf(open) { if (typeof open === 'boolean') shelfOpen = open; return shelfOpen; },
    input(p) {
      if (tab === 'data') return dataPage();
      return h('div', { class: 'web', id: 'web', 'data-open': fold, 'data-shelf': shelfOpen ? null : 'closed' }, toggles(), side(p), shelf(), work(p));
    },
  };
})();

// 랜딩 → 캠페인 대시보드 → 에디터 화면 순서로 열어요.
function refreshDashboard() {
  const list = document.getElementById('dashboard-campaign-list');
  const count = document.getElementById('dashboard-campaign-count');
  const toneCount = document.getElementById('dashboard-tone-count');
  if (!list || !count) return;

  const campaigns = typeof VAULT === 'object' && VAULT ? VAULT.all() : [];
  const query = (document.getElementById('dashboard-search')?.value || '').trim().toLowerCase();
  count.textContent = `총 ${campaigns.length}개`;
  if (toneCount) toneCount.textContent = `${typeof VOICE === 'object' && VOICE ? VOICE.list().length : 0}장`;
  const filtered = campaigns.filter(c => !query || (c.name || '').toLowerCase().includes(query));
  list.replaceChildren();

  if (!filtered.length) {
    const empty = document.createElement('p');
    empty.className = 'dashboard-empty';
    empty.textContent = campaigns.length ? '검색한 캠페인이 없어요.' : '저장한 캠페인이 없어요. 새 캠페인을 시작해 보세요.';
    list.append(empty);
    return;
  }

  for (const campaign of filtered) {
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'dashboard-campaign-card';
    const title = document.createElement('strong');
    title.textContent = campaign.name || '이름 없는 캠페인';
    const detail = document.createElement('span');
    detail.textContent = typeof VAULT.lineOf === 'function' ? VAULT.lineOf(campaign) : '가이드 점검';
    const date = document.createElement('small');
    date.textContent = campaign.deadline ? `마감 ${Calendar.say(campaign.deadline)}` : `저장 ${campaign.savedAt || ''}`;
    card.append(title, detail, date);
    card.addEventListener('click', () => {
      showApp();
      if (typeof openSaved === 'function') openSaved(campaign, false);
    });
    list.append(card);
  }
}

function showDashboard() {
  const landing = document.querySelector('.landing');
  const dashboard = document.getElementById('dashboard');
  const main = document.getElementById('main');
  if (!landing || !dashboard || !main) return;
  landing.hidden = true;
  dashboard.hidden = false;
  main.hidden = true;
  document.body.classList.remove('app-open');
  document.body.classList.add('dashboard-open');
  window.scrollTo({ top: 0, behavior: 'auto' });
  refreshDashboard();
  if (typeof VAULT === 'object' && VAULT) VAULT.load().then(refreshDashboard);
}

function showApp() {
  const landing = document.querySelector('.landing');
  const dashboard = document.getElementById('dashboard');
  const main = document.getElementById('main');
  if (!landing || !dashboard || !main) return;
  landing.hidden = true;
  dashboard.hidden = true;
  main.hidden = false;
  document.body.classList.remove('dashboard-open');
  document.body.classList.add('app-open');
  window.scrollTo({ top: 0, behavior: 'auto' });
  document.getElementById('page-title')?.focus({ preventScroll: true });
}

async function openQuickDraft() {
  showApp();
  if (typeof Draft === 'object' && Draft.has()) {
    if (typeof show === 'function') show('draft', 'draft-page-title');
    return;
  }
  if (typeof VAULT === 'object' && VAULT) {
    await VAULT.load().catch(() => {});
    const all = VAULT.all().sort((a, b) => String(b.savedAt || '').localeCompare(String(a.savedAt || '')));
    const cur = S.campaign ? VAULT.get(S.campaign) : null;
    const withDraft = (cur && VAULT.made(cur.id) ? cur : null) || all.find(c => VAULT.made(c.id));
    if (withDraft && typeof openSaved === 'function') {
      openSaved(withDraft, true);
      return;
    }
    if (!S.guide || !S.guide.trim()) {
      const recent = all[0];
      if (recent && typeof openSaved === 'function') openSaved(recent, false);
    }
  }
  if (typeof Api === 'object' && !Api.mock && S.guide && S.guide.trim() && typeof makeDraft === 'function') {
    return makeDraft();
  }
  if (typeof show === 'function') show('draft', 'draft-page-title');
}

function resetComposer() {
  if (typeof Draft === 'object' && Draft) Draft.forget();
  Object.assign(S, {
    view: 'input', guide: '', draft: '', base: null, pasted: null, scenario: null,
    pasteInfo: null, info: null, doc: null, original: null, dropped: [], form: null,
    picking: false, removed: [], request: null, readGuide: null, aiState: 'idle', aiMsg: '',
    edits: {}, gone: new Set(), formPick: null, res: null, error: null, busy: '', aiOff: '',
    tipsOpen: false, extra: { title: '', photo: null, video: null, map: null, tags: '', mine: '', mineSet: false },
    judging: false, judgeMsg: '', judged: null, last: null, changed: null, reader: null,
    draftStale: false, photo: { state: 'idle' }, photoDone: null, selected: null, campaign: null,
  });
}

function openNewCampaign() {
  resetComposer();
  showApp();
  if (typeof show === 'function') show('input', 'guide');
}

function showLanding(sectionId) {
  const landing = document.querySelector('.landing');
  const dashboard = document.getElementById('dashboard');
  const main = document.getElementById('main');
  if (!landing || !dashboard || !main) return;
  landing.hidden = false;
  dashboard.hidden = true;
  main.hidden = true;
  document.body.classList.remove('app-open', 'dashboard-open');
  window.scrollTo({ top: 0, behavior: 'auto' });
  if (sectionId) document.getElementById(sectionId)?.scrollIntoView({ block: 'start', behavior: 'smooth' });
}

document.querySelectorAll('[data-open-dashboard]').forEach(button => button.addEventListener('click', showDashboard));
document.querySelectorAll('[data-open-app]').forEach(button => button.addEventListener('click', showApp));
document.querySelector('.dashboard-tone')?.addEventListener('click', () => {
  if (typeof show === 'function') show('input', 'voice');
  const v = document.getElementById('voice');
  if (v) { v.open = true; v.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
});
document.querySelector('[data-quick-draft]')?.addEventListener('click', openQuickDraft);
document.querySelector('[data-new-campaign]')?.addEventListener('click', openNewCampaign);
document.getElementById('dashboard-search')?.addEventListener('input', refreshDashboard);
document.querySelector('[data-load-sample]')?.addEventListener('click', () => {
  const sample = typeof Api === 'object' && Api.scenarios ? Api.scenarios[0] : null;
  if (!sample || typeof S !== 'object') return openNewCampaign();
  resetComposer();
  showApp();
  const request = sample.request || {};
  Object.assign(S, {
    view: 'input', guide: sample.guide || '', draft: request.draft_text || '',
    base: null, pasted: null, pasteInfo: null, info: null, scenario: null,
    doc: null, original: null, readGuide: null, res: null, error: null,
    campaign: null, last: null, changed: null, selected: null, reader: null,
    aiState: 'idle', aiMsg: '',
    extra: { title: request.title || '', photo: request.photo_count ?? null, video: request.video_count ?? null,
      map: request.map_count ?? null, tags: '', mine: '', mineSet: false },
  });
  show('input', 'guide');
});
document.querySelectorAll('.marketing-nav a[href^="#landing-"]').forEach(link => {
  link.addEventListener('click', event => {
    event.preventDefault();
    showLanding(link.getAttribute('href').slice(1));
  });
});
