// 캠페인 보관함 (크롬 확장에서만). 블로거가 넣은 가이드를 캠페인별로 이 컴퓨터의 확장 저장소(chrome.storage.local)에 둬요.
//
// 지키는 선 (extension/README.md):
// - 저장하는 것: 캠페인 이름, 가이드 글, 가이드에서 읽은 항목, 마감일, 지난 결과의 항목별 상태(잘 지킴·고칠 것·직접 볼 것).
// - 저장하지 않는 것: 내 글(제목·본문). 이 파일은 내 글을 받지도 않아요.
// - 우리 서버에는 저장하지 않아요. 서버는 지금처럼 요청 때만 받아요.
// - 마감일이 지나고 KEEP_AFTER_DEADLINE일 뒤에 스스로 지워요. 캠페인마다 지우기 버튼이 있어요.
// 화면의 상태는 fe/app.js가 맡아요. 여기서는 app.js의 currentGuide, openSaved, forgetSaved, render만 불러요.
'use strict';

const PromPatchVault = (() => {
  const KEY = 'pp.campaigns';
  const KEEP_AFTER_DEADLINE = 14;     // 일. 수정 요청은 낸 뒤에 와서, 마감 뒤에도 잠깐 둬요 (우리 기준)
  const KEEP_WITHOUT_DEADLINE = 60;   // 일. 마감일을 모르는 캠페인은 넣은 날부터 (우리 기준)
  const MAIN = ['keyword_count', 'title_keyword', 'length', 'photo_count', 'video_count', 'hashtag', 'link', 'map'];   // 목록에 먼저 보여 줄 항목
  let items = {};                     // id → 캠페인
  let name = '', note = '', busy = false;

  const save = () => chrome.storage.local.set({ [KEY]: items });
  // 이 캠페인이 지워지는 날
  const dropDay = c => (c.deadline ? Calendar.addDays(c.deadline, KEEP_AFTER_DEADLINE) : Calendar.addDays(c.savedAt, KEEP_WITHOUT_DEADLINE));
  const list = () => Object.values(items).sort((a, b) => (a.deadline || '9999') < (b.deadline || '9999') ? -1 : 1);
  // "주요 항목 3~4개": 셀 수 있는 항목의 이름을 정해진 차례로
  const mainLabels = doc => doc.conditions.filter(c => c.countable && MAIN.includes(c.type))
    .sort((a, b) => MAIN.indexOf(a.type) - MAIN.indexOf(b.type)).slice(0, 4).map(c => c.label);

  // 저장소에서 읽고, 지울 날이 지난 캠페인을 지워요
  async function load(today = Calendar.today()) {
    items = (await chrome.storage.local.get(KEY))[KEY] || {};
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
    if (!old) name = '';
    items[c.id] = { ...c, ...now };
    await save();
    return c.id;
  }

  // "보관함에 넣기": 글 없이 가이드만 읽어서 넣어요
  async function put() {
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
  }

  async function remove(id) {
    delete items[id];
    await save();
    forgetSaved(id);
  }

  function row(c, picked) {
    const date = h('input', { type: 'date', id: `due-${c.id}`, value: c.deadline || '', 'aria-label': `${c.name} 마감일` });
    date.addEventListener('change', async () => {
      items[c.id] = { ...c, deadline: date.value || null, deadlineFrom: 'manual' };
      await save();
      render();
    });
    return h('li', { class: `row vault-row${picked ? ' on' : ''}`, 'data-campaign': c.id },
      button(c.name, 'link vault-name', () => openSaved(c), { 'aria-pressed': String(picked) }),
      h('span', { class: 'line', text: [c.deadline ? `${Calendar.say(c.deadline)} 마감` : '마감일 모름', ...mainLabels(c.doc)].join(' · ') }),
      h('div', { class: 'vault-tools' },
        h('label', { class: 'hint', for: `due-${c.id}`, text: c.deadline ? '마감일' : '마감일을 골라 주세요' }), date,
        c.deadline ? Calendar.buttons(c.name, c.deadline) : null,
        h('span', { class: 'hint', text: `${Calendar.say(dropDay(c))}에 지워져요` }),
        button('지우기', 'link', () => remove(c.id), { 'data-drop': c.id })));
  }

  return {
    load, keep,
    get: id => items[id] || null,

    // 처음 화면 맨 위: 넣어 둔 캠페인 목록
    view(pickedId) {
      const all = list();
      return h('section', { class: 'sheet input-sheet vault', id: 'vault', 'aria-labelledby': 'vault-label' },
        h('p', { class: 'sheet-label', id: 'vault-label', text: '캠페인 보관함' }),
        h('p', { class: 'sheet-help', text: `가이드는 이 컴퓨터의 확장 안에만 둬요. 마감 ${KEEP_AFTER_DEADLINE}일 뒤에 지워져요.` }),
        all.length ? h('ul', { class: 'rows', id: 'vault-list' }, all.map(c => row(c, c.id === pickedId)))
          : h('p', { class: 'hint', id: 'vault-empty', text: '아직 넣은 캠페인이 없어요. 아래에 가이드를 붙여 넣어 주세요.' }));
    },

    // 가이드 칸 아래: 이름 칸과 "보관함에 넣기"
    saveRow(pickedId) {
      if (pickedId) return h('p', { class: 'hint', id: 'vault-picked', text: '보관함에서 고른 캠페인이에요. 가이드를 고치면 새 캠페인으로 넣어요.' });
      const input = h('input', { type: 'text', id: 'vault-name', class: 'title-input', autocomplete: 'off', maxlength: '30',
        placeholder: '캠페인 이름 (비우면 가이드 첫 줄)', 'aria-label': '캠페인 이름' });
      input.value = name;
      input.addEventListener('input', () => { name = input.value; });
      return h('div', { class: 'vault-save' }, input,
        button('보관함에 넣기', 'quiet', put, { id: 'vault-put', disabled: busy }),
        h('p', { class: 'hint', id: 'vault-note', role: 'status', text: note }));
    },
  };
})();
