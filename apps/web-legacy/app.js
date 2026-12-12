// 화면. 처음에는 "가이드"(꼭), "내 글"(있으면) 두 칸이 보여요 (2026-12-05: 점검·초안·말투 탭을 하나로 합쳤어요).
// 화면은 입력 → 결과 둘이에요. 할 일("가이드 지켰는지 점검하기"는 내 글이 있을 때만, "초안 만들기")은 화면 아래 막대의 두 단추로 골라요
// (2026-12-07 카티 결정. 12/6에는 입력 화면 위에 뜨는 창에서 골랐어요). 고른 뒤의 확인은 가운데 창으로 하나씩 물어요.
// 화면마다 할 일 단추는 아래 막대에, 결과의 묶음은 칩에 있어요 (칩을 누르면 그 묶음만 보여요. results.js의 groupChips).
// 결과 화면에는 "입력으로 돌아가기"가 있고, 적은 가이드와 글은 그대로예요.
// 점검 결과는 원고 위에 빨간 표시와 여백 메모를 단 "교정지"로 보여 줘요.
//
// - 원고를 읽어 오는 부분은 reader.js, 결과를 그리는 부분은 results.js예요. 이 파일은 상태와 흐름만 맡아요.
// - 붙여 넣은 글은 글자(textContent, value)로만 화면에 써요. 서식(HTML)으로 넣지 않고, 사진을 불러오지 않아요.
// - 서버와 만나는 곳은 api.js뿐이에요. 이 파일에는 요청을 보내는 코드가 없어요.
// - 점검 결과는 무엇이 빠졌고 어디인지까지만 보여 줘요. 초안(draft.js)은 가이드와 말투 카드로 만들고, 경험 부분은 [예시]로 채워서 블로거가 자기 경험으로 바꿔 써요 (2026-12-02). 예전: 블로거의 메모와 말투로만 제안하고,
//   메모에 없는 경험·평가는 만들지 않아요. 블로거가 직접 고쳐 써요.
'use strict';

const $ = id => document.getElementById(id);
const clone = v => JSON.parse(JSON.stringify(v));

// 대가성 문구 예시: 고정 문구예요. AI가 만들지 않아요.
const DISCLOSURE_EXAMPLE = '본 포스팅은 업체로부터 제품 또는 서비스를 제공받아 작성했습니다.';
const MAX_GUIDE = 20000, MAX_DRAFT = 60000;          // be/server.py의 한도와 같아요. 보내기 전에 먼저 알려 줘요
const FORMS = { reviewplace: '리뷰플레이스', revu: '레뷰', gangnam: '강남맛집', reviewnote: '리뷰노트' };
// "바꾸기"에서 고를 수 있는 형식. 일반 가이드는 고정 칸을 읽지 않고 AI와 문장 규칙으로만 읽어요
const FORM_CHOICES = [['revu', '레뷰'], ['gangnam', '강남맛집'], ['reviewplace', '리뷰플레이스'], ['reviewnote', '리뷰노트'], ['general', '일반']];
const shownForm = form => (form && FORMS[form] ? form : null);
const TYPE = {
  title_keyword: '제목 키워드', keyword_count: '본문 키워드', length: '글자 수', photo_count: '사진 수',
  video_count: '동영상', link: '링크', map: '지도', hashtag: '해시태그', exact_phrase: '이름 표기',
  banned_terms: '쓰면 안 되는 말', required_phrase: '꼭 넣을 문구', disclosure: '협찬 문구',
  outside_draft: '글 밖에서 확인', judgment: '직접 볼 것',
};
const UNIT = { keyword_count: '회', length: '자', photo_count: '장', video_count: '개', link: '개' };
// mineSet: "키워드 보기"의 다시 세기를 눌렀는지 (누르기 전에만 제품 이름을 채워 둬요)
const fresh = () => ({ title: '', photo: null, video: null, map: null, tags: '', mine: '', mineSet: false });
// 크롬 확장(extension/panel.js)에서만 있어요: "점검하기"를 누른 그때, 편집 중인 글을 읽어 오는 함수. 웹에서는 null이라 붙여 넣기로 받아요
const SOURCE = typeof PromPatchSource === 'function' ? PromPatchSource : null;
// 캠페인 보관함(vault.js): 가이드와 읽은 항목을 이 기기 안(store.js)에 둬요. 내 글은 넣지 않아요. 웹과 확장 같이 써요
const VAULT = typeof PromPatchVault === 'object' ? PromPatchVault : null;
// 내 말투 카드(voice.js): 점검이나 초안을 고를 때 내 글이 있으면 그 글에서 말투만 세어 한 장씩 쌓아요. 이 기기 안에만 둬요 (2026-12-05)
const VOICE = typeof PromPatchVoice === 'object' ? PromPatchVoice : null;
// 웹 화면의 새 틀(web.js. 2026-12-01 시안): 위쪽 탭, 왼쪽 메뉴, 보관함 목록, 점검 카드. 확장 패널은 이 파일을 불러오지 않아서 예전 모양 그대로예요
const WEBUI = typeof PromPatchWeb === 'object' ? PromPatchWeb : null;
// 크롬 확장(extension/capture.js)에서만 있어요: 글쓰기 화면의 사진·스티커·배너 자리를 찍어 오는 것. 웹에서는 null이라 사진 확인이 없어요
const PHOTOS = typeof PromPatchPhotos === 'object' ? PromPatchPhotos : null;

const S = {
  view: 'input',                    // input(처음 화면) → busy(점검 중) → result(교정지)
  guide: '', draft: '', base: null, pasted: null, scenario: null,
  pasteInfo: null, info: null,      // 붙여 넣은 서식에서 읽은 화면용 정보(Reader의 info), 점검한 원고의 것
  doc: null, original: null, dropped: [], form: null, picking: false, removed: [], request: null, readGuide: null,
  // 나눠 보여 주기: 코드가 읽은 결과를 먼저 보여 주고, 가이드의 나머지(AI가 읽는 조건)는 도착하면 이어 붙여요
  aiState: 'idle', aiMsg: '',                      // idle → reading → done | failed
  edits: {}, gone: new Set(), formPick: null,       // 고친 조건 값, 뺀 조건(조건 표시로 기억), "바꾸기"로 고른 형식
  res: null, error: null, busy: '',
  // 세부 항목 점검(AI 확인): "가이드 지켰는지 점검하기"를 고르면 뜨는 동의 창에서 골라요. 기본은 켬 (2026-12-04 카티 결정, 창은 2026-12-05).
  // 켰을 때만 원고 글이 AI 서비스로 가요. 서버가 "너무 자주"라고 답하면 끄고 까닭(aiOff)을 한 줄 보여 줘요.
  // 사진 설명은 늘 글자 수에 넣고, 도움이 될 팁은 늘 보여 줘요 (2026-12-04 카티 결정. 전에는 설정에서 끌 수 있었어요)
  ai: true, aiOff: '',
  tipsOpen: false,                  // 도움이 될 팁을 펼쳐 뒀는지 (펼쳤을 때만 원고에 표시)
  extra: fresh(),                   // 결과 화면의 "점검에 필요한 것"에서 받은 값
  judging: false, judgeMsg: '', judged: null, last: null, changed: null,
  aiNotice: false,                                    // 생성형 AI로 초안을 만든다는 안내를 본 적이 있는지 (저장소에서 읽어요)
  // 사진 확인(확장에서만): idle → running → done | need-icon(권한이 없어 건너뜀) | failed.
  // photoDone: 지난 사진 결과(패널이 열려 있는 동안만). 글의 사진이 그대로일 때만 써요 (사진을 넣거나 빼거나 바꾸면 버려요)
  photo: { state: 'idle' }, photoDone: null,
  selected: null,
  campaign: null,                   // 보관함에서 고른(또는 방금 넣은) 캠페인
  fromDraft: null,                  // 내 글 칸의 글이 "이 초안으로 점검"으로 온 캠페인 (그 글만 고칠 때마다 캠페인에 둬요. 붙여 넣으면 풀려요)
  // 시험 기간 이용 열쇠 (2026-12-05): role은 서버가 알려 준 열쇠 종류(admin·tester, 시험 기간이 아니면 null), locked면 열쇠 창이 떠요.
  // testerOk는 참가 열쇠의 단계별 확인 시험 동의(참·거짓, 아직이면 null). 열쇠와 동의는 이 기기 안에만 둬요
  role: null, locked: false, keyMsg: '', testerOk: null,
  reader: null,                     // 글 방향 추천 (독자 엔진, #155): { guide, result }. 보관함 캠페인과 같이 이 기기 안에 둬요 (#162). 서버에는 두지 않아요
  draftStale: false,                // 가이드를 고쳐서 초안 칸을 닫았는지 ("가이드가 바뀌었어요" 한 줄을 보여 줘요)
  onboarded: true,                  // 첫 사용 안내를 닫았는지. 저장소에서 읽기 전에는 보이지 않게 true로 시작해요
};

// ── 공통 ─────────────────────────────────────────────────────────────────

// 사진을 봐야 아는 항목 (judgment의 about: "photo". 사진의 분위기·느낌, 장수 없는 장면. 2026-12-01). 글 AI에 묻지 않고 사진 확인이 봐요
const aboutPhoto = c => c.type === 'judgment' && (c.params || {}).about === 'photo';
// AI에게 물을 조건: 셀 수 없는 조건 중 원고로 판단할 수 있는 것 (ai/judge.py의 qualitative와 같아요)
// 체험단 배너 항목 (judgment의 banner: "top". 2026-12-01): 서버의 코드가 맨 위 배너로 판정해요. 글 AI에 묻지 않아요
const isBannerItem = c => c.type === 'judgment' && (c.params || {}).banner === 'top';
const qualitative = doc => doc.conditions.filter(c => !c.countable && c.type !== 'outside_draft'
  && c.type !== 'photo_count' && !aboutPhoto(c) && !isBannerItem(c) && !(c.params || {}).unverified);
function statuses(result) {
  const m = {};
  for (const r of result.results) m[keyOf('condition', r)] = r.status;
  for (const p of result.principles) m[keyOf('principle', p)] = p.status;
  return m;
}
function markChanged(skip = new Set()) {
  const now = statuses(S.res.result);
  S.changed = S.last ? new Set(Object.keys(now).filter(k => !skip.has(k) && k in S.last && S.last[k] !== now[k])) : null;
}

// ── 캠페인 보관함 ─────────────────────────────────────────────

const currentGuide = () => S.guide.replace(/\r\n?/g, '\n');
const GUIDE_MAX = 20000;                             // 점검 요청에 같이 보내는 가이드 글의 한도 (be/server.py의 MAX_GUIDE와 같아요)
// 보관함에 둘 것: 가이드, 읽은 항목, 고친 숫자, 뺀 항목, 지난 결과의 항목별 상태. 내 글은 넣지 않아요
// 글 방향 추천(#162)은 지금 가이드의 것을 받았을 때만 같이 둬요. 없으면 칸을 넣지 않아서 스위치가 꺼져 있으면 저장이 지금과 같아요
const savedNow = () => ({ guide: S.readGuide, doc: clone(S.original), form: S.form, full: S.aiState === 'done',
  edits: clone(S.edits), gone: [...S.gone], last: S.last, product: productNow(),
  ...(S.reader && S.reader.guide === S.readGuide ? { reader: S.reader.result } : {}) });
// 결과가 나올 때마다 "지난 결과"로 기억해요. 보관함에도 적어서, 화면을 닫았다 열어도 "지난번과 달라졌어요"가 나와요
function keepLast(result) {
  S.last = statuses(result);
  const guide = S.readGuide;
  if (!VAULT) return;
  VAULT.keep(S.campaign, savedNow()).then(id => { if (S.readGuide === guide) S.campaign = id; });
}
// 제품 이름 (#142, 2026-12-04): 블로거가 적은 것 → 보관함 캠페인에 둔 것 → 가이드에서 코드가 찾은 것 (fe/draft.js의 guessProduct) 차례예요.
// 적은 것은 이 가이드를 보는 동안 기억하고, 보관함 캠페인이면 칸을 떠날 때 그 캠페인에 같이 저장해요 (우리 서버에는 저장하지 않아요)
function productNow() {
  if (S.product && S.product.guide === S.readGuide) return S.product.name;
  const saved = VAULT && S.campaign && VAULT.get(S.campaign);
  if (saved && typeof saved.product === 'string') return saved.product;
  return typeof Draft === 'object' ? Draft.guessProduct(S.readGuide, S.doc) : '';
}
function setProduct(name, keep) {
  S.product = { guide: S.readGuide, name: String(name) };
  if (keep && VAULT && S.campaign) VAULT.keep(S.campaign, savedNow());
}
// 리뷰 마감일과 캘린더에 적을 이름. 보관함에 있으면 그 것(블로거가 고친 날짜·이름), 없으면 가이드의 등록기간 줄과 첫 줄
function dueNow() {
  if (typeof Calendar !== 'object') return null;       // 서버가 calendar.js를 아직 내주지 않으면(be/server.py의 STATIC) 버튼 없이 그대로 돌아요
  const saved = VAULT && S.campaign && VAULT.get(S.campaign);
  const day = saved ? saved.deadline : Calendar.deadline(S.readGuide);
  return day ? { name: saved ? saved.name : nameNow(), day } : null;
}
// 아직 넣지 않은 캠페인의 이름: 이름 칸에 적은 이름, 없으면 가이드 첫 줄 (2026-12-11 카티 결정: 넣으면 보관함·대시보드에도 이 이름이에요)
const nameNow = () => (VAULT && VAULT.typed && VAULT.typed()) || Calendar.nameOf(S.readGuide);
// 첫 사용 안내 (처음 온 사람에게 한 번). "알겠어요"를 누르면 이 기기 안(store.js)에 기억해요. 차례가 있는 일이라 번호를 붙여요
const ONBOARD_KEY = 'pp.onboarded';
const SHELF_KEY = 'pp.shelfOpen';                 // 웹: 보관함 목록 칸을 열어 뒀는지 (화면 설정 하나. 2026-12-02)
const ACCESS_KEY = 'pp.accessKey', TESTER_OK_KEY = 'pp.testerOk';    // 시험 기간 이용 열쇠와 단계별 확인 시험 동의 (2026-12-05)
const AI_NOTICE_KEY = 'pp.aiNotice';            // 생성형 AI로 초안을 만든다는 안내를 본 적이 있는지 (AI 기본법 사전 안내. 참·거짓 하나만)
const PHOTO_NOTICE_KEY = 'pp.photoNotice';      // 사진 확인 안내를 본 적이 있는지 (확장에서만. 이미 안내를 닫은 사람에게도 한 번 다시 보여 줘요)
const PHOTO_NOTICE = '"AI로 확인하기"를 켜면 글 속 사진도 찍어 AI 서비스(Anthropic)로 보내 확인해요. 저장하지 않아요.';
// 사용 가이드(첫 사용 안내, 다시 보기 단추, 웹 메뉴의 "사용 가이드")는 가려요 (12/5 카티 결정: 새 흐름은 화면만 보고 알 수 있어서 사용 가이드를 가림).
// 코드는 남겨요. 사진이 AI로 간다는 말은 확장의 동의 창(askCheck)에 그대로 있어요
const ONBOARD_HIDDEN = true;
function onboard() {
  if (ONBOARD_HIDDEN || S.onboarded) return null;
  const close = async () => {
    S.onboarded = true;
    if (typeof Store === 'object') await Store.set({ [ONBOARD_KEY]: true, ...(PHOTOS ? { [PHOTO_NOTICE_KEY]: true } : {}) });
    render();
  };
  return h('section', { class: 'onboard', id: 'onboard', 'aria-labelledby': 'onboard-title' },
    h('h2', { id: 'onboard-title', text: '처음이라면 이렇게 써 보세요' }),
    h('ol', { class: 'onboard-steps' },
      h('li', { text: `체험단 가이드를 붙여 넣고 "${WEBUI ? '보관함에 저장' : '보관함에 넣기'}"를 눌러요. 마감일과 주요 항목을 읽어 둬요.` }),
      h('li', { text: SOURCE ? '네이버 블로그 글쓰기 화면을 연 채로 "점검하기"를 눌러요.' : '블로그 글쓰기 화면에서 글을 모두 복사해 "내 글" 칸에 붙여 넣어요.' }),
      h('li', { text: '고칠 것과 그 자리를 보고 고친 뒤 "다시 확인"을 눌러요.' })),
    PHOTOS ? h('p', { class: 'hint', id: 'onboard-photo', text: PHOTO_NOTICE }) : null,
    button('알겠어요', 'quiet', close, { id: 'onboard-close' }));
}

// 웹에서만: 크롬 확장 받기 창. 서버가 이 서버 주소를 넣어 만들어 둔 zip(/extension.zip)으로 가는 보통 링크예요 (화면 코드가 파일을 만들지 않아요).
// 확장 패널 안(SOURCE)과 예시 모드(파일로 연 화면)에서는 없어요. 크롬 웹 스토어에는 아직 올리지 않아서 풀어서 설치해요.
// 2026-12-02 카티 결정: 점검하기 아래의 설치 칸을 빼고, 웹 왼쪽 메뉴의 크롬 확장 카드를 누르면 이 창이 떠요 (fe/web.js)
const EXT_STEPS = ['받은 zip 파일을 풀어요. 푼 폴더는 지우지 말고 그대로 둬요.', '크롬 주소창에 chrome://extensions 를 입력해요.',
  '오른쪽 위의 "개발자 모드"를 켜요.', '"압축해제된 확장 프로그램을 로드합니다"를 누르고 푼 폴더를 골라요.',
  '주소창 오른쪽 퍼즐 모양을 눌러 Helpry를 핀으로 고정해요.', '네이버 블로그 글쓰기 화면에서 Helpry 아이콘을 눌러요.'];
function getExtension() {
  if (SOURCE || Api.mock) return null;
  const box = h('dialog', { class: 'get-ext', id: 'get-ext', 'aria-labelledby': 'get-ext-title' },
    h('h2', { id: 'get-ext-title', text: '크롬 확장으로 쓰기' }),
    h('p', { class: 'hint', text: '네이버 블로그 글쓰기 화면 옆에서 바로 점검해요. 글을 복사해 붙여 넣지 않아도 돼요. PC 크롬에서 써요.' }),
    h('a', { class: 'primary', id: 'get-ext-link', href: 'extension.zip', text: '크롬 확장 프로그램 설치' }),
    h('h3', { text: '설치하는 법' }),
    h('ol', { class: 'onboard-steps', id: 'get-ext-steps' }, EXT_STEPS.map(text => h('li', { text }))),
    h('p', { class: 'hint', text: '패널은 오른쪽 위 X로 닫아요. Helpry 아이콘을 다시 눌러도 닫히지 않아요.' }),
    button('닫기', 'quiet', () => box.close(), { id: 'get-ext-close' }));
  return box;
}

