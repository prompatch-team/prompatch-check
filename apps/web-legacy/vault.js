// 캠페인 보관함 (웹과 크롬 확장 같이 써요). 블로거가 넣은 가이드를 캠페인별로 이 기기 안(store.js: 확장 저장소, 웹은 이 브라우저)에 둬요.
//
// 지키는 선 (extension/README.md):
// - 저장하는 것: 캠페인 이름, 가이드 글, 가이드에서 읽은 항목, 마감일, 지난 결과의 항목별 상태(잘 지킴·고칠 것·직접 볼 것), 확인한 제품 이름(#142),
//   받은 글 방향 추천(#162. 독자 엔진을 켰을 때만. 캠페인과 같이 지워지고 내보내져요),
//   우리가 만든 초안의 지문(2026-12-05. Style.sketch의 숫자 모음뿐이고 글로 되돌릴 수 없어요. 그 글로 말투 카드를 쌓지 않으려고요),
//   마지막으로 만든 초안 하나와 그 아래에 적은 경험 메모(2026-12-06 카티 결정. 다른 화면에 갔다 와도, 캠페인을 다시 열어도 보이게요. 캠페인과 같이 지워지고 내보내져요).
// - 저장하지 않는 것: 내 글(제목·본문). 이 파일은 내 글을 받지도 않아요.
// - 우리 서버에는 저장하지 않아요. 서버는 지금처럼 요청 때만 받아요.
// - 마감일이 지나고 KEEP_AFTER_DEADLINE일 뒤에 스스로 지워요. 캠페인마다 지우기 버튼이 있어요.
// - 내보내기·가져오기: 보관함을 파일 하나로 옮겨요 (컴퓨터를 바꿀 때, 웹↔확장). 파일은 블로거 기기에만 생기고 서버로 가지 않아요.
// - 웹은 공용 컴퓨터일 수 있어서 "이 브라우저에서 모두 지우기"가 있어요.
// 화면의 상태는 fe/app.js가 맡아요. 여기서는 app.js의 currentGuide, openSaved, forgetSaved, render만 불러요.
'use strict';

