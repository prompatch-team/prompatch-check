// 웹 화면의 틀 (2026-12-01 새 시안). 웹(index.html)만 이 파일을 불러와요. 크롬 확장 패널은 불러오지 않아서 예전 모양 그대로예요.
//
// - 위쪽 탭(캠페인 관리), 왼쪽 메뉴, 가운데 캠페인 보관함 목록, 오른쪽 점검 카드를 그려요.
// - 새 기능은 없어요. 칸과 단추는 app.js가 만든 것을 받아서 자리만 잡고, 보관함 일은 vault.js에 맡겨요.
// - 그림 파일을 쓰지 않아요. 아이콘은 화면 안에 선으로 그려요 (바깥 주소를 불러오지 않아요).
// - 알림·프로필·로그인은 없어요. 서버로 보내는 코드와 저장소를 만지는 코드도 여기에 없어요.
'use strict';

const PromPatchWeb = (() => {
  let tab = 'campaign';        // campaign(캠페인 관리) | data(데이터, 지금은 가려요)
  let find = '';               // 보관함 목록의 찾는 말 (이 화면이 열려 있는 동안만)
  let fold = null;             // 휴대폰에서 펼쳐 둔 칸: null(둘 다 접음) | side(메뉴) | shelf(보관함). PC에서는 늘 둘 다 보여요
  let shelfOpen = true;        // PC에서 가운데 보관함 목록 칸을 열어 뒀는지 (2026-12-02 카티 결정). 이 브라우저에 기억하는 일은 app.js가 store.js로 해요

  // 아이콘: 24칸 모눈에 선으로 (글자 색을 따라가요)
  const NS = document.querySelector('svg.brand-symbol, svg.wordmark').namespaceURI; // 그림(SVG) 이름 공간. 현재 로고에서 얻어요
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
  // 2026-12-04 카티 결정: "데이터" 탭(파일로 내보내기·가져오기·모두 지우기)은 사이트에서 가려요. dataPage는 그대로 둬요.
  // "설정" 탭은 점검 설정 두 가지를 없애서 비어 없앴어요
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
  // "칸 비우기" (점검 카드 안, 2026-12-02: 왼쪽 메뉴의 "새 캠페인 만들기"를 옮겼어요): 고른 캠페인을 내려놓고 가이드 칸과 내 글 칸(제목·본문·사진 수)을 비워요.
  // 보관함에서 캠페인을 지울 때(forgetSaved)는 내 글을 그대로 둬요
  function clearFields() {
    Object.assign(S, { draft: '', base: null, pasted: null, pasteInfo: null, info: null, scenario: null, extra: fresh() });
    if (typeof Draft === 'object') Draft.forget();
    forgetSaved(S.campaign);
    $('guide').focus();
  }
  // "사용 가이드": 첫 사용 안내를 다시 펼쳐요 (따로 만든 안내 쪽은 없어요)
  function openGuide() {
    S.onboarded = false;
    go('campaign');
    $('onboard').scrollIntoView({ block: 'center' });
  }
  // "캠페인 보관함": PC에서는 가운데 보관함 목록 칸을 열고 닫아요. 닫으면 점검 카드가 그만큼 넓어져요. 휴대폰에서는 위쪽 "보관함 N개" 단추와 같아요
  function toggleShelf(keep) {
    if (matchMedia('(max-width: 860px)').matches) return $('fold-shelf') && $('fold-shelf').click();
    shelfOpen = !shelfOpen;
    if (keep) keep(shelfOpen);
    const y = window.scrollY;                       // 누른 뒤에도 화면이 제자리에 있게요 (show는 맨 위로 올려서 쓰지 않아요. 2026-12-06)
    render();
    window.scrollTo(0, y);
    const b = $('side-vault');
    if (b) b.focus({ preventScroll: true });
  }

  // 왼쪽 메뉴. 2026-12-04 카티 결정: 모두 지우기(vault.js의 files)는 사이트에서 가려요. vault.js와 menuOf는 그대로 둬요
  function side(p) {
    return h('aside', { class: 'web-side', id: 'side', 'aria-label': '캠페인 메뉴' },      // 결과 화면의 결과 칸(app.js의 .side)과 다른 이름이에요
      h('div', { class: 'side-menu' },
        item('folder', '캠페인 보관함', () => toggleShelf(p.keepShelf), { class: `side-item${shelfOpen ? ' on' : ''}`, id: 'side-vault',
          'aria-expanded': String(shelfOpen), 'aria-controls': 'vault' }),
        // "사용 가이드"는 가려요 (12/5 카티 결정: 새 흐름은 화면만 보고 알 수 있어서 사용 가이드를 가림). openGuide는 남겨 둬요
        ONBOARD_HIDDEN ? null : [h('hr'), item('help', '사용 가이드', openGuide, { id: 'onboard-open' })]),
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

  // 가운데: 캠페인 보관함 목록. 이름으로 찾고, 카드를 누르면 그 캠페인을 열어요. 차례는 마감 빠른 순으로 고정이에요 (2026-12-05)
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
      // 찾기 칸과 개수는 저장한 캠페인이 있을 때만 보여요 (2026-12-06: 빈 보관함에는 안내 한 줄만)
      VAULT.all().length ? [h('label', { class: 'find' }, icon('search'), search),
        h('div', { class: 'shelf-bar' }, h('span', { class: 'hint', id: 'vault-count', text: `총 ${VAULT.all().length}개` }))] : null,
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
  // 칸 머리: 그림과 이름. 긴 안내는 뺐어요 (칸 안의 흐린 글이 같은 말을 해요). 이름표는 넣었다가 뺐어요 (2026-12-06 카티 결정): 꼭 넣는 칸은 그림만 짙어요
  const head = (name, id, title, must) => h('div', { class: `w-head${must ? ' must' : ''}` }, h('span', { class: 'w-ico' }, icon(name)),
    h('label', { class: 'w-title', id: `${id}-label`, for: id, text: title }));

  // 사진 수: 블로거가 직접 적는 칸 (결과 화면의 "점검에 필요한 것"과 같은 값). 서식째 붙여 넣어서 이미 셌으면 그 수를 보여 줘요.
  // 비워 두면 모르는 것으로 둬요 (0으로 보내지 않아요)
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

  // 한 흐름 (2026-12-05 카티 결정: 점검·초안·말투 탭을 없앴어요): "만든 초안 보기"(work가 칸 위에 둬요), 가이드 | 내 글, 점검하기 줄, 쌓인 말투 카드(접힘).
  // 경험 메모는 초안 아래에서만 받아요 (2026-12-06)
  function flow(p) {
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
      h('div', { class: 'go web-go' },
        // 누르면 할 일(점검·초안)을 고르는 창이 떠요 (app.js의 choose). 이 줄은 화면 아래에 붙어 있어요
        h('button', { type: 'button', class: 'primary', id: 'check', 'aria-describedby': 'check-help', onclick: choose }, icon('check'), h('span', { text: '점검하기' })),
        h('p', { class: 'hint check-help', id: 'check-help', text: CHECK_HELP }),
        button('칸 비우기', 'link clear-fields', clearFields, { id: 'clear-fields' })),
      p.voice];
  }

  // 오른쪽: 점검 카드. p: app.js가 만든 칸과 조각들
  function work(p) {
    return h('div', { class: 'work', id: 'work' },
      h('div', { class: 'intro' },
        h('h1', { id: 'page-title', tabindex: '-1', text: '내 글, 캠페인 가이드에 맞게 작성됐을까요?' }),
        h('p', { class: 'lead', text: '가이드만 넣으면 초안을, 내 글도 넣으면 점검을 받아요.' })),
      S.error && S.error.where === 'top' ? h('p', { class: 'form-error', id: 'form-error', role: 'alert', tabindex: '-1', text: S.error.text }) : null,
      p.onboard,
      campHead(),
      p.draftBox,                                    // "만든 초안 보기"는 칸 위에 둬요 (2026-12-06: 캠페인을 다시 열면 바로 보이게)
      flow(p),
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
        h('p', { class: 'hint', text: '내보낸 파일에는 가이드 글과 만든 초안, 메모가 들어 있어요. 다른 사람에게 보내지 마세요. 파일은 우리 서버로 가지 않아요.' })));
  }

  return {
    tabs, icon,
    shelfView: shelf,          // 보관함 칸을 다시 그릴 때 (아래의 shelf(open)은 열림 값이라 이름을 갈랐어요. 전에는 같은 이름이라 칸 자리에 "true" 글자가 들어갔어요)
    tab: () => tab,
    shelf(open) { if (typeof open === 'boolean') shelfOpen = open; return shelfOpen; },      // app.js가 저장소에서 읽은 값을 넘겨요
    // 처음 화면 (app.js의 viewInput이 불러요)
    input(p) {
      if (tab === 'data') return dataPage();
      return h('div', { class: 'web', id: 'web', 'data-open': fold, 'data-shelf': shelfOpen ? null : 'closed' }, toggles(), side(p), shelf(), work(p));
    },
  };
})();