// 캠페인 보관함 칸: 머리의 "보관함 N개"로 펴고 접어요 (2026-12-07 카티 결정: 왼쪽 메뉴와 휴대폰의 접기 단추 대신).
// 넓은 화면은 펴 둔 것을 이 브라우저에 기억하고, 좁은 화면과 확장 패널은 접힌 채로 시작해 기억하지 않아요 (2026-12-02 결정 그대로).
// 접어도 화면에는 있어요 (hidden): 캠페인을 고른 표시와 찾는 말이 그대로예요
const NARROW = '(max-width: 860px)';
const STACKED = '(max-width: 1080px)';      // 결과 칸이 내 글 위로 올라가는 폭 (style.css의 .proof와 같은 값)
let shelfOpen = !matchMedia(NARROW).matches;
const shelfBox = (picked = S.campaign) => {
  if (!VAULT) return null;
  const box = WEBUI ? WEBUI.shelfView() : VAULT.view(picked);
  box.hidden = !shelfOpen;
  return box;
};
function toggleShelf() {
  const away = S.view !== 'input';                    // 결과·초안 화면에서 누르면 입력 화면으로 가서 펴요
  shelfOpen = away ? true : !shelfOpen;
  if (!away && !matchMedia(NARROW).matches && typeof Store === 'object') Store.set({ [SHELF_KEY]: shelfOpen }).catch(() => {});
  if (away) show('input');
  else {                                              // 눌러도 화면이 제자리에 있어요 (다시 그리면 맨 위로 가서)
    const y = window.scrollY;
    render();
    window.scrollTo(0, y);
  }
  const box = $('vault');
  if (shelfOpen && box) box.scrollIntoView({ block: 'nearest' });
  if ($('side-vault')) $('side-vault').focus({ preventScroll: true });
}
// 머리의 단추 (2026-12-07 카티 결정: 위쪽 탭과 왼쪽 메뉴를 없앴어요): 보관함 N개 · 내 말투 카드 N장 · 크롬 확장 프로그램(웹에서만. 예시 모드에는 받을 확장이 없어요).
// 좁은 화면에서는 짧은 이름만 보여요 (style.css의 .long). 열쇠 창이 떠 있을 때는 비워요
function topButtons() {
  const nav = $('tabs');
  if (!nav) return;
  const openVoice = () => {
    if (S.view !== 'input') show('input');
    const box = $('voice');
    if (!box) return;
    box.open = true;
    box.scrollIntoView({ block: 'start' });      // 편 칸이 화면보다 길어도 제목 줄이 띠 밑에 보여요 (2026-12-09. 가운데에 맞추면 제목 줄이 띠에 가렸어요)
    box.querySelector('summary').focus({ preventScroll: true });
  };
  const long = text => h('span', { class: 'long', text });
  const cards = VOICE ? VOICE.list().length : 0;
  nav.replaceChildren(...tidy(S.locked ? [] : [
    VAULT ? h('button', { type: 'button', class: 'top-btn', id: 'side-vault', 'aria-expanded': String(S.view === 'input' && shelfOpen), 'aria-controls': 'vault', onclick: toggleShelf },
      `보관함 ${VAULT.all().length}개`) : null,
    VOICE ? h('button', { type: 'button', class: 'top-btn', id: 'top-voice', onclick: openVoice }, long('내 '), '말투', long(' 카드'), cards ? ` ${cards}장` : null) : null,
    SOURCE || Api.mock ? null : h('button', { type: 'button', class: 'top-btn', id: 'side-ext', 'aria-haspopup': 'dialog', onclick: () => {
      if (S.view !== 'input') show('input');
      const box = $('get-ext');
      if (box) box.showModal();
    } }, long('크롬 '), '확장', long(' 프로그램')),
    WEBUI && !ONBOARD_HIDDEN ? h('button', { type: 'button', class: 'top-btn', id: 'onboard-open', onclick: WEBUI.openGuide }, '사용 가이드') : null]));
}
// 고른 캠페인의 머리: 이름, 마감일과 주요 항목, 큰 D-day (다이어리 화면). 고른 캠페인이 없으면 없어요
function campHead() {
  const c = VAULT && S.campaign && VAULT.get(S.campaign);
  if (!c) return null;
  const dday = Calendar.dday(c.deadline);
  return h('div', { class: 'camp-head', id: 'camp-head' },
    h('div', {}, h('p', { class: 'camp-name', text: c.name }), h('p', { class: 'hint', text: VAULT.lineOf(c) }),
      h('details', { class: 'camp-edit', id: 'camp-edit' }, h('summary', { text: '마감일 고치기 · 캘린더 · 지우기' }), VAULT.tools(c))),
    dday ? h('p', { class: 'dday', id: 'dday' }, h('small', { text: '리뷰 마감까지' }), dday) : null);
}
// 보관함의 캠페인을 지금 가이드로 올려요. 가이드를 다시 읽지 않아요 (AI를 다시 부르지 않아요)
function openSaved(c, toDraft) {
  Object.assign(S, { guide: c.guide, campaign: c.id, edits: clone(c.edits || {}), gone: new Set(c.gone || []), formPick: null, error: null,
    draftStale: false, fromDraft: null });
  // 다른 캠페인의 초안은 보여 주지 않고, 이 캠페인에 둔 마지막 초안과 메모를 다시 보여 줘요 (2026-12-06)
  if (typeof Draft === 'object') { Draft.forget(); Draft.restore(VAULT && VAULT.made(c.id)); }
  // 생성형 AI 금지 칸(ai_ban)이 없는 옛 저장 캠페인은 화면이 채우지 않아요 (2026-12-04). AI 초안·제목을 청할 때 서버가 가이드 글로 판단해요 (askAi)
  const doc = c.doc;
  Object.assign(S, { original: clone(doc), doc: withEdits(doc), dropped: [], form: shownForm(c.form), readGuide: c.guide,
    aiState: c.full ? 'done' : 'failed', aiMsg: '', removed: doc.conditions.filter(x => S.gone.has(sig(x))).map(clone),
    last: c.last || null, changed: null, judged: null, res: null, extra: fresh(), tipsOpen: false, picking: false,
    // 받아 둔 글 방향 추천은 AI를 다시 부르지 않고 그대로 보여 줘요 (#162). 지금 서버와 판이 다른 옛 추천은 버리고 다시 받아요 (2026-12-11)
    reader: c.reader && c.reader.version === READER_VERSION ? { guide: c.guide, result: c.reader } : null });
  // 만든 초안이 있는 캠페인은 마지막에 보던 초안 화면으로 바로 열어요 (2026-12-06 카티 결정). 그 화면 맨 위의 "입력으로 돌아가기"로 처음 화면에 가요.
  // 보관함에서 눌러 열 때만이에요 (toDraft). 가이드를 읽어 보관함에 넣는 길(VAULT.save)은 하던 일이 있어서 처음 화면 그대로예요
  if (toDraft && typeof Draft === 'object' && Draft.has()) show('draft', 'draft-page-title');
  else show('input', 'choose-check');
}
// 지운 캠페인이 지금 올려 둔 것이면 처음 화면을 비워요
function forgetSaved(id) {
  if (S.campaign === id && typeof Draft === 'object') Draft.forget();      // 그 캠페인의 초안과 메모도 화면에서 지워요
  if (S.campaign === id) Object.assign(S, { guide: '', campaign: null, doc: null, original: null, readGuide: null, res: null, last: null,
    changed: null, judged: null, edits: {}, gone: new Set(), aiState: 'idle', aiMsg: '', draftStale: false, reader: null, fromDraft: null });
  show('input', 'page-title');
}

// 아래 막대의 높이를 재서 CSS에 알려요 (--bar-h): 따라오는 결과 칸의 높이와, 자리로 갈 때 멈추는 여백이 이 값을 써요. 막대가 없으면 0이에요
const barSize = typeof ResizeObserver === 'function' ? new ResizeObserver(list => {
  document.documentElement.style.setProperty('--bar-h', `${Math.ceil(list[list.length - 1].target.offsetHeight)}px`);
}) : null;
function watchBar() {
  const bar = document.querySelector('#main .bar');
  if (barSize) barSize.disconnect();
  document.documentElement.style.setProperty('--bar-h', `${bar ? bar.offsetHeight : 0}px`);
  if (bar && barSize) barSize.observe(bar);
}
// 웹의 붙박이 머리 띠(.top) 높이도 재서 알려요 (--top-h, 2026-12-09): 따라오는 결과 칸·보관함과 자리로 갈 때 멈추는 여백이 띠 밑에서 시작해요.
// 띠가 붙어 있지 않으면(확장 패널) 0이라 그대로예요
const topBand = document.querySelector('.top');
const topSize = () => document.documentElement.style.setProperty('--top-h',
  `${topBand && getComputedStyle(topBand).position === 'sticky' ? Math.ceil(topBand.offsetHeight) : 0}px`);
topSize();
if (topBand && typeof ResizeObserver === 'function') new ResizeObserver(topSize).observe(topBand);
function render() {
  const mode = $('mode');
  mode.hidden = !Api.mock;
  mode.textContent = '예시 모드: 지어낸 예시로만 해 볼 수 있어요';
  topButtons();
  const view = { input: viewInput, busy: viewBusy, result: viewResult, draft: viewDraft }[S.view];
  // 늦게 온 응답(열쇠 확인, 보관함 읽기)으로 다시 그려도 초점을 잃지 않게, 같은 id의 새 칸으로 돌려줘요
  const had = document.activeElement && $('main').contains(document.activeElement) ? document.activeElement.id : '';
  $('main').replaceChildren(...tidy(view()));
  if (had && document.activeElement === document.body && $(had)) $(had).focus({ preventScroll: true });
  document.body.dataset.view = S.view;
  watchBar();
  if (S.locked && !$('key-gate')) askKey();
}

// 시험 기간 이용 열쇠 (2026-12-05): 서버가 시험 기간이라고 하면 처음에 열쇠를 물어요. 맞으면 이 기기(store.js)에 두고 다시 묻지 않아요.
// 서버가 점검·AI 요청마다 다시 봐요. 화면에서만 막지 않아요. 열쇠가 꺼지면 어느 요청에서든 이 창으로 돌아와요. 예시 모드에는 없어요
// 가운데 뜨는 창이에요 (2026-12-05). 취소 단추와 Esc가 없어요: 열쇠 없이는 점검·AI 요청을 서버가 받지 않아서요
const KEY_LOCKED = '지금은 시험 기간이라 초대받은 분만 쓸 수 있어요.';
function askKey() {
  const input = h('input', { type: 'text', id: 'access-key', class: 'title-input', autocomplete: 'off', spellcheck: 'false', maxlength: '20',
    'aria-describedby': 'access-key-help access-key-err' });
  const err = h('p', { class: 'field-err', id: 'access-key-err', role: 'alert', text: S.keyMsg });
  const go = async () => {
    const key = input.value.trim();
    if (!key) { err.textContent = '받은 이용 열쇠를 적어 주세요.'; input.focus(); return false; }
    try {
      const got = await Api.useKey(key);
      await unlock(key, got);
      return true;
    } catch (why) {
      err.textContent = why.key ? '열쇠가 맞지 않아요. 받은 열쇠를 다시 확인해 주세요.' : why.message;
      input.focus();
      return false;
    }
  };
  return modal({ id: 'key-gate', title: KEY_LOCKED, cancel: null, opener: 'main',
    body: [h('label', { for: 'access-key', text: '이용 열쇠' }), input,
      h('p', { class: 'hint', id: 'access-key-help', text: '받은 열쇠를 넣어 주세요. 맞으면 이 기기에 두고 다시 묻지 않아요.' }), err],
    ok: { label: '열쇠 넣기', id: 'key-go', onOk: go } });
}
async function unlock(key, got) {
  const stored = await Store.get([ACCESS_KEY]);
  const fresh = stored[ACCESS_KEY] !== key;                       // 새 열쇠면 단계별 확인 시험 동의를 다시 물어요
  S.role = got.need ? got.role : null;
  S.locked = false;
  S.keyMsg = '';
  if (fresh) S.testerOk = null;
  await Store.set({ [ACCESS_KEY]: got.need ? key : null, ...(fresh ? { [TESTER_OK_KEY]: null } : {}) });
  if (S.view === 'busy') S.view = 'input';
  render();
}
Api.onLocked(() => {
  S.locked = true;
  S.role = null;
  S.keyMsg = '이용 열쇠가 더는 맞지 않아요. 받은 열쇠를 다시 넣어 주세요.';
  if (typeof Store === 'object') Store.set({ [ACCESS_KEY]: null });
  render();
});

function show(view, focusId) {
  S.view = view;
  render();
  const target = focusId && $(focusId);
  if (target) target.focus({ preventScroll: true });
  // 처음 화면의 칸 오류는 그 칸으로, 나머지(점검 중, 결과)는 맨 위로 가요. 머리의 이름이 보이게요
  if (target && view === 'input' && focusId !== 'page-title') target.scrollIntoView({ block: 'center' });
  else window.scrollTo(0, 0);
}

async function copyText(text, btn, done) {
  let ok = true;
  try { await navigator.clipboard.writeText(text); }
  catch {
    const ta = h('textarea', { class: 'offscreen' });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    ok = document.execCommand('copy');
    ta.remove();
  }
  const old = btn.textContent;
  btn.textContent = ok ? done : '복사하지 못했어요';
  setTimeout(() => { btn.textContent = old; }, 1800);
}

// ── 처음 화면: 가이드, 원고, 점검하기 ─────────────────────────────────────

// 원고 칸 아래 한 줄: 무엇을 읽었는지
function readLine() {
  if (!S.draft.trim()) return '';
  if (S.base && S.draft !== S.pasted) return '붙여 넣은 글을 고쳐서 글자만으로 점검해요. 사진·링크·지도까지 세려면 에디터에서 다시 붙여 넣어 주세요.';
  if (!S.base) return '직접 쓴 글로 점검해요. 사진 수가 필요하면 결과 화면에서 물어볼게요.';
  const b = S.base;
  if (b.input_mode === 'text') return '글자만 읽었어요. 사진 수가 필요하면 결과 화면에서 물어볼게요.';
  const banner = b.banner_count ? ` (체험단 배너 ${b.banner_count}개는 사진에서 뺐어요${b.banner_top ? ', 맨 위 배너는 대가성 표시로 봐요' : ''})` : '';
  const cards = cardsLine(S.pasteInfo), gif = S.pasteInfo && S.pasteInfo.gifCount;
  return `서식째 읽었어요. 사진 ${b.photo_count}장${gif ? `(GIF ${gif}개 포함)` : ''}${banner}, 동영상 ${b.video_count}개, `
    + `지도 ${b.has_map ? '있음' : '없음'}.${cards ? ` ${cards}.` : ''}`;
}

// "링크 카드 N개 (도메인)": 링크 카드는 사진 수에 넣지 않고 따로 보여요
const cardsLine = info => info && info.cardCount
  ? `링크 카드 ${info.cardCount}개${info.cardHosts.length ? ` (${info.cardHosts.join(', ')})` : ''}` : '';
// 결과 화면 한 줄: GIF 수(사진 수에 넣었어요)와 링크 카드
const pasteLine = info => [info && info.gifCount ? `GIF ${info.gifCount}개 (사진 수에 포함)` : '', cardsLine(info)].filter(Boolean).join(' · ');

function fieldError(id) {
  return S.error && S.error.where === id ? S.error.text : '';
}