const PromPatchVault = (() => {
  const KEY = 'pp.campaigns';
  const KEEP_AFTER_DEADLINE = 14;     // 일. 수정 요청은 낸 뒤에 와서, 마감 뒤에도 잠깐 둬요 (우리 기준)
  const KEEP_WITHOUT_DEADLINE = 60;   // 일. 마감일을 모르는 캠페인은 넣은 날부터 (우리 기준)
  const MAIN = ['keyword_count', 'title_keyword', 'length', 'photo_count', 'video_count', 'hashtag', 'link', 'map'];   // 목록에 먼저 보여 줄 항목
  let items = {};                     // id → 캠페인
  let name = '', note = '', fileNote = '', busy = false;
  const BACKUP = 'prompatch-backup', STYLE_KEY = 'pp.style', VOICES_KEY = 'pp.voices';     // 내보낸 파일의 표시, 합친 말투 카드와 쌓인 카드 자리 (voice.js의 KEY·LIST와 같아요)
  const MAX_FILE = 5 * 1024 * 1024;
  const DAY = /^\d{4}-\d{2}-\d{2}$/;

  const save = () => Store.set({ [KEY]: items });
  // 이 캠페인이 지워지는 날
  const dropDay = c => (c.deadline ? Calendar.addDays(c.deadline, KEEP_AFTER_DEADLINE) : Calendar.addDays(c.savedAt, KEEP_WITHOUT_DEADLINE));
  const list = () => Object.values(items).sort((a, b) => (a.deadline || '9999') < (b.deadline || '9999') ? -1 : 1);
  // "주요 항목 3~4개": 셀 수 있는 항목의 이름을 정해진 차례로
  const mainLabels = doc => doc.conditions.filter(c => c.countable && MAIN.includes(c.type))
    .sort((a, b) => MAIN.indexOf(a.type) - MAIN.indexOf(b.type)).slice(0, 4).map(c => c.label);

  // 저장소에서 읽고, 지울 날이 지난 캠페인을 지워요
  async function load(today = Calendar.today()) {
    items = (await Store.get(KEY))[KEY] || {};
    const old = Object.values(items).filter(c => dropDay(c) < today);
    for (const c of old) delete items[c.id];
    if (old.length) await save();
  }

  // 읽은 가이드를 넣거나(새 캠페인), 같은 가이드가 있으면 그 캠페인을 고쳐요. now: app.js가 준 것 { guide, doc, form, full, edits, gone, last }
  async function keep(id, now) {
    const old = items[id] || Object.values(items).find(c => c.guide === now.guide);
    // 읽은 마감일이 이미 지울 날을 넘겼으면(옛 가이드, 잘못 읽은 날짜) 모르는 것으로 둬요. 넣자마자 지워지지 않게요
    const due = Calendar.deadline(now.guide);
    const c = old || { id: 'c' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), savedAt: Calendar.today(),
      name: name.trim() || Calendar.nameOf(now.guide), deadlineFrom: 'guide',
      deadline: due && Calendar.addDays(due, KEEP_AFTER_DEADLINE) >= Calendar.today() ? due : null };
    // 이름 칸에 적은 이름이 있으면, 같은 가이드로 이미 넣어 둔 캠페인(점검 중에 저절로 넣은 것)도 그 이름으로 바꿔요 (2026-12-11 카티 결정:
    // 가이드 첫 줄 이름이 남아서 보관함·대시보드에 적은 이름이 안 보였어요). 적은 이름은 한 번 쓰고 비워요.
    // 보관함에서 연 캠페인(id로 찾은 것)은 이름 칸이 없는 화면이라 바꾸지 않아요 (적어 두고 다른 캠페인을 열어 점검해도 그 이름이 그대로예요)
    const opened = !!(id && items[id]);
    const named = name.trim() && !opened ? { name: Array.from(name.trim()).slice(0, 30).join('') } : {};
    if (!opened) name = '';
    items[c.id] = { ...c, ...now, ...named };
    await save();
    return c.id;
  }

  // "보관함에 넣기": 글 없이 가이드만 읽어서 넣어요. done: 넣고 그 캠페인을 연 뒤에 할 일 ("초안 만들기"를 고르면 확인 창으로 이어요)
  async function put(done) {
    const guide = currentGuide();
    if (!guide.trim()) { note = '가이드를 붙여 넣어 주세요.'; return render(); }
    busy = true;
    note = '가이드를 읽고 있어요. 조금 걸릴 수 있어요.';
    render();
    let got, full = true;
    try {
      try { got = await Api.extract(guide); }
      catch { got = await Api.extract(guide, { ai: false }); full = false; }      // 나머지를 못 읽었으면 점검할 때 다시 읽어요
    } catch (why) {
      busy = false;
      note = why.message;
      return render();
    }
    busy = false;
    note = '';
    const id = await keep(null, { guide, doc: got.doc, form: got.form, full, edits: {}, gone: [], last: null });
    openSaved(items[id]);
    if (typeof done === 'function') done();
  }

  // 내보내기: 보관함과 말투 카드를 JSON 파일 하나로 내려받아요
  async function exportAll() {
    const got = await Store.get([KEY, STYLE_KEY]);
    const file = { kind: BACKUP, version: 1, made: Calendar.today(), campaigns: got[KEY] || {}, style: got[STYLE_KEY] || null };
    const url = URL.createObjectURL(new Blob([JSON.stringify(file)], { type: 'application/json' }));
    const a = h('a', { href: url, download: `prompatch-${Calendar.today()}.json` });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    fileNote = '파일로 내보냈어요. 가이드와 만든 초안, 메모가 들어 있어요. 다른 사람에게 보내지 마세요.';
    render();
  }
  // 글 방향 추천(#162)은 화면이 그릴 수 있는 모양일 때만 가져와요
  // 옛 추천(0.1)도 받아요: PromReader 줄과 미리보기 첫 두 줄 없이 그려요 (2026-12-05). 지금 서버가 내는 0.3도 받아요 (2026-12-10)
  const readerOk = r => !!r && ['0.1', '0.2', '0.4'].includes(r.version) && Array.isArray(r.readers) && Array.isArray(r.reasons) && !!r.search && Array.isArray(r.search.words)
    && !!r.click && !!r.read_to_end && Array.isArray(r.read_to_end.order) && Array.isArray(r.to_check) && !!r.hypothesis;
  // 가져온 캠페인은 아는 칸만 남겨요 (모양이 다르면 버려요)
  function fromFile(c) {
    if (!c || typeof c.id !== 'string' || !/^c[a-z0-9]{4,20}$/.test(c.id) || typeof c.name !== 'string' || typeof c.guide !== 'string'
      || !c.doc || !Array.isArray(c.doc.conditions) || !DAY.test(c.savedAt || '') || (c.deadline != null && !DAY.test(c.deadline))) return null;
    return { id: c.id, savedAt: c.savedAt, name: c.name.slice(0, 30), deadline: c.deadline || null, deadlineFrom: c.deadlineFrom === 'manual' ? 'manual' : 'guide',
      guide: c.guide, doc: c.doc, form: typeof c.form === 'string' ? c.form : null, full: !!c.full,
      edits: c.edits && typeof c.edits === 'object' ? c.edits : {}, gone: Array.isArray(c.gone) ? c.gone.filter(g => typeof g === 'string') : [],
      last: c.last && typeof c.last === 'object' ? c.last : null, ...(typeof c.product === 'string' ? { product: c.product.slice(0, 60) } : {}),
      ...(readerOk(c.reader) ? { reader: c.reader } : {}), ...(madeOf(c) ? { made: madeOf(c) } : {}),
      // 초안 지문도 같이 가져와요 (가져온 초안을 거의 그대로 올린 글로 말투 카드를 쌓지 않게요). 숫자 모음만 받아요
      ...(Array.isArray(c.aiPrints) ? { aiPrints: c.aiPrints.filter(p => Array.isArray(p) && p.length > 0 && p.length <= 64 && p.every(Number.isInteger)).slice(0, PRINTS) } : {}) };
  }
  // 가져오기: 같은 캠페인은 파일의 것으로 바꾸고, 지울 날이 지난 것은 바로 지워요
  async function importFile(file) {
    let data;
    try {
      if (!file || file.size > MAX_FILE) throw new Error('size');
      data = JSON.parse(await file.text());
      if (!data || data.kind !== BACKUP || data.version !== 1) throw new Error('kind');
    } catch {
      fileNote = '내보내기로 만든 파일이 아니에요. 다시 골라 주세요.';
      return render();
    }
    const got = Object.values(data.campaigns && typeof data.campaigns === 'object' ? data.campaigns : {}).map(fromFile).filter(Boolean);
    for (const c of got) items[c.id] = c;
    await save();
    await load();
    let style = false;
    if (data.style && typeof data.style === 'object' && typeof Style === 'object') {
      await Store.set({ [STYLE_KEY]: Style.clean(data.style), [VOICES_KEY]: null });      // 쌓인 카드 대신 가져온 카드 한 장으로 시작해요
      style = true;
      if (typeof PromPatchVoice === 'object') await PromPatchVoice.load();
    }
    fileNote = `캠페인 ${got.length}개${style ? '와 말투 카드' : ''}를 가져왔어요.`;
    render();
  }
  // 웹에서만: 이 브라우저에 둔 보관함과 말투 카드를 모두 지워요 (공용 컴퓨터)
  async function clearAll() {
    if (!window.confirm('이 브라우저의 보관함과 말투 카드를 모두 지울까요? 되돌릴 수 없어요.')) return;
    await wipe();
  }
  // 묻지 않고 지워요
  async function wipe() {
    const ids = Object.keys(items);
    items = {};
    await Store.set({ [KEY]: null, [STYLE_KEY]: null, [VOICES_KEY]: null });     // 빈 목록도 남기지 않고 지워요 (쌓인 말투 카드도)
    if (typeof PromPatchVoice === 'object') await PromPatchVoice.load();
    fileNote = '모두 지웠어요.';
    for (const id of ids) forgetSaved(id);
    render();
  }
  function fileTools() {
    const pick = h('input', { type: 'file', accept: '.json,application/json', id: 'vault-file', hidden: true, 'aria-hidden': 'true', tabindex: '-1' });
    pick.addEventListener('change', () => { importFile(pick.files[0]); pick.value = ''; });
    return h('div', { class: 'vault-files' },
      button('파일로 내보내기', 'link', exportAll, { id: 'vault-export' }),
      button('파일에서 가져오기', 'link', () => pick.click(), { id: 'vault-import' }), pick,
      Store.web ? button('이 브라우저에서 모두 지우기', 'link', clearAll, { id: 'vault-clear' }) : null,
      h('p', { class: 'hint', id: 'vault-file-note', role: 'status', text: fileNote }));
  }

  // 우리가 만든 초안의 지문을 그 캠페인에 둬요. 숫자 모음만 받고 글은 받지 않아요. 캠페인과 같이 지워져요
  const PRINTS = 5;                   // 캠페인마다 최근 5개 (우리 기준)
  async function addPrint(id, print) {
    const c = items[id];
    if (!c || !Array.isArray(print) || !print.length) return;
    items[id] = { ...c, aiPrints: [print, ...(c.aiPrints || [])].slice(0, PRINTS) };
    await save();
  }

  // 마지막으로 만든 초안과 경험 메모를 그 캠페인에 둬요 (2026-12-06 카티 결정). 기기 안에만 있고 캠페인과 같이 지워져요 (지우기, 마감 뒤 자동 삭제, 모두 지우기)
  // 화면이 그릴 수 있는 모양일 때만 두고 돌려줘요. 모양이 다르면(옛 판, 손댄 파일) 말없이 버려요
  const MEMO_MAX = 1000;              // 초안 요청의 memo 한도와 같아요
  const said = list => list == null || (Array.isArray(list) && list.every(x => x && typeof x.label === 'string' && typeof x.note === 'string'));
  const madeOk = d => !!d && typeof d.title === 'string' && Number.isInteger(d.examples) && !!d.progress && typeof d.progress === 'object'
    && Array.isArray(d.blocks) && d.blocks.length > 0 && d.blocks.every(b => b && typeof b.kind === 'string' && typeof b.text === 'string'
      && Array.isArray(b.parts) && b.parts.every(p => p && typeof p.text === 'string' && (p.from == null || Array.isArray(p.from))))
    && said(d.left) && said(d.advice)
    && (d.title_picks == null || (Array.isArray(d.title_picks) && d.title_picks.every(t => t && typeof t.text === 'string' && Array.isArray(t.marks))))
    && (d.advice || []).every(a => a.suggest == null || (typeof a.suggest.text === 'string' && typeof a.suggest.field === 'string'));
  // edited (2026-12-11 카티 결정): "이 초안으로 점검"으로 가져가 내 글 칸에서 고친 글이에요. 그 길로 들어온 글만 두고, 직접 붙여 넣은 글은 두지 않아요.
  // 초안 옆에 두고 초안과 같이 지우고 내보내요. 새 초안이 오면(문단이 달라지면) 버려요. 제목만 고른 것은 같은 초안이라 그대로 둬요
  const EDITED_MAX = 60000;            // 내 글 칸의 한도 (app.js의 MAX_DRAFT)
  const madeOf = c => (c && c.made && madeOk(c.made.result)
    ? { result: c.made.result, memo: typeof c.made.memo === 'string' ? Array.from(c.made.memo).slice(0, MEMO_MAX).join('') : '',
      ...(typeof c.made.edited === 'string' && c.made.edited.trim() ? { edited: Array.from(c.made.edited).slice(0, EDITED_MAX).join('') } : {}) } : null);
  async function keepMade(id, result, memo) {
    const c = items[id];
    if (!c || !madeOk(result)) return;
    const same = !!(c.made && c.made.edited && JSON.stringify(c.made.result.blocks) === JSON.stringify(result.blocks));
    items[id] = { ...c, made: madeOf({ made: { result, memo, ...(same ? { edited: c.made.edited } : {}) } }) };
    await save();
  }
  async function keepEdited(id, text) {
    const c = items[id];
    if (!c || !c.made || typeof text !== 'string') return;
    items[id] = { ...c, made: madeOf({ made: { ...c.made, edited: text } }) };
    await save();
  }

  async function remove(id) {
    delete items[id];
    await save();
    forgetSaved(id);
  }

  // 고른 캠페인의 도구: 마감일 고치기, 캘린더, 지우는 날, 지우기 (캠페인 머리에 붙어요. app.js의 campHead)
  function tools(c) {
    const date = h('input', { type: 'date', id: `due-${c.id}`, value: c.deadline || '', 'aria-label': `${c.name} 마감일` });
    date.addEventListener('change', async () => {
      items[c.id] = { ...c, deadline: date.value || null, deadlineFrom: 'manual' };
      await save();
      render();
    });
    return h('div', { class: 'vault-tools' },
      h('label', { class: 'hint', for: `due-${c.id}`, text: c.deadline ? '마감일' : '마감일을 골라 주세요' }), date,
      c.deadline ? Calendar.buttons(c.name, c.deadline) : null,
      h('span', { class: 'hint', text: `${Calendar.say(dropDay(c))}에 지워져요` }),
      button('지우기', 'link', () => remove(c.id), { 'data-drop': c.id }));
  }

  // 인덱스 탭: 마감 차례로 색 넷을 돌려 써요 (t0~t3). 누르면 그 캠페인을 열어요
  function row(c, picked, i) {
    return h('li', { class: `row vault-row t${i % 4}${picked ? ' on' : ''}`, 'data-campaign': c.id },
      button(c.name, 'link vault-name', () => openSaved(c, true), { 'aria-pressed': String(picked) }),
      h('span', { class: 'tab-dday', 'aria-hidden': 'true', text: Calendar.dday(c.deadline) || 'D-?' }),
      h('span', { class: 'line', text: [c.deadline ? `${Calendar.say(c.deadline)} 마감` : '마감일 모름', ...mainLabels(c.doc)].join(' · ') }));
  }

  // 가이드를 어디에 얼마나 두는지 한 줄 (보관함 아래에 늘 보여 줘요)
  const keepNote = () => (Store.web
    ? `가이드와 만든 초안은 이 브라우저 안에만 둬요. 마감 ${KEEP_AFTER_DEADLINE}일 뒤에 지워져요. 공용 컴퓨터라면 다 쓰고 지워 주세요.`
    : `가이드와 만든 초안은 이 컴퓨터의 확장 안에만 둬요. 마감 ${KEEP_AFTER_DEADLINE}일 뒤에 지워져요.`);

  return {
    load, keep, wipe, tools, keepNote, addPrint, keepMade, keepEdited, remove,
    typed: () => name.trim(),       // 아직 넣지 않은 캠페인의 이름 칸에 적은 이름 (없으면 ''). 편집 머리·결과 머리·캘린더가 가이드 첫 줄보다 먼저 써요
    made: id => madeOf(items[id]),      // 그 캠페인에 둔 마지막 초안과 메모 { result, memo, edited? } (없거나 모양이 다르면 null)
    prints: () => Object.values(items).flatMap(c => c.aiPrints || []),      // 모든 캠페인의 초안 지문 (voice.js가 비교해요)
    save: put,                // 가이드를 읽어 넣고 그 캠페인을 열어요 (넣은 뒤 할 일을 줄 수 있어요)
    all: list,                // 넣어 둔 캠페인 (마감 빠른 차례). 웹의 새 화면(web.js)이 목록을 그릴 때 써요
    files: fileTools,         // 파일로 내보내기·가져오기·모두 지우기 단추
    get: id => items[id] || null,
    // 고른 캠페인의 머리 한 줄: 마감일과 주요 항목 (app.js의 D-day 머리)
    lineOf: c => [c.deadline ? `${Calendar.say(c.deadline)} 마감` : '마감일 모름', ...mainLabels(c.doc)].join(' · '),
    // 결과가 한 번이라도 나온 캠페인 수 (재사용 숫자용. app.js가 개수만 보내요)
    checked: () => Object.values(items).filter(c => c.last).length,

    // 처음 화면 맨 위: 넣어 둔 캠페인 목록
    view(pickedId) {
      const all = list();
      return h('section', { class: 'sheet input-sheet vault', id: 'vault', 'aria-labelledby': 'vault-label' },
        h('p', { class: 'sheet-label', id: 'vault-label', text: '캠페인 보관함' }),
        all.length ? h('ul', { class: 'rows', id: 'vault-list' }, all.map((c, i) => row(c, c.id === pickedId, i)))
          : h('p', { class: 'hint', id: 'vault-empty', text: '아직 넣은 캠페인이 없어요. 아래에 가이드를 붙여 넣어 주세요.' }),
        fileTools(),
        h('p', { class: 'sheet-help', text: keepNote() }));
    },

    // 가이드 칸 아래: 이름 칸과 "보관함에 넣기"
    saveRow(pickedId) {
      if (pickedId) return h('p', { class: 'hint', id: 'vault-picked', text: '보관함에서 고른 캠페인이에요. 가이드를 고치면 새 캠페인으로 넣어요.' });
      const input = h('input', { type: 'text', id: 'vault-name', class: 'title-input', autocomplete: 'off', maxlength: '30',
        placeholder: '캠페인 이름 (비우면 가이드 첫 줄)', 'aria-label': '캠페인 이름' });
      input.value = name;
      // 적으면 편집 머리의 제목이 바로 따라와요. 비우면 다시 가이드 첫 줄이에요 (2026-12-11)
      input.addEventListener('input', () => { name = input.value; if (typeof retitle === 'function') retitle(); });
      return h('div', { class: 'vault-save' }, input,
        // 웹의 새 화면(2026-12-01 시안)에서는 "보관함에 저장"이라고 불러요. 확장 패널은 그대로예요
        button(typeof PromPatchWeb === 'object' ? '보관함에 저장' : '보관함에 넣기', 'quiet', put, { id: 'vault-put', disabled: busy }),
        h('p', { class: 'hint', id: 'vault-note', role: 'status', text: note }));
    },
  };
})();