// 랜딩 → 캠페인 대시보드 → 기존 점검 화면 순서로 열어요.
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
  // 파일을 직접 열면 Api가 미리 계산한 예시만 돌려줘요. 가짜 초안을 실제 결과처럼 보여주지 않아요.
  if (typeof Api === 'object' && Api.mock) {
    S.error = { where: 'top', text: '현재 예시 모드예요. 실제 초안을 만들려면 백엔드 서버 주소로 사이트를 열어 주세요.' };
    if (typeof show === 'function') show('input', 'form-error');
    return;
  }
  // 현재 가이드가 비어 있으면 최근 캠페인을 열어 초안을 만들어요. 새 캠페인은 별도 단추에서 시작해요.
  if ((!S.guide || !S.guide.trim()) && typeof VAULT === 'object' && VAULT) {
    await VAULT.load().catch(() => {});
    const recent = VAULT.all().sort((a, b) => String(b.savedAt || '').localeCompare(String(a.savedAt || '')))[0];
    if (recent && typeof openSaved === 'function') openSaved(recent, false);
  }
  // 실제 가이드가 있으면 백엔드 초안 생성과 동의 절차로 바로 가요. 저장된 가이드가 없으면 입력 칸에서 시작해요.
  if (S.guide && S.guide.trim() && typeof makeDraft === 'function') return makeDraft();
  if (typeof show === 'function') show('input', 'guide');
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