// 입력 화면 아래 막대의 두 단추 (2026-12-07 카티 결정. 12/6에는 "점검하기"를 누르면 "무엇을 할까요?" 창이 떴어요).
// 웹: 내 글이 없으면 점검 단추는 꺼지고 까닭을 한 줄 보여 줘요 (초점은 받아요. 확인 창이 닫히면 이 단추로 돌아와요).
// 확장: 누를 때만 글을 읽어서 미리 끌 수 없어요. 누른 뒤 못 읽으면 단추 아래에 까닭을 적어요
const NO_POST = '내 글이 없어서 점검은 할 수 없어요. 글을 넣으면 켜져요.';
const CHECK_WHY = '내 글이 가이드 항목을 지켰는지 봐요.', DRAFT_WHY = '가이드에 맞춘 초안을 AI로 만들어요.';
const checkOff = () => (SOURCE ? S.chooseWhy || '' : S.draft.trim() ? '' : NO_POST);
// 내 글 칸을 고칠 때마다 점검 단추와 까닭 줄을 맞춰요 (화면을 다시 그리지 않아요)
function syncChoose() {
  const btn = $('choose-check'), line = $('choose-check-why');
  if (!btn || !line) return;
  const why = checkOff();
  if (why && !SOURCE) btn.setAttribute('aria-disabled', 'true'); else btn.removeAttribute('aria-disabled');
  line.textContent = why || CHECK_WHY;
  line.classList.toggle('why-on', !!why);
}
function chooseBar(...more) {
  const why = checkOff();
  const one = (id, label, cls, what, help, off = false) => h('div', { class: 'choose-one' },
    h('button', { type: 'button', class: cls, id, 'aria-describedby': `${id}-why`, 'aria-disabled': off ? 'true' : null, onclick: () => choose(what) }, label),
    h('p', { class: `hint choose-why${help === why ? ' why-on' : ''}`, id: `${id}-why`, 'aria-live': 'polite', text: help }));
  // 좁은 화면에서는 "점검하기"만 보여요 (style.css의 .long)
  return h('div', { class: 'bar choose-bar', id: 'choose-bar' },
    one('choose-check', [h('span', { class: 'long', text: '가이드 지켰는지 ' }), '점검하기'], 'primary', 'check', why || CHECK_WHY, !!why && !SOURCE),
    one('choose-draft', '초안 만들기', 'quiet', 'draft', DRAFT_WHY),
    more);
}
function viewInput() {
  const guide = h('textarea', { id: 'guide', class: 'paper-input', spellcheck: 'false', 'aria-describedby': 'guide-err',
    'aria-invalid': fieldError('guide') ? 'true' : null,
    placeholder: '캠페인 페이지의 가이드를 처음부터 끝까지 복사해서 붙여 넣으세요.' });
  guide.value = S.guide;
  guide.addEventListener('input', () => {              // 새 가이드는 형식을 다시 알아봐요. 보관함에서 고른 가이드를 고치면 새 캠페인이에요
    S.guide = guide.value;
    S.formPick = null;
    S.fromDraft = null;
    if (S.campaign) { S.campaign = null; $('vault').replaceWith(shelfBox(null)); $('vault-picked').replaceWith(VAULT.saveRow(null)); }
    if ($('draft-open') && !draftReady()) { S.draftStale = true; $('draft-open').replaceWith(staleLine()); }
  });

  const draft = h('textarea', { id: 'draft', class: 'paper-input', spellcheck: 'false', 'aria-describedby': 'draft-read draft-err',
    'aria-invalid': fieldError('draft') ? 'true' : null,
    placeholder: '블로그 에디터에서 본문을 모두 선택(Ctrl+A)해 복사한 뒤 붙여 넣으세요.' });
  draft.value = S.draft;
  const read = h('p', { class: 'read-line', id: 'draft-read', role: 'status', text: readLine() });
  const draftErr = h('p', { class: 'field-err', id: 'draft-err', role: 'alert', text: fieldError('draft') });
  draft.addEventListener('paste', e => {
    e.preventDefault();                                 // 붙여 넣은 서식을 화면에 넣지 않고 분석만 해요
    const got = Reader.fromPaste(e.clipboardData.getData('text/html'), e.clipboardData.getData('text/plain'));
    if (got.error) { draftErr.textContent = got.error; return; }
    Object.assign(S, { base: got.request, pasteInfo: got.info, scenario: null, draft: got.request.draft_text, pasted: got.request.draft_text, fromDraft: null });
    // 보기 화면 복사는 제목을 찾아 채워요. 블로거가 먼저 적은 제목이 있으면 그대로 둬요
    if (got.request.title && !S.extra.title.trim()) { S.extra.title = got.request.title; title.value = got.request.title; }
    draft.value = S.draft;                               // 읽은 본문 글자만 칸에 보여 줘요
    draftErr.textContent = '';
    read.textContent = readLine();
    syncChoose();
  });
  draft.addEventListener('input', () => { S.draft = draft.value; read.textContent = readLine(); syncChoose(); liveCount(); });
  // 코드 점검 요약 한 줄 (2026-12-11 카티 결정. 웹만: 확장에는 내 글 칸이 없어요). 자리만 잡고 꾸미기는 리릭님 몫이에요
  liveBox = SOURCE ? null : h('p', { class: 'hint draft-live', id: 'draft-live', role: 'status' });
  if (S.fromDraft) liveCount();
  // 제목 한 줄 (필수 아님). 글쓰기 화면 복사에는 제목이 오지 않아서 따로 받아요. 결과 화면의 "블로그 글 제목"과 같은 값이에요
  const title = h('input', { type: 'text', id: 'post-title', class: 'title-input', autocomplete: 'off', 'aria-describedby': 'post-title-help',
    placeholder: '블로그 글 제목 (없어도 돼요)' });
  title.value = S.extra.title;
  title.addEventListener('input', () => { S.extra.title = title.value; });
  const titleField = h('div', { class: 'title-field' },
    h('label', { class: 'title-label', for: 'post-title', text: '제목' }), title,
    h('p', { class: 'hint', id: 'post-title-help', text: '복사할 때 제목은 안 따라와요. 적으면 같이 봐요.' }));

  const sheet = (id, title, input, ...after) => h('section', { class: 'sheet input-sheet', 'aria-labelledby': `${id}-label` },
    h('label', { class: 'sheet-label', id: `${id}-label`, for: id, text: title }),
    input, after);

  // 칸 위: "만든 초안 보기". 점검하기 아래: 쌓인 말투 카드(접힘). 웹의 새 틀과 아래의 다이어리 화면이 같은 것을 써요. 경험 메모는 초안 아래에서만 받아요 (2026-12-06).
  // 초안은 초안 결과 화면에 있어요 (2026-12-05). 여기는 그 화면으로 가는 단추만 둬요. 가이드를 고쳤으면 그 자리에 "가이드가 바뀌었어요" 한 줄을 둬요
  const draftBox = typeof Draft === 'object' && VAULT && draftReady() && Draft.has()
    ? button('만든 초안 보기', 'quiet', () => show('draft', 'draft-page-title'), { id: 'draft-open' })
    : (S.draftStale && S.guide.trim() ? staleLine() : null);
  // 웹: 새 틀이 자리를 잡아요 (같은 칸과 조각을 넘겨요). 아래는 확장 패널의 화면이에요
  if (WEBUI) return [WEBUI.input({ guide, draft, read, draftErr, live: liveBox, warn: banTop(), title, onboard: onboard(), voice: VOICE && VOICE.view(), draftBox,
    ext: getExtension(), shelf: shelfBox() }), chooseBar()];      // "칸 비우기"는 편집 머리에 있어요 (리릭님 화면)

  // 다이어리 화면: 왼쪽은 캠페인 인덱스 탭(보관함), 오른쪽은 종이 한 장 (2026-11-29 시안 나)
  const page = [
    h('div', { class: 'intro' },
      h('h1', { id: 'page-title', tabindex: '-1', text: '내기 전에, 가이드와 내 글을 맞춰 봐요' }),
      SOURCE ? null : h('p', { class: 'lead', text: '가이드만 넣으면 초안을, 내 글도 넣으면 점검을 받아요.' })),
    S.error && S.error.where === 'top' ? h('p', { class: 'form-error', id: 'form-error', role: 'alert', tabindex: '-1', text: S.error.text }) : null,
    onboard(),
    campHead(),
    draftBox,                                          // "만든 초안 보기"는 칸 위에 둬요 (2026-12-06: 캠페인을 다시 열면 바로 보이게)
    h('div', { class: 'desk' },
      sheet('guide', '가이드', guide,
        h('p', { class: 'field-err', id: 'guide-err', role: 'alert', text: fieldError('guide') }),
        VAULT && VAULT.saveRow(S.campaign)),
      SOURCE ? h('section', { class: 'sheet input-sheet', 'aria-labelledby': 'draft-label' },
        h('p', { class: 'sheet-label', id: 'draft-label', text: '내 글' }),
        h('p', { class: 'sheet-help', id: 'draft-help', text: '"점검하기"나 "초안 만들기"를 누르면 지금 쓰는 글을 읽어요. 누를 때만 읽고, 저장하지 않아요.' }), draftErr)
        : sheet('draft', '내 글', [titleField, draft], read, draftErr)),
    // 쌓인 말투 카드는 칸 아래에 둬요
    VOICE && VOICE.view(),
    // 사용 가이드를 가려서 다시 보기 단추도 가려요 (12/5 카티 결정)
    !ONBOARD_HIDDEN && S.onboarded && button('사용 안내 다시 보기', 'link', () => { S.onboarded = false; render(); $('onboard').scrollIntoView(); }, { id: 'onboard-open' }),
    getExtension(),
  ];
  // 두 단추는 종이 밖, 화면 아래에 붙어 있어요 (2026-12-07)
  return VAULT ? [shelfBox(), h('div', { class: 'page', id: 'page' }, page), chooseBar()] : [page, chooseBar()];
}

// ── 점검 중 ──────────────────────────────────────────────────────────────

function viewBusy() {
  // 코드가 읽는 단계라 금방 끝나요. 가이드의 나머지는 결과 화면에서 읽어요
  return h('section', { class: 'busy', id: 'busy', role: 'status', 'aria-live': 'polite' },
    h('h1', { id: 'busy-title', tabindex: '-1', text: '글을 확인하고 있어요' }),
    h('ol', { class: 'busy-steps' }, h('li', { class: 'now', text: '가이드를 읽고 내 글을 세고 있어요' })));
}

function fail(text, where = 'top') {
  S.error = { text, where };
  show('input', where === 'top' ? 'form-error' : where);
}

function draftRequest() {
  if (S.base && S.draft === S.pasted) return clone(S.base);
  return Reader.fromPaste('', S.draft);                 // 손으로 쓰거나 고친 글: 글자만으로 읽어요
}

async function start() {
  S.error = null;
  GROUP.result = 'fix';                               // 새로 점검하면 고칠 것부터 보여요
  const guide = S.guide.replace(/\r\n?/g, '\n');
  if (!guide.trim()) return fail('가이드를 붙여 넣어 주세요.', 'guide');
  if (guide.length > MAX_GUIDE) return fail(`가이드가 너무 길어요. ${MAX_GUIDE.toLocaleString()}자까지 점검할 수 있어요.`, 'guide');
  if (!S.draft.trim()) return fail('내 글을 붙여 넣어 주세요.', 'draft');
  if (Array.from(S.draft).length > MAX_DRAFT) return fail(`글이 너무 길어요. ${MAX_DRAFT.toLocaleString()}자까지 점검할 수 있어요.`, 'draft');
  const base = draftRequest();
  if (base.error) return fail(base.error, 'draft');
  S.info = S.base && S.draft === S.pasted ? S.pasteInfo : null;
  if (S.doc && S.readGuide === guide) {
    // 가이드가 그대로면(원고만 고쳐서 다시 점검) 조건을 다시 뽑지 않아요. AI를 다시 부르지 않고,
    // 결과 화면에서 적은 값(제목, 사진 수, 자율 키워드, 고친 조건)과 뺀 조건도 그대로 둬요
    S.request = base.request || base;
    await check();
    if (S.aiState === 'failed') readRest();           // 지난번에 나머지를 못 읽었으면 다시 읽어요
    else if (S.aiState === 'done') autoReader();      // 글 방향 추천을 못 받아 둔 가이드면 다시 받아요 (받아 뒀으면 부르지 않아요)
    return;
  }
  S.busy = 'check';
  show('busy', 'busy-title');
  const t0 = performance.now();                         // 걸린 시간: 누른 때부터 (숫자만 서버 기록으로)
  let got;
  try {
    got = await Api.extract(guide, { ai: false, form: S.formPick || null });     // 1단계: 코드가 고정 칸에서 읽은 조건만
  } catch (why) {
    return fail(`${why.message}`);
  }
  if (!got) return fail('예시 모드에서는 예시 가이드만 점검할 수 있어요.');
  if (typeof Draft === 'object') Draft.forget();         // 다른 가이드의 초안을 보여 주지 않아요
  Object.assign(S, { doc: got.doc, original: clone(got.doc), dropped: got.dropped, form: shownForm(got.form), picking: false,
    scenario: got.scenario || S.scenario, removed: [], extra: { ...fresh(), title: S.extra.title, photo: WEBUI ? S.extra.photo : null }, last: null, changed: null, judged: null,
    request: base.request || base, readGuide: guide, draftStale: false, aiState: 'reading', aiMsg: '', edits: {}, gone: new Set(), tipsOpen: false });
  await check();
  readRest({ t0, first: Math.round(performance.now() - t0) });   // 2단계: 가이드의 나머지는 AI가 읽고, 오면 이어 붙여요
}

// 확장: 누른 지금, 편집 중인 글을 읽어요 (제목·아래 태그도 함께). 아래 막대의 두 단추와 결과의 "다시 확인"을 누를 때만 불러요.
// 못 읽으면 까닭을 돌려주고, 지난번에 읽은 글은 비워요 (지금 쓰는 글만 써요)
async function readPost() {
  const got = await SOURCE();
  const paste = got.error ? got : Reader.fromPaste(got.html, '');
  if (paste.error) {
    Object.assign(S, { base: null, pasteInfo: null, draft: '', pasted: '' });
    return got.error || '글쓰기 화면에 쓴 글이 없어요. 글을 쓴 뒤 다시 눌러 주세요.';
  }
  Object.assign(S, { base: paste.request, pasteInfo: paste.info, scenario: null, draft: paste.request.draft_text, pasted: paste.request.draft_text });
  S.extra.title = got.title || paste.request.title || S.extra.title;      // 제목을 못 읽으면 블로거가 적어 둔 제목을 그대로 둬요
  if (got.tags) S.extra.tags = got.tags.join(', ');
  return '';
}

// 아래 막대의 두 단추 (2026-12-07 카티 결정: 고르는 창을 없앴어요). 가이드는 꼭 있어야 해요.
// 확장에서는 어느 단추든 누른 그때 편집 중인 글을 읽어요 (초안을 고르면 그 글로 말투 카드만 쌓아요. 못 읽어도 초안은 만들어요).
// 누른 뒤의 확인은 창으로 하나씩 물어요: 점검은 세부 항목 점검 동의, 초안은 제품 이름 → 금지 경고 또는 가이드 확인 → 생성형 AI 안내(처음 한 번)
async function choose(what) {
  S.error = null;
  if (!S.guide.trim()) return fail('가이드를 붙여 넣어 주세요.', 'guide');
  if (S.guide.replace(/\r\n?/g, '\n').length > MAX_GUIDE) return fail(`가이드가 너무 길어요. ${MAX_GUIDE.toLocaleString()}자까지 점검할 수 있어요.`, 'guide');
  S.chooseWhy = SOURCE ? await readPost() : S.draft.trim() ? '' : NO_POST;
  if (what === 'draft') {
    if (SOURCE) S.chooseWhy = '';                       // 초안은 내 글이 없어도 만들어요. 점검 단추 아래에 까닭을 남기지 않아요
    syncChoose();
    return makeDraft();
  }
  syncChoose();
  if (S.chooseWhy) return $('choose-check') && $('choose-check').focus();      // 까닭은 단추 아래 한 줄에 있어요
  return askCheck();
}
// 점검 결과·초안 결과 화면 맨 위의 한 줄 (2026-12-07): 입력으로 돌아가기 | 캠페인 이름 | D-day | 마감일과 캘린더. more는 그 화면의 제목 같은 것이에요.
// 마감일은 읽었을 때만 보여요. 일정 제목에는 캠페인 이름과 "리뷰 마감"만 들어가요
function campLine(...more) {
  const due = S.readGuide ? dueNow() : null, dday = due && Calendar.dday(due.day);
  const saved = VAULT && S.campaign && VAULT.get(S.campaign);
  const name = saved ? saved.name : (due ? due.name : (typeof Calendar === 'object' && S.readGuide ? nameNow() : ''));
  return h('div', { class: 'result-head camp-line' },
    backButton(),
    name ? h('p', { class: 'camp-name', id: 'camp-name', text: name }) : null,
    dday ? h('p', { class: 'dday', id: 'dday' }, h('small', { text: '리뷰 마감까지' }), ' ', dday) : null,
    more,
    due && h('p', { class: 'form-line', id: 'due-line' }, `리뷰 마감 ${Calendar.say(due.day)} · `, Calendar.buttons(due.name, due.day)));
}
// 점검 결과·초안 결과 화면 맨 위: 처음 화면으로 돌아가요. 적은 가이드와 글은 그대로예요. 브라우저 뒤로 가기는 쓰지 않아요 (자체 시험이 주소의 #을 써서요)
const backButton = () => button('입력으로 돌아가기', 'link back-input', () => { S.error = null; show('input', 'guide'); }, { id: 'back-input' });

// 세부 항목 점검 동의 (2026-12-04 카티 결정, 창은 2026-12-05): 기본은 켬이고 점검할 때마다 물어요.
// 이 체크는 내 글을 AI 서비스로 보내는 스위치라, 무엇이 가는지를 체크 옆에 꼭 적어요. 금지 경고와는 상관없어요.
// 예시 모드는 AI를 쓸 수 없어서 묻지 않고 바로 점검해요
const READER_SENDS = '글 방향 추천도 같이 받아요. 가이드와 제품 이름, 적은 키워드가 AI로 가요.';
async function askCheck() {
  if (!Api.mock) {
    const useAi = h('input', { type: 'checkbox', id: 'use-ai' });
    useAi.checked = S.ai;
    // 확장에서는 사진 확인도 이 체크를 따라가요 (새 스위치·새 동의 없이). 그래서 사진도 간다고 여기에 적어요
    const help = PHOTOS ? '켜면 내 글과 글 속 사진이 AI 서비스(Anthropic)로 전송돼요. 사진 속 협찬 표시도 함께 확인해요. 결과는 참고용이에요.'
      : '세기 어려운 항목을 AI로 확인해요. 켜면 내 글이 AI 서비스(Anthropic)로 전송돼요. 결과는 참고용이에요.';
    const ok = await modal({ id: 'ask-ai', title: '점검하기 전에 골라 주세요', opener: 'choose-check', cancelId: 'check-cancel',
      body: [h('label', { class: 'opt use-ai', for: 'use-ai' }, useAi, h('span', {},
        h('strong', { text: WEBUI ? '세부 항목까지 함께 점검하기' : '세기 어려운 항목도 AI로 확인하기' }), h('br'), help)),
        // 글 방향 추천은 위의 체크와 상관없이 자동으로 받아요. 무엇이 AI로 가는지 여기서 먼저 알려요 (2026-12-06 밤)
        Api.readerOn() ? h('p', { class: 'hint', id: 'reader-sends', text: READER_SENDS }) : null,
        S.aiOff ? h('p', { class: 'hint ai-off', id: 'ai-off', role: 'status', text: S.aiOff }) : null],
      ok: { label: '점검 시작', id: 'check-go' } });
    if (!ok) return;
    S.ai = useAi.checked;
    if (S.ai) S.aiOff = '';
  }
  await stackVoice();
  return start();
}

// 말투 카드 쌓기 (2026-12-05): 점검이나 초안을 고르고 확인까지 지났을 때, 내 글이 있으면 그 글로 한 장. 글은 카드만 만들고 버려요 (voice.js)
async function stackVoice() {
  if (VOICE && S.draft.trim()) await VOICE.stack(S.draft, S.extra.title, currentGuide()).catch(() => {});
}

// 초안 칸을 보여 줄 수 있는지: 보관함의 캠페인을 열었거나, 지금 가이드 칸의 가이드를 이미 읽었을 때
const draftReady = () => !!S.doc && (!!S.campaign || (!!S.readGuide && S.readGuide === currentGuide()));
const staleLine = () => h('p', { class: 'hint draft-stale', id: 'draft-stale', role: 'status', text: '가이드가 바뀌었어요. 다시 읽은 뒤 초안을 만들 수 있어요.' });
const AI_NOTICE_SEEN = { seen: () => S.aiNotice, see: async () => { S.aiNotice = true; if (typeof Store === 'object') await Store.set({ [AI_NOTICE_KEY]: true }); } };
// 만든 초안(다듬은 것도)의 지문을 그 캠페인에 둬요 (2026-12-05). 이 초안을 거의 그대로 점검하면 말투 카드를 쌓지 않아요 (voice.js).
// 마지막 초안과 메모도 그 캠페인에 둬요 (2026-12-06. draftTools의 keep). 우리 서버에는 저장하지 않아요
async function draftAndPrint(request) {
  const id = S.campaign;                                  // 부른 때의 캠페인에 둬요 (받는 동안 다른 캠페인을 열어도 섞이지 않게)
  const d = await askAi(Api.draft, request);
  if (VAULT && id && d && typeof Style === 'object') {
    await VAULT.addPrint(id, Style.sketch([d.title || '', ...(d.blocks || []).map(b => b.text || '')].join('\n'))).catch(() => {});
  }
  return d;
}
// retry (2026-12-06): 초안을 못 만들었을 때 "다시 만들기". 확인 창은 이 캠페인에서 아직 안 본 것만 떠요 (서버가 금지로 새로 알려 준 캠페인의 경고 등)
// doc: 초안 점검을 네 묶음으로 나눌 때 조건(사진 조건인지)을 찾아요 (2026-12-08)
const draftTools = () => ({ copy: copyText, draft: draftAndPrint, product: productNow, doc: () => S.doc,
  event: name => { if (name === 'draft_make' && S.reader) S.reader.ownNext = false; return Api.event(name); },      // 새 초안에는 새 이유가 실려 갔어요 (readerOwn의 next)
  reader: readerForDraft, redraw: () => { if (S.view === 'draft') render(); },
  // titles: 받은 추천의 제목 셋 (2026-12-06 밤). 초안의 제목 칸에서 하나 골라요. 추천이 없거나 가이드가 제목을 정했으면 비어 있어요
  titles: () => titlesOf(S.reader && S.reader.guide === readerGuide() ? S.reader.result : null),
  // checkTitle: 고르거나 고친 제목을 코드로만 다시 봐요 (2026-12-06 밤. AI로 가지 않아요). 걸린 것 목록을 주고, 못 받으면 null이에요
  checkTitle: title => {
    const g = readerGuide(), w = readerKeywords();
    return Api.titleCheck(S.doc, { version: '0.1', title: title.slice(0, 100), ...Draft.productPart(productNow()), ...(w.length ? { keywords: w } : {}),
      ...(g.trim() && g.length <= GUIDE_MAX ? { guide_text: g } : {}) }).then(r => (r && Array.isArray(r.items) ? r.items : null), () => null);
  },
  // prepare: 초안을 쓰기 전에 독자 엔진을 먼저 돌려요 (2026-12-06 밤. 받아 둔 것이 있으면 바로 지나가요). readerNote: 추천 없이 만든 까닭 한 줄
  prepare: () => autoReader(true), readerNote,
  // keep: 저장이 안 돼도 화면의 초안은 그대로예요. ask: 메모로 다듬기 전의 확인 창 (이 초안과 메모도 간다고 알려요)
  keep: (draft, memo) => { if (VAULT && S.campaign) VAULT.keepMade(S.campaign, draft, memo).catch(() => {}); },
  ask: () => confirmAi({ ...AI_NOTICE_SEEN, memo: true }),
  retry: async () => { if (await confirmAi(AI_NOTICE_SEEN)) await Draft.make(VOICE && VOICE.get(), draftTools()); } });
// 확인 창 묶음 (Draft.confirm): 초안·추천 제목·글 방향 추천이 같이 써요
const confirmAi = (notice = null) => Draft.confirm(S.doc, { product: productNow, setProduct }, notice);
// "초안 만들기" (2026-12-05): 이 가이드를 아직 읽지 않았으면 보관함에 저장하는 것과 같이 가이드를 읽어 넣은 뒤에(AI를 한 번 불러요) 확인 창을 띄워요.
// 만든 초안은 초안 결과 화면에 보여요 (2026-12-05). 초안은 쌓인 말투 카드를 합친 한 장으로 써요
async function makeDraft() {
  if (typeof Draft !== 'object' || !VAULT) return;
  const from = S.view;                                // 입력 화면의 고르는 창, 또는 점검 결과의 "이 가이드로 초안 만들기"
  if (!draftReady()) {
    let read = false;
    if (from !== 'input') show('input');              // 가이드를 읽는 동안의 안내와 못 읽은 까닭은 처음 화면의 보관함 칸에 보여요
    await VAULT.save(() => { read = true; });
    if (!read) return;
    if (from !== 'input') show(from);
  }
  if (!await confirmAi(AI_NOTICE_SEEN)) return;
  await stackVoice();
  show('draft', 'draft-page-title');
  await Draft.make(VOICE && VOICE.get(), draftTools());
}
// 초안 결과 화면 (2026-12-05 카티 결정): 왼쪽은 초안, 오른쪽은 글 방향 추천과 그 초안을 점검한 결과예요 (점검 결과 화면과 같은 짜임).
// 좁은 화면에서는 남은 일 칩 → 초안 → 고른 묶음 차례예요 (2026-12-07 카티 결정, 안 2 그림. 전에는 맨 위에 "결과로 바로 가기"가 있었어요): 칩을 누르면 초안 아래의 그 묶음으로 가요.
// 초안 점검은 초안 응답에 이미 들어 있어서 서버를 더 부르지 않아요
// ── 초안 → 점검 (2026-12-11 카티 결정. 웹만) ─────────────────────────────────────────────
// "이 초안으로 점검": 초안 글("[예시]" 표시째)과 제목을 내 글 칸에 넣고 입력 화면으로 가요. 그 캠페인에 고친 글이 있으면 그 글을 넣어요.
// 칸에서 고치다 잠깐 멈추면 서버의 코드 점검만 다시 불러 요약 한 줄(고칠 것, 글자 수, 키워드, 남은 예시)을 바꿔요.
// AI 세부 점검·사진 확인·말투 카드·결과 저장은 하지 않아요 ("점검하기"를 눌렀을 때만). 초안에서 온 글만 고칠 때마다 그 캠페인에 둬요
// 다시 세는 것도 초안에서 온 글일 때만이에요: 직접 붙여 넣은 글은 지금처럼 "점검하기"를 누를 때만 서버로 가요
const LIVE_WAIT = 800;                  // 멈춘 뒤 다시 세기까지 (ms). 치는 동안에는 부르지 않아요
let liveBox = null, liveTimer = 0, liveTurn = 0;
function checkThisDraft() {
  const d = typeof Draft === 'object' && Draft.current();
  if (!d) return;
  const saved = VAULT && S.campaign ? VAULT.made(S.campaign) : null;
  Object.assign(S, { draft: saved && saved.edited ? saved.edited : Draft.textOf(d), base: null, pasted: null, pasteInfo: null, scenario: null,
    error: null, fromDraft: S.campaign || null });
  S.extra.title = Draft.titleText(d);
  show('input', 'draft');
}
function liveCount() {
  clearTimeout(liveTimer);
  const turn = ++liveTurn;
  liveTimer = setTimeout(async () => {
    if (S.fromDraft && S.fromDraft === S.campaign && VAULT) VAULT.keepEdited(S.campaign, S.draft).catch(() => {});
    const box = liveBox;
    if (!box || !box.isConnected) return;
    if (Api.mock || !S.fromDraft || !S.doc || S.readGuide !== S.guide.replace(/\r\n?/g, '\n') || !S.draft.trim()) { box.replaceChildren(); return; }
    const base = draftRequest();
    if (base.error) return;
    const was = S.request;
    S.request = base.request || base;
    const req = finalRequest();
    S.request = was;
    let got;
    try { got = await Api.check(S.doc, req, null); } catch { return; }      // 못 받으면(너무 자주 등) 지난 줄을 그대로 둬요
    if (turn !== liveTurn || !box.isConnected) return;
    box.replaceChildren(...liveLine(got.result).map(([k, text]) => h('span', { 'data-k': k, text })));
  }, LIVE_WAIT);
}
// 숫자는 모두 서버 결과에서 와요. 고칠 것은 결과 화면의 "고칠 것"과 같은 셈(빠진 것 모두)이에요. 남은 예시는 p9가 찾은 곳 수예요
function liveLine(r) {
  const cond = id => S.doc.conditions.find(c => c.id === id) || {};
  const all = [...r.results, ...r.principles];
  const p9 = r.principles.find(p => p.rule_id === 'p9');
  const len = r.results.find(x => cond(x.condition_id).type === 'length' && Number.isFinite(x.actual));
  const range = (c, x, unit) => {
    const p = c.params || {};
    return p.min != null ? ` (가이드 ${x.expected.toLocaleString()}${unit} 이상)` : p.max != null ? ` (가이드 ${x.expected.toLocaleString()}${unit} 이하)` : '';
  };
  return [
    ['fix', `고칠 것 ${all.filter(x => x.status === 'missing').length}개`],
    ['chars', len ? `글자 ${len.actual.toLocaleString()}자${range(cond(len.condition_id), len, '자')}` : `글자 ${Array.from(S.draft).length.toLocaleString()}자`],
    ...r.results.filter(x => cond(x.condition_id).type === 'keyword_count' && Number.isFinite(x.actual)).map(x => {
      const c = cond(x.condition_id);
      return ['keyword', `키워드 "${((c.params || {}).keywords || []).join('/')}" ${x.actual}회${range(c, x, '회')}`];
    }),
    ['examples', `남은 예시 ${p9 && p9.status === 'missing' ? p9.draft_spans.length : 0}곳`]];
}

function viewDraft() {
  const tools = draftTools();
  const reader = aiReader(true);
  const box = Draft.view(S.doc, VOICE && VOICE.get(), tools);
  // 오른쪽 칸 (2026-12-07 카티 결정): 남은 일 칩(고칠 것 · 바꿀 곳 · 사진 자리 · 직접 볼 것 · 추천)과 고른 묶음 하나예요. 글 방향 추천과 검색 조언은 "추천"에 있어요
  const side = h('aside', { class: 'margin side', id: 'side', tabindex: '-1', 'aria-label': '초안 확인 결과' },
    box || !(WEBUI && WEBUI.draftCheckEmpty) ? Draft.checkView(tools, reader ? readerCard(reader) : null)
      : [WEBUI.draftCheckEmpty(), reader ? readerCard(reader) : null]);      // 초안이 없으면 무엇이 생기는지 미리 보여 줘요 (리릭님 화면)
  const chips = box && matchMedia(STACKED).matches ? side.querySelector('.group-chips') : null;      // 좁은 화면: 칩만 초안 위로 옮겨요
  // 화면 제목은 캠페인 이름이에요 (리릭님 시안). 맨 위 줄의 캠페인 이름은 제목과 겹쳐서 빼요. D-day와 마감일 줄은 그대로예요
  const campaign = VAULT && S.campaign ? VAULT.get(S.campaign) : null;
  const guideTitle = String(S.guide || '').split(/\r?\n/).map(line => line.trim()).find(line => line && !/^[-*#\s]+$/.test(line));
  const title = campaign && campaign.name || (guideTitle || '').replace(/^#{1,6}\s*/, '').replace(/[\[\]]/g, '').trim()
    || (S.extra && S.extra.title || '').trim() || '새 캠페인';
  const head = campLine(h('h1', { id: 'draft-page-title', tabindex: '-1', text: title }));
  head.classList.add('draft-head');
  if (head.querySelector('#camp-name')) head.querySelector('#camp-name').remove();
  head.querySelector('#back-input').textContent = '← 입력으로 돌아가기';
  return [
    head,
    h('div', { class: 'proof draft-proof' },
      h('div', { class: 'draft-main' }, chips, box || (WEBUI && WEBUI.draftEmpty ? WEBUI.draftEmpty() : h('p', { class: 'hint', text: '만든 초안이 없어요.' }))),
      side),
    // 아래 막대: 경험 메모와 "메모로 다듬기" (2026-12-07). 웹에서는 "이 초안으로 점검"도 여기 둬요 (2026-12-11. 자리만, 꾸미기는 리릭님 몫)
    withCheckButton(Draft.memoBar(), !!box),
  ];
}

// 초안에서 온 글을 점검하는 동안(입력 화면과 결과 화면) 금지 캠페인이면 초안 화면과 같은 경고를 위에 둬요 (2026-12-11 카티 결정)
function banTop() {
  const d = S.fromDraft && S.fromDraft === S.campaign && typeof Draft === 'object' ? Draft.current() : null;
  return d && Draft.banMarked(d, S.doc) ? Draft.aiMark(d, S.doc, 'check-ban-mark') : null;
}
function withCheckButton(bar, made) {
  if (bar && made && !SOURCE && Draft.current()) bar.append(button('이 초안으로 점검', 'quiet', checkThisDraft, { id: 'draft-to-check' }));
  return bar;
}

// 가이드의 나머지 조건(AI가 읽는 것)을 받아 조건 목록을 바꾸고 다시 점검해요. 코드 결과는 그동안 그대로 보여요.
async function readRest(clock = null) {
  const guide = S.readGuide;
  S.aiState = 'reading';
  S.aiMsg = '';
  if (S.view === 'result') render();
  let got;
  try {
    got = await Api.extract(guide, { ai: true, form: S.formPick || null });
  } catch (why) {
    if (S.readGuide !== guide) return;                  // 그새 다른 가이드로 점검했으면 버려요
    S.aiState = 'failed';
    S.aiMsg = why.message;
    if (S.view === 'result') render();
    runPhotos();                                        // 가이드의 나머지를 못 읽어도 사진 확인은 해요 (확장에서 AI 확인을 켰을 때만)
    if (clock) Api.timing({ first_ms: clock.first, full_ms: null, ai: 'failed' });
    return;
  }
  if (S.readGuide !== guide) return;
  if (got) {
    Object.assign(S, { dropped: got.dropped, form: shownForm(got.form), original: clone(got.doc), doc: withEdits(got.doc) });
  }
  S.aiState = 'done';
  if (!S.doc.conditions.length) S.aiMsg = '가이드에서 지킬 항목을 찾지 못했어요. 체험단 가이드가 맞는지 확인해 주세요.';
  await check({ quiet: true });
  if (S.view === 'result' && S.readGuide === guide) autoReader();      // 가이드를 다 읽은 뒤에 글 방향 추천을 자동으로 받아요 (2026-12-06 밤)
  if (clock) Api.timing({ first_ms: clock.first, full_ms: Math.round(performance.now() - clock.t0), ai: 'done' });
}

// 다시 받은 조건 목록에 블로거가 고친 값과 뺀 조건을 그대로 다시 적용해요
function withEdits(doc) {
  const out = clone(doc);
  out.conditions = out.conditions.filter(c => !(S.gone || new Set()).has(sig(c)));
  for (const c of out.conditions) {
    const edit = (S.edits || {})[sig(c)];
    if (edit) { Object.assign(c.params, edit); delete c.params.needs_review; }
  }
  return out;
}
const sig = c => `${c.type}|${c.guide_quote.start}|${c.guide_quote.end}`;

// 조건 빼기: 다시 점검하거나 가이드의 나머지를 읽어 와도 빠진 채로 남아요
function removeCondition(c) {
  const at = S.doc.conditions.findIndex(x => x.id === c.id);
  if (at < 0) return;
  S.removed.push(...S.doc.conditions.splice(at, 1));
  S.gone.add(sig(c));
}

// 결과 화면에서 받은 값(제목, 사진 수 등)을 원고 요청에 더해요
function finalRequest() {
  const e = S.extra, req = clone(S.request);
  // 제목은 블로거가 적은 것이 먼저예요 (처음 화면의 제목 칸 = 결과 화면의 "블로그 글 제목". 붙여 넣은 글에서 찾은 제목은 그 칸에 미리 채워요).
  // 사진 수 같은 다른 값은 받은 원고에 없을 때만 채워요
  if (e.title.trim()) req.title = e.title.trim();
  if (!req.title || !String(req.title).trim()) req.title = null;      // 제목을 모르면 null. 빈 글자("")로 보내지 않아요
  for (const [key, field] of [['photo', 'photo_count'], ['video', 'video_count'], ['map', 'has_map']]) {
    if (e[key] !== null && req[field] == null) { req[field] = e[key]; req.counts_source = 'user'; }
  }
  const tags = e.tags.split(/[,\s]+/).filter(Boolean).map(t => t.startsWith('#') ? t : '#' + t);
  req.hashtags = [...new Set([...req.hashtags, ...tags])];
  if (tags.length) req.tag_area = [...new Set([...(req.tag_area || []), ...tags])];    // 적은 태그는 태그 칸 태그예요 (태그 칸까지 세는 키워드 횟수)
  // 내가 더 넣고 싶은 키워드: 키워드 보기에서 세기만 해요. 저장하지 않아요 (2026-12-02 밤)
  const mine = [...new Set(e.mine.split(',').map(k => k.trim().slice(0, 40)).filter(Boolean))].slice(0, MY_KEYWORDS_MAX);
  if (mine.length) req.my_keywords = mine;
  // 말투 카드의 제목 습관: 점검 결과의 제목 추천 틀을 내 짜임으로 만들어요 (2026-12-02 밤). 숫자와 정해 둔 종류뿐이에요
  const card = VOICE && VOICE.get();
  if (card && card.title) req.title_habit = card.title;
  // 가이드 글도 같이 보내요 (2026-12-01): 서버의 코드가 가이드 문장을 그대로 옮긴 곳을 찾는 데만 써요. AI로 가지 않고, 서버에 남지 않아요.
  // 예시 모드에는 서버가 없어서 넣지 않아요. 너무 긴 가이드(서버 한도 20,000자)도 넣지 않아요
  const guide = S.readGuide || currentGuide();
  if (!Api.mock && guide.trim() && guide.length <= GUIDE_MAX) req.guide_text = guide;
  return req;
}

// quiet: 결과 화면을 그대로 두고 다시 점검해요 (AI가 나머지를 읽어 왔을 때, 조건을 고쳤을 때)
async function check({ quiet = false } = {}) {
  if (!quiet) {
    S.busy = 'check';
    show('busy', 'busy-title');
  }
  S.checking = true;                                    // 다시 점검하는 중 (화면을 다시 그리기 전까지)
  try {
    S.res = await Api.check(S.doc, finalRequest(), S.scenario);
  } catch (why) {
    S.checking = false;
    if (quiet) { S.aiMsg = why.message; render(); return; }
    return fail(why.message);
  }
  S.checking = false;
  S.judging = false;
  if (!quiet && !S.photoBusy) S.photo = { state: 'idle' };   // 지난 사진 확인 안내 줄은 지우고 시작해요
  if (quiet) render(); else { S.selected = null; show('result', 'summary'); }   // 코드로 센 결과를 먼저 보여 줘요
  if (S.aiState === 'done') runJudge();                 // 셀 수 없는 조건 판단은 조건을 다 읽은 뒤에
  if (S.aiState !== 'reading') runPhotos();             // 사진 확인도 조건을 다 읽은 뒤에 한 번 (확장에서 AI 확인을 켰을 때만)
}

// 서버가 "너무 자주"라고 답했는지 (429). 세부 항목 점검을 끌 때 봐요 (2026-12-04)
const tooOften = why => !!why && why.status === 429;

// 정적 결과를 보여 준 뒤에 불러요. 셀 수 없는 조건만 AI로 판단해 결과를 이어 붙여요.
// 다시 점검할 때 조건과 원고가 그대로면 AI를 다시 부르지 않고 지난 판단을 써요.
async function runJudge() {
  const mine = S.res;
  const asked = qualitative(mine.doc);
  S.judgeMsg = '';
  if (!S.ai || Api.mock || !asked.length) { markChanged(); keepLast(mine.result); render(); return; }
  const key = JSON.stringify([mine.doc, mine.request]);
  if (S.judged && S.judged.key === key) {
    mine.result = clone(S.judged.result);
    markChanged();
    keepLast(mine.result);
    render();
    return;
  }
  markChanged(new Set(asked.map(c => `condition:${c.id}`)));
  S.judging = true;
  render();
  try {
    const result = await Api.judge(mine.doc, mine.request);
    if (S.res !== mine) return;                         // 그새 다시 점검했으면 버려요
    mine.result = result;
    S.judged = { key, result: clone(result) };
    markChanged();
    keepLast(result);
  } catch (why) {
    if (S.res !== mine) return;
    // 서버가 "너무 자주"라고 답하면 세부 항목 점검을 끄고 까닭을 한 줄 보여 줘요 (2026-12-04 카티 결정). 다시 켜는 것은 블로거가 해요
    if (tooOften(why)) { S.ai = false; S.aiOff = `세부 항목 점검을 껐어요. ${why.message}`; }
    S.judgeMsg = tooOften(why) ? S.aiOff : why.message;      // 코드로 센 결과는 그대로 둬요
    keepLast(mine.result);
  } finally {
    if (S.res === mine) { S.judging = false; render(); }
  }
}

// ── 사진 확인 (크롬 확장에서만, "AI로 확인하기"를 켰을 때만. 2026-12-01) ─────────────────────
// 코드로 센 결과를 먼저 보여 준 뒤에 돌아요. 글쓰기 화면의 사진·스티커·배너 자리를 찍어(extension/capture.js) 서버로 보내고,
// 받은 조각은 그릴 때만 덧붙여요. 코드로 센 결과(S.res.result)는 바꾸지 않아요. 실패해도 코드 결과는 그대로예요.
const PHOTO_PX = { find: 256, read: 1024, show: 512 };     // 긴 쪽 크기. 1차는 작게, 다시 볼 것만 크게
const PHOTO_BYTES = { find: 45000, read: 280000, show: 45000 };   // 한 장의 바이트 (서버 한도보다 조금 작게)
const PHOTO_MAX = 40;                                       // 한 번에 보내는 사진 수 (contracts/photo-request)
const PHOTO_HINT = '사진까지 확인하려면 주소창 옆 Helpry 아이콘을 한 번 눌러 주세요.';
// 사진 내용 항목: 사진 수 조건에 대상이 있는 것, 사진을 봐야 아는 항목 (ai/photos.py의 subjects와 같아요)
const isSubject = c => !c.countable && !(c.params || {}).unverified
  && (c.type === 'photo_count' ? !!(c.params || {}).subject && !(c.params || {}).gif : aboutPhoto(c) && !!(c.params || {}).question);

// 사진을 볼 일이 있는지: 글자 협찬 문구가 제목이나 글 앞에 있으면 협찬 표시는 보지 않아요. 가이드에 사진 내용 항목이 있으면 그것만 봐요.
function photoNeeds(res) {
  const p1 = res.result.principles.find(p => p.rule_id === 'p1');
  return { find: !(p1 && p1.status === 'kept' && p1.draft_spans.length), show: res.doc.conditions.some(isSubject) };
}
// 지난 사진 결과는 세 조각으로 기억해요 (S.photoDone). 글의 사진이 그대로일 때만 쓰고, 조각마다 다시 물을 때가 달라요.
// - found: 1차(다시 볼 번호, 얼굴·차 번호 팁). 사진만 보면 되는 답이라 가이드가 바뀌어도 그대로 써요
// - read: 2차(협찬 표시 항목). 협찬 쪽 코드 결과나 가이드의 협찬 문구 항목이 달라지면 다시 물어요
// - show: 사진 내용 항목. 가이드의 사진 내용 항목이 달라지면 다시 물어요 (가이드만 바꾸면 이것만 다시 해요)
function readBasis(res) {
  const p1 = res.result.principles.find(p => p.rule_id === 'p1');
  const guide = res.doc.conditions.filter(c => c.type === 'disclosure');
  // 체험단 배너 항목도 같은 배너를 보는 것이라 협찬 조각과 함께 바뀌어요 (be/photos.py)
  const loose = new Set([...guide.filter(c => c.countable && !(c.params || {}).phrase), ...res.doc.conditions.filter(isBannerItem)].map(c => c.id));
  return JSON.stringify([p1 && [p1.status, p1.draft_spans.length], guide.map(c => [c.id, (c.params || {}).phrase, (c.params || {}).position]),
    res.result.results.filter(r => loose.has(r.condition_id)).map(r => [r.condition_id, r.status, r.draft_spans.length])]);
}
const showBasis = res => JSON.stringify(res.doc.conditions.filter(isSubject).map(c => [c.id, c.type, c.params.min, c.params.subject, c.params.question]));
// 지금 코드 결과에 붙여도 되는 조각만 골라요
function photoParts(res) {
  const done = S.photoDone, need = photoNeeds(res);
  if (!done || !S.ai) return {};
  return { found: need.find ? done.found : null, read: need.find && done.read && done.read.basis === readBasis(res) ? done.read : null,
    show: need.show && done.show && done.show.basis === showBasis(res) ? done.show : null };
}
// 화면에 그릴 결과: 코드로 센 결과에 사진 확인 조각을 덧붙인 것
function shownResult() {
  const { result } = S.res, { found, read, show } = photoParts(S.res);
  if (!found && !read && !show) return result;
  const results = [...(read ? read.results : []), ...(show ? show.results : [])];
  const swap = (items, key, patch) => items.map(item => patch.find(p => p[key] === item[key]) || item);
  return { ...result, principles: swap(result.principles, 'rule_id', read ? read.principles : []),
    results: swap(result.results, 'condition_id', results), tips: [...(result.tips || []), ...(found ? found.tips : [])] };
}
function setPhoto(state, more = {}) {
  S.photo = { state, ...more };
  if (S.view === 'result') render();
}
// 서버에 물어 조각을 받아요 (ask에 적힌 것만). 보내는 것은 번호, 종류, 맨 위인지, 잘라 줄인 사진뿐이에요 (사진 주소는 보내지 않아요)
async function askPhotos(res, ask, pictures, done) {
  const pack = (list, stage) => Promise.all(list.slice(0, PHOTO_MAX).map(async p =>
    ({ n: p.n, kind: p.kind, top: p.top, image: await p.image(PHOTO_PX[stage], PHOTO_BYTES[stage]) })));
  const base = { version: res.request.version };
  if (ask.find) {
    const found = await Api.photos({ ...base, stage: 'find', pictures: await pack(pictures, 'find') });
    done.found = { flagged: found.flagged, tips: found.tips };
  }
  if (ask.read) {
    const again = pictures.filter(p => done.found.flagged.includes(p.n));
    const read = again.length ? await Api.photos({ ...base, stage: 'read', pictures: await pack(again, 'read'), conditions: res.doc, request: res.request })
      : { principles: [], results: [] };
    done.read = { basis: readBasis(res), principles: read.principles, results: read.results };
  }
  const photos = pictures.filter(p => p.kind === 'photo');
  if (ask.show) {
    const shown = photos.length ? await Api.photos({ ...base, stage: 'show', pictures: await pack(photos, 'show'), conditions: res.doc, request: res.request })
      : { results: [] };
    done.show = { basis: showBasis(res), results: shown.results };
  }
}
// 코드 결과(와 가이드의 나머지)가 다 나온 뒤에 한 번 불러요. 같은 사진·같은 코드 결과면 다시 찍지도 묻지도 않아요.
// 사진을 넣거나 빼거나 바꿨으면 새 사진만 찍고(찍어 둔 것은 extension/capture.js가 사진 주소로 기억해요) AI에는 다시 물어요.
async function runPhotos() {
  const mine = S.res;
  if (!PHOTOS || !S.ai || Api.mock || !mine) {             // 꺼져 있으면 찍지도 묻지도 않아요
    if (S.photo.state !== 'idle') setPhoto('idle');
    return;
  }
  const need = photoNeeds(mine);
  if (!need.find && !need.show) return setPhoto('idle');
  if (S.photoBusy) { S.photoAgain = true; return; }      // 도는 중이면 끝난 뒤에 한 번 더 맞춰 봐요
  S.photoBusy = true;
  try {
    const listed = await PHOTOS.list();                  // 사진 자리만 읽어요 (찍지 않아요)
    if (S.res !== mine) return;
    if (listed.status !== 'ok') return setPhoto(listed.status === 'none' ? 'idle' : 'failed');
    // 글의 사진이 달라졌으면(넣음, 뺌, 바꿈) 지난 사진 결과를 버려요
    if (!S.photoDone || S.photoDone.signature !== listed.signature) S.photoDone = { signature: listed.signature, found: null, read: null, show: null, skipped: [] };
    const done = S.photoDone;
    const ask = { find: need.find && !done.found, read: need.find && !(done.found && done.read && done.read.basis === readBasis(mine)),
      show: need.show && !(done.show && done.show.basis === showBasis(mine)) };
    if (!ask.find && !ask.read && !ask.show) return setPhoto('done', { skipped: done.skipped, cut: listed.cut });
    setPhoto('running');
    const shot = await PHOTOS.capture(listed);           // 새 사진만 찍어요. 권한을 먼저 보고, 움직이며 찍고, 제자리로 되돌려요
    if (shot.status === 'no-permission') return setPhoto('need-icon', { tabId: shot.tabId });
    if (shot.status !== 'ok') return setPhoto('failed');
    done.skipped = shot.skipped;
    await askPhotos(mine, ask, shot.pictures, done);
    setPhoto('done', { skipped: shot.skipped, cut: listed.cut });
  } catch {
    setPhoto('failed');                                  // 코드로 센 결과는 그대로 둬요
  } finally {
    S.photoBusy = false;
    if (S.photoAgain) { S.photoAgain = false; runPhotos(); }
  }
}
// 권한이 없어 건너뛴 탭에서 블로거가 확장 아이콘을 누르면, 사진 확인만 이어서 돌려요 (코드 결과와 글의 AI 확인은 다시 돌리지 않아요)
if (PHOTOS) PHOTOS.onIcon = tabId => { if (S.view === 'result' && S.photo.state === 'need-icon' && S.photo.tabId === tabId) runPhotos(); };

// ── 결과: 교정지 ─────────────────────────────────────────────────────────

function feedback(kind, id, label, status) {
  const box = h('div', { class: 'fb', hidden: true });
  const agree = h('input', { type: 'checkbox', id: `agree-${kind}-${id}` });
  const send = button('보내기', 'quiet', async () => {
    // 동의한 경우에만, 해당 조건과 판정만 보내요. 원고 글과 note는 넣지 않아요.
    try {
      const got = await Api.feedback({ kind, id, label, status });
      box.replaceChildren(h('p', { class: 'hint', 'data-sent': id,
        text: got.saved ? '받았어요. 고마워요.' : '받았어요. 예시 모드라서 저장하지는 않아요.' }));
    } catch (why) {
      box.append(h('p', { class: 'field-err', text: why.message }));
    }
  }, { disabled: true, 'data-send': id });
  agree.addEventListener('change', () => { send.disabled = !agree.checked; });
  box.append(h('label', { class: 'opt', for: `agree-${kind}-${id}` }, agree,
    h('span', { text: '이 항목 이름과 결과만 보내는 데 동의해요. 내 글은 보내지 않아요.' })), send);
  return [button('결과가 이상해요', 'link', () => { box.hidden = !box.hidden; }, { 'data-wrong': id }), box];
}

function card(kind, r, opts = {}) {
  const id = kind === 'condition' ? r.condition_id : r.rule_id;
  const key = keyOf(kind, r);
  const cond = kind === 'condition' ? S.doc.conditions.find(c => c.id === r.condition_id) : null;
  const quote = cond && !(cond.params || {}).unverified ? String((cond.guide_quote || {}).text || '').trim() : '';
  return noteCard(kind, r, { ...opts, quote, tips: cardTips(cond && cond.id), changed: !!(S.changed && S.changed.has(key)),
    onPick: () => pick(key), foot: feedback(kind, id, r.label, r.status), edit: cond ? editor(cond) : null,
    edited: !!(cond && S.edits[sig(cond)]),
    // 글 AI가 본 항목이면, AI가 내 글에서 짚은 문장을 "자세히"에 보여 줘요 (상태는 늘 직접 볼 것이에요)
    evidence: cond && qualitative({ conditions: [cond] }).length ? evidenceOf(r, S.res && S.res.request) : '',
    // 세기 어려운 항목을 직접 볼 것으로 뒀는데 AI가 꺼져 있으면 켤 수 있다고 작게 알려요 (예시 모드는 켤 수 없어서 빼요)
    hint: cond && r.status === 'hold' && !S.ai && !Api.mock && qualitative({ conditions: [cond] }).length ? 'AI로 확인하기를 켜면 같이 볼게요' : null });
}

// 이 항목에 붙는 팁 (관련 항목 카드 바로 밑에 작게)
function cardTips(id) {
  const items = shownTips().map((t, i) => [t, i]).filter(([t]) => id && t.condition_id === id);
  return items.length ? h('ul', { class: 'card-tips' }, items.map(([t, i]) => tipItem(t, i, openTip))) : null;
}
// 조언의 "이렇게 바꿔 볼 수도 있어요": 누를 때만 바꿔 넣고 다시 점검해요 (2026-12-02 밤).
// 확장에서는 네이버 글쓰기 화면을 고치지 않아서 복사만 해요. 서식째 붙여 넣은 글은 서식을 지키려고 첫 줄도 복사만 해요
function applySuggest(t, btn) {
  const s = t.suggest;
  if (t.kind === 'title_pick') return copyText(s.text, btn, '복사했어요');      // 제목 추천은 어디서나 복사만 (2026-12-02 밤)
  const plain = !S.base && S.res && S.draft === S.res.request.draft_text;
  if (SOURCE || (s.field === 'body' && !plain)) return copyText(s.text, btn, '복사했어요');
  if (s.field === 'title') S.extra.title = s.text;
  else S.draft = S.draft.slice(0, s.at) + '\n' + s.text + S.draft.slice(s.at);
  start();
}
// AI 초안·추천 제목을 청할 때 가이드 글도 같이 보내요 (2026-12-04): 서버가 생성형 AI 금지를 가이드로 다시 판단하는 데만 써요.
// AI로 가지 않고 서버에 남지 않아요. 서버가 금지로 보면 그 까닭(ai_ban)을 조건 목록에 받아 적어서, 화면이 금지 안내로 바뀌어요.
// 금지 캠페인에서 블로거가 경고를 보고 "알겠습니다"를 눌렀으면 그것도 같이 보내요 (ban_ack. 2026-12-04 밤). 저장하지 않아요
// 금지 캠페인은 AI 요청마다 경고를 거쳐요 (2026-12-11 급한 버그: 다시 만들기는 경고를 거치지 않아서, 보관함에서 다시 연 뒤에는 확인 표시 없이 가서 막혔어요).
// 이 캠페인에서 이미 "알겠습니다"를 눌렀으면 창 없이 지나가요. 확인한 것은 지금처럼 저장하지 않아요
const BAN_CANCEL = '경고를 확인해야 AI로 만들 수 있어요.';
async function askAi(send, request) {
  if (typeof Draft === 'object' && !await Draft.warnBan(S.doc)) throw new Error(BAN_CANCEL);
  const guide = S.readGuide || currentGuide();
  const asked = typeof Draft === 'object' && Draft.banned(S.doc) && Draft.banAck() ? { ...request, ban_ack: true } : request;
  try {
    return await send(S.doc, guide.trim() && guide.length <= GUIDE_MAX ? { ...asked, guide_text: guide } : asked);
  } catch (why) {
    if (why.ai_ban) for (const doc of [S.doc, S.original]) if (doc) doc.ai_ban = why.ai_ban;
    throw why;
  }
}
// "추천 제목 받기" (2026-12-02 밤): 예시 모드에서는 단추가 없어요. 누를 때만 AI를 한 번 불러요.
// AI 금지 캠페인에도 단추가 있고, 누르면 먼저 경고해요 (2026-12-04 밤 카티 결정. 전에는 단추가 없었어요)
function aiTitle() {
  if (Api.mock || !S.doc || !S.res) return null;
  const ask = () => {
    const req = finalRequest();
    return askAi(Api.title, { version: '0.1', title: req.title || null, text: String(S.res.request.draft_text || '').slice(0, 20000),
      ...(typeof Draft === 'object' ? Draft.productPart(productNow()) : {}), ...(req.title_habit ? { title_habit: req.title_habit } : {}),
      ...readerForTitle() });      // 받은 글 방향 추천도 같이 실어요 (#162)
  };
  // 누르면 초안과 같은 확인 창이 하나씩 떠요 (제품 이름 → 금지 경고 또는 가이드 확인). 이 캠페인에서 한 번 지났으면 다시 묻지 않아요
  return typeof Draft === 'object' ? Object.assign(ask, { confirm: () => confirmAi() }) : ask;
}
// 글 방향 추천 (독자 엔진 첫 판, #155): 서버의 스위치가 켜졌을 때만(가이드 읽기 답의 표시) 카드가 생겨요. 꺼져 있으면 null이라 화면이 지금과 같아요.
// 단추 없이 자동으로 받아요 (2026-12-06 밤 카티 결정. 아래 autoReader). 금지 캠페인에서는 먼저 경고해요. 적은 키워드("키워드 보기")도 같이 보내요.
// 받은 결과는 보관함 캠페인과 같이 이 기기 안에 둬요 (#162, 2026-12-04 카티 결정). 가이드가 같으면 다시 부르지 않고, 가이드가 바뀌면 새 캠페인이라 다시 받아요
const readerGuide = () => S.readGuide || currentGuide();
// 글 방향 추천에 보내는 키워드: "더 넣고 싶은 키워드"에 적은 것. 키워드 칸은 단추와 같이 없앴어요 (2026-12-06 밤).
// 가이드에 키워드 항목이 없고 적은 것도 없으면 제품 이름이 가요. 블로거가 확인 창에서 확인한 이름일 때만이에요 (AI가 키워드를 만들지 않아요.
// 가이드에서 코드가 찾은 어림 이름은 키워드로 보내지 않아요. 점검에서는 확인 창이 없어서요)
const guideHasWords = () => S.doc.conditions.some(c => ['title_keyword', 'keyword_count'].includes(c.type)
  && ((c.params || {}).keywords || []).some(w => typeof w === 'string' && w.trim()));
function readerWords() {
  const name = !guideHasWords() && !String(S.extra.mine || '').trim() && Draft.named() ? productNow().trim() : '';
  return name ? { text: name, product: true } : { text: S.extra.mine || '', product: false };
}
const readerKeywords = () => readerWords().text.split(/[,，]/).map(s => s.trim()).filter(Boolean).slice(0, 10);
// 독자 엔진 자동 실행 (2026-12-06 밤 카티 결정. 전에는 "글 방향 추천 받기" 단추를 눌러야 받았어요):
// 점검하면 가이드를 다 읽은 뒤에, 초안은 만들기 바로 전에 한 번 불러요. 이 가이드의 추천을 받아 뒀으면(이 기기의 캠페인) 다시 부르지 않아요.
// 받는 중에 또 부르면 같은 요청을 기다려요 (두 번 부르지 않아요). 못 받으면 null이고 까닭 한 줄만 남겨요 (S.readerRun). 점검과 초안은 그대로 이어 가요.
// 못 받은 것은 두지 않아서, 다음에 점검하거나 초안을 만들 때 다시 불러요. 받는 동안 다른 가이드로 갔으면 그 결과는 버려요.
// AI 금지 캠페인 (2026-12-06 밤 카티 결정): 점검만 할 때는 경고 창 없이 받지 않고 결과 화면에 한 줄로 알려요 (서버가 금지로 새로 알려 줬을 때도).
// 경고 창은 초안을 만들 때만 떠요 (making). 초안 확인 창에서 이미 알겠다고 했으면 그대로 받아요.
// 예시 모드와 스위치가 꺼진 서버에서는 부르지 않아요
const READER_SAY = { busy: '읽을 사람과 글 방향을 찾고 있어요.', failed: '글 방향 추천은 받지 못했어요. 추천 없이 이어 가요.',
  often: '요청이 많아서 글 방향 추천은 받지 못했어요. 추천 없이 이어 가요.', declined: 'AI 사용을 막는 가이드라서 글 방향 추천은 받지 않았어요.' };
function autoReader(making = false) {
  if (!S.doc || typeof Draft !== 'object' || !Api.readerOn()) return Promise.resolve(null);      // 예시 모드에서는 스위치 표시가 오지 않아요
  const guide = readerGuide();
  if (S.reader && S.reader.guide === guide) return Promise.resolve(S.reader.result);
  const last = S.readerRun && S.readerRun.guide === guide ? S.readerRun : null;
  if (last && last.state === 'busy') return last.promise;
  if (last && last.state === 'declined' && !Draft.banAck()) return Promise.resolve(null);
  const run = { guide, state: 'busy', text: READER_SAY.busy };
  const redraw = () => { if (readerGuide() === guide && ['result', 'draft'].includes(S.view)) render(); };
  const stop = (state, text) => { Object.assign(run, { state, text }); return null; };
  const work = async () => {
    try {
      const w = readerKeywords();
      const request = { version: '0.1', ...Draft.productPart(productNow()), ...(w.length ? { keywords: w } : {}) };
      let got = null;
      for (let i = 0; i < 2 && !got; i++) {
        if (!(making ? await Draft.warnBan(S.doc) : !Draft.banned(S.doc) || Draft.banAck())) return stop('declined', READER_SAY.declined);
        try { got = await askAi(Api.reader, request); } catch (why) { if (i || !why.ai_ban || readerGuide() !== guide) throw why; }
      }
      if (readerGuide() !== guide) return stop('failed', READER_SAY.failed);
      S.reader = { guide, result: got };
      if (S.readerRun === run) S.readerRun = null;
      if (VAULT && S.readGuide === guide) VAULT.keep(S.campaign, savedNow()).then(id => { if (S.readGuide === guide) S.campaign = id; });
      return got;
    } catch (why) {
      return stop('failed', tooOften(why) ? READER_SAY.often : READER_SAY.failed);
    } finally { redraw(); }
  };
  S.readerRun = run;
  redraw();                                             // 받는 동안의 한 줄을 먼저 보여 줘요
  run.promise = work();
  return run.promise;
}
// 초안 화면의 한 줄: 추천 없이 만든 까닭 (못 받았거나 금지 가이드라 받지 않았을 때만)
const readerNote = () => { const r = S.readerRun; return r && r.guide === readerGuide() && r.state !== 'busy' ? r.text : ''; };
// 추천 카드에 넘기는 것. held: 초안 결과 화면이에요. 받아 둔 추천은 초안 요청에 실려 가니까, 스위치를 아직 모를 때도 그대로 보여 줘요 (2026-12-05 카티 결정).
// 서버 답이 꺼져 있다고 했으면 점검 결과처럼 보이지 않아요. state: 받는 중이거나 못 받았을 때의 한 줄 (없으면 카드가 없어요)
function aiReader(held = false) {
  if (!S.doc || typeof Draft !== 'object') return null;
  const guide = readerGuide();
  if (!Api.readerOn() && !(held && !Api.readerOff() && S.reader && S.reader.guide === guide)) return null;
  // 다시 만들기는 그 추천을 받을 때 보낸 키워드(결과의 블로거 키워드)로 해요. 다시 연 캠페인에서 제품 이름으로 돌아가지 않게요
  const sentWords = () => (S.reader && S.reader.guide === guide ? ((S.reader.result.search || {}).words || []).filter(x => x.source === 'blogger').map(x => x.word) : null);
  const base = () => { const w = sentWords() || readerKeywords(); return { ...Draft.productPart(productNow()), ...(w.length ? { keywords: w } : {}) }; };
  return { copy: copyText, got: () => (S.reader && S.reader.guide === guide ? S.reader.result : null), steps: readerSteps(guide, base),
    state: () => (S.readerRun && S.readerRun.guide === guide ? S.readerRun : null),
    own: readerOwn(guide, base),
    places: () => (S.view === 'result' ? recsNow() : null), names: () => Api.readerNames(), open: held,
    draft: () => (held ? Draft.current() : null),          // 초안 결과 화면: 미리보기 첫 두 줄이 지금 초안을 따라가요 (2026-12-10)
    // 점검 결과의 추천 제목을 고르거나 고치면 초안의 제목 칸과 같은 길로 그 제목만 코드로 다시 봐요 (2026-12-07 카티 결정. AI로 가지 않아요)
    checkTitle: title => draftTools().checkTitle(title) };
}
// 단계별 확인 시험 (2026-12-05): 시험 기간 이용 열쇠가 있을 때만. 참가 열쇠는 처음 한 번 동의를 묻고, 동의해야 단추가 생겨요.
// 관리자 열쇠(팀원)는 묻지 않고 단추가 생기고, 다시 만들기 횟수 제한이 없고 기록도 남지 않아요 (서버가 정해요).
// 열쇠가 없거나 참여하지 않기로 했으면 null이라 카드와 요청이 전과 같아요. 참가 열쇠의 다시 만들기는 카드 하나의 단계마다 다섯 번까지예요 (서버도 세요)
// ponytail: 남은 횟수와 카드 값은 화면 메모리에만 둬요. 보관함에서 다시 열면 새 카드로 세요
const REDO_MAX = 5;
const newCard = () => [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, '0')).join('');
function readerSteps(guide, base) {
  const admin = S.role === 'admin';
  if (!S.role || (!admin && S.testerOk === false)) return null;
  const cur = () => (S.reader && S.reader.guide === guide ? S.reader : null);
  return {
    on: () => admin || S.testerOk === true,
    asking: () => !admin && S.testerOk !== true,
    left: stage => (admin ? null : REDO_MAX - (((cur() || {}).redos || {})[stage] || 0)),      // 관리자는 null (횟수 없음)
    // 좋아요를 누른 단계는 다시 만들 수 없어요 (2026-12-11 카티 결정). 카드 값을 같이 보내서 서버도 같은 카드의 그 단계 다시 만들기를 막아요.
    // 다시 만든 단계는 새 결과라서 좋아요를 다시 누를 수 있어요
    liked: stage => !!((cur() || {}).liked || {})[stage],
    like: async stage => {
      const c = cur();
      const card = c.card || newCard();
      const got = await Api.step({ action: 'like', stage, card });
      if (cur() === c) S.reader = { ...c, card, liked: { ...c.liked, [stage]: true } };
      return got;
    },
    join: async () => {
      await Api.step({ action: 'join' });
      S.testerOk = true;
      await Store.set({ [TESTER_OK_KEY]: true });
    },
    decline: async () => { S.testerOk = false; await Store.set({ [TESTER_OK_KEY]: false }); },
    redo: async (stage, reason) => {
      const c = cur();
      const card = c.card || newCard();
      const got = await askAi(Api.reader, { ...base(), version: '0.3', redo: { stage, reason, card, keep: c.result } });
      S.reader = { ...c, result: got, card, redos: { ...c.redos, [stage]: ((c.redos || {})[stage] || 0) + 1 }, liked: { ...c.liked, [stage]: false } };
      if (VAULT && S.readGuide === guide) VAULT.keep(S.campaign, savedNow()).then(id => { if (S.readGuide === guide) S.campaign = id; });
      return got;
    } };
}
// 메모 반영해서 다시 보기 (2026-12-12 카티 결정): 첫 초안 뒤에 메모나 내 글이 들어오면 거기서 나온 것만 읽을 사람과 고를 이유에 보태고, 추천 제목도 거기에 맞춰 새로 받아요. 나머지는 지난 추천 그대로예요.
// 고를 이유가 가이드를 옮긴 말뿐이면(reasons_thin) 카드에 한 줄 적는 칸이 나와요. 블로거가 누를 때만 AI로 가고, 금지 캠페인은 askAi가 경고를 거쳐요.
// 좋아요를 눌렀어도 보태고, 새 결과라서 그 둘의 좋아요는 지워요. 적은 한 줄은 따로 저장하지 않아요 (받은 추천의 고를 이유에 남아요)
function readerOwn(guide, base) {
  const cur = () => (S.reader && S.reader.guide === guide ? S.reader : null);
  // 내 글은 점검 결과 화면에서만, 우리가 만든 초안에 없는 문장만 보내요 (AI가 쓴 문장이 블로거의 사실이 되지 않게)
  const facts = () => {
    const d = Draft.current();
    if (!d) return {};
    const lines = text => String(text || '').split(/\n+|(?<=[.!?])\s+/).map(s => s.trim()).filter(Boolean);
    const ours = new Set(lines(Draft.textOf(d)).map(s => s.replace(/\s+/g, '')));
    const memo = Draft.memo().trim();
    const post = S.view === 'result' && S.res ? lines(S.res.request.draft_text).filter(s => !s.includes('[예시]') && !ours.has(s.replace(/\s+/g, ''))).join('\n').slice(0, 20000) : '';
    return { ...(memo ? { memo } : {}), ...(post ? { post } : {}) };
  };
  const sign = f => JSON.stringify([f.memo || '', f.post || '']);
  return {
    said: () => (cur() || {}).ownSaid || '',
    next: () => !!(cur() || {}).ownNext,                  // 새 이유가 들어왔고 그 뒤로 초안을 다시 만들지 않았어요
    made: () => !!Draft.current(),
    ready: () => { const f = facts(); return !!cur() && Object.keys(f).length > 0 && sign(f) !== cur().ownUsed; },
    run: async said => {
      const c = cur(), part = facts();
      const got = await askAi(Api.reader, { ...base(), version: '0.4', again: { keep: c.result, ...part, ...(said ? { said } : {}), ...(c.card ? { card: c.card } : {}) } });
      if (cur() !== c) throw new Error('그 사이 추천이 바뀌었어요. 다시 눌러 주세요.');
      const found = JSON.stringify([got.readers, got.reasons]) !== JSON.stringify([c.result.readers, c.result.reasons]);
      // 추천 제목도 새로 왔어요. 블로거가 고르거나 고친 제목은 그대로 두고 나머지만 바꿔요. 고르지 않았으면 초안 제목도 새 첫째예요 (2026-12-12 카티 결정)
      const titled = found && JSON.stringify(titlesOf(got)) !== JSON.stringify(titlesOf(c.result));
      const picked = TITLE_NOW.get(c.result.click), mine = picked && picked.text ? picked : Draft.titleKept();
      const next = titled ? keepTitle(got, mine) : got;
      if (picked) TITLE_NOW.set(next.click, picked);
      S.reader = { ...c, result: next, liked: { ...c.liked, who: false, why: false }, ownUsed: sign(part),
        ownNext: !!c.ownNext || JSON.stringify(got.reasons) !== JSON.stringify(c.result.reasons),
        ownSaid: !found ? '새로 더할 것을 찾지 못해서 그대로 뒀어요.' : !titled ? '적은 말에서 나온 것만 더했어요. 나머지는 그대로예요.'
          : `적은 말에서 나온 것을 더했어요. ${mine ? '고른 제목은 두고 나머지 제목만 바꿨어요.' : '추천 제목도 새로 받았어요.'}` };
      // 고친 제목에는 "새로"를 붙이지 않아요 (블로거가 쓴 것이라서요)
      REDONE.set(next, titled && mine ? { ...c.result, click: { ...c.result.click, titles: [...c.result.click.titles, { text: mine.text, marks: [] }] } } : c.result);
      if (titled) Draft.retitle(draftTools(), kept => titlesOf(keepTitle(got, kept)));
      if (VAULT && S.readGuide === guide) VAULT.keep(S.campaign, savedNow()).then(id => { if (S.readGuide === guide) S.campaign = id; });
      render();
      const say = $('reader-own-said');
      if (say) say.focus();
    } };
}
// 다시 본 추천의 제목 셋: 블로거가 고르거나 고친 제목(kept)이 첫째이고 나머지 자리만 새 제목이에요. 질문형은 하나만 맨 뒤에 둬요. kept가 없으면 받은 그대로예요
function keepTitle(r, kept) {
  if (!kept || !titlesOf(r).length) return r;
  const asks = t => /[?？]/.test(t.text), rest = r.click.titles.filter(t => t.text !== kept.text), plain = rest.filter(t => !asks(t));
  const more = asks(kept) || !rest.some(asks) ? plain.slice(0, 2) : [...plain.slice(0, 1), rest.find(asks)];
  const marks = kept.marks.map(p => [kept.text.indexOf(p), p.length]).filter(([at]) => at >= 0).map(([start, n]) => ({ start, end: start + n }));
  return { ...r, click: { ...r.click, title: { ...r.click.title, text: (marks.length ? '[예시] ' : '') + kept.text }, titles: [{ text: kept.text, marks }, ...more] } };
}
// 메모를 적으면 단추가 나와요 (화면을 다시 그리지 않고 보이기만 바꿔요)
document.addEventListener('change', e => {
  const box = e.target.id === 'draft-memo-text' ? $('reader-own-again') : null, reader = box && aiReader(true);
  if (reader) box.hidden = !reader.own.ready();
});
// 초안·추천 제목 요청에 싣는 글 방향 추천 (draft-request·title-request의 reader): 받은 추천이 지금 가이드의 것일 때만. 읽을 사람 한 명, 고를 이유, 글 차례 (가이드가 정했으면 빈 목록)
function readerForDraft() {
  const r = S.reader && S.reader.guide === readerGuide() ? S.reader.result : null;
  const who = r && r.readers[0];
  if (!who || !who.who) return null;
  const t = renamed(r.promreader, Api.readerNames());      // PromReader와 글 꼴 (2026-12-05). 옛 추천에는 없어서 싣지 않아요. 이름은 지금 이름표로 다시 붙여요 (2026-12-06)
  // 추천 제목과 미리보기 첫 두 줄 (2026-12-06 밤 카티 결정: 초안에 처음부터 녹여요). 가이드가 정한 자리(잠긴 것)와 코드가 넣은 협찬 줄은 싣지 않고, 표시([예시])는 떼요
  const bare = s => String(s || '').replace(/^\[예시\]\s*/, '').trim();
  const click = r.click || {};
  const title = click.title && !click.title.locked ? bare(click.title.text) : '';
  const lines = click.first_lines && !click.first_lines.locked ? click.first_lines.lines.filter(x => x.from === 'guess').map(x => bare(x.text)).filter(Boolean) : [];
  return { who: who.who, situation: who.situation, reasons: r.reasons.map(x => x.text).filter(Boolean),
    order: r.read_to_end.locked ? [] : r.read_to_end.order.map(x => x.part).filter(Boolean),
    ...(title ? { title } : {}), ...(lines.length ? { first_lines: lines } : {}),
    ...(t ? { type: { code: t.code, name: t.name }, layout: t.layout.map(b => ({ part: b.part, chars: b.chars, photos: b.photos })),
      shots: t.shots.map(s => ({ scene: s.scene, count: s.count })) } : {}) };
}
// 제목 요청에 싣는 것: 초안 요청과 같되 추천 제목과 미리보기 줄은 빼요 (title-request의 reader에는 그 칸이 없어서 넣으면 서버가 받지 않아요.
// 제목에는 읽을 사람·상황·고를 이유만 써요. 2026-12-06 밤)
function readerForTitle() {
  const r = readerForDraft();
  if (!r) return {};
  const { title, first_lines, ...rest } = r;
  return { reader: rest };
}
// "자리 보기": 팁 자리를 내 글에 연한 색으로 켜고 그 자리로 가요
function openTip(i) {
  S.tipsOpen = true;
  redrawSheet();
  showTip(i);
}

// 조건 고치기 (가볍게): 그 조건의 값(횟수·장수·글자 수, 키워드·태그)만 고치거나 조건을 지워요.
// 고친 값은 조건 표시(sig)로 기억해서, 원고를 다시 점검하거나 가이드의 나머지를 읽어 와도 남아요.
const EDIT_NUMBERS = { min: { keyword_count: '횟수', photo_count: '장수', video_count: '개수', length: '글자 수', link: '개수', hashtag: '태그 수' },
  max: { photo_count: '최대 장수' } };
const EDIT_LISTS = { keywords: '키워드 (쉼표로 나눠요)', tags: '태그 (쉼표로 나눠요)' };

function editor(c) {
  const p = c.params;
  const fields = [];
  if (c.countable && !p.unverified) {
    for (const [key, names] of Object.entries(EDIT_NUMBERS)) {
      if (Number.isInteger(p[key]) && names[c.type]) fields.push([key, names[c.type], 'number']);
    }
    for (const [key, name] of Object.entries(EDIT_LISTS)) {
      if (Array.isArray(p[key]) && (p[key].length || p.free)) fields.push([key, name, 'list']);
    }
  }
  const err = h('p', { class: 'field-err', role: 'alert' });
  const inputs = fields.map(([key, name, kind]) => {
    const id = `edit-${c.id}-${key}`;
    const input = h('input', { id, type: kind === 'number' ? 'number' : 'text', min: kind === 'number' ? 0 : null,
      inputmode: kind === 'number' ? 'numeric' : null, autocomplete: 'off' });
    input.value = kind === 'list' ? p[key].join(', ') : p[key];
    return [key, kind, input, h('div', { class: 'need' }, h('label', { for: id, text: name }), input)];
  });
  const save = () => {
    const patch = {};
    for (const [key, kind, input] of inputs) {
      if (kind === 'number') {
        const n = Number(input.value);
        if (input.value.trim() === '' || !Number.isInteger(n) || n < 0) { err.textContent = '0 이상의 숫자로 적어 주세요.'; return; }
        patch[key] = n;
      } else {
        const items = input.value.split(',').map(s => s.trim()).filter(Boolean).map(s => key === 'tags' && !s.startsWith('#') ? '#' + s : s);
        if (!items.length && !p.free) { err.textContent = '하나 이상 적어 주세요.'; return; }
        patch[key] = items;
      }
    }
    if (Number.isInteger(patch.max) && Number.isInteger(patch.min) && patch.max < patch.min) { err.textContent = '최대는 최소보다 작을 수 없어요.'; return; }
    Object.assign(p, patch);
    delete p.needs_review;
    S.edits[sig(c)] = { ...(S.edits[sig(c)] || {}), ...patch };
    check({ quiet: true });
  };
  const box = h('div', { class: 'edit-box', id: `edit-${c.id}`, hidden: true },
    inputs.map(x => x[3]),
    err,
    h('div', { class: 'edit-actions' },
      inputs.length ? button('고친 숫자로 다시 확인', 'quiet', save, { 'data-save': c.id }) : null,
      button('이 항목 지우기', 'link', () => { removeCondition(c); check({ quiet: true }); }, { 'data-delete': c.id })));
  const toggle = button('가이드 숫자 고치기', 'link', () => {
    box.hidden = !box.hidden;
    toggle.setAttribute('aria-expanded', String(!box.hidden));
    if (!box.hidden && inputs[0]) inputs[0][2].focus();
  }, { 'data-edit': c.id, 'aria-expanded': 'false', 'aria-controls': `edit-${c.id}` });
  return [toggle, box];
}

function allItems() {
  const { doc } = S.res, result = shownResult();
  const outside = new Set(doc.conditions.filter(c => c.type === 'outside_draft').map(c => c.id));
  // 지금 조건에 있는 것만 (예시 모드의 미리 계산한 결과에는 지운 조건이 남아 있을 수 있어요)
  const now = new Set(S.doc.conditions.map(c => c.id));
  const results = result.results.filter(r => now.has(r.condition_id));
  return {
    inside: [...results.filter(r => !outside.has(r.condition_id)).map(r => ['condition', r]),
      ...result.principles.map(p => ['principle', p])],
    outside: results.filter(r => outside.has(r.condition_id)),
  };
}

// 도움이 될 팁: 늘 보여 줘요. 지금 조건에서 나온 것만 보여 주고, 판정(allItems, fixNotes)에는 넣지 않아요
// "더 많이 눌리게" 카드는 숨겨서(results.js의 ADVICE_HIDDEN, 2026-12-05) 여기서 빼요. 그래야 원고에 카드 없는 자리 표시가 남지 않아요. 제목 추천은 남겨요
function shownTips() {
  const now = new Set(S.doc.conditions.map(c => c.id));
  return (shownResult().tips || []).filter(t => (!t.condition_id || now.has(t.condition_id))
    && !(ADVICE_HIDDEN.includes(t.group) && t.kind !== 'title_pick'));
}
const openTips = () => (S.tipsOpen ? shownTips() : []);      // 펼쳐 둔 동안만 원고에 표시해요

// 추천(제목·미리보기 첫 두 줄·대표 사진)을 내 글의 자리와 잇는 글자표: 지금 가이드로 받은 추천이 있을 때만 (2026-12-06)
const recsNow = () => (Api.readerOn() && S.reader && S.reader.guide === readerGuide() && S.res ? recPlaces(S.res.request, S.reader.result) : null);

// 원고 종이만 다시 그려요 (항목을 골랐을 때, 팁을 펼치거나 접었을 때)
function redrawSheet() {
  const picked = S.selected && allItems().inside.find(([kind, r]) => keyOf(kind, r) === S.selected);
  const sheet = $('manuscript');
  if (sheet) sheet.replaceWith(proofSheet(S.res.request, fixNotes(), picked && picked[1], openTips(), recsNow()));
}

function pick(key) {
  S.selected = key;
  redrawSheet();
  if ($('pick-bar')) $('pick-bar').replaceWith(pickBar());
  markPicked(key);
}

// 좁은 화면의 아래 띠 (2026-12-06): 글과 목록이 위아래라서, 고른 항목 한 줄과 앞·뒤, 목록으로 돌아가기를 화면 아래에 붙여 둬요.
// 넓은 화면에서는 보이지 않아요 (style.css). 앞·뒤는 번호가 있는 고칠 것만 차례로 돌아요
function pickBar() {
  const cur = S.selected && allItems().inside.find(([kind, r]) => keyOf(kind, r) === S.selected);
  const bar = h('div', { class: 'pick-bar', id: 'pick-bar', role: 'group', 'aria-label': '고른 항목', hidden: !cur || !cur[1].draft_spans.length });
  if (bar.hidden) return bar;
  const notes = fixNotes().filter(x => x.n), at = notes.findIndex(x => keyOf(x.kind, x.r) === S.selected);
  const step = (d, label, name) => (at < 0 ? null : button(label, 'quiet', () => pick(keyOf(notes[at + d].kind, notes[at + d].r)),
    { 'aria-label': name, 'data-step': String(d), disabled: !notes[at + d] }));
  bar.append(...tidy(step(-1, '‹', '앞 고칠 것'),
    h('span', { class: 'pick-bar-text' }, h('strong', { text: at < 0 ? STATUS[cur[1].status] : `고칠 것 ${at + 1} / ${notes.length}` }), ` · 글에서 ${cur[1].draft_spans.length}곳`),
    step(1, '›', '뒤 고칠 것'),
    button('목록', 'quiet', () => showCard(document.querySelector('#side [data-key].on')), { id: 'pick-bar-list' })));
  return bar;
}

// 고칠 곳 메모: 원고 전체에 대한 것(위치 없음)을 먼저, 그다음 원고에 나오는 차례대로 번호를 매겨요
function fixNotes() {
  const firstAt = r => {
    const s = r.draft_spans[0];
    return s ? (s.field === 'title' ? -1 : s.start) : -2;
  };
  let n = 0;
  return allItems().inside.filter(([, r]) => r.status === 'missing')
    .sort((a, b) => firstAt(a[1]) - firstAt(b[1]))
    .map(([kind, r]) => ({ kind, r, n: r.draft_spans.length ? ++n : null }));
}

// "점검에 필요한 것": 결과를 더 정확히 하려고 꼭 필요할 때만 묻는 칸
function needs() {
  const { request, result } = S.res;
  const doc = S.doc;                                  // 지금 조건 (고친 값이 바로 보이게)
  const byId = Object.fromEntries(result.results.map(r => [r.condition_id, r]));
  const has = type => doc.conditions.some(c => c.type === type && c.countable);
  const out = [];
  const titleConds = doc.conditions.some(c => c.countable && (c.type === 'title_keyword'
    || ['title', 'title_and_body'].includes((c.params || {}).scope)));
  if (request.title == null && titleConds) {
    out.push(['need-title', '블로그 글 제목', h('input', { type: 'text', id: 'need-title', value: S.extra.title, autocomplete: 'off' }),
      '제목을 알려 주시면 제목도 볼게요.']);
  }
  const counts = [['photo', 'photo_count', '사진 수', '장'], ['video', 'video_count', '동영상 수', '개']];
  for (const [key, field, name, unit] of counts) {
    if (request[field] == null && has(field)) {
      out.push([`need-${key}`, name, h('span', { class: 'with-unit' },
        h('input', { type: 'number', id: `need-${key}`, min: 0, inputmode: 'numeric', value: S.extra[key] ?? '' }), h('span', { text: unit })),
      '글만 붙여 넣어서 셀 수 없었어요.']);
    }
  }
  if (request.has_map == null && has('map')) {
    const sel = h('select', { id: 'need-map' }, [['', '모름'], ['true', '있음'], ['false', '없음']].map(([v, t]) => h('option', { value: v, text: t })));
    sel.value = S.extra.map === null ? '' : String(S.extra.map);
    out.push(['need-map', '지도', sel, '글만 붙여 넣어서 알 수 없었어요.']);
  }
  for (const c of doc.conditions.filter(c => c.params && c.params.free === true)) {
    out.push([`need-free-${c.id}`, '자율 키워드', h('input', { type: 'text', id: `need-free-${c.id}`, value: (c.params.keywords || []).join(', '),
      autocomplete: 'off' }), '일부 체험단 플랫폼 가이드는 지정 키워드 말고 직접 고른 키워드도 3번 이상 써야 해요. 고른 키워드를 적어 주세요.']);
  }
  for (const c of doc.conditions.filter(c => c.params && c.params.needs_review === true && Number.isInteger(c.params.min))) {
    out.push([`need-min-${c.id}`, `가이드 숫자: ${c.label}`, h('span', { class: 'with-unit' },
      h('input', { type: 'number', id: `need-min-${c.id}`, min: 0, inputmode: 'numeric', value: c.params.min }), h('span', { text: UNIT[c.type] || '' })),
    '가이드에서 이 숫자를 못 찾았어요. 가이드와 맞는지 봐 주세요.']);
  }
  // 태그 칸까지 세는 키워드(제목 + 본문 + 태그 칸)가 모자란데 붙여 넣은 글에 태그 칸이 없을 때 (글쓰기 화면 복사에는 따라오지 않아요)
  const tagScope = doc.conditions.some(c => c.countable && c.type === 'keyword_count' && (c.params || {}).scope === 'title_body_tags'
    && byId[c.id] && byId[c.id].status !== 'kept');
  const askTagArea = tagScope && !(S.request.tag_area || []).length;
  const cut = !!(S.info && S.info.tagsCut);           // 발행된 글에서 복사하면 아래 태그가 "+10"처럼 접혀 일부만 와요
  if (cut || askTagArea || doc.conditions.some(c => c.type === 'hashtag' && byId[c.id] && byId[c.id].status !== 'kept')) {    // 태그 칸을 몰라 태그 수를 판단 보류할 때도 물어요 (#83)
    out.push(['need-tags', cut || askTagArea ? '블로그 아래 태그 칸의 태그' : '에디터 태그 칸의 태그',
      h('input', { type: 'text', id: 'need-tags', value: S.extra.tags, placeholder: '#태그1, #태그2', autocomplete: 'off' }),
      cut ? '하단 태그는 직접 붙여 넣어 주세요. 발행된 글에서 복사하면 아래 태그가 일부만 따라와요.'
        : askTagArea ? '블로그 아래 태그 칸에 넣은 태그를 적어 주시면 함께 셀게요. 일부 체험단 플랫폼은 태그 칸의 키워드도 횟수에 들어가요.'
        : '태그 칸에 넣은 태그는 복사할 때 따라오지 않아요. 넣었다면 적어 주세요.']);
  }
  if (!out.length) return null;
  const err = h('p', { class: 'field-err', id: 'needs-err', role: 'alert' });
  const apply = () => {
    const num = id => { const el = $(id); if (!el || el.value.trim() === '') return null; const n = Number(el.value); return Number.isInteger(n) && n >= 0 ? n : NaN; };
    const vals = { photo: num('need-photo'), video: num('need-video') };
    if (Object.values(vals).some(Number.isNaN)) { err.textContent = '사진·동영상 수는 0 이상의 숫자로 적어 주세요.'; return; }
    if ($('need-title')) S.extra.title = $('need-title').value;
    if ($('need-photo')) S.extra.photo = vals.photo;
    if ($('need-video')) S.extra.video = vals.video;
    if ($('need-map')) S.extra.map = $('need-map').value === '' ? null : $('need-map').value === 'true';
    if ($('need-tags')) S.extra.tags = $('need-tags').value;
    for (const c of S.doc.conditions) {
      const free = $(`need-free-${c.id}`), min = $(`need-min-${c.id}`);
      if (free) {
        c.params.keywords = free.value.split(',').map(s => s.trim()).filter(Boolean);
        S.edits[sig(c)] = { ...(S.edits[sig(c)] || {}), keywords: c.params.keywords };
      }
      if (min && min.value.trim() !== '') {
        const n = Number(min.value);
        if (!Number.isInteger(n) || n < 0) { err.textContent = '가이드 숫자는 0 이상의 숫자로 적어 주세요.'; return; }
        c.params.min = n;
        delete c.params.needs_review;                    // 숫자를 확인했으면 표시를 지워요
        S.edits[sig(c)] = { ...(S.edits[sig(c)] || {}), min: n };
      }
    }
    check();
  };
  return h('section', { class: 'needs', id: 'needs', 'aria-labelledby': 'needs-title' },
    h('h2', { id: 'needs-title', text: '정확히 보려면 알려 주세요' }),
    h('div', { class: 'needs-fields' }, out.map(([id, name, input, help]) => h('div', { class: 'need' },
      h('label', { for: id, text: name }), input, h('p', { class: 'hint', text: help })))),
    err,
    button('다시 확인', 'quiet', apply, { id: 'recheck' }));
}

function conditionsList(formLine) {
  const d = S.doc;                                       // 지금 조건 (예시 모드의 결과는 처음 조건으로 미리 계산한 값이라 S.res.doc과 다를 수 있어요)
  // 가이드 형식 줄과 바꾸기는 여기에 있어요 (2026-12-06. 전에는 결과 머리). 바꾸기를 누르면 이 칸을 펼친 채로 다시 그려요
  return h('details', { class: 'fold', id: 'conds-list', open: S.picking },
    h('summary', { text: `가이드 항목 ${d.conditions.length}개` }),
    formLine,
    h('p', { class: 'hint', text: '항목이 아닌 줄은 빼고 다시 확인할 수 있어요.' }),
    h('ol', { class: 'conds' }, d.conditions.map(c => h('li', { class: 'cond', 'data-id': c.id },
      h('span', { class: 'kind', text: c.params.unverified ? '자동 확인 어려움' : TYPE[c.type] || c.type }),
      h('strong', { text: c.params.unverified ? `${c.label}. ${c.params.question}` : c.label }),
      c.guide_quote.text ? h('q', { class: 'quote', text: c.guide_quote.text }) : null,
      (c.extra_quotes || []).map(x => h('q', { class: 'quote quote-more', text: x.text })),
      button('이 항목 빼기', 'link', () => {
        removeCondition(c);
        check();
      }, { 'data-remove': c.id })))),
    S.removed.length ? h('p', { class: 'undo' }, `뺀 항목 ${S.removed.length}개. `,
      button('되돌리기', 'link', () => {
        const order = S.original.conditions.map(c => c.id);
        for (const c of S.removed) S.gone.delete(sig(c));
        S.doc.conditions.push(...S.removed.splice(0));
        S.doc.conditions.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
        check();
      }, { id: 'undo' })) : null);
}

// AI가 읽은 항목을 코드가 가이드에서 확인하지 못한 것(params.unverified)은 한 카드로 묶어요.
// 결과가 아니라서 "결과가 이상해요"를 두지 않아요. 무엇을 볼지는 서버가 항목마다 준 설명 그대로예요 (2026-12-08. 전에는 고정 문구 하나였어요).
// 하나면 카드의 한 줄이 그 설명이고, 여럿이면 자세히에 항목마다 설명과 가이드 문장(못 찾았으면 그렇다고)을 보여 줘요
function unreadCard(items, doc) {
  const quoteOf = r => String(((doc.conditions.find(c => c.id === r.condition_id) || {}).guide_quote || {}).text || '').trim();
  const r = { condition_id: 'unread', status: 'hold', label: `가이드에서 읽지 못한 부분 ${items.length}개`,
    note: items.length === 1 ? items[0][1].note : '자세히에 항목마다 볼 것을 적었어요.', draft_spans: [] };
  return noteCard('condition', r, { cls: 'note-card look',
    foot: h('ul', { class: 'unread-quotes', id: 'unread-quotes' }, items.map(([, x]) => h('li', {}, x.note,
      ' ', quoteOf(x) ? h('q', { class: 'quote', text: quoteOf(x) }) : h('small', { text: '가이드에서 위치를 찾지 못했어요' })))) });
}

// 고칠 것: 같은 종류 카드가 2개 넘으면 한 카드로 묶어요 (예: 본문 키워드 2가지). 하나하나는 그 안에 작게.
// 직접 볼 것 (2026-12-05): 같은 말(앞 문장)을 하는 카드끼리 묶어요. 그 말은 한 번만 쓰고, 항목 이름은 하나하나 그대로 둬요.
// 카드는 모두 접혀 있어요: 항목 이름과 한 줄만 먼저 보이고 누르면 펼쳐져요
const GROUP_NAME = { photo_count: '사진 내용', judgment: '직접 볼 내용', keyword_count: '본문 키워드', title_keyword: '제목 키워드',
  hashtag: '태그', required_phrase: '꼭 넣을 문구', banned_terms: '쓰면 안 되는 말', exact_phrase: '이름 표기', link: '링크' };
function grouped(entries, section) {           // entries: [{ kind, r, n }]
  const typeOf = e => (e.kind === 'condition' ? (S.doc.conditions.find(c => c.id === e.r.condition_id) || {}).type : null);
  const lists = [], byType = new Map();
  for (const e of entries) {
    const t = typeOf(e);
    if (t && byType.has(t)) { byType.get(t).push(e); continue; }
    const list = [e];
    if (t) byType.set(t, list);
    lists.push(list);
  }
  const cls = section === 'fix' ? 'note-card' : 'note-card look';
  if (section === 'look') return sameNote(entries).map(list => {
    if (list.length === 1) return card(list[0].kind, list[0].r, { n: list[0].n, cls, fold: true });
    const say = splitNote(list[0].r.note).head[0] || list[0].r.label;
    const exact = list.every(e => (splitNote(e.r.note).head[0] || e.r.label) === say);
    return h('li', { class: `${cls} group same-note hold` },
      h('div', { class: 'card-main' }, h('div', { class: 'card-text' },
        h('span', { class: 'label', text: `${list.length}개 · ${list.map(e => e.r.label).join(', ')}` }), h('strong', { class: 'say', text: say }))),
      h('ol', { class: 'sub-cards' }, list.map(e => card(e.kind, e.r, { n: e.n, cls: 'sub-card', fold: true, plain: exact }))));
  });
  return lists.map(list => {
    if (list.length === 1) return card(list[0].kind, list[0].r, { n: list[0].n, whole: section === 'fix', cls, fold: true });
    const type = typeOf(list[0]);
    const name = GROUP_NAME[type] || TYPE[type] || '항목';
    const say = section === 'fix' ? `${name} ${list.length}개를 고쳐 주세요` : `${name} ${list.length}개는 직접 확인해 주세요`;
    return h('li', { class: `${cls} group ${section === 'fix' ? 'missing' : 'hold'}`, 'data-group': type },
      h('div', { class: 'card-main' }, h('div', { class: 'card-text' },
        h('span', { class: 'label', text: `${name} ${list.length}개` }), h('strong', { class: 'say', text: say }))),
      h('ol', { class: 'sub-cards' }, list.map(e => card(e.kind, e.r, { n: e.n, cls: 'sub-card', fold: true }))));
  });
}

function viewResult() {
  const { exact, doc, request } = S.res;
  const { inside, outside } = allItems();
  const notes = fixNotes();
  const holds = inside.filter(([, r]) => r.status === 'hold').sort((a, b) => (a[0] === 'principle') - (b[0] === 'principle'));
  const unverified = new Set(doc.conditions.filter(c => (c.params || {}).unverified).map(c => c.id));
  const unread = holds.filter(([kind, r]) => kind === 'condition' && unverified.has(r.condition_id));
  // 네 묶음 (2026-12-08 카티 결정, results.js의 checkGroup): 사진 조건과 우리 기준 알림을 직접 확인할 것에서 따로 모아요. 서버 값은 그대로예요
  const rest = holds.filter(x => !unread.includes(x));
  const photoHolds = rest.filter(([, r]) => checkGroup(r, doc.conditions) === 'photo');
  const polish = rest.filter(([, r]) => checkGroup(r, doc.conditions) === 'polish');
  const look = rest.filter(x => !photoHolds.includes(x) && !polish.includes(x));
  const lookCount = look.length + (unread.length ? 1 : 0);
  const pasted = pasteLine(S.info);
  const kept = inside.filter(([, r]) => r.status === 'kept');
  const picked = S.selected && inside.find(([kind, r]) => keyOf(kind, r) === S.selected);
  const asked = qualitative(doc).length;
  const formName = S.form ? FORMS[S.form] : '일반';
  // 관련 항목 카드가 있는 팁은 그 카드 밑에. 없는 팁만 아래 "더 잘 쓰는 팁"으로
  const shown = new Set(inside.filter(([kind]) => kind === 'condition').map(([, r]) => r.condition_id));
  const numbered = shownTips().map((t, i) => [t, i]);
  const loose = numbered.filter(([t]) => !isAdvice(t) && (!t.condition_id || !shown.has(t.condition_id)));
  const advice = numbered.filter(([t]) => isAdvice(t));
  const pickForm = h('select', { id: 'form-pick', 'aria-label': '가이드 형식' },
    FORM_CHOICES.map(([value, text]) => h('option', { value, text: `${text} 가이드` })));
  pickForm.value = S.form || 'general';
  const copyBtn = button('문구 복사', 'quiet', () => copyText(DISCLOSURE_EXAMPLE, copyBtn, '복사했어요'), { id: 'copy-disclosure' });
  // 가이드 형식은 가이드의 칸 이름으로 알아봐요. 묻지 않고, 못 알아보면 일반 가이드로 읽어요
  const formLine = [
    h('p', { class: 'form-line', id: 'form-line' }, `${formName} 가이드로 읽었어요 · `,
      // 다시 그리면 위에서 펼쳐 둔 카드가 접혀서 자리가 밀려요. 누른 단추를 다시 보이게 하고 초점을 돌려줘요 (2026-12-06)
      button('바꾸기', 'link', () => {
        S.picking = !S.picking;
        render();
        const btn = document.getElementById('change-form');
        if (btn) { btn.scrollIntoView({ block: 'center' }); btn.focus(); }
      }, { id: 'change-form', 'aria-expanded': String(S.picking) })),
    S.picking ? h('div', { class: 'form-pick' }, pickForm,
      button('이 형식으로 다시 읽기', 'quiet', () => {
        S.formPick = pickForm.value;
        S.readGuide = null;                            // 같은 가이드라도 고른 형식으로 다시 읽어요
        start();
      }, { id: 'reread' })) : null];
  // 낚시성 제목·썸네일과 유행 키워드는 판정하지 않고 안내 한 줄만 (2026-12-02 밤). 직접 볼 것 칸의 마지막 줄이에요 (2026-12-06. 칸이 없으면 그 자리에)
  const bait = h('p', { class: 'hint', id: 'bait-line', text: '제목·대표 사진이 글 내용과 맞는지 직접 봐 주세요. 글과 상관없는 유행 키워드는 빼 주세요.' });
  // 확장에서는 글을 네이버 화면에서 고치니까, 누르면 바로 다시 읽어 확인해요
  const again = async () => {
    S.error = null;
    if (!SOURCE) return show('input', 'draft');
    const why = await readPost();                    // 누른 지금 편집 중인 글을 다시 읽어요
    return why ? fail(why, 'draft') : start();
  };
  const sums = [`고칠 것 ${notes.length}개`, photoHolds.length ? `사진에서 확인할 것 ${photoHolds.length}개` : null, `직접 확인할 것 ${lookCount}개`,
    polish.length ? `더 다듬기 ${polish.length}개` : null, `잘 지킨 것 ${kept.length}개`].filter(Boolean);
  // 요약 숫자가 칩이에요 (2026-12-07 카티 결정): 누르면 그 묶음만 보여요. 처음에는 고칠 것이에요. 글 아래에 있던 것은 "가이드·키워드"에 있어요
  // 사진에서 확인할 것과 더 다듬기는 0이면 칩이 없어요 (2026-12-08. 확장 패널이 좁아요)
  const chips = [{ id: 'fix', label: `고칠 것 ${notes.length}`, cls: notes.length ? 'has-fix' : '' },
    photoHolds.length ? { id: 'photo-check', label: `사진에서 확인할 것 ${photoHolds.length}` } : null, { id: 'look', label: `직접 확인할 것 ${lookCount}` },
    polish.length ? { id: 'polish', label: `더 다듬기 ${polish.length}` } : null,
    { id: 'rec', label: '추천' }, { id: 'kept', label: `잘 지킨 것 ${kept.length}` }, { id: 'guide', label: '가이드·키워드' }].filter(Boolean);
  const tabs = groupChips('result', '결과 묶음', chips);

  return [
    campLine(
      // 요약 한 줄은 화면에는 칩으로 보이고, 이 제목은 화면 읽기 프로그램과 초점 자리로 남겨요
      h('h1', { id: 'summary', class: 'offscreen', tabindex: '-1' }, sums.map((t, i) => [i ? h('span', { class: 'sep', text: ' · ' }) : null, h('span', { class: 'sum', text: t })])),
      pasted && h('p', { class: 'form-line', id: 'paste-line', text: pasted })),
    banTop(),
    !exact && h('p', { class: 'banner', id: 'mock-banner', text:
      '예시 모드라서 미리 계산해 둔 결과예요. 붙여 넣은 글과 고친 숫자는 서버에 연결하면 반영돼요.' }),
    S.aiState === 'reading' && h('p', { class: 'banner reading', id: 'ai-status', role: 'status',
      text: '가이드의 나머지를 읽고 있어요. 먼저 읽은 항목의 결과부터 보여 드려요.' }),
    S.aiState === 'failed' && h('div', { class: 'banner', id: 'ai-failed', role: 'alert' },
      h('p', { text: `가이드의 나머지를 읽지 못했어요. ${S.aiMsg} 먼저 읽은 결과는 그대로예요.` }),
      button('다시 시도', 'quiet', () => readRest(), { id: 'retry-ai' })),
    S.aiState === 'done' && S.aiMsg && h('p', { class: 'banner', id: 'ai-msg', role: 'status', text: S.aiMsg }),
    // 결과 전체에 대한 서버의 안내 (점검 결과의 notices. 예: 줄바꿈과 사진 정보가 빠진 붙여넣기). 안내가 없으면 아무것도 안 보여요
    (shownResult().notices || []).map(n => h('p', { class: 'banner notice', 'data-notice': n.kind, role: 'status', text: n.note })),
    S.judging && h('p', { class: 'banner', id: 'judge-status', role: 'status',
      text: `세기 어려운 항목 ${asked}개를 AI로 확인하는 중이에요. 지금은 자동으로 센 결과예요.` }),
    S.judgeMsg && h('p', { class: 'banner', id: 'judge-msg', role: 'status', text: `${S.judgeMsg} 자동으로 센 결과는 그대로예요.` }),
    S.photo.state === 'running' && h('p', { class: 'banner reading', id: 'photo-status', role: 'status', text: '사진 확인 중… 화면이 잠깐 움직여요' }),
    S.photo.state === 'need-icon' && h('p', { class: 'banner', id: 'photo-hint', role: 'status', text: PHOTO_HINT }),
    S.photo.state === 'failed' && h('p', { class: 'banner', id: 'photo-msg', role: 'status', text: '사진은 확인하지 못했어요' }),
    S.photo.state === 'done' && (S.photo.skipped || []).length ? h('p', { class: 'banner', id: 'photo-skipped', role: 'status',
      text: `${S.photo.skipped.join('·')}번째 그림은 못 봤어요. 나머지 사진만 확인했어요.` }) : null,
    // 사진이 많으면 앞의 40장만 봐요 (extension/capture.js의 LIMITS.pictures). 빠진 사진이 있다고 알려요
    S.photo.state === 'done' && S.photo.cut ? h('p', { class: 'banner', id: 'photo-cut', role: 'status', text: `앞의 사진 ${S.photo.cut}장만 확인했어요.` }) : null,
    h('div', { class: 'proof' },
      proofSheet(request, notes, picked && picked[1], openTips(), recsNow()),
      // 오른쪽 칸 (2026-12-07 카티 결정): 칩 → 정확히 보려면 알려 주세요 → 고른 묶음 하나. PC에서는 긴 글을 내려도 따라와요(sticky).
      // 좁은 화면과 확장에서는 "알려 주세요"가 고른 묶음 아래예요: 칩 바로 밑에 고칠 것이 보이게요
      // 묶음: 고칠 것 / 사진에서 확인할 것 / 직접 확인할 것 / 더 다듬기 / 추천(글 방향, 검색 조언, 제목) / 잘 지킨 것 / 가이드·키워드(글 아래에 있던 것)
      h('aside', { class: 'margin side', id: 'side', 'aria-label': '확인 결과' },
        tabs,
        matchMedia(STACKED).matches ? null : needs(),
        groupPanel('result', 'fix', h('section', { class: 'side-group', 'aria-labelledby': 'fix-title' },
          h('h2', { id: 'fix-title', text: `고칠 것 ${notes.length}개` }),
          notes.length ? h('ol', { class: 'notes', id: 'notes' }, byBasis(notes, list => grouped(list, 'fix')))
            : h('p', { class: 'clean', id: 'notes-empty', text: '고칠 것이 없어요. 남은 묶음만 확인해 주세요.' }))),
        photoHolds.length ? groupPanel('result', 'photo-check', h('section', { class: 'side-group', id: 'photo-check-list', 'aria-labelledby': 'photo-check-title' },
          h('h2', { id: 'photo-check-title', text: `사진에서 확인할 것 ${photoHolds.length}개` }),
          h('p', { class: 'hint', text: '사진을 보고 가이드대로 찍었는지 확인해 주세요.' }),
          h('ol', { class: 'notes', id: 'photo-check' }, grouped(photoHolds.map(([kind, r]) => ({ kind, r, n: null })), 'look')))) : null,
        groupPanel('result', 'look', h('section', { class: 'side-group look-fold', id: 'look-fold', 'aria-labelledby': 'look-title' },
          h('h2', { id: 'look-title', text: `직접 확인할 것 ${lookCount}개` }),
          lookCount ? [h('p', { class: 'hint', text: '자동으로 판단하기 어려운 것이에요.' }),
            h('ol', { class: 'notes', id: 'look' }, byBasis(look.map(([kind, r]) => ({ kind, r, n: null })), list => grouped(list, 'look'),
              unread.length ? unreadCard(unread, doc) : null))] : null, bait)),
        polish.length ? groupPanel('result', 'polish', h('section', { class: 'side-group', id: 'polish-list', 'aria-labelledby': 'polish-title' },
          h('h2', { id: 'polish-title', text: `더 다듬기 ${polish.length}개` }),
          h('p', { class: 'hint', text: '가이드 항목이 아니에요. 우리 기준으로 본 참고예요.' }),
          h('ol', { class: 'notes', id: 'polish' }, grouped(polish.map(([kind, r]) => ({ kind, r, n: null })), 'look')))) : null,
        groupPanel('result', 'rec', (r => r && readerCard(r))(aiReader()),
          h('section', { class: 'side-group recommend', id: 'recommend', 'aria-labelledby': 'recommend-title' },
            h('h2', { id: 'recommend-title', text: '추천' }),
            adviceGroups(advice, openTip, applySuggest, aiTitle()))),
        groupPanel('result', 'kept', h('section', { class: 'side-group', id: 'kept-list', 'aria-labelledby': 'kept-title' },
          h('h2', { id: 'kept-title', text: `잘 지킨 것 ${kept.length}개` }),
          kept.length ? h('ol', { class: 'rows', id: 'kept' }, byBasis(kept.map(([kind, r]) => ({ kind, r })),
            list => list.map(e => card(e.kind, e.r, { cls: 'row' })))) : null)),
        groupPanel('result', 'guide',
          looseTips(loose, openTip),
          keywordView(shownResult().keyword_view, S.extra.mine, value => { S.extra.mine = value; S.extra.mineSet = true; check({ quiet: true }); },
            !S.extra.mineSet && !guideHasWords() ? productNow().trim() : ''),
          outside.length ? h('details', { class: 'fold', id: 'outside-list' },
            h('summary', { text: `글 밖에서 확인할 것 ${outside.length}개` }),
            h('p', { class: 'hint', text: '등록 기간처럼 글만 봐서는 알 수 없는 것이에요. 위 개수에는 넣지 않았어요.' }),
            h('ul', { class: 'rows', id: 'outside' }, outside.map(r => h('li', { class: 'row plain' },
              h('strong', { class: 'label', text: r.label }), h('span', { class: 'line', text: r.note }))))) : null,
          conditionsList(formLine),
          h('details', { class: 'fold', id: 'disclosure' },
            h('summary', { text: '협찬 문구 예시' }),
            h('p', { class: 'example-text', id: 'disclosure-example', text: DISCLOSURE_EXAMPLE }),
            h('p', { class: 'hint', text: '정해진 예시 문구예요. 가이드가 문구를 따로 정했다면 가이드 문구를 쓰세요.' }),
            copyBtn),
          keywordLinks(doc)),
        matchMedia(STACKED).matches ? needs() : null)),
    pickBar(),
    // 아래 막대 (2026-12-07): 화면 아래에 늘 붙어 있어요. 좁은 화면에서 고른 항목의 띠(pick-bar)가 뜨면 이 막대는 숨어요
    h('div', { class: 'bar result-bar', id: 'result-bar' },
      // 좁은 화면에서는 "다시 확인"과 "초안 만들기"만 보여요 (style.css의 .long). 셋이 한 줄에 들어가요
      h('button', { type: 'button', class: 'primary', id: 'edit', onclick: again }, SOURCE ? null : h('span', { class: 'long', text: '글 고치고 ' }), '다시 확인'),
      // 이 가이드로 초안 만들기 (2026-12-05): 확인 창을 지나면 초안 결과 화면으로 가요
      h('button', { type: 'button', class: 'quiet', id: 'draft-go-result', onclick: makeDraft }, h('span', { class: 'long', text: '이 가이드로 ' }), '초안 만들기'),
      button('새로 확인하기', 'quiet', () => {
        Object.assign(S, { guide: '', draft: '', base: null, pasted: null, pasteInfo: null, info: null, scenario: null, doc: null, res: null,
          error: null, readGuide: null, campaign: null, draftStale: false,
          aiState: 'idle', aiMsg: '', edits: {}, gone: new Set(), formPick: null,
          extra: fresh(), last: null, changed: null, judged: null, selected: null, tipsOpen: false,
          photo: { state: 'idle' }, photoDone: null });
        show('input', 'page-title');
      }, { id: 'reset' })),
  ];
}

render();
if (VAULT) VAULT.load().then(render);                  // 보관함은 저장소에서 읽어 온 뒤에 한 번 더 그려요
const askSwitch = () => Api.health().then(render);      // 독자 엔진 스위치를 한 번 물어요. 다시 연 캠페인에도 추천 카드·받기 단추가 생겨요
askSwitch();
// 첫 사용 안내를 닫은 적이 있는지. 확장에서는 사진 확인 안내를 본 적이 없으면 한 번 다시 보여 줘요
if (VOICE) VOICE.load();                               // 말투 카드도 저장소에서 읽어요 (그 칸이 스스로 다시 그리고, 머리의 장수도 맞춰요)
if (typeof Store === 'object') Store.get([ONBOARD_KEY, PHOTO_NOTICE_KEY, AI_NOTICE_KEY, SHELF_KEY, ACCESS_KEY, TESTER_OK_KEY]).then(got => {
  S.aiNotice = !!got[AI_NOTICE_KEY];
  S.testerOk = typeof got[TESTER_OK_KEY] === 'boolean' ? got[TESTER_OK_KEY] : null;
  // 시험 기간인지, 둔 열쇠가 아직 맞는지 서버에 물어요. 열쇠가 필요한데 없거나 틀리면 열쇠 칸만 보여요. 서버에 닿지 못하면 그대로 두고 요청 때 알려요
  Api.useKey(got[ACCESS_KEY] || '').then(r => { S.role = r.need ? r.role : null; render(); }).catch(why => {
    if (!why.key) return;
    S.locked = true;
    if (got[ACCESS_KEY]) { S.keyMsg = '이용 열쇠가 더는 맞지 않아요. 받은 열쇠를 다시 넣어 주세요.'; Store.set({ [ACCESS_KEY]: null }); }
    render();
  });
  if (got[SHELF_KEY] === false && !matchMedia(NARROW).matches) shelfOpen = false;
  S.onboarded = !!got[ONBOARD_KEY] && (!PHOTOS || !!got[PHOTO_NOTICE_KEY]);
  render();
});

// 자체 시험과 화면 확인용 (평소에는 불러오지 않아요)
if (/^#(selftest|selftest-server|shot-\d)$/.test(location.hash)) document.body.append(h('script', { src: 'selftest.js' }));
