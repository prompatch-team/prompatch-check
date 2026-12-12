// 화면 자체 시험. index.html#selftest 로 열면 지어낸 예시로 흐름을 끝까지 눌러 보고 결과를 화면 아래에 적어요.
// index.html#shot-0 … #shot-9 는 그 화면까지만 가요 (캡처할 때). 평소에는 불러오지 않아요 (app.js 맨 아래).
'use strict';

(async () => {
  const checks = [];
  const ok = (name, pass) => checks.push([name, !!pass]);
  const wait = () => new Promise(r => setTimeout(r, 0));
  const settle = async () => { for (let i = 0; i < 6; i++) await wait(); };
  const until = async test => { for (let i = 0; i < 400 && !test(); i++) await new Promise(r => setTimeout(r, 25)); return test(); };
  const q = sel => document.querySelector(sel);
  const all = sel => [...document.querySelectorAll(sel)];
  const type = (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); };
  const paste = (el, html, plain) => {
    const dt = new DataTransfer();
    if (html) dt.setData('text/html', html);
    if (plain) dt.setData('text/plain', plain);
    el.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
  };
  // 처음에는 랜딩이 떠요 (리릭님 화면). 블로거처럼 "시작하기" → "계속 작성하기"를 눌러 점검 화면을 열고 시작해요
  const landingFirst = !!q('.landing') && !q('.landing').hidden && $('main').hidden;
  if (q('[data-open-dashboard]')) { q('[data-open-dashboard]').click(); q('[data-open-app]').click(); }
  ok('처음에는 랜딩이 보이고, "시작하기" → "계속 작성하기"로 점검 화면이 열림', landingFirst && q('.landing').hidden && $('dashboard').hidden && !$('main').hidden);
  // 캠페인 이름 (2026-12-11 카티 결정): 편집 머리의 제목은 이름 칸에 적은 이름이 먼저이고, 없으면 가이드 첫 줄이에요. 가이드를 고쳐도 적은 이름이 남아요.
  // 같은 가이드로 이미 넣어 둔 캠페인(점검 중에 저절로 넣은 것)도 적은 이름으로 바뀌어 보관함·대시보드에 같은 이름이 보여요
  if ($('vault-name') && $('page-title')) {
    const g = '지어낸 캠페인 첫 줄\n- 사진 10장 이상', doc = { version: '0.4', conditions: [] };
    type($('guide'), g);
    const fromGuide = $('page-title').textContent;
    type($('vault-name'), '내가 정한 캠페인');
    const typed = $('page-title').textContent;
    type($('guide'), g + '\n- 지도 넣기');
    const stays = $('page-title').textContent;
    type($('guide'), g);
    const typedName = VAULT.typed();
    type($('vault-name'), '');
    const back = $('page-title').textContent;
    await VAULT.load();                          // 처음 여는 보관함 읽기가 끝난 뒤에 넣어요 (넣은 것을 읽기가 덮지 않게)
    const id = await VAULT.keep(null, { guide: g, doc });
    const first = VAULT.get(id).name;
    type($('vault-name'), '내가 정한 캠페인');
    await VAULT.keep(null, { guide: g, doc });
    const renamed = VAULT.get(id).name, cleared = VAULT.typed();
    type($('vault-name'), '다른 이름');
    await VAULT.keep(id, { guide: g, doc });                 // 보관함에서 연 캠페인을 점검할 때: 적어 둔 이름으로 바꾸지 않아요
    const kept = VAULT.get(id).name;
    type($('vault-name'), '');
    refreshDashboard();
    const onDash = all('#dashboard-campaign-list strong').some(e => e.textContent === '내가 정한 캠페인');
    render();
    const onShelf = all('.vault-name').some(e => e.textContent === '내가 정한 캠페인');
    await VAULT.remove(id);
    type($('guide'), '');
    render();
    ok('캠페인 이름: 머리 제목은 적은 이름이 먼저(가이드를 고쳐도 남음), 비우면 가이드 첫 줄. 이미 넣은 같은 가이드 캠페인도 적은 이름으로 바뀌어 보관함·대시보드에 같은 이름',
      fromGuide === '지어낸 캠페인 첫 줄' && typed === '내가 정한 캠페인' && stays === '내가 정한 캠페인' && typedName === '내가 정한 캠페인'
      && back === '지어낸 캠페인 첫 줄' && first === '지어낸 캠페인 첫 줄' && renamed === '내가 정한 캠페인' && cleared === '' && kept === '내가 정한 캠페인' && onDash && onShelf && !VAULT.get(id));
  }
  // 예시 가이드와 원고를 칸에 넣어요 (2026-12-04: 화면의 "예시로 해 보기"는 뺐고, 시험은 예시 데이터(mock-data.js)를 그대로 써요)
  const sample = async id => {
    const s = MOCK.scenarios.find(x => x.id === id);
    Object.assign(S, { guide: s.guide, base: JSON.parse(JSON.stringify(s.request)), pasteInfo: null, draft: s.request.draft_text, pasted: s.request.draft_text,
      scenario: s.id, error: null, formPick: null });
    S.extra.title = s.request.title || '';
    render();
    await wait();
  };
  // 아래 막대의 "가이드 지켰는지 점검하기" (2026-12-07: 고르는 창을 없앴어요) → (서버 모드) 동의 창의 "점검 시작" (2026-12-05). 예시 모드는 동의 창 없이 바로 점검해요
  // 창이 닫힌 뒤에 이어져서(close 이벤트) 조금 기다려요. 점검 중 화면을 거쳤는지는 views에 남겨요
  const views = [];
  const realShow = window.show;
  window.show = (view, focusId) => { views.push(view); const out = realShow(view, focusId); if (view === 'busy') views.live = $('busy') && $('busy').getAttribute('aria-live'); return out; };
  // 화면은 입력 → 결과예요. 할 일은 입력 화면 아래 막대의 두 단추로 골라요 (2026-12-07). 처음 화면이 아니면 "입력으로 돌아가기"로 돌아가요 (적은 칸은 그대로)
  const toInput = async () => { if (S.view !== 'input' && $('back-input')) { $('back-input').click(); await wait(); } };
  // 서버 모드: 점검 단추를 눌러 동의 창(세부 항목 점검)까지 열어요
  const openConsent = async () => { views.length = 0; await toInput(); $('choose-check').click(); await until(() => !!$('use-ai')); };
  // 아래 막대의 "초안 만들기"
  const pickDraft = async () => { await toInput(); $('choose-draft').click(); await until(() => S.view === 'draft' || !!q('dialog.modal')); await settle(); };
  const pressCheck = async () => {
    views.length = 0;
    await toInput();
    $('choose-check').click();
    await settle();
    if ($('check-go')) { $('check-go').click(); await settle(); }
  };
  const go = pressCheck;
  // 가이드의 나머지(AI 몫)까지 다 읽을 때까지 기다려요 (예시 모드는 60ms쯤 걸리는 것처럼 흉내 내요)
  const ready = async () => { for (let i = 0; i < 300 && (S.view !== 'result' || S.aiState === 'reading' || S.checking); i++) await new Promise(r => setTimeout(r, 10)); };
  const run = async id => {
    if (id && S.view !== 'input') { $('edit').click(); await wait(); }
    if (id) await sample(id);
    await pressCheck();
    await ready();
  };
  const key = k => q(`[data-key="${k}"]`);
  // 자리로 갈 때 부드럽게 움직이지 않고 바로 가게 해요 (움직임을 줄인 설정처럼. results.js의 calmNow). 움직이는 동안에는 간 자리를 잴 수 없어요
  const realMedia = window.matchMedia.bind(window);
  window.matchMedia = query => (/prefers-reduced-motion/.test(query) ? { matches: true } : realMedia(query));
  // 묶음 칩 (2026-12-07): 칩을 누르면 그 묶음만 보여요. shown은 지금 보이는 묶음 이름들이에요
  const chip = (name, view = 'result') => q(`#${view}-groups [data-group="${name}"]`);
  const groupsShown = () => all('#side .group-panel').filter(e => !e.hidden).map(e => e.dataset.panel).join();
  // 웹의 붙박이 머리 띠(.top)에 가리지 않았는지: 그 자리의 위 끝이 띠의 아래 끝보다 아래에 있어요 (2026-12-09). 띠가 붙어 있지 않으면(확장 패널) 늘 참이에요
  const clearOfHead = el => { const top = q('.top'); return !top || getComputedStyle(top).position !== 'sticky' || el.getBoundingClientRect().top >= top.getBoundingClientRect().bottom - 1; };
  // 아래 막대에 가리지 않았는지: 그 자리의 아래 끝이 막대의 위 끝보다 위에 있어요. 위의 머리 띠에도 가리지 않아야 해요 (2026-12-09)
  const clearOfBar = el => { const bar = q('#main > .bar'); return !!el && (!bar || getComputedStyle(bar).display === 'none' || el.getBoundingClientRect().bottom <= bar.getBoundingClientRect().top + 1) && clearOfHead(el); };
  const A = 'https://example.invalid/';
  const HTML = `<div class="se-component se-text"><p>업체에서 제품을 받아 쓴 글이에요 🍵</p><p>둘째 줄 <a href="${A}a">링크</a></p></div>`
    + `<script>window.__pasted_script_ran = 1</script><p onclick="window.__pasted_script_ran = 1">굵은 <b style="background:url(${A}bg.png)">글</b></p>`
    + `<div class="se-component se-image"><img src="${A}1.jpg" onerror="window.__pasted_script_ran = 1" onload="window.__pasted_script_ran = 1"></div>`
    + `<div class="se-component se-image"><img src="${A}2.jpg"></div><iframe src="${A}frame"></iframe><a href="javascript:window.__pasted_script_ran = 1">누르지 마세요</a>`
    + `<div class="se-component se-sticker"><img src="${A}s.png"></div><div class="se-component se-text"><p>#본문태그</p></div>`;

  // ── 캡처용: 그 화면까지만 가요 ──
  const shot = /^#shot-(\d)$/.exec(location.hash);
  if (shot) {
    const n = Number(shot[1]);
    if (n === 0) {                 // 보관함에 캠페인 셋이 있는 처음 화면 (캡처용, 지어낸 예시 가이드)
      const today = Calendar.today(), camps = {};
      [['sample-2', '바다숲 녹차 스틱', 10], ['sample-1', '봄날 브런치 카페', 4], ['sample-3', '물결 수분 크림', 16]].forEach(([id, name, d], i) => {
        const sc = MOCK.scenarios.find(x => x.id === id);
        camps[`cshot${i}aaaa`] = { id: `cshot${i}aaaa`, savedAt: today, name, deadline: Calendar.addDays(today, d), deadlineFrom: 'manual',
          guide: sc.guide, doc: sc.doc, form: sc.form, full: true, edits: {}, gone: [], last: null };
      });
      await Store.set({ 'pp.campaigns': camps, 'pp.onboarded': true });
      S.onboarded = true;                                   // 캡처에서는 첫 사용 안내를 닫은 상태로
      await PromPatchVault.load();
      render();
      q('[data-campaign="cshot0aaaa"] .vault-name').click();
      await wait();
      window.scrollTo(0, 0);
    }
    if (n === 1) { await run('sample-1'); $('tips').open = true; }      // 도움이 될 팁을 펼친 결과 화면
    if (n === 2) await sample('sample-2');
    if (n === 3) await run('sample-2');
    if (n === 4) { await run('sample-3'); q('#notes .pick').click(); }
    if (n === 5) { await sample('sample-2'); S.busy = 'extract'; show('busy', 'busy-title'); }
    if (n === 6) { $('choose-check').click(); await settle(); }
    if (n === 7) await run('sample-4');
    if (n === 8) {                 // 모두 지킨 결과 (캡처용: 예시 2의 결과에서 빠짐을 지킴으로 바꿔 그려요)
      await run('sample-2');
      for (const r of [...S.res.result.results, ...S.res.result.principles]) if (r.status === 'missing') r.status = 'kept';
      render();
    }
    if (n === 9) { await sample('sample-2'); fail('서버에 닿지 못했어요. 인터넷 연결을 확인하고 다시 해 주세요.'); }   // 서버 오류 (캡처용)
    return;
  }

  // ── 서버에서 열었을 때: 진짜 서버를 불러 끝까지 가요 (be/test_server.py가 가짜 AI로 서버를 띄워서 돌려요) ──
  if (location.hash === '#selftest-server') {
    const two = MOCK.scenarios.find(s => s.id === 'sample-2');
    ok('서버 모드에서는 예시 모드 안내가 없고, 처음 화면에는 AI 체크가 없음 (점검하기를 누를 때 물어요)', !Api.mock && $('mode').hidden && !$('use-ai') && !$('ask-ai'));
    // 2026-12-02 카티 결정: 점검하기 아래 칸 대신, 왼쪽 메뉴의 크롬 확장 카드를 누르면 설치 창이 떠요
    const closedFirst = !!$('get-ext') && $('get-ext').tagName === 'DIALOG' && !$('get-ext').open;
    $('side-ext').click();
    ok('웹에서는 크롬 확장 카드를 누르면 설치 창이 뜨고, "크롬 확장 프로그램 설치" 링크와 설치하는 법 여섯 줄이 있음', closedFirst && $('get-ext').open
      && $('get-ext-link').getAttribute('href') === 'extension.zip' && all('#get-ext-steps li').length === 6);
    $('get-ext-close').click();
    type($('guide'), two.guide);
    // 글쓰기 화면 복사처럼 제목 없이 온 원고 + 처음 화면 제목 칸에 적은 제목
    const noTitle = JSON.parse(JSON.stringify(two.request));
    noTitle.title = null;
    Object.assign(S, { base: noTitle, draft: noTitle.draft_text, pasted: noTitle.draft_text });
    type($('post-title'), two.request.title);
    await openConsent();
    ok('점검하기에서 점검을 고르면 가운데 동의 창이 뜨고, "세부 항목까지 함께 점검하기"가 기본으로 켜져 있음', $('ask-ai').tagName === 'DIALOG' && $('ask-ai').open && $('use-ai').checked && !$('use-ai').disabled
      && $('ask-ai').textContent.includes('세부 항목까지 함께 점검하기') && $('ask-ai').textContent.includes('켜면 내 글이 AI 서비스(Anthropic)로 전송돼요.')
      && !$('ask-ai').textContent.includes('사진') && S.view === 'input' && !$('choose') && document.activeElement === $('check-go'));
    $('check-cancel').click();
    await settle();
    ok('"취소"를 누르면 동의 창이 닫히고 점검하지 않으며 입력 화면의 "점검하기"로 초점이 돌아옴', !$('ask-ai') && !q('dialog.modal') && S.view === 'input' && document.activeElement === $('choose-check'));
    await openConsent();
    $('use-ai').click();                                  // 이번에는 끄고 점검해요 (AI를 끈 결과를 먼저 봐요)
    $('check-go').click();
    ok('누르면 점검 중 화면이 먼저 나옴', await until(() => views.includes('busy')) && views.live === 'polite');
    ok('코드 결과를 먼저 보이고, 가이드의 나머지까지 읽으면 교정지가 채워짐 (조건 14개)',
      await until(() => S.view === 'result' && S.aiState === 'done' && !S.checking) && !$('mock-banner')
      && all('#conds-list .cond').length === 14);
    // 내 글 제목 줄의 제목 글자 (2026-12-07): 글 방향 추천이 오면 제목 앞에 추천 번호표가 붙어요. 번호표는 빼고 봐요
    const msTitle = () => [...$('ms-title').childNodes].filter(n => !(n.classList && n.classList.contains('rec'))).map(n => n.textContent).join('');
    ok('처음 화면 제목 칸에 적은 제목으로 제목 키워드를 판정함', S.res.request.title === two.request.title
      && msTitle() === two.request.title && !!key('condition:c1') && !key('condition:c1').classList.contains('hold') && !$('need-title'));
    // 점검하면 글 방향 추천을 자동으로 받아요 (2026-12-06 밤. 시험 서버의 독자 엔진은 가짜 답이에요). 추천이 와도 블로거가 적은 제목은 그대로예요.
    // 예시 가이드 2의 제품명 표기는 제목을 정한 게 아니라서 추천 제목도 와요 (2026-12-10 코디네이터 판단). 그래도 적은 제목은 그대로예요
    // 추천 제목이 가이드 조건(제품명 표기 등)에 걸려 모두 빠지면 번호표도 없어요 (recPlaces. 서버 시험의 가짜 독자 엔진이 그래요)
    ok('글 방향 추천이 와도 적은 제목 그대로 판정하고, 제목 줄 앞에 추천 번호표만 붙음', await until(() => !!S.reader && !!q('#ms-title [data-rec="title"]') === recPlaces(S.res.request, S.reader.result).has('title'))
      && msTitle() === two.request.title && S.extra.title === two.request.title && S.res.request.title === two.request.title
      && !key('condition:c1').classList.contains('hold'));
    ok('서버가 알아본 가이드 형식을 작게 보여 줌', $('form-line').textContent.startsWith('리뷰플레이스 가이드로 읽었어요'));
    ok('첫 결과·전체 결과까지 걸린 시간을 숫자로 서버에 남김', await until(() =>
      performance.getEntriesByType('resource').some(e => e.name.endsWith('/api/timing'))));
    ok('사진 설명은 늘 글자 수에 넣어서 점검 요청에 끄는 값이 없음', !('count_captions' in S.res.request) && !S.ai);
    ok('점검 요청에 가이드 글을 같이 보내고, 가이드 문장을 그대로 옮긴 곳 항목이 결과에 보임',
      S.res.request.guide_text === currentGuide() && S.res.result.principles.some(p => p.rule_id === 'p8') && !!key('principle:p8'));
    // 기준 숫자를 확인하지 못한 조건이 있다고 치고 (가짜 AI 결과에는 없어요) "점검에 필요한 것"에서 고쳐 봐요
    const review = S.doc.conditions.find(c => c.type === 'photo_count' && c.countable);
    review.params.needs_review = true;
    render();
    type($(`need-min-${review.id}`), String(review.params.min + 1));
    $('recheck').click();
    const row = id => key(`condition:${id}`);
    ok('확인한 기준 숫자가 결과에 반영됨', await until(() => S.view === 'result' && row(review.id) && row(review.id).classList.contains('missing'))
      && row(review.id).textContent.includes(`가이드 ${review.params.min}장`));
    ok('확인한 숫자는 다시 묻지 않음', !$(`need-min-${review.id}`));
    q('[data-remove="c14"]').click();
    ok('뺀 조건은 결과에 없음', await until(() => S.view === 'result' && !S.doc.conditions.some(c => c.id === 'c14')) && !$('outside-list'));
    showGroup('result', 'kept');
    row('c3').querySelector('.pick').click();
    // 본문 글 4번 + 본문 해시태그(#바다숲녹차) 1번 (2026-11-27부터 해시태그 안도 세요)
    ok('강조 위치가 원고와 맞음', all('#ms-body mark.on').map(m => m.textContent).join() === Array(5).fill('바다숲녹차').join());
    row('c3').querySelector('.more').open = true;
    q('[data-wrong="c3"]').click();
    $('agree-condition-c3').click();
    q('[data-send="c3"]').click();
    ok('"결과가 이상해요"를 서버가 받음', await until(() => q('[data-sent="c3"]')) && q('[data-sent="c3"]').textContent.includes('고마워요'));
    // 셀 수 없는 조건은 켰을 때만 AI로. 코드 결과를 먼저 보여 준 뒤 이어 붙여요
    const quote = S.doc.conditions[0].guide_quote;
    S.doc.conditions.push({ id: 'c99', type: 'judgment', label: '비교 내용 없음', countable: false,
      params: { question: '다른 브랜드와 비교하는 내용이 없는가' }, guide_quote: { ...quote } });
    const judgeCalls = () => performance.getEntriesByType('resource').filter(e => e.name.endsWith('/api/judge')).length;
    const noJudge = judgeCalls();
    check();
    ok('AI를 끈 채로는 판단 보류 메모에 "켜면 같이 볼게요"가 보이고 판단 요청이 가지 않음', await until(() => S.view === 'result' && !S.checking && row('c99'))
      && row('c99').classList.contains('hold') && row('c99').textContent.includes('AI로 확인하기를 켜면 같이 볼게요') && judgeCalls() === noJudge);
    $('edit').click();
    await openConsent();
    $('use-ai').click();                                  // 동의 창의 체크로 다시 켜요
    $('check-go').click();
    ok('처음 화면에서 AI로 살펴보기를 켜고 점검하면 판단 요청이 가고 AI 결과를 이어 붙임', await until(() => S.view === 'result' && !S.checking
      && !S.judging && judgeCalls() > noJudge && row('c99') && row('c99').querySelector('.say').textContent.startsWith('AI 참고'))
      && !!row('c99').querySelector('.tag') && !row('c99').textContent.includes('켜면 같이 볼게요'));
    ok('AI 참고는 늘 직접 볼 것이고, AI가 어떻게 봤는지가 첫 줄에 보임', row('c99').classList.contains('hold')
      && row('c99').querySelector('.say').textContent === 'AI 참고: 지킨 것 같아요' && row('c99').textContent.includes('글을 보고 직접 확인해 주세요'));
    const before = judgeCalls();
    check();
    ok('조건과 원고가 그대로면 AI를 다시 부르지 않음', await until(() => S.view === 'result' && !S.judging)
      && judgeCalls() === before && row('c99').querySelector('.say').textContent.startsWith('AI 참고'));
    ok('다시 점검하면 달라진 결과 없음 표시가 없음', !q('.tag.changed'));
    $('edit').click();
    type($('guide'), '가'.repeat(20001));
    await go();
    ok('너무 긴 가이드는 보내기 전에 이유를 알려 줌', S.view === 'input' && $('guide-err').textContent.includes('너무 길어요'));
    type($('guide'), '오늘 점심은 국수를 먹었어요.');
    await go();
    // 서버가 AI를 부르기 전에 거절하거나(위쪽 안내), 조건이 하나도 없으면(가이드 칸 옆 안내) 이유를 말해 줘요
    const why = () => ($('guide-err') && $('guide-err').textContent) || ($('form-error') && $('form-error').textContent) || '';
    ok('가이드가 아닌 글이면 사람이 알아들을 말로 알려 줌', await until(() => S.view === 'input' && why())
      && /가이드 글이 맞는지|가이드를 확인할 수 없어요/.test(why()));
    // 원고만 고쳐 다시 점검: 진짜 버튼으로. 가이드가 그대로면 조건을 다시 뽑지 않고, 결과 화면에서 적은 제목도 남아요
    const extracts = () => performance.getEntriesByType('resource').filter(e => e.name.endsWith('/api/extract')).length;
    type($('guide'), two.guide);
    const untitled = JSON.parse(JSON.stringify(two.request));
    untitled.title = null;
    Object.assign(S, { base: untitled, draft: untitled.draft_text, pasted: untitled.draft_text, ai: false });
    render();
    type($('post-title'), '');
    await go();
    await until(() => S.view === 'result' && !S.checking);
    ok('제목 칸을 비우면 "제목을 몰라요"가 뜨고 제목 키워드는 판단 보류', msTitle() === '제목을 몰라요'
      && !!row('c1') && row('c1').classList.contains('hold') && !!$('need-title'));
    type($('need-title'), '바다숲녹차 후기');
    $('recheck').click();
    ok('결과 화면에서 적은 제목이 점검 요청에 실림', await until(() => S.view === 'result' && S.res.request.title === '바다숲녹차 후기'));
    const calls = extracts();
    $('edit').click();
    type($('draft'), $('draft').value + '\n덧붙인 문장이에요.');
    await go();
    ok('원고만 고쳐 다시 점검하면 조건을 다시 뽑지 않고 적은 제목도 남음', await until(() => S.view === 'result' && S.res.request.draft_text.includes('덧붙인'))
      && extracts() === calls && S.res.request.title === '바다숲녹차 후기');
    // 태그 칸까지 세는 키워드(제목 + 본문 + 태그 칸): 붙여 넣은 글에 태그 칸이 없으면 판단 보류 + 태그 입력칸. 적은 태그는 tag_area로 (지어낸 키워드)
    S.doc.conditions.push({ id: 'c98', type: 'keyword_count', label: '제목·본문·태그 칸에 지정 키워드 1회 이상', countable: true,
      params: { keywords: ['지어낸태그말'], min: 1, pick: 'any', scope: 'title_body_tags' }, guide_quote: { ...quote } });
    check();
    ok('태그 칸까지 세는 키워드: 태그 칸이 없으면 판단 보류 + 태그 칸 입력칸', await until(() => S.view === 'result' && !S.checking && row('c98'))
      && row('c98').classList.contains('hold') && !!$('need-tags')
      && row('c98').textContent.includes('태그 칸에 넣은 태그를 적어 주시면'));
    type($('need-tags'), '#지어낸태그말');
    $('recheck').click();
    ok('태그 칸까지 세는 키워드: 적은 태그는 tag_area로 가고 지킴', await until(() => S.view === 'result' && !S.checking
      && (S.res.request.tag_area || []).includes('#지어낸태그말')) && row('c98').classList.contains('kept'));
    // 추천 제목 (2026-12-07 카티 결정): 블로거가 제목을 적었어도 점검 결과에 추천 제목 셋을 보여 줘요. 고르기 전에는 적은 제목을 건드리지 않아요.
    // 고르거나 고치면 그 제목만 코드로 다시 봐서 추천 카드 안에만 보여 줘요 (적은 제목과 내 글 점검 결과는 그대로). 예시 가이드 1은 제목이 자유예요
    const one = MOCK.scenarios.find(s => s.id === 'sample-1'), mine = '내가 적은 제목';
    const sent = path => performance.getEntriesByType('resource').filter(e => e.name.endsWith(path)).length;
    const untouched = () => S.extra.title === mine && S.res.request.title === mine && msTitle() === mine;
    const at = id => $(id) || document.createElement('input');      // 칸이 없으면 빈 칸으로 (시험이 멈추지 않고 실패로 적히게)
    const seen = () => at('reader-title-seen').textContent;
    $('edit').click();
    type($('guide'), one.guide);
    Object.assign(S, { base: JSON.parse(JSON.stringify(one.request)), draft: one.request.draft_text, pasted: one.request.draft_text, ai: false });
    render();
    type($('post-title'), mine);
    await go();
    ok('블로거가 제목을 적었어도 점검 결과에 추천 제목 셋을 보여 주고, 적은 제목 그대로 판정함',
      await until(() => S.view === 'result' && !S.checking && all('#reader-title-picks input[type="radio"]').length === 3) && untouched()
      && at('reader-title-pick-0').checked && !seen() && sent('/api/title-check') === 0);
    const res = S.res, checked = sent('/api/check');
    at('reader-title-pick-1').click();
    ok('추천 제목을 고르면 그 제목만 코드로 다시 보고 추천 카드 안에만 보여 줌', await until(() => !!seen())
      && seen() === '제목 쪽만 다시 봤어요. 걸린 것이 없어요.' && sent('/api/title-check') === 1
      && at('reader-title-text').value === '전포동 카페 매장 외관부터 좌석까지' && untouched() && S.res === res && sent('/api/check') === checked);
    type(at('reader-title-text'), '모래알 좌석 후기');
    at('reader-title-text').dispatchEvent(new Event('change', { bubbles: true }));
    const left = () => q('#reader-title-seen [data-code="keyword"]');
    ok('추천 제목을 고쳐서 키워드가 빠지면 추천 카드 안에서만 알리고, 적은 제목과 내 글 점검 결과는 그대로임', await until(() => !!left())
      && left().textContent.startsWith('직접 볼 것 · 제목 키워드: ') && sent('/api/title-check') === 2 && untouched() && S.res === res && sent('/api/check') === checked);
    render();
    ok('화면을 다시 그려도 고친 추천 제목과 다시 본 결과가 남음', at('reader-title-text').value === '모래알 좌석 후기' && !!left() && untouched());
    // 초안 → 점검 (2026-12-11 카티 결정): 초안에서 가져온 글을 내 글 칸에서 고치다 멈추면 서버의 코드 점검만 한 번 다시 불러 요약 한 줄을 바꿔요.
    // AI 세부 점검(judge)은 부르지 않아요. 남은 [예시]는 고칠 것으로 세요. 직접 붙여 넣은 글은 다시 세지 않아요
    {
      const was = { draft: S.draft, base: S.base, pasted: S.pasted, fromDraft: S.fromDraft };
      show('input', 'draft');
      await settle();
      const id = S.campaign;
      const one = '[예시] 지어낸 문장이에요.';
      if (id) await PromPatchVault.keepMade(id, { version: '0.6', model: 'claude-sonnet-5-5', title: '지어낸 제목', examples: 1,
        blocks: [{ kind: 'text', text: one, parts: [{ text: one, from: ['example'], example: true }] }], progress: { items: 1, kept: 1, examples: 1, chars_short: 0, photos: 0 }, fix: [], left: [] }, '');
      Object.assign(S, { base: null, pasted: null, fromDraft: id || 'c시험' });
      const checks0 = sent('/api/check'), judges0 = sent('/api/judge');
      const body = `${two.request.draft_text}\n\n[예시] 라떼가 고소했어요.\n\n[예시] 다시 가고 싶어요.`;
      type($('draft'), body.slice(0, -3));
      type($('draft'), body);                              // 이어 쳐도 멈춘 뒤 한 번만 불러요
      const span = k => q(`#draft-live [data-k="${k}"]`);
      await until(() => !!span('examples'));
      const fix = span('fix') && +((span('fix').textContent.match(/고칠 것 (\d+)개/) || [])[1]);
      const savedEdit = !!id && (PromPatchVault.made(id) || {}).edited === body;
      ok('초안에서 온 글을 고치면 멈춘 뒤 코드 점검만 한 번 다시 불러 요약(고칠 것·글자·남은 예시)을 바꾸고, 남은 [예시]는 고칠 것에 셈. AI 판단은 부르지 않고, 고친 글은 그 캠페인에 둠',
        !!span('examples') && span('examples').textContent === '남은 예시 2곳' && fix >= 1 && !!span('chars')
        && sent('/api/check') === checks0 + 1 && sent('/api/judge') === judges0 && savedEdit);
      S.fromDraft = null;
      type($('draft'), body + ' 붙여 넣은 글');
      await new Promise(r => setTimeout(r, 1200));
      ok('직접 넣은 글(초안에서 온 표시가 없는 글)은 고쳐도 다시 세지 않고 캠페인에 두지 않음', sent('/api/check') === checks0 + 1 && (!id || PromPatchVault.made(id).edited === body));
      Object.assign(S, was);
      if (id) { delete PromPatchVault.get(id).made; await PromPatchVault.keep(id, {}); }      // 다른 시험에 남지 않게 지워요
    }
    // 대시보드 빠른 초안 (2026-12-09): 골라 둔 캠페인이 있을 때 빠른 초안 칸의 가이드를 고쳐 만들면, 입력 칸처럼 고친 가이드의 캠페인으로 만들어요.
    // 골라 둔 캠페인은 그대로예요. 초안과 글 방향 추천은 지어낸 실패로 바꿔서 AI로 가지 않아요
    {
      const picked = S.campaign, before = JSON.stringify(PromPatchVault.get(picked) || null);
      const realDraft = Api.draft, realReader = Api.reader;
      let sentDoc = null;
      Api.draft = async doc => { sentDoc = doc; throw new Error('지어낸 실패'); };
      Api.reader = async () => { throw new Error('지어낸 실패'); };
      Draft.forget();
      show('draft', 'draft-page-title');
      await settle();
      const box = !!$('quick-draft-guide');
      type($('quick-draft-guide'), two.guide);
      $('quick-draft-go').click();
      for (let i = 0; i < 6 && !$('draft-fail'); i++) {
        await until(() => !!$('draft-fail') || !!$('product-ok') || !!$('ban-ok-go') || !!$('ban-warn-ok') || !!$('ai-notice-ok'));
        if ($('product-ok')) $('product-ok').click();
        else if ($('ban-warn-ok')) $('ban-warn-ok').click();
        else if ($('ban-ok-go')) { if (!$('draft-ban-ok').checked) $('draft-ban-ok').click(); $('ban-ok-go').click(); }
        else if ($('ai-notice-ok')) $('ai-notice-ok').click();
        await settle();
      }
      const now = S.campaign && PromPatchVault.get(S.campaign);
      ok('빠른 초안 칸에서 가이드를 고쳐 만들면 골라 둔 캠페인은 그대로이고, 고친 가이드의 캠페인으로 만듦', box && !!picked && !!sentDoc
        && JSON.stringify(PromPatchVault.get(picked)) === before && S.campaign !== picked && !!now && now.guide === two.guide.replace(/\r\n?/g, '\n'));
      Api.draft = realDraft;
      Api.reader = realReader;
    }
    const local = location.origin;
    ok('우리 서버 말고는 요청이 없음', performance.getEntriesByType('resource').every(e => e.name.startsWith(local)));
    const pass = checks.filter(c => c[1]).length;
    document.body.append(h('section', { id: 'selftest-report' },
      h('h2', { id: 'selftest', class: pass === checks.length ? 'ok' : 'bad', text: `서버 자체 시험 ${pass}/${checks.length} 통과` }),
      h('ol', {}, checks.map(([name, good]) => h('li', { 'data-pass': String(good), text: `${good ? '통과' : '실패'}: ${name}` })))));
    return;
  }

  const logs = [];
  const realLog = console.log;
  try {
  console.log = (...args) => logs.push(args);
  const stray = () => /(^|[^가-힣\w])(false|null|undefined|NaN)([^가-힣\w]|$)/.test($('main').textContent);

  // ── 1. 처음 화면: 두 칸과 아래 막대의 두 단추 ──
  // 2026-12-07 카티 결정: 고르는 창 없이, 아래 막대에 두 단추가 늘 있어요. 숫자 칸은 직접 적는 사진 수 하나예요
  ok('처음 화면에는 가이드·원고 두 칸이 있고, 아래 막대에 "가이드 지켰는지 점검하기"와 "초안 만들기" 두 단추가 늘 있음',
    all('.pair textarea').length === 2 && all('#choose-bar button').map(b => b.id).join() === 'choose-check,choose-draft' && $('camp-head').contains($('clear-fields'))
    && $('choose-check').textContent === '가이드 지켰는지 점검하기' && $('choose-draft').textContent === '초안 만들기'
    && $('main').lastElementChild === $('choose-bar') && getComputedStyle($('choose-bar')).position === 'sticky' && !$('check')
    && all('.work input[type="number"], .work select').map(i => i.id).join() === 'post-photos');
  // 2026-11-27: 글쓰기 화면 복사에는 제목이 오지 않아서 원고 칸 위에 제목 한 줄 (필수 아님)
  ok('원고 칸 위에 제목 한 줄 입력칸이 있고 비워도 됨',
    all('.pair input[type="text"]:not(#vault-name)').map(i => i.id).join() === 'post-title' && !$('post-title').required
    && !!($('post-title').compareDocumentPosition($('draft')) & Node.DOCUMENT_POSITION_FOLLOWING));
  // 사용 가이드는 가렸어요 (12/5 카티 결정: 새 흐름은 화면만 보고 알 수 있어서). 처음 온 사람에게도 안내 칸·다시 보기 단추·메뉴 항목이 없어요. 코드는 남아요
  await settle();
  ok('사용 가이드는 가려서 처음 온 사람에게도 안내 칸, 다시 보기 단추, 메뉴의 "사용 가이드"가 없음 (코드는 남음)',
    S.onboarded === false && !$('onboard') && !$('onboard-open') && !$('onboard-close') && ONBOARD_HIDDEN === true && typeof onboard === 'function'
    && !all('button, a').some(b => /사용 (가이드|안내)/.test(b.textContent)));
  // 2026-12-04 카티 결정: 사이트에서는 파일로 내보내기·가져오기·모두 지우기를 가려요 (코드는 그대로예요. 크롬 확장은 내보내기·가져오기를 써요)
  ok('웹에도 캠페인 보관함이 있고, 사이트에는 파일로 내보내기·가져오기·모두 지우기가 없음',
    !!$('vault') && !$('vault-export') && !$('vault-import') && !$('vault-file') && !$('vault-clear') && Store.web && !q('[data-tab="data"]'));
  // 가져오기: 내보내기 모양의 파일에서 맞는 캠페인만 넣고(모양이 다른 것은 버려요), 모두 지우기로 다시 비워요
  {
    const today = Calendar.today();
    const file = new File([JSON.stringify({ kind: 'prompatch-backup', version: 1, campaigns: {
      cselftest1: { id: 'cselftest1', savedAt: today, name: '시험 캠페인', guide: '지어낸 가이드', doc: { conditions: [] }, deadline: null, product: '시험 제품' },
      bad: { id: 'bad id', name: 1 } } })], 'prompatch.json', { type: 'application/json' });
    const dt = new DataTransfer();
    dt.items.add(file);
    const tools = PromPatchVault.files();          // 화면에서는 가렸지만 가져오기 코드는 그대로예요 (화면 밖에서 불러요)
    const inCode = !!tools.querySelector('#vault-export') && !!tools.querySelector('#vault-import') && !tools.querySelector('#vault-clear') === !Store.web;
    const pick = tools.querySelector('#vault-file');
    pick.files = dt.files;
    pick.dispatchEvent(new Event('change'));
    ok('가린 가져오기 코드로 보관함 파일을 넣으면 맞는 캠페인 하나만 들어감', inCode && await until(() => all('#vault-list [data-campaign]').length === 1
      && !!q('[data-campaign="cselftest1"]')));
    // 머리의 단추 (2026-12-07 카티 결정: 위쪽 탭과 왼쪽 메뉴를 없앴어요): 보관함 N개 · 내 말투 카드. 예시 모드에는 크롬 확장 단추가 없어요
    ok('머리에 보관함·말투 카드 단추가 있고 위쪽 탭과 왼쪽 메뉴는 없으며, 예시로 해 보기·로그인·알림·프로필은 없음', all('#tabs .top-btn').map(b => b.id).join() === 'side-vault,top-voice'
      && $('side-vault').textContent === '보관함 1개' && $('top-voice').textContent === '내 말투 카드' && !q('#tabs .tab, .web-side, .web-toggles, #fold-side, #fold-shelf')
      && !$('new-campaign') && !!$('clear-fields') && !$('try-sample') && !$('onboard-open')
      && !q('[id*="login"], [id*="profile"], [id*="bell"], [id*="account"]'));
    // 좁은 창(휴대폰 너비)에서는 보관함이 접힌 채로 시작하고, 넓은 창(PC)에서는 펴져 있어요. 접어도 화면에는 있어요 (찾는 말과 고른 표시가 그대로)
    const narrow = matchMedia('(max-width: 860px)').matches, seen = id => !!$(id) && !$(id).hidden && getComputedStyle($(id)).display !== 'none';
    const startOpen = seen('vault') === !narrow && $('side-vault').getAttribute('aria-expanded') === String(!narrow) && $('side-vault').getAttribute('aria-controls') === 'vault';
    ok('좁은 창에서는 보관함이 접힌 채로 시작하고 넓은 창에서는 펴져 있으며, 가이드 | 내 글 칸은 늘 보임', startOpen && seen('work') && !!$('vault'));
    // "보관함 N개" (2026-12-02 카티 결정): 누르면 보관함 칸을 접고 펴요. 넓은 창은 이 브라우저에 기억하고, 좁은 창은 기억하지 않아요. 펴면 보이는 자리로 가요
    {
      const inView = () => { const r = $('vault').getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0 && clearOfBar($('vault-label')); };
      const remembered = () => localStorage.getItem('pp.shelfOpen');
      $('side-vault').click();
      const flipped = seen('vault') === narrow && $('side-vault').getAttribute('aria-expanded') === String(narrow) && remembered() === (narrow ? null : 'false')
        && (!narrow || inView()) && document.activeElement === $('side-vault');
      $('side-vault').click();
      const back = seen('vault') === !narrow && $('side-vault').getAttribute('aria-expanded') === String(!narrow) && remembered() === (narrow ? null : 'true')
        && (narrow || inView());
      ok('머리의 "보관함 N개"를 누르면 보관함 칸이 접히고 다시 누르면 펴져서 보이는 자리로 감 (넓은 창은 기억하고, 좁은 창은 기억하지 않음)', flipped && back);
      if (narrow) $('side-vault').click();              // 아래 시험은 보관함을 편 채로 해요
    }
    $('vault-find').value = '없는 이름';
    $('vault-find').dispatchEvent(new Event('input'));
    const none = !!$('vault-none') && !$('vault-list');
    $('vault-find').value = '시험';
    $('vault-find').dispatchEvent(new Event('input'));
    ok('보관함 목록은 진짜 보관함 내용이고, 이름으로 찾을 수 있음 (총 1개, 저장한 날과 마감)', none && $('vault-count').textContent === '총 1개'
      && all('#vault-list [data-campaign]').length === 1 && q('[data-campaign="cselftest1"] .shelf-day').textContent.endsWith('마감일 모름')
      && !q('#vault-sort') && !!q('[data-campaign="cselftest1"] .shelf-more [data-drop]'));
    $('vault-find').value = '';
    $('vault-find').dispatchEvent(new Event('input'));
    type($('post-photos'), '3');
    const three = S.extra.photo === 3;
    type($('post-photos'), '');
    ok('사진 수는 직접 적는 칸이고, 비우면 모르는 것으로 둠 (0으로 보내지 않음)', three && S.extra.photo === null && !$('post-photos').disabled
      && $('guide-count').textContent === '0 / 20,000' && $('draft-count').textContent === '0 / 60,000');
    // 2026-12-04 카티 결정: 데이터 탭은 가리고, 사진 설명·팁 설정을 없애서 설정 탭과 점검 설정 단추도 없어요
    ok('데이터 탭·설정 탭·점검 설정 단추가 없음 (사진 설명은 늘 세고 팁은 늘 보여요)', !q('[data-tab="data"]') && !q('[data-tab="settings"]')
      && !$('settings') && !$('opt-captions') && !$('opt-tips') && !$('samples'));
    type($('guide'), '지어낸 가이드 한 줄');
    $('clear-fields').click();
    ok('아래 막대의 "칸 비우기"를 누르면 가이드 칸이 비고 그 칸으로 감', $('guide').value === '' && S.guide === '' && document.activeElement === $('guide'));
    type($('post-title'), '지어낸 제목');
    type($('draft'), '지어낸 내 글 한 줄');
    type($('post-photos'), '5');
    $('clear-fields').click();
    ok('"칸 비우기"를 누르면 내 글 칸(제목·본문·사진 수)도 빔 (2026-12-02)', $('draft').value === '' && S.draft === '' && $('post-title').value === ''
      && S.extra.title === '' && $('post-photos').value === '' && S.extra.photo === null && !S.base);
    // 한 흐름 (2026-12-05 카티 결정): 탭이 없어요. 가이드·내 글, 그 아래 쌓인 말투 카드(접힘). 초안은 만들기 전에는 없어요.
    // 경험 메모 칸은 입력 화면에 없어요 (2026-12-07 카티 결정: 초안 화면의 아래 막대에서만 받아요)
    ok('탭이 없고, 칸 아래에 말투 카드가 접혀 있음. 경험 메모 칸은 입력 화면에 없음 (초안 칸은 만들기 전에는 없음)',
      !q('.panes, .pane-tab') && !!$('choose-check') && !$('draft-memo') && !$('draft-memo-text') && !!$('voice') && !$('voice').open && !$('draft-box')
      && !!($('draft').compareDocumentPosition($('voice')) & Node.DOCUMENT_POSITION_FOLLOWING) && !$('voice-agree') && !$('voice-paste'));
    // 두 단추 (2026-12-07 카티 결정: 고르는 창을 없앴어요): 내 글이 없으면 점검은 꺼지고 까닭이 한 줄. 꺼진 단추도 초점을 받고, 눌러도 아무것도 하지 않아요
    type($('guide'), '지어낸 가이드 한 줄');
    const offNow = $('choose-check').getAttribute('aria-disabled') === 'true' && !$('choose-check').disabled && $('choose-check-why').textContent.includes('내 글이 없어서')
      && $('choose-check-why').classList.contains('why-on') && !$('choose-draft').hasAttribute('aria-disabled') && !$('choose-draft').disabled;
    $('choose-check').focus();
    $('choose-check').click();
    await settle();
    ok('고르는 창 없이 아래 막대의 두 단추로 고르고, 내 글이 없으면 점검은 꺼지고 까닭이 한 줄 보이며 눌러도 화면이 그대로임',
      S.view === 'input' && offNow && !q('dialog.modal') && !$('choose') && document.activeElement === $('choose-check') && $('guide').value === '지어낸 가이드 한 줄');
    type($('draft'), '지어낸 내 글 한 줄');
    const onNow = !$('choose-check').hasAttribute('aria-disabled') && $('choose-check-why').textContent === '내 글이 가이드 항목을 지켰는지 봐요.' && !$('choose-check-why').classList.contains('why-on');
    type($('draft'), '');
    ok('내 글을 넣으면 점검 단추가 켜지고, 지우면 다시 꺼지며 적은 가이드는 그대로임', onNow && $('choose-check').getAttribute('aria-disabled') === 'true'
      && $('guide').value === '지어낸 가이드 한 줄' && S.view === 'input');
    // 이름표는 없어요 (2026-12-06 카티 결정). 두 단추 아래에는 누르면 무엇을 하는지 한 줄씩 있어요
    ok('칸 이름 옆 이름표는 없고 내 글 칸 이름은 "내 글"이며 두 단추 아래에 하는 일이 한 줄씩 있음',
      !q('.tag.need') && !$('guide-help') && $('draft-label').textContent === '내 글' && $('guide').getAttribute('aria-describedby') === 'guide-err'
      && $('choose-check').getAttribute('aria-describedby') === 'choose-check-why' && $('choose-draft').getAttribute('aria-describedby') === 'choose-draft-why'
      && $('choose-draft-why').textContent === '가이드에 맞춘 초안을 AI로 만들어요.');
    type($('guide'), '');
    q('[data-campaign="cselftest1"] .vault-name').click();
    await settle();
    // AI 금지 캠페인: 조건 목록의 ai_ban 칸이 금지면, 초안을 고른 뒤 금지로 본 가이드 문장과 함께 경고 창이 떠요. "알겠습니다"를 눌러야 다음으로 가요 (2026-12-04 밤)
    {
      const kept = S.doc.ai_ban;
      S.doc.ai_ban = { banned: true, quotes: [{ text: '- 생성형 AI 이용 불가', start: 0, end: 14 }] };
      let called = 0;
      const realDraft = Api.draft;
      Api.draft = async () => { called += 1; throw new Error('지어낸 실패'); };
      await pickDraft();
      const named = !!$('product-ask') && $('draft-product').value === '시험 제품' && !$('product-ok').disabled;
      $('product-ok').click();
      await settle();
      const warned = !!$('ban-warn') && $('ban-warn').open && !Draft.banAck() && !$('ban-ok') && called === 0
        && $('ban-warn-title').textContent === '이 캠페인은 가이드가 AI 사용을 막고 있어요.'
        && $('ban-warn').textContent.includes('금지로 본 까닭: "- 생성형 AI 이용 불가"') && $('ban-warn-ok').textContent === '알겠습니다';
      $('ban-warn-ok').click();
      await settle();
      ok('AI 금지 캠페인에서 초안 만들기를 고르면 제품 이름 창 다음에 금지로 본 가이드 문장과 경고 창이 뜨고, "알겠습니다"를 눌러야 다음(생성형 AI 안내)으로 감',
        named && warned && Draft.banAck() && !$('ban-warn') && !!$('ai-notice') && called === 0 && !$('draft-out'));
      $('ai-notice-cancel').click();
      await settle();
      ok('안내 창을 취소하면 AI를 부르지 않고 안내를 본 것으로 기억하지 않음', called === 0 && !$('ai-notice') && !localStorage.getItem('pp.aiNotice') && !$('draft-box'));
      Draft.forget();
      ok('"알겠습니다"는 저장하지 않아서 다른 캠페인으로 갔다 오면 다시 물음', !Draft.banAck());
      // 추천 제목도 같은 확인 창을 써요: 경고가 먼저 뜨고, "알겠습니다"를 눌러야 AI를 불러요
      let asked = 0;
      const onTitle = Object.assign(async () => { asked += 1; return { title: '지어낸 추천 제목' }; }, { confirm: () => confirmAi() });
      const box = suggestBox({ kind: 'title_pick', suggest: { field: 'title', text: '○○ 후기' } }, null, onTitle);
      $('main').append(box);
      box.querySelector('#title-pick-ask').click();
      await until(() => !!$('product-ok'));
      $('product-ok').click();
      await settle();
      const titleWarned = asked === 0 && !!$('ban-warn') && $('ban-warn').textContent.includes('금지로 본 까닭: "- 생성형 AI 이용 불가"');
      $('ban-warn-ok').click();
      await until(() => asked === 1);
      ok('AI 금지 캠페인에서 추천 제목 받기를 누르면 같은 창으로 경고가 먼저 뜨고, "알겠습니다"를 누른 뒤에만 제목을 받음',
        titleWarned && asked === 1 && Draft.banAck() && !$('ban-warn') && box.querySelector('#title-pick-text').textContent === '지어낸 추천 제목');
      box.remove();
      // 낱말 반복이 있어도 제목은 그대로 보여 주고 "직접 볼 것" 한 줄을 붙여요 (2026-12-06 밤 카티 결정. 전에는 제목을 주지 않았어요)
      const twice = suggestBox({ kind: 'title_pick', suggest: { field: 'title', text: '○○ 후기' } }, null,
        async () => ({ title: '지어낸 카페에서 쉰 카페 후기', note: '제목에 "카페"가 두 번 나와요' }));
      $('main').append(twice);
      twice.querySelector('#title-pick-ask').click();
      await until(() => !twice.querySelector('#title-pick-ask'));
      ok('추천 제목에 낱말 반복이 있어도 제목을 그대로 주고 "직접 볼 것" 한 줄을 붙임', twice.querySelector('#title-pick-text').textContent === '지어낸 카페에서 쉰 카페 후기'
        && twice.querySelector('#title-pick-hint').textContent === '추천 제목 · 직접 볼 것: 제목에 "카페"가 두 번 나와요');
      twice.remove();
      Api.draft = realDraft;
      if (kept) S.doc.ai_ban = kept; else delete S.doc.ai_ban;
      Draft.forget();
      render();
    }
    // 제품 이름 창 (#142): 보관함의 이름을 채워 두고, 비우면 확인 단추가 꺼지고, 적으면 켜지며 보관함 캠페인에 같이 저장해요
    {
      await pickDraft();
      const filled = $('draft-product').value === '시험 제품' && $('draft-product-help').textContent.includes('이 이름만');
      type($('draft-product'), '');
      const off = $('product-ok').disabled && $('draft-product-help').textContent.includes('못 찾았어요');
      type($('draft-product'), '지어낸 빵집');
      const on = !$('product-ok').disabled;
      $('draft-product').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));      // Enter는 확인이에요
      await until(() => !!$('ban-ok'));
      const kept = VAULT.get('cselftest1').product === '지어낸 빵집';
      const guessed = Draft.guessProduct('지어낸 안내\n- 제품명 : 솔빛 크림\n', null) === '솔빛 크림' && Draft.guessProduct('업체명: ○○베이커리', null) === ''
        && Draft.guessProduct('안내만 있어요', { conditions: [{ type: 'exact_phrase', params: { allowed: '이슬결' } }] }) === '이슬결';
      ok('제품 이름 창: 보관함의 이름을 채워 두고, 비우면 확인 단추가 꺼지고, 적고 Enter를 누르면 다음 창으로 가며 보관함 캠페인에 같이 저장함. 가이드의 "제품명:" 줄과 정한 표기에서 찾고 빈자리(○○)는 채우지 않음',
        filled && off && on && kept && guessed);
      // 가이드 확인 창 (2026-12-04): 금지로 잡히지 않은 캠페인에서도 "가이드에 AI 사용 금지가 없는지 확인했어요"를 눌러야 확인 단추가 켜져요
      const waited = $('ban-ok-go').disabled && !$('draft-ban-ok').checked && !Draft.banOk() && q('label[for="draft-ban-ok"]').textContent === '가이드에 AI 사용 금지가 없는지 확인했어요';
      $('draft-ban-ok').click();
      const enabled = !$('ban-ok-go').disabled;
      $('ban-ok-go').click();
      await settle();
      ok('가이드 확인 창: 칸을 누르기 전에는 확인 단추가 꺼져 있고, 누르면 켜짐', waited && enabled && Draft.banOk());
      ok('처음 초안을 만들 때는 생성형 AI 안내 창부터 보여 주고, 아직 AI를 부르지 않음',
        !!$('ai-notice') && $('ai-notice').textContent.includes('생성형 AI(Claude)') && $('ai-notice').textContent.includes('가이드와 제품 이름, 말투 카드')
        && !$('draft-busy') && !$('draft-fail') && !localStorage.getItem('pp.aiNotice'));
      $('ai-notice-ok').click();
      ok('"알겠어요"를 누르면 안내를 본 것만 이 기기에 기억하고, 예시 모드에서는 AI 초안을 만들 수 없다고 알려 줌',
        await until(() => !!$('draft-fail')) && $('draft-fail').textContent.includes('예시 모드') && localStorage.getItem('pp.aiNotice') === 'true' && !$('ai-notice'));
      {
        // 못 만들었을 때 (2026-12-06): "다시 만들기"를 누르면 이미 본 확인 창 없이 한 번 더 해요
        const realDraft = Api.draft;
        let again = 0, lines = false;                  // 만드는 동안에는 빈 글 모양이 보여요 (2026-12-06)
        Api.draft = async () => { again += 1; lines = !!$('draft-waiting') && $('draft-waiting').getAttribute('aria-hidden') === 'true' && !!$('draft-busy'); throw new Error('지어낸 실패'); };
        const had = !!$('draft-retry') && $('draft-retry').textContent === '다시 만들기' && !$('draft-out');
        $('draft-retry').click();
        ok('초안을 못 만들면 "다시 만들기" 단추가 있고, 누르면 확인 창을 다시 띄우지 않고 한 번 더 만듦',
          had && await until(() => again === 1 && !!$('draft-fail') && $('draft-fail').textContent === '지어낸 실패') && !q('dialog.modal') && !!$('draft-retry')
          && lines && !$('draft-waiting'));
        Api.draft = realDraft;
      }
      setProduct('시험 제품', true);
      await settle();
    }
    // 처음 초안 요청 (2026-12-06 카티 결정): 메모는 초안 아래에서만 받고 "메모로 다듬기"를 누를 때만 가요. 처음 만들 때는 메모도 지난 초안도 보내지 않아요
    {
      await toInput();
      let sent = null;
      const realDraft = Api.draft;
      Api.draft = async (doc, request) => { sent = request; throw new Error('지어낸 실패'); };
      await pickDraft();                                  // 이 캠페인에서 확인 창은 다 지났어요 (다시 묻지 않아요)
      await until(() => !!$('draft-fail'));
      Api.draft = realDraft;
      ok('처음 초안 요청에는 메모와 지난 초안이 없고, 못 만든 화면에는 메모 칸이 없음. 한 번 지난 확인 창은 다시 묻지 않음',
        !!sent && !('memo' in sent) && !('previous' in sent) && !('fix' in sent) && sent.version === '0.7' && sent.product_name === '시험 제품'      // 확인한 제품 이름도 실려요 (#142)
        && (S.doc.conditions.some(c => c.type === 'length') ? !('size' in sent) : sent.size === 1000)      // 고른 길이는 가이드에 글자 수가 없을 때만 (2026-12-11)
        && sent.guide_text === '지어낸 가이드' && !('reader' in sent) && !$('draft-reader') && !q('dialog.modal') && !$('draft-memo'));
      await toInput();
      ok('처음 화면으로 돌아오면 "만든 초안 보기" 단추가 생기고 메모 칸은 없음', !$('draft-memo') && !!$('draft-open') && !$('draft-box'));
      // 글 방향 추천을 받았으면 (#155) 초안 요청에 실리고, 그렇다고 한 줄 알려요. 초안 결과 오른쪽에도 그 카드가 그려져서 계약의 칸을 다 채운 지어낸 추천이에요
      const slot = text => ({ text, locked: false, source: 'guess', note: null });
      const heldReader = { version: '0.1', model: 'claude-haiku-5-5', readers: [{ who: '근처 직장인', situation: '점심시간이 짧은', source: 'guide' }],
        reasons: [{ text: '매일 새로 무친 반찬', source: 'guide' }], search: { words: [{ word: '지어낸 동네 백반', source: 'blogger' }], note: null },
        click: { title: slot('[예시] 지어낸 제목'), cover_photo: slot('반찬이 놓인 한 상') },
        read_to_end: { order: [{ part: '반찬 소개', why: '고를 이유예요' }], locked: false, note: null },
        hypothesis: { sentence: '지어낸 문장이에요.', links: {}, grade: 'tentative' }, to_check: [], failed: null };
      S.reader = { guide: readerGuide(), result: heldReader };
      sent = null;
      Api.draft = async (doc, request) => { sent = request; throw new Error('지어낸 실패'); };
      await pickDraft();
      await until(() => !!$('draft-fail'));
      Api.draft = realDraft;
      ok('받은 글 방향 추천은 초안 요청에 실리고 그렇다고 한 줄 알림 (#155)', !!$('draft-reader') && !!sent
        && JSON.stringify(sent.reader) === JSON.stringify({ who: '근처 직장인', situation: '점심시간이 짧은', reasons: ['매일 새로 무친 반찬'], order: ['반찬 소개'], title: '지어낸 제목' }));      // 추천 제목은 표시([예시])를 떼고 실어요 (2026-12-06 밤)
      ok('추천 제목 요청에는 추천 제목·미리보기 줄을 싣지 않음 (제목 요청 형식에 없는 칸이라 서버가 받지 않아요)',
        JSON.stringify(readerForTitle()) === JSON.stringify({ reader: { who: '근처 직장인', situation: '점심시간이 짧은', reasons: ['매일 새로 무친 반찬'], order: ['반찬 소개'] } }));
      // 초안 결과 오른쪽 칸 (2026-12-05 카티 결정): 가이드만 넣고 만든 초안도, 받아 둔 추천을 점검 결과와 같은 카드로 보여 줘요.
      // 다시 연 캠페인으로 점검 없이 초안을 만들면 스위치 표시가 오지 않아요. 그래도 받아 둔 것은 보이고, AI를 다시 부르지 않아요
      {
        const realOn = Api.readerOn, realReader = Api.reader;
        let readerCalls = 0;
        Api.reader = async () => { readerCalls += 1; throw new Error('지어낸 실패'); };
        Api.readerOn = () => false;
        S.reader = { guide: readerGuide(), result: heldReader };
        const parts = ['reader-hypo', 'reader-who', 'reader-why', 'reader-words', 'reader-click', 'reader-order'];
        sent = null;
        Api.draft = async (doc, request) => { sent = request; throw new Error('지어낸 실패'); };
        await pickDraft();
        await until(() => !!$('draft-fail'));
        ok('가이드만 넣고 만든 초안도 결과 오른쪽 맨 위에 받아 둔 글 방향 추천(읽을 사람·고를 이유·들어오는 길·첫 화면·글 차례)이 보이고 AI를 다시 부르지 않음 (스위치 표시가 없어도)',
          S.chooseWhy.includes('내 글이 없어서') && S.view === 'draft' && $('side').firstElementChild === $('reader-card')
          && parts.every(id => $('side').contains($(id))) && !$('reader-ask') && readerCalls === 0 && !!sent && !!sent.reader && !!$('draft-reader')
          && !$('reader-more').open);                    // 2026-12-06: 초안 결과에서도 "자세히"를 접어 둬요 (전에는 펼친 채)
        // 서버 답이 스위치가 꺼져 있다고 했으면 초안 결과에도 받아 둔 카드를 보이지 않아요 (점검 결과와 같아요. 스위치가 꺼지면 화면이 전과 같아요)
        const realOff = Api.readerOff;
        Api.readerOff = () => true;
        render();
        await settle();
        ok('서버가 스위치가 꺼져 있다고 알려 줬으면 초안 결과에 받아 둔 글 방향 추천 카드가 없음', S.view === 'draft' && !$('reader-card') && readerCalls === 0);
        Api.readerOff = realOff;
        // 처음 열 때 health로 스위치를 물어요 (2026-12-05): 다시 연 캠페인도 켜져 있으면 받기 단추, 꺼져 있으면 카드 없음. 못 닿으면 전과 같아요
        {
          const realHealth = Api.health, realOnH = Api.readerOn, realOffH = Api.readerOff, held = S.reader;
          let said = null;
          Api.readerOn = () => said === 'on';
          Api.readerOff = () => said === 'off';
          S.reader = null;
          render();
          await settle();
          const before = S.view === 'draft' && !$('reader-card');
          Api.health = async () => { said = 'on'; };
          await askSwitch();
          await settle();
          const onShown = !$('reader-card') && !$('reader-ask') && readerCalls === 0;      // 켜져 있어도 그리기만으로는 부르지 않고, 받아 둔 것이 없으면 카드가 없어요 (2026-12-06 밤)
          S.reader = held;
          said = null;
          Api.health = async () => {};                   // 못 닿음: 모르는 채로 둬요
          await askSwitch();
          await settle();
          const failKept = !!$('reader-hypo') && !$('reader-more').open && readerCalls === 0;
          Api.health = async () => { said = 'off'; };
          await askSwitch();
          await settle();
          const offHidden = !$('reader-card') && readerCalls === 0;
          ok('처음 열 때 health로 스위치를 물음: 켜져 있어도 받아 둔 추천이 없으면 카드 없이 AI를 부르지 않음(그리기만으로는), 꺼져 있으면 카드 없음, 못 닿으면 전과 같음',
            before && onShown && failKept && offHidden);
          Object.assign(Api, { health: realHealth, readerOn: realOnH, readerOff: realOffH });
        }
        // 받아 둔 추천이 없으면 (2026-12-06 밤 카티 결정): 초안을 쓰기 전에 독자 엔진을 한 번 불러요. 못 받으면 추천 없이 초안을 이어 가고 한 줄로 알려요.
        // 스위치 표시가 없으면 부르지 않고 카드도 없어요 (전과 같아요)
        S.reader = null;
        S.readerRun = null;
        Api.readerOn = () => true;
        await pickDraft();
        await until(() => !!$('draft-fail'));
        const failedLine = '글 방향 추천은 받지 못했어요. 추천 없이 이어 가요.';
        const asking = $('side').contains($('reader-card')) && $('reader-hint').textContent === failedLine && !$('reader-ask') && !$('reader-hypo') && readerCalls === 1
          && !!$('draft-reader-off') && $('draft-reader-off').textContent === failedLine && !$('draft-reader') && !!sent && !sent.reader;
        Api.readerOn = () => false;
        render();
        await settle();
        ok('독자 엔진이 실패하면 추천 없이 초안을 이어 가고 한 줄로 알림 (받기 단추 없음). 스위치 표시가 없으면 카드도 없음',
          asking && !$('reader-card') && readerCalls === 1 && !sent.reader);
        S.readerRun = null;
        // 엔진이 답하면 그 결과를 실어 초안을 만들고, 같은 가이드로 다시 만들 때는 엔진을 다시 부르지 않아요
        Api.readerOn = () => true;
        Api.reader = async () => { readerCalls += 1; return heldReader; };
        await pickDraft();
        await until(() => !!$('draft-fail'));
        const carried = readerCalls === 2 && !!sent && !!sent.reader && sent.reader.who === '근처 직장인' && sent.reader.title === '지어낸 제목' && !!$('draft-reader') && !$('draft-reader-off');
        sent = null;
        await pickDraft();
        await until(() => !!$('draft-fail') && !!sent);
        ok('초안을 쓰기 전에 독자 엔진을 한 번 불러 그 결과(읽을 사람·추천 제목)를 실어 보내고, 같은 가이드로 다시 만들 때는 다시 부르지 않음',
          carried && readerCalls === 2 && !!sent && !!sent.reader);
        Api.draft = realDraft;
        Api.readerOn = realOn;
        Api.reader = realReader;
      }
      S.reader = null;
      render();
      await settle();
    }
    // AI 초안 화면: 서버 대신 지어낸 초안 결과(0.6)를 돌려주게 하고 그려 봐요 (안내는 위에서 이미 봤어요)
    {
      const realDraft = Api.draft, top = '본 포스팅은 업체로부터 제품 또는 서비스를 제공받아 작성했습니다.';
      const kw = '달빛정원';       // 가이드 키워드 항목을 하나 잠깐 더해요 (아래에서 빼요)
      S.doc.conditions.push({ id: 'c97', type: 'keyword_count', label: '키워드 1회 이상', countable: true, params: { keywords: [kw], min: 1, pick: 'any', scope: 'body' },
        guide_quote: { text: kw, start: 0, end: kw.length } });
      // 사진 조건 둘 (params.about이 photo, 2026-12-08): 초안 점검의 항목에는 조건 번호가 없어서 이름으로 찾아 "사진에서 확인할 것"에 모아요
      for (const [id, label] of [['c95', '음식 사진'], ['c94', '가게 사진']]) S.doc.conditions.push({ id, type: 'judgment', label, countable: false,
        params: { question: `${label}이 있는가`, about: 'photo' }, guide_quote: { text: label, start: 0, end: label.length } });
      const a = '[예시] 라떼를 마셨어요.', b = `[예시] ${kw} 찾다가 알게 됐어요.`;
      Api.draft = async () => ({ version: '0.6', model: 'claude-sonnet-5-5', title: '시험 제목', examples: 2,
        blocks: [{ kind: 'text', text: top, fixed: true, parts: [{ text: top, from: ['guide'], example: false }] },
          { kind: 'text', text: `${a} ${b}`, parts: [{ text: a, from: ['example'], example: true }, { text: b, from: ['example'], example: true }] },
          { kind: 'text', text: '주차가 불편했어요.', parts: [{ text: '주차가 불편했어요.', from: ['memo'], example: false }] }],
        progress: { items: 3, kept: 2, examples: 2, chars_short: 120, photos: 0 },
        fix: [{ label: '사진 10장 이상', note: '사진을 10장 더 넣어 주세요' }],
        left: [{ label: '예시 문장이 남아 있음', status: 'missing', rule_id: 'p9', note: '예시 문장이 2곳 남아 있어요. 내 경험으로 바꿔 주세요' },
          { label: '사진 10장 이상', status: 'missing', note: '사진을 10장 더 넣어 주세요' }, { label: '리뷰 등록기간', status: 'hold', note: '글 밖에서 확인할 것이에요' },
          { label: '같은 키워드 반복 없음', status: 'hold', rule_id: 'p3', note: '이어진 두 문장에 같은 키워드가 반복돼요' },
          { label: '음식 사진', status: 'hold', note: '사진을 봐야 알 수 있어요. 사진을 보고 직접 확인해 주세요' },
          { label: '가게 사진', status: 'hold', note: '사진을 봐야 알 수 있어요. 사진을 보고 직접 확인해 주세요' }] });
      await pickDraft();
      const items = () => all('#draft-fix > li').map(li => li.textContent), looks = () => all('#draft-look .draft-left > li').map(li => li.textContent);
      ok('AI 초안 화면 (2026-12-05: 초안 결과 화면): 왼쪽 초안에 "AI로 만든 초안이에요", 노란 [예시] 둘. 오른쪽에 초안을 점검한 결과와 남은 일 칩(고칠 것·바꿀 곳·사진에서 확인할 것·직접 확인할 것·더 다듬기, 0인 사진 자리는 없음. 남은 예시 문장은 고칠 것이 아니라 바꿀 곳). 아래 막대에 메모 칸(더 다듬기 단추는 없음). 경험 확인 목록 없음',
        await until(() => !!$('draft-ai-mark')) && $('draft-ai-mark').textContent === 'AI로 만든 초안이에요.' && !$('draft-ai-mark').hasAttribute('data-level')
        && S.view === 'draft' && !$('check') && q('.draft-proof > .draft-main').contains($('draft-box')) && $('side').contains($('draft-check'))
        && !$('draft-box').contains($('draft-check')) && $('back-input').textContent === '← 입력으로 돌아가기' && !$('to-side')
        // 남은 일 (2026-12-07 카티 결정): 초안 옆 목록 위의 칩이에요 (좁은 화면에서는 칩만 초안 위). 0인 칩은 없고, 처음에는 첫 칩의 묶음만 보여요
        && !$('draft-progress') && (realMedia('(max-width: 1080px)').matches ? q('.draft-proof > .draft-main').firstElementChild === $('draft-groups') : $('draft-check').contains($('draft-groups'))) && all('#draft-groups .group-chip').map(b => b.dataset.group).join() === 'fix,examples,photo-check,look,polish'
        && all('#draft-groups .group-chip').map(b => b.textContent).join('|') === '고칠 것 1개 · 글 120자 더|바꿀 곳 1문단 · 예시 2곳|사진에서 확인할 것 2개|직접 확인할 것 1개|더 다듬기 1개'
        && chip('fix', 'draft').getAttribute('aria-pressed') === 'true' && groupsShown() === 'fix' && !$('draft-out').textContent.includes('개 반영')
        && $('draft-box-title').parentElement.contains($('draft-ai-mark')) && $('draft-box-title').parentElement.contains($('draft-copy'))
        && all('#draft-box button').filter(x => x.textContent === '복사').length === 1      // AI 표시와 복사 단추는 초안 머리에, 복사 단추는 하나뿐 (2026-12-06. 리릭님 화면: 복사 단추를 머리로)
        && all('#draft-text mark.example').map(m => m.textContent).join('|') === `${a}|${b}`
        && !!kw && all('#draft-text mark.example strong.keyword').map(s => s.textContent).join('|') === kw && !!$('draft-keyword-keep')      // [예시] 안의 키워드는 굵게, 남겨 달라는 안내
        && $('draft-text').textContent.includes('주차가 불편했어요.') && !all('#draft-text mark').some(m => m.textContent.includes('주차'))      // 메모에서 온 문장은 표시 없이
        // 바꿀 곳 (2026-12-06 카티 결정): 남은 [예시]는 초안 결과에서 "고칠 것"이 아니라 "바꿀 곳"이고 문단으로 세요. 번호표와 띠는 문단마다 하나예요
        && $('draft-check-title').textContent === '초안을 점검한 결과' && $('draft-fix-title').textContent === '고칠 것 1개'
        && items().length === 1 && items()[0].startsWith('사진 10장 이상') && !$('draft-check').textContent.includes('예시 문장이 남아 있음')      // 묶음 이름은 항목 앞에 붙이지 않아요 (2026-12-08)
        && $('draft-places-title').textContent === '바꿀 곳 1문단 · 예시 문장 2곳' && all('#draft-places li').length === 1
        && q('#draft-places li').textContent === '1 첫머리 · 예시 2곳' && all('#draft-text .draft-block.place').length === 1
        && all('#draft-text button.n.ex').length === 1 && q('#draft-text .draft-block.place').contains(q('#draft-text button.n.ex'))
        && all('#draft-text .draft-block.fixed .keep').length === 1 && !$('draft-photos')
        && $('side').firstElementChild === $('draft-check')                    // 오른쪽 칸 맨 위는 초안을 점검한 결과예요
        // 네 묶음 (2026-12-08 카티 결정): 사진 조건은 "사진에서 확인할 것"에 붙어 있고 같은 말은 한 번만, 우리 기준 알림(p3)은 "더 다듬기", 나머지는 "직접 확인할 것"
        && $('group-look').hidden && $('draft-look-title').textContent === '직접 확인할 것 1개' && looks().length === 1 && looks()[0].startsWith('리뷰 등록기간')
        && $('draft-photo-check-title').textContent === '사진에서 확인할 것 2개' && !q('#draft-photo-check li.same-note strong') && !$('draft-check').textContent.includes('같은 말')      // 묶음 이름 없이 항목만 (2026-12-10)
        && all('#draft-photo-check .same-labels li').map(li => li.textContent).join('|') === '음식 사진|가게 사진'
        && $('draft-photo-check').textContent.split('사진을 봐야 알 수 있어요').length === 2
        && $('draft-polish-title').textContent === '더 다듬기 1개' && q('#draft-polish-list .draft-left > li').textContent.startsWith('같은 키워드 반복 없음 · 참고 (우리 기준)')
        && !/(고칠 것|직접 볼 것|직접 확인할 것) · /.test($('draft-check').textContent)
        // "초안을 그대로 점검한 결과예요"는 맨 위에 한 번만 있어요 (2026-12-10. 전에는 묶음마다)
        && all('#draft-check .draft-checked').length === 1 && $('draft-check-title').nextElementSibling === q('#draft-check .draft-checked')
        && $('draft-check').textContent.split('초안을 그대로 점검한 결과예요').length === 2
        // 메모는 초안 화면의 아래 막대에 있어요 (2026-12-07 카티 결정. 12/6에는 초안 바로 아래)
        && !$('draft-polish') && $('main').lastElementChild === $('draft-memo') && $('draft-memo').classList.contains('bar') && !$('draft-box').contains($('draft-memo'))
        && getComputedStyle($('draft-memo')).position === 'sticky' && q('#draft-memo label').textContent === '내 경험·느낌 메모'
        && $('draft-memo-go').textContent === '메모로 다듬기' && $('draft-memo-sent').textContent === '누를 때만 이 초안과 메모가 AI 서비스(Anthropic)로 가요.'
        && $('draft-memo-text').value === '' && !$('draft-shape') && !q('#draft-out #experience'));
      {
        // 칩을 누르면 그 묶음만 보이고, 화면을 다시 그려도 고른 묶음이 남아요
        chip('look', 'draft').click();
        const picked = groupsShown() === 'look' && chip('look', 'draft').getAttribute('aria-pressed') === 'true' && chip('fix', 'draft').getAttribute('aria-pressed') === 'false'
          && chip('look', 'draft').getAttribute('aria-controls') === 'group-look';
        render();
        const stays = groupsShown() === 'look' && chip('look', 'draft').getAttribute('aria-pressed') === 'true';
        chip('fix', 'draft').click();
        ok('초안 결과의 남은 일 칩을 누르면 그 묶음만 보이고, 화면을 다시 그려도 고른 묶음이 남음', picked && stays && groupsShown() === 'fix');
        // 좁은 화면에서는 막대의 "메모 적고 다듬기"로 메모 칸을 펴요. 넓은 화면에서는 단추 없이 늘 펴져 있어요
        const tog = $('draft-memo-toggle'), small = getComputedStyle(tog).display !== 'none', body = () => getComputedStyle($('draft-memo-body')).display !== 'none';
        const first = body() === !small;
        if (small) tog.click();
        ok('메모 칸: 넓은 화면에서는 늘 펴져 있고, 좁은 화면에서는 막대의 단추를 누르면 펴지며 메모 칸으로 초점이 감', first && body()
          && (!small || (tog.getAttribute('aria-expanded') === 'true' && document.activeElement === $('draft-memo-text'))));
        // 대가를 받지 않았다는 말 (2026-12-11 카티 결정): 메모에 적으면 메모 칸 아래에 바로 알리고, 지우면 알림도 없어져요
        const memoArea = $('draft-memo-text'), memoWas = memoArea.value;
        memoArea.value = '맛있었음. 이번엔 협찬이 아니라 제가 결제함';
        memoArea.dispatchEvent(new Event('input'));
        const warned = $('draft-memo-denial').textContent;
        memoArea.value = '맛있었음';
        memoArea.dispatchEvent(new Event('input'));
        const cleared = $('draft-memo-denial').textContent;
        memoArea.value = memoWas;
        memoArea.dispatchEvent(new Event('input'));
        ok('메모에 대가를 받지 않았다는 말을 적으면 메모 칸 아래에 "협찬 글에는 이 말을 쓸 수 없어요"를 알림', warned.includes('"협찬이 아니"')
          && warned.includes('협찬 글에는 이 말을 쓸 수 없어요') && cleared === '' && $('draft-memo-text').getAttribute('aria-describedby').includes('draft-memo-denial'));
      }
      {
        // 초안의 제목 칸 (2026-12-06 밤 카티 결정): 추천 제목 셋에서 하나 고르면 초안 제목이 되고, 칸에서 바로 고칠 수 있어요.
        // 고칠 자리(가이드에 없는 횟수)는 노랗게 표시하고 "실제와 다르면 고쳐 주세요"를 붙여요. 고치면 표시가 없어져요
        const before = $('draft-title-text').value, alone = !$('draft-title-picks') && $('draft-title-fix').hidden;
        const slot = text => ({ text, locked: false, source: 'guess', note: null });
        const keptReader = S.reader;
        S.reader = { guide: readerGuide(), result: { version: '0.1', model: 'claude-haiku-5-5', readers: [{ who: '근처 직장인', situation: '점심시간이 짧은', source: 'guide' }],
          reasons: [{ text: '매일 새로 무친 반찬', source: 'guide' }], search: { words: [], note: null },
          click: { title: slot('[예시] 지어낸 백반, 두 번 가 본 점심'), cover_photo: slot('반찬이 놓인 한 상'),
            titles: [{ text: '지어낸 백반, 두 번 가 본 점심', marks: [{ start: 8, end: 11 }] }, { text: '점심이 짧은 날의 지어낸 백반', marks: [] }] },
          read_to_end: { order: [{ part: '반찬 소개', why: '고를 이유예요' }], locked: false, note: null },
          hypothesis: { sentence: '지어낸 문장이에요.', links: {}, grade: 'tentative' }, to_check: [], failed: null } };
        render();
        const radios = all('#draft-title-picks input[type="radio"]');
        radios[0].checked = true;
        radios[0].dispatchEvent(new Event('change'));
        const picked = $('draft-title-text').value === '지어낸 백반, 두 번 가 본 점심' && $('draft-title-fix').textContent === '두 번 실제와 다르면 고쳐 주세요.'
          && q('#draft-title-picks mark.example').textContent === '두 번' && $('draft-places-title').textContent.startsWith('바꿀 곳 1문단과 제목')
          && document.activeElement === $('draft-title-pick-0') && $('draft-title-pick-0').checked;
        const box = $('draft-title-text');
        box.value = '지어낸 백반, 세 번 가 본 점심';
        box.dispatchEvent(new Event('input'));
        const fixed = $('draft-title-fix').hidden;
        box.value = before;
        box.dispatchEvent(new Event('input'));
        box.dispatchEvent(new Event('change'));
        S.reader = keptReader;
        render();
        ok('초안의 제목 칸: 추천 제목에서 하나 고르면 초안 제목이 되고 고칠 자리가 노랗게 보임. 칸에서 고치면 표시가 없어짐. 추천 제목이 없으면 제목 칸만',
          !!before && alone && radios.length === 2 && picked && fixed && $('draft-title-text').value === before && !$('draft-title-picks')
          && $('draft-places-title').textContent === '바꿀 곳 1문단 · 예시 문장 2곳' && $('draft-title-copy').textContent === '제목 복사');
      }
      {
        // 제목 다시 점검 (2026-12-06 밤 카티 결정): 제목을 고치면 제목 쪽만 서버의 코드로 다시 봐요 (여기서는 가짜 답). 걸린 것은 "고칠 것"에 붙고, 고치면 없어져요
        const realCheck = Api.titleCheck, before = $('draft-title-text').value, asked = [];
        const miss = { code: 'keyword', label: '제목 키워드', status: 'missing', note: "제목에 '지어낸 백반'이 없어요. 넣어 주세요." };
        Api.titleCheck = async (doc, request) => { asked.push(request); return { version: '0.1', items: request.title.includes('백반') ? [] : [miss] }; };
        const type = async text => { const box = $('draft-title-text'); box.focus(); box.value = text; box.dispatchEvent(new Event('change')); await settle(); };
        const fixes = () => all('#draft-fix li').map(li => li.textContent);
        const was = fixes().length;
        await type('점심이 짧은 날 다녀온 곳');
        const flagged = fixes().length === was + 1 && fixes().some(t => t === `제목 키워드${miss.note}`)
          && $('draft-fix-title').textContent === `고칠 것 ${was + 1}개` && document.activeElement === $('draft-title-text') && $('draft-title-text').value === '점심이 짧은 날 다녀온 곳';
        await type('점심이 짧은 날의 백반');
        const cleared = fixes().length === was && !fixes().some(t => t.includes('제목 키워드'));
        await type(before);
        Api.titleCheck = realCheck;
        ok('제목 다시 점검: 제목을 고치면 제목 쪽만 다시 보고 걸린 것이 "고칠 것"에 붙음. 고치면 없어짐. 제목만 보내고 쓰던 칸의 초점은 그대로',
          flagged && cleared && asked.length === 3 && asked.every(r => r.version === '0.1' && !('text' in r) && !('blocks' in r)) && $('draft-title-text').value === before);
      }
      {
        // 번호표로 오가기: 글의 노란 번호표를 누르면 오른쪽 "바꿀 곳"의 같은 번호로, 거기서 누르면 다시 그 문단으로 가요.
        // 다른 묶음을 보고 있어도 "바꿀 곳" 묶음으로 바꿔서 보여 주고, 간 자리는 아래 막대에 가리지 않아요 (2026-12-07)
        const hiddenFirst = groupsShown() === 'fix' && $('group-examples').hidden;
        q('#draft-text button.n.ex').click();
        const toList = document.activeElement === q('#draft-places button.n.ex') && q('#draft-places li').classList.contains('flash')
          && groupsShown() === 'examples' && chip('examples', 'draft').getAttribute('aria-pressed') === 'true' && await until(() => clearOfBar(q('#draft-places button.n.ex')));
        q('#draft-places button.n.ex').click();
        ok('초안의 바꿀 곳 번호표를 누르면 글과 오른쪽 목록을 오가고, 가려진 묶음이면 그 묶음을 보여 주며 아래 막대에 가리지 않음', hiddenFirst && toList
          && document.activeElement === q('#draft-text button.n.ex') && await until(() => clearOfBar(q('#draft-text button.n.ex')))
          && q('#draft-text .draft-block.place').classList.contains('flash') && !q('#draft-places li').classList.contains('flash'));
      }
      // 초안 지문 (2026-12-05): 만든 초안은 지문(숫자)만 그 캠페인에 두고, 그 초안을 거의 그대로 넣은 글로는 말투 카드를 쌓지 않아요
      const camp = S.campaign && PromPatchVault.get(S.campaign), cards = PromPatchVoice.list().length;
      const posted = ['시험 제목', top, a.replace('[예시] ', ''), b.replace('[예시] ', ''), '주차가 불편했어요.'].join('\n');
      ok('만든 초안은 지문(숫자)만 그 캠페인에 남고, 그 초안을 거의 그대로 넣은 글로는 말투 카드를 쌓지 않음',
        !!camp && Array.isArray(camp.aiPrints) && camp.aiPrints.length === 1 && camp.aiPrints[0].length > 0 && camp.aiPrints[0].every(Number.isInteger)
        && !JSON.stringify(camp.aiPrints).includes('라떼') && await PromPatchVoice.stack(posted, '', '') === false && PromPatchVoice.list().length === cards);
      let copied = '';
      const realClip = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
      try { Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async t => { copied = t; } } }); } catch { /* 바꿀 수 없는 브라우저 */ }
      $('draft-copy').click();
      ok('AI 초안을 복사하면 안내 두 줄(AI로 만든 초안, 남은 예시 문장)이 단추 가까이에 뜨고, 복사한 글에는 [예시] 표시가 남고 "AI로 만든" 줄은 없음',
        await until(() => $('draft-copied').textContent === 'AI로 만든 초안을 복사했어요. 내 경험으로 고쳐 쓴 뒤 올려 주세요.')
        && $('draft-copied-examples').textContent === '예시 문장이 2곳 남아 있어요. 내 경험으로 바꿔 주세요.'
        && !!$('draft-ai-mark') && (!copied || (copied.startsWith(top) && copied.includes(a) && !copied.includes('AI로 만든'))));
      if (realClip) Object.defineProperty(navigator, 'clipboard', realClip); else delete navigator.clipboard;
      // 글 길이 (2026-12-11 카티 결정): 모자라면 "○자 모자라요" 옆에 "더 길게 쓰기". 누르면 지금 초안(제목 그대로)과 grow를 한 번 보내요.
      // 길이 선택 칸은 가이드에 글자 수가 없을 때만 보여요. 여기서는 서버 대신 같은 글에 모자람이 없는 지어낸 초안을 돌려줘요
      {
        const first = Api.draft, lengths = S.doc.conditions.filter(c => c.type === 'length');
        let calls = 0, sent = null;
        const shortShown = $('draft-short') && $('draft-short').textContent === '120자 모자라요' && $('draft-grow').textContent === '더 길게 쓰기';
        S.doc.conditions = S.doc.conditions.filter(c => c.type !== 'length');
        render();
        await settle();
        const picks = $('draft-size') ? all('#draft-size option').map(o => o.textContent).join('|') : '';
        S.doc.conditions.push({ id: 'c96', type: 'length', label: '글자 수 1000자 이상', countable: true, params: { min: 1000, count_spaces: false },
          guide_quote: { text: '1000자', start: 0, end: 5 } });
        render();
        await settle();
        const hidden = !$('draft-size');
        // 가이드 1,000자: 점검(chars_short)은 모자람 0이어도, 공백 뺀 목표(goal 1,100자)에 모자라면 단추가 보여요 (2026-12-11 카티 결정)
        Api.draft = async (doc, request) => {
          calls += 1;
          sent = request;
          const d = await first();
          return { ...d, progress: { ...d.progress, chars_short: 0, chars: 900, goal: 1100 } };
        };
        $('draft-grow').click();
        await until(() => calls === 1 && !$('draft-busy'));
        Api.draft = first;
        const byGoal = $('draft-short') && $('draft-short').textContent === '200자 모자라요' && !!$('draft-grow') && !chip('fix', 'draft').textContent.includes('자 더');
        // 가이드에 글자 수가 없으면 고른 길이 × 1.1과 견줘요 (1,500자 → 1,650자)
        S.doc.conditions = [...S.doc.conditions.filter(c => c.id !== 'c96'), ...lengths];
        render();
        await settle();
        $('draft-size').value = '1500';
        $('draft-size').dispatchEvent(new Event('change'));
        await settle();
        const bySize = $('draft-short') && $('draft-short').textContent === '750자 모자라요';
        $('draft-size').value = '1000';
        $('draft-size').dispatchEvent(new Event('change'));
        await settle();
        ok('글자 수가 모자라면 "○자 모자라요" 옆에 "더 길게 쓰기"가 있고, 누르면 지금 초안과 제목을 grow로 한 번 보냄. 모자람은 공백 뺀 목표(× 1.1)로 세고 고칠 것에는 없음. 길이 선택 칸은 가이드에 글자 수가 없을 때만',
          shortShown && picks === '1,000자|1,500자|2,000자' && hidden && calls === 1 && sent.grow === true && sent.version === '0.7'
          && sent.previous.title === '시험 제목' && sent.previous.blocks.length === 3 && !('fix' in sent) && !q('dialog.modal')
          && byGoal && bySize && $('draft-short').textContent === '200자 모자라요'      // 고른 1,000자 × 1.1 = 1,100자
          && $('draft-text').textContent.includes('주차가 불편했어요.'));
      }
      // 메모로 다듬기 (2026-12-06 카티 결정): 메모 없이 누르면 메모 칸으로 가고 AI를 부르지 않아요. 적고 누르면 지난 초안과 메모를 한 번 보내고,
      // 받은 초안으로 왼쪽 글·할 일·오른쪽 바꿀 곳이 바뀌어요. 여기서는 서버 대신 예시 하나가 메모의 경험으로 바뀐 지어낸 초안을 돌려줘요
      {
        const first = Api.draft, me = '라떼가 고소했어요.';
        let calls = 0, sent = null;
        Api.draft = async (doc, request) => {
          calls += 1;
          sent = request;
          const d = await first();
          return { ...d, examples: 1, progress: { ...d.progress, examples: 1 },
            blocks: [d.blocks[0], { kind: 'text', text: `${me} ${b}`, parts: [{ text: me, from: ['memo'], example: false }, d.blocks[1].parts[1]] }, d.blocks[2]] };
        };
        $('draft-memo-go').click();
        await settle();
        const asked = calls === 0 && $('draft-memo-said').textContent === '메모를 먼저 적어 주세요.' && document.activeElement === $('draft-memo-text');
        type($('draft-memo-text'), '라떼 고소했음');
        $('draft-memo-go').focus();
        $('draft-memo-go').click();
        await until(() => calls === 1 && !$('draft-busy'));
        ok('메모 없이 "메모로 다듬기"를 누르면 메모 칸으로 가고 AI를 부르지 않음. 적고 누르면 지난 초안과 메모를 한 번 보내고 초안·할 일·바꿀 곳이 새 초안으로 바뀜',
          asked && calls === 1 && sent.memo === '라떼 고소했음' && sent.previous.title === '시험 제목' && sent.previous.blocks.length === 3
          && !('fix' in sent) && !('reader' in sent) && sent.product_name === '시험 제품' && !q('dialog.modal')
          && all('#draft-text mark.example').length === 1 && $('draft-text').textContent.includes(me)
          && $('draft-places-title').textContent === '바꿀 곳 1문단 · 예시 문장 1곳'
          && chip('examples', 'draft').textContent === '바꿀 곳 1문단 · 예시 1곳'
          && $('draft-memo-said').textContent === '예시 문장이 2곳에서 1곳으로 줄었어요.' && $('draft-memo-text').value === '라떼 고소했음'
          && document.activeElement === $('draft-memo-go'));
        {
          // 미리보기 첫 두 줄 (2026-12-10): 초안 결과 화면에서는 지금(다듬은) 초안을 따라가요. 협찬 줄은 추천 그대로, AI 줄 자리는 초안의 첫 문장. 복사에는 [예시]가 없어요
          const realOn = Api.readerOn, keepReader = S.reader;
          const none = { text: null, locked: false, source: 'guess', note: null };
          Api.readerOn = () => true;
          S.reader = { guide: readerGuide(), result: { version: READER_VERSION, model: 'claude-haiku-5-5', readers: [], reasons: [], search: { words: [], note: null },
            click: { title: none, cover_photo: none, first_lines: { lines: [{ text: top, from: 'guide' }, { text: '[예시] 옛 추천 줄이에요.', from: 'guess' }], locked: false, note: null } },
            read_to_end: { order: [], locked: false, note: null }, hypothesis: { sentence: null, links: {}, grade: 'none' }, to_check: [], failed: null } };
          render();
          await settle();
          const preview = () => all('#reader-click [data-slot="first_lines"] .reader-line').map(p => p.textContent);
          const follows = preview().join('|') === `${top}|${me}`;
          let copiedLines = '';
          const realClip = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
          try { Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async t => { copiedLines = t; } } }); } catch { /* 바꿀 수 없는 브라우저 */ }
          q('#reader-click [data-copy="first_lines"]').click();
          await settle();
          if (realClip) Object.defineProperty(navigator, 'clipboard', realClip); else delete navigator.clipboard;
          // 복사 단추가 [예시]를 떼는지는 따로 그린 카드에서 봐요 (클립보드 없이 받은 복사 함수로)
          let spied = '';
          const lone = document.createElement('div');
          lone.append(...tidy(readerResult(S.reader.result, t => { spied = t; }, null, true, null, null, null,
            { blocks: [{ kind: 'text', text: '[예시] 지어낸 첫 문장이에요.', parts: [{ text: '[예시] 지어낸 첫 문장이에요.', from: ['example'], example: true }] }] })));
          lone.querySelector('[data-copy="first_lines"]').click();
          ok('메모로 다듬은 뒤 글 방향 추천의 미리보기 첫 두 줄은 지금 초안을 따라감 (협찬 줄은 그대로), 복사에는 [예시]가 없음',
            follows && (!copiedLines || copiedLines === `${top}\n${me}`) && spied === `${top}\n지어낸 첫 문장이에요.`
            && lone.querySelector('[data-slot="first_lines"] mark.example').textContent === '[예시] 지어낸 첫 문장이에요.');
          // 제목 칸 (2026-12-10): 화면이 따로 판단하지 않고 서버의 잠금 값(click.title.locked)만 써요.
          // 잠겼으면 초안의 제목(가이드가 정한 제목)을, 안 잠겼으면 추천 제목 셋을 보여 줘요 (초안 결과에서는 고르기는 초안의 제목 칸에서 해요)
          const titleSlot = () => q('#reader-click [data-slot="title"]');
          S.reader.result.click.title = { text: null, locked: true, source: 'guide', note: '가이드가 제목을 정했어요. 가이드대로 써요' };
          render();
          await settle();
          const lockedShown = !!titleSlot() && titleSlot().textContent.includes(Draft.current().title) && titleSlot().textContent.includes('가이드대로 써요');
          const three = ['지어낸 추천 제목 하나', '지어낸 추천 제목 둘', '지어낸 추천 제목은 셋일까?'];
          S.reader.result.click.title = { text: three[0], locked: false, source: 'guess', note: null };
          S.reader.result.click.titles = three.map(text => ({ text, marks: [] }));
          render();
          await settle();
          const threeShown = all('#reader-click [data-slot="title"] .reader-line').map(p => p.textContent).join('|') === three.join('|') && !$('reader-title-text');
          ok('초안 결과의 글 방향 추천 제목 칸: 서버가 잠갔으면 초안의 제목, 안 잠갔으면 추천 제목 셋', lockedShown && threeShown);
          Api.readerOn = realOn;
          S.reader = keepReader;
          render();
          await settle();
        }
        // 마지막 초안과 메모는 그 캠페인에 남아요 (이 기기 안에만). 보관함에서 캠페인을 다시 열면 그대로 보이고,
        // 다시 연 캠페인에서 다듬으려면 확인 창(제품 이름, 가이드 확인)을 다시 지나요
        const kept = PromPatchVault.made(S.campaign);
        // 받는 동안 다른 가이드·캠페인으로 가면(화면이 초안을 잊으면) 늦게 온 초안은 버려요. 화면에도, 캠페인에도 두지 않아요
        const counting = Api.draft;
        let late = null;
        Api.draft = () => new Promise(r => { late = r; });
        $('draft-memo-go').click();
        const busyName = await until(() => !!late) && $('draft-memo-go').textContent === '다듬고 있어요' && $('draft-memo-go').getAttribute('aria-disabled') === 'true';
        Draft.forget();
        late({ ...kept.result, title: '늦게 온 제목' });
        await settle();
        ok('다듬는 동안 단추는 "다듬고 있어요". 그새 화면이 초안을 잊으면 늦게 온 초안은 버리고 캠페인에 둔 것도 그대로',
          busyName && !Draft.has() && PromPatchVault.made(S.campaign).result.title === '시험 제목');
        Api.draft = counting;
        await toInput();
        openSaved(PromPatchVault.get(S.campaign));
        await settle();
        const stays = S.view === 'input' && !!$('draft-open') && !$('draft-memo');       // 눌러 연 것이 아니면 처음 화면 그대로
        // 만든 초안이 있는 캠페인을 보관함에서 눌러 다시 열면 초안 화면으로 바로 가요 (2026-12-06). 맨 위에 "입력으로 돌아가기"가 있어요
        q('#vault .vault-name[aria-pressed="true"]').click();
        await settle();
        const again = stays && S.view === 'draft' && !$('draft-open') && $('back-input').textContent === '← 입력으로 돌아가기' && document.activeElement === $('draft-page-title');
        const shown = S.view === 'draft' && $('draft-text').textContent.includes(me) && $('draft-memo-text').value === '라떼 고소했음' && all('#draft-text mark.example').length === 1;
        $('draft-memo-go').click();
        const reasked = await until(() => !!$('product-ok')) && calls === 1;
        $('product-ok').click();
        await until(() => !!$('ban-ok-go'));
        $('draft-ban-ok').click();
        $('ban-ok-go').click();
        await until(() => calls === 2 && !$('draft-busy'));
        ok('마지막 초안과 메모는 그 캠페인에 남고, 캠페인을 다시 열면 그대로 보임. 다시 연 캠페인에서 다듬을 때는 확인 창을 다시 지남. 모양이 다른 저장 값은 버림',
          !!kept && kept.memo === '라떼 고소했음' && kept.result.examples === 1 && kept.result.title === '시험 제목' && again && shown && reasked && calls === 2
          && PromPatchVault.made('c없는캠페인') === null);
        Api.draft = first;
      }
      // 초안 → 점검 (2026-12-11 카티 결정): "이 초안으로 점검"은 아래 막대에 있고, 누르면 초안 글([예시] 표시째)과 제목이 내 글 칸에 들어가요.
      // 그 글을 고치면 그 캠페인에 두고(다시 누르면 고친 글), 직접 붙여 넣은 글은 두지 않아요. 예시 모드에서는 다시 세지 않아요 (서버 시험에서 봐요)
      {
        const id = S.campaign, cur = Draft.current();
        const inBar = !!$('draft-to-check') && !!q('.bar #draft-to-check');
        $('draft-to-check').click();
        await settle();
        const put = S.view === 'input' && $('draft').value === Draft.textOf(cur) && $('draft').value.includes('[예시]')
          && $('post-title').value === Draft.titleText(cur) && S.fromDraft === id && !!id;
        const edited = $('draft').value + '\n\n내가 고친 문장이에요.';
        type($('draft'), edited);
        const quietMock = !!$('draft-live') && $('draft-live').textContent === '';
        await PromPatchVault.keepEdited(id, edited);           // 멈춘 뒤 저절로 두는 길은 서버 시험에서 봐요 (여기는 시간이 짧아요)
        show('draft', 'draft-page-title');
        await settle();
        $('draft-to-check').click();
        await settle();
        const again = $('draft').value === edited;
        paste($('draft'), '', '내가 직접 쓴 글이에요. 붙여 넣었어요.');
        ok('"이 초안으로 점검": 아래 막대의 단추를 누르면 초안 글([예시] 표시째)과 제목이 내 글 칸에 들어가고, 그 캠페인에 고친 글이 있으면 그 글이 들어감. 붙여 넣으면 초안에서 온 표시가 풀림',
          inBar && put && quietMock && again && S.fromDraft === null);
        Object.assign(S, { draft: '', base: null, pasted: null, pasteInfo: null });
        S.extra.title = '';
        show('draft', 'draft-page-title');
        await settle();
      }
      Api.draft = realDraft;
      S.doc.conditions = S.doc.conditions.filter(c => !['c97', 'c95', 'c94'].includes(c.id));
    }
    // 내 말투 카드 (2026-12-05 카티 결정): 초안이나 점검을 고를 때 내 글이 있으면 그 글로 카드가 한 장 쌓여요. 카드만 이 브라우저에 남아요
    const mine = '안녕하세요 모카예요. 오늘은 동네 카페에서 라떼를 마셨어요. 진짜 고소했어요. 다음에 또 갈 거예요.';
    // 보기 화면에서 복사한 모양(머리 줄과 [출처] 줄)으로 넣고 제목은 제목 칸에 (지어낸 글과 제목)
    const titled = '[서면 카페] 봄날 라떼 솔직 후기 ☕';
    const viewCopy = ['일상 기록', titled, '', '프로파일', '가나다 ・ 2026. 1. 2. 10:00', 'URL 복사  이웃추가', '본문 기타 기능', '', mine, `[출처] ${titled}|작성자 가나다`].join('\n');
    await toInput();
    type($('post-title'), titled);
    type($('draft'), viewCopy);
    await pickDraft();
    await toInput();                                      // 쌓인 말투 카드는 처음 화면에 있어요
    await until(() => !!$('voice-list'));
    const saved = () => localStorage.getItem('pp.voices') || '';
    ok('초안을 고르면 넣은 글로 말투 카드가 한 장 쌓이고, 카드만 이 브라우저에 남고 원문·제목·머리 줄은 남지 않음',
      all('#voice-list .voice-row').length === 1 && !!localStorage.getItem('pp.style') && !saved().includes('동네 카페') && !saved().includes('봄날')
      && !saved().includes('프로파일') && !localStorage.getItem('pp.style').includes('동네 카페') && !$('voice').textContent.includes('동네 카페')
      && $('voice-mine').textContent === '내 글이 아니면 지워 주세요.' && q('#voice > summary').textContent === '내 말투 카드 1장');
    await pickDraft();
    await toInput();
    ok('같은 글로 다시 고르면 새로 쌓지 않고 그 카드를 바꿈', all('#voice-list .voice-row').length === 1);
    // 머리의 "내 말투 카드 N장"을 누르면 접혀 있던 말투 카드 칸이 펴지고 그리로 가요 (2026-12-07)
    const cardCount = $('top-voice').textContent === '내 말투 카드 1장' && !$('voice').open;
    $('top-voice').click();
    ok('머리의 "내 말투 카드 N장"에 쌓인 장수가 보이고, 누르면 말투 카드 칸이 펴지며 그리로 초점이 감', cardCount && $('voice').open
      && document.activeElement === q('#voice > summary') && await until(() => clearOfBar(q('#voice > summary'))));
    ok('합친 말투 카드는 갈래 일곱의 칩으로 보이고, 제목 습관은 대괄호·끝맺음·이모지를 모으고 제목 글자는 없음',
      all('#voice-card .voice-group-name').map(e => e.textContent).join() === '끝맺음,자주 쓰는 인사·마무리,이모지·웃음 습관,문장 길이·문단,자주 쓰는 표현,제목 습관,태그 습관'
      && all('#voice-card .chip').length >= 5 && all('#voice-card .voice-group')[5].textContent.includes('대괄호 [ ]로 시작')
      && all('#voice-card .voice-group')[5].textContent.includes('끝맺음 "솔직 후기"') && !$('voice-card').textContent.includes('봄날'));
    q('#voice-list [data-voice-drop]').click();
    ok('카드 옆 "지우기"를 누르면 그 카드가 지워지고 저장소에도 남지 않음', await until(() => !$('voice-list')) && !!$('voice-empty')
      && !localStorage.getItem('pp.voices') && !localStorage.getItem('pp.style'));
    await pickDraft();
    await toInput();
    await until(() => !!$('voice-list'));
    type($('post-title'), '');
    type($('draft'), '');
    localStorage.removeItem('pp.aiNotice');
    S.aiNotice = false;
    const realConfirm = window.confirm;
    window.confirm = () => true;
    PromPatchVault.files().querySelector('#vault-clear').click();      // 사이트에서는 가렸지만 코드는 그대로예요
    ok('가린 "이 브라우저에서 모두 지우기" 코드를 부르면 보관함이 비고 저장소에도 남지 않음',
      await until(() => !!$('vault-empty')) && !localStorage.getItem('pp.campaigns'));
    ok('모두 지우기는 쌓인 말투 카드도 지우고, 열어 둔 캠페인의 초안 칸도 닫음',
      await until(() => !$('voice-list')) && !localStorage.getItem('pp.style') && !localStorage.getItem('pp.voices') && !$('draft-box'));
    window.confirm = realConfirm;
  }
  ok('점검 설정 칸이 없고, AI 확인은 기본으로 켜져 있음 (예시 모드에서는 묻는 칸도 AI 체크도 없음)',
    !$('settings') && !$('opt-captions') && !$('opt-tips') && S.ai === true && !$('ask-ai') && !$('use-ai'));
  {
    // 사진을 봐야 아는 항목(about: photo)은 글 AI에 묻지 않고 사진 확인이 봐요. 글로 보는 항목은 그 반대예요
    const mood = { id: 'm1', type: 'judgment', countable: false, params: { question: '사진이 밝은 분위기인가', about: 'photo' } };
    const words = { id: 'm2', type: 'judgment', countable: false, params: { question: '매장 분위기를 글로 소개했는가' } };
    const front = { id: 'm3', type: 'photo_count', countable: false, params: { min: 1, subject: '외관' } };
    const banner = { id: 'm4', type: 'judgment', countable: false, params: { question: '본문 맨 위에 체험단 배너를 넣었는가', banner: 'top' } };
    ok('사진을 봐야 아는 항목은 글 AI에 묻지 않고 사진 확인으로 감', qualitative({ conditions: [mood, words, front, banner] }).map(c => c.id).join() === 'm2'
      && [mood, words, front, banner].filter(isSubject).map(c => c.id).join() === 'm1,m3');
    ok('체험단 배너 항목은 글 AI에도 사진 내용 확인에도 묻지 않음 (서버의 코드가 맨 위 배너로 봐요)', isBannerItem(banner) && !isBannerItem(words));
    const seen = { note: 'AI 참고: 빠진 것 같아요. 글을 보고 직접 확인해 주세요', draft_spans: [{ start: 3, end: 9 }] };
    const card = noteCard('condition', { condition_id: 'm2', label: '분위기', status: 'hold', ...seen },
      { evidence: evidenceOf(seen, { draft_text: '가나다 라마바사아 자차' }) });
    ok('AI 참고 카드의 "자세히"에 AI가 본 문장이 보임', card.querySelector('.evidence q').textContent === '라마바사아'
      && evidenceOf({ ...seen, note: '직접 확인해 주세요' }, { draft_text: '가나다 라마바사아 자차' }) === ''
      && evidenceOf({ ...seen, draft_spans: [] }, { draft_text: '가나다' }) === '');
  }
  ok('예시 모드에서는 "크롬 확장 프로그램 설치"가 보이지 않음 (받을 서버가 없어요)', !$('get-ext') && !$('side-ext'));
  ok('주소(URL) 입력칸이 없음', !q('input[type="url"]'));
  {
    // 시험 기간 이용 열쇠 (2026-12-05): 서버가 열쇠를 거절하면 열쇠 칸만 보이고, 맞는 열쇠를 넣으면 이 기기에 두고 원래 화면으로 돌아와요
    const realUse = Api.useKey;
    Api.useKey = async k => { if (k !== 'Ab3dEf7h') throw Object.assign(new Error('x'), { status: 403, key: true }); return { need: true, role: 'tester' }; };
    Object.assign(S, { locked: true, keyMsg: '' });
    render();
    // 가운데 뜨는 창이에요 (2026-12-05). 취소 단추가 없고 Esc로도 닫히지 않아요 (열쇠 없이는 서버가 요청을 받지 않아서요)
    const esc = new Event('cancel', { cancelable: true });
    if ($('key-gate')) $('key-gate').dispatchEvent(esc);
    const gate = !!$('key-gate') && $('key-gate').tagName === 'DIALOG' && $('key-gate').open && !$('key-gate-cancel') && esc.defaultPrevented
      && $('key-gate-title').textContent === '지금은 시험 기간이라 초대받은 분만 쓸 수 있어요.' && document.activeElement === $('access-key');
    $('access-key').value = 'zzzzzzzz';
    $('key-go').click();
    const wrong = await until(() => $('access-key-err').textContent.includes('맞지 않아요')) && !!$('key-gate');
    $('access-key').value = 'Ab3dEf7h';
    $('key-go').click();
    const opened = await until(() => !$('key-gate') && !!$('guide')) && S.role === 'tester' && localStorage.getItem('pp.accessKey') === '"Ab3dEf7h"';
    ok('시험 기간 열쇠: 거절되면 가운데 열쇠 창이 뜨고(취소·Esc 없음), 틀리면 창 안에 알리고, 맞으면 기기에 두고 창이 닫힘', gate && wrong && opened);
    Api.useKey = realUse;
    Object.assign(S, { role: null, locked: false });
    await Store.set({ 'pp.accessKey': null });
    render();
  }
  // 여기부터는 말투 카드를 쌓지 않아요: 쌓으면 점검 요청에 제목 습관(title_habit)이 실려서 미리 계산한 예시 결과와 달라져요. 쌓기는 위에서 봤어요
  await Store.set({ 'pp.voices': null, 'pp.style': null });
  await PromPatchVoice.load();
  PromPatchVoice.stack = async () => {};
  $('choose-check').click();
  await settle();
  ok('빈 칸으로 누르면 무엇이 빠졌는지 칸 옆에 알려 줌 (예시 모드는 묻는 칸 없이 바로)', !$('ask-ai') && S.view === 'input' && $('guide-err').textContent === '가이드를 붙여 넣어 주세요.'
    && $('guide').getAttribute('aria-invalid') === 'true');
  type($('guide'), '가'.repeat(20001));
  $('choose-check').click();
  await settle();
  ok('너무 긴 가이드는 고르는 창 없이 보내기 전에 알려 줌', $('guide-err').textContent.includes('너무 길어요') && S.view === 'input' && !$('choose'));
  type($('guide'), '예시가 아닌 가이드');
  type($('draft'), '그냥 쓴 원고예요.');
  await pressCheck();
  ok('예시가 아닌 가이드는 예시 모드 안내가 나옴', S.view === 'input' && $('form-error').textContent.includes('예시 가이드만'));

  // ── 2. 원고 붙여 넣기 ──
  paste($('draft'), HTML, '업체에서 제품을 받아 쓴 글이에요 🍵');
  ok('서식째 붙여 넣으면 무엇을 읽었는지 한 줄로 알려 줌 (사진 2장, 스티커 제외)',
    S.base.input_mode === 'html' && S.base.photo_count === 2 && $('draft-read').textContent.includes('사진 2장'));
  ok('붙여 넣은 서식이 화면에 들어가지 않음 (img·iframe·video 0개, 칸에는 글자만)',
    !all('img, iframe, video').some(x => !x.matches('.landing-preview-reference')) && !$('draft').value.includes('<') && $('draft').value.includes('업체에서 제품을 받아'));
  ok('붙여 넣은 서식의 스크립트와 이벤트 속성이 실행되지 않음',
    window.__pasted_script_ran === undefined && !q('[onclick], [onerror], [onload], script:not([src])')
    && !all('a').some(a => (a.getAttribute('href') || '').startsWith('javascript:')));
  ok('javascript: 주소는 링크로 세지 않음', !S.base.links.some(l => l.url.startsWith('javascript:')));
  type($('draft'), $('draft').value + ' 덧붙임');
  ok('붙여 넣은 뒤 글을 고치면 글자만으로 점검하고, 다시 붙여 넣으라고 알려 줌', $('draft-read').textContent.includes('다시 붙여 넣어'));
  const VIEW = ['일상 기록', '솔바람 녹차 후기 | 녹차추천', '', '프로파일', '가나다 ・ 2026. 1. 2. 10:00', 'URL 복사  이웃추가',
    '본문 기타 기능', '', '녹차를 마셨어요.', '[출처] 솔바람 녹차 후기 | 녹차추천|작성자 가나다'].join('\n');
  const before = S.base;
  paste($('draft'), '', VIEW + '\n\n다음 글\n프로파일\n가나다 ・ 2026. 1. 3. 10:00\n본문');
  ok('글이 여러 개 들어오면 점검하지 않고 알려 줌', S.base === before && $('draft-err').textContent === Reader.MANY_POSTS);
  paste($('draft'), '', VIEW);
  ok('보기 화면에서 복사한 글은 [출처] 줄에서 제목을 찾음', S.base.title === '솔바람 녹차 후기 | 녹차추천' && $('draft-err').textContent === '');
  {
    // 모바일 보기 화면 (2026-11-27): 머리 줄 "프로필", 작성자 이름 줄과 날짜 줄이 따로 와요 (지어낸 글)
    const mobile = ['[서울 종로] 솔바람 찻집 후기', '', '프로필', '가나다', '2026. 11. 9. 21:40', '', '본문이에요.'].join('\n');
    ok('모바일 보기 화면 글도 제목과 글 개수를 알아봄',
      Reader.guessTitle(mobile) === '[서울 종로] 솔바람 찻집 후기' && Reader.countPosts(mobile) === 1 && Reader.countPosts(mobile + '\n' + mobile) === 2);
  }
  const banner = `<div class="se-component se-image"><img class="se-image-resource" src="//www.revu.net/campaign/img.php?p=1"></div>`
    + `<img class="img" src="//blogpfthumb-phinf.pstatic.net/x.jpg"><p>본문이에요</p>`
    + `<div class="se-component se-imageGroup"><img class="se-image-resource" src="${A}g1.jpg"><img class="se-image-resource" src="${A}g2.jpg"></div>`
    + `<div class="se-component se-image"><img class="se-image-resource" src="${A}3.jpg"></div><div class="se-component se-oglink"><img src="${A}thumb.jpg"></div>`;
  paste($('draft'), banner, '본문이에요');
  ok('사진 수에서 캠페인 배너·프로필 사진·링크 카드 썸네일은 빼고, 묶음 안의 사진은 하나씩 셈', S.base.photo_count === 3);
  ok('원고 읽기(Reader)와 결과 그리기(results.js)가 따로 있음', typeof Reader.fromPaste === 'function' && typeof proofSheet === 'function');

  // ── 글자 수 기준 (2026-11-27): 스마트에디터 글 블록만 세요. 같은 글을 글자로 붙여 넣은 be/test_engine.py의 SE_TEXT_PASTE와 같은 수 ──
  const T = t => `<div class="se-component se-text"><div class="se-module se-module-text"><p class="se-text-paragraph"><span>${t}</span></p></div></div>`;
  const SE_HTML = `<div class="blog-head"><p>일상 기록</p><p>솔바람 녹차 후기</p><p>프로파일</p></div>`
    + T('솔바람 녹차를 한 달 마셨어요.')
    + `<div class="se-component se-image"><img class="se-image-resource" src="${A}1.jpg">`
    + `<div class="se-module se-module-text se-caption"><p class="se-text-paragraph"><span>아침에 우린 녹차</span></p></div></div>`
    + T(`${A}item`)
    + `<div class="se-component se-oglink"><a href="${A}item"><strong class="se-oglink-title">솔바람 녹차 30포</strong>`
    + `<p class="se-oglink-summary">녹차 전문</p><p class="se-oglink-url">example.invalid</p></a></div>`
    + `<div class="se-component se-imageGroup"><img class="se-image-resource" src="${A}2.jpg"><button>Previous image</button><button>Next image</button></div>`
    + T('향이 좋았어요.') + T('#녹차 #아침차')
    + `<div class="post-tags"><span>태그</span><a>#녹차</a><a>#태그칸만</a></div>`;
  const se = analyze(SE_HTML), seReq = toRequest(se);
  ok('스마트에디터 서식: 글 블록 글자만 세요 (머리·꼬리·태그 칸·링크 카드·단추 빠짐, 본문 해시태그·주소·사진 설명 들어감)',
    JSON.stringify(Reader.counts(se.draft)) === JSON.stringify({ spaces: 70, noSpaces: 62 })        // 줄바꿈은 안 세요 (11/28)
    && !se.draft.includes('프로파일') && !se.draft.includes('30포') && !se.draft.includes('Previous') && !se.draft.includes('태그칸만'));
  ok('사진 설명 자리를 captions로 알려 줌', seReq.captions.length === 1
    && Array.from(seReq.draft_text).slice(seReq.captions[0].start, seReq.captions[0].end).join('') === '아침에 우린 녹차');
  ok('맨 아래 태그 칸의 태그도 해시태그로는 찾음', seReq.hashtags.includes('#태그칸만') && seReq.photo_count === 2);
  const head = '일상 기록\n솔바람 녹차 후기\n\n프로파일\n 가나다 ・ 2026. 1. 2. 10:00\n솔바람 녹차를 한 달 마셨어요.';
  const one = Reader.fromPaste(SE_HTML, head);
  ok('스마트에디터 서식: 제목을 함께 온 글자에서 찾음', one.request && one.request.title === '솔바람 녹차 후기');
  ok('스마트에디터 서식: 글이 여러 개면 함께 온 글자로 알아봄', Reader.fromPaste(SE_HTML, head + '\n' + head).error === Reader.MANY_POSTS);

  // ── 3. 예시 2로 점검: 교정지 ──
  await sample('sample-2');
  ok('예시를 고르면 두 칸이 채워짐', $('guide').value.length > 0 && $('draft').value === S.base.draft_text);
  await pressCheck();
  ok('점검 단추를 누르면 점검 중 화면이 나옴', views.includes('busy') && views.live === 'polite');
  ok('코드가 읽은 결과를 먼저 보여 주고 나머지는 읽는 중이라고 알려 줌',
    S.view === 'result' && S.aiState === 'reading' && $('ai-status').textContent.includes('가이드의 나머지를 읽고 있어요')
    && S.doc.conditions.every(c => c.source === 'rule') && !$('mock-banner'));
  const firstCount = S.doc.conditions.length;
  await ready();
  ok('AI 결과가 오면 이어 붙이고 읽는 중 안내가 사라짐', S.aiState === 'done' && !$('ai-status') && S.doc.conditions.length > firstCount);
  ok('교정지가 보이고 예시 그대로라 안내가 없음', S.view === 'result' && !$('mock-banner'));
  ok('가이드 형식은 묻지 않고 작게 보여 줌 ("○○ 가이드로 읽었어요 · 바꾸기")',
    $('form-line').textContent === '리뷰플레이스 가이드로 읽었어요 · 바꾸기' && !$('form-pick')
    && $('conds-list').contains($('form-line')) && !$('conds-list').open && !q('.result-head .form-line:not(#due-line):not(#paste-line)'));      // 2026-12-06: 접힌 가이드 항목 칸 안
  ok('결과 화면에 false, null 같은 글자가 새어 나오지 않음', !stray());
  const fix = S.res.result.results.filter(r => r.status === 'missing' && r.condition_id !== 'c14').length
    + S.res.result.principles.filter(p => p.status === 'missing').length;
  // 요약 숫자 (2026-12-07 카티 결정): 화면에는 칩으로 보이고, 칩을 누르면 그 묶음만 보여요. 처음에는 고칠 것이 보여요.
  // 한 줄 요약은 화면 읽기 프로그램과 초점 자리로 남아요
  // 네 묶음 (2026-12-08 카티 결정): 사진에서 확인할 것과 더 다듬기는 0이면 칩도 요약도 없어요
  const groupN = k => allItems().inside.filter(([, r]) => checkGroup(r, S.res.doc.conditions) === k).length;
  const photoN = groupN('photo'), polishN = groupN('polish'), extraN = (photoN ? 1 : 0) + (polishN ? 1 : 0);
  ok('요약 숫자가 칩이고 (고칠 것 N · 사진에서 확인할 것 N · 직접 확인할 것 N · 더 다듬기 N · 추천 · 잘 지킨 것 N · 가이드·키워드) 고칠 것 수와 같으며, 0인 묶음 칩은 없고, 처음에는 고칠 것 묶음만 보임',
    $('summary').textContent.startsWith(`고칠 것 ${fix}개 · `) && $('summary').textContent.includes('직접 확인할 것 ') && $('summary').textContent.includes(' · 잘 지킨 것 ')
    && all('#summary .sum').length === 3 + extraN && all('#summary .sep').length === 2 + extraN && $('summary').classList.contains('offscreen')
    && all('#result-groups .group-chip').map(b => b.dataset.group).join() === ['fix', photoN ? 'photo-check' : '', 'look', polishN ? 'polish' : '', 'rec', 'kept', 'guide'].filter(Boolean).join()
    && polishN > 0 && chip('polish').textContent === `더 다듬기 ${polishN}` && chip('fix').textContent === `고칠 것 ${fix}`
    && chip('rec').textContent === '추천' && chip('guide').textContent === '가이드·키워드' && chip('fix').getAttribute('aria-pressed') === 'true' && groupsShown() === 'fix'
    && all('#notes [data-key]').length === fix);
  {
    // 제목 칸에 적은 제목이 점검 요청에 실려요. 비우면 받은 원고의 제목(없으면 null)
    const kept = S.extra.title, base = S.request.title;
    S.extra.title = '적은 제목';
    const typed = finalRequest().title;
    S.extra.title = '';
    const blank = finalRequest().title;
    S.extra.title = kept;
    ok('제목 칸에 적은 제목이 요청에 실리고, 비우면 받은 원고의 제목', typed === '적은 제목' && blank === (base || null));
    ok('가이드 글은 서버가 있을 때만 점검 요청에 넣음 (예시 모드에는 넣지 않아요)', ('guide_text' in finalRequest()) === !Api.mock);
  }
  {
    // 글 방향 추천 카드 (#155): 스위치가 꺼져 있으면(예시 모드도) 카드도 초안 요청 칸도 없어요.
    // 켜면 단추 없이 자동으로 한 번 받아서 결과 칸 맨 위에 생겨요 (2026-12-06 밤 카티 결정. 서버 대신 지어낸 결과)
    const off = !$('reader-card') && !Api.readerOn() && readerForDraft() === null;
    const realOn = Api.readerOn, realReader = Api.reader, keptProduct = S.product;
    const slot = (text, locked = false, note = null) => ({ text, locked, source: locked ? 'guide' : 'guess', note });
    const axis = (axis, side, title, label, by, say, quote = null) => ({ axis, side, title, label, by, say, quote });
    const fake = { version: READER_VERSION, model: 'claude-haiku-5-5',
      readers: [{ who: '근처 직장인', situation: '점심시간이 짧은', when: '평일 점심 전에', wants: '빨리 나오는지', alternative: '근처 다른 백반집', source: 'guide', quote: '근처 직장인' },
        ...['시장 구경 온 손님', '혼자 사는 사람'].map(who => ({ who, situation: '', when: '주말 낮에', wants: '먹기 편한지', alternative: '분식집', source: 'guess', quote: null }))],
      reasons: [{ text: '매일 새로 무친 반찬', source: 'guide', quote: '반찬을 매일 무쳐요' }],
      search: { words: [], note: '가이드에 키워드가 없어요. 넣고 싶은 키워드를 적어 주세요' },
      click: { title: slot(null, true, '가이드가 제목을 정했어요. 가이드대로 써요'), cover_photo: slot('반찬이 놓인 한 상'),
        first_lines: { lines: [{ text: '지어낸 백반집에서 식사를 제공받아 썼어요.', from: 'guide' }, { text: '[예시] 점심이 짧은 날 찾았어요.', from: 'guess' }], locked: false, note: null } },
      promreader: { code: 'QGVJ', name: '지어낸 유형 이름',
        axes: [axis('read', 'skim', '읽는 법', '훑어봐요', 'code', '바로 정하려는 사람이라 빠르게 훑어볼 것으로 봤어요'), axis('time', 'now', '찾는 때', '지금 쓸 것', 'code', '키워드를 보면 바로 갈 곳을 찾는 사람으로 봤어요'),
          axis('value', 'worth', '고르는 기준', '실속', 'code', '고를 이유가 실제로 도움이 되는 점이에요'),
          axis('shape', 'story', '이 독자에게 맞는 글 꼴', '겪어 본 듯이', 'ai', '가이드 문장을 보고 골랐어요', '방문 후기로 써 주세요')],
        industry: { kind: '음식점', meet: 'visit', claims: 'none' },
        layout: [{ part: '협찬 문구', chars: 0, photos: 0, locked: false }, { part: '총평', chars: 50, photos: 0, locked: false }, { part: '대표 사진', chars: 0, photos: 1, locked: true }],
        order_locked: false, shots: [{ scene: '가이드가 정한 대표 사진', part: '대표 사진', count: 1, from: 'guide', cover: true }],
        notes: ['다른 손님 얼굴이 나오지 않게 찍어요'], size: { chars: 650, photos: 5, chars_from: 'guide', photos_from: 'ours' } },
      read_to_end: { order: [{ part: '협찬 표시', why: '첫 부분에 둬요' }, { part: '반찬 소개', why: '고를 이유예요' }], locked: false, note: null },
      hypothesis: { sentence: '점심시간이 짧은 근처 직장인은 검색해 볼 것이고, 매일 새로 무친 반찬을 보고 여기를 고를 것이다.',
        links: { problem: 'ok', versus: 'ok', search: 'unknown', facts: 'ok' }, grade: 'holds' },
      to_check: ['가격', '영업시간'], failed: null };
    let asked = null, readerAsks = 0, release = null;
    const gate = new Promise(r => { release = r; });
    Api.readerOn = () => true;
    Api.reader = async (doc, request) => { readerAsks += 1; asked = request; await gate; return fake; };
    Draft.forget();
    setProduct('지어낸 백반집', false);
    S.reader = null;
    S.readerRun = null;
    render();
    await settle();
    // 단추가 없어요 (2026-12-06 밤 카티 결정). 그리기만으로는 부르지 않고, 점검이 가이드를 다 읽으면 autoReader가 확인 창 없이 한 번 받아요.
    // 받는 동안에는 결과 칸 맨 위에 한 줄이 보이고, 그동안 또 불러도 같은 요청이에요
    const placed = !$('reader-card') && !$('reader-ask') && asked === null;
    const going = autoReader(), same = autoReader();
    await settle();
    const card = $('reader-card');
    const ready = going === same && !!card && $('group-rec').firstElementChild === card && !q('#recommend #reader-card')
      && $('reader-hint').textContent === '읽을 사람과 글 방향을 찾고 있어요.' && !$('reader-hypo') && !$('product-ok') && !$('ban-ok-go');
    release();
    await going;
    Api.reader = async (doc, request) => { readerAsks += 1; asked = request; return fake; };
    await until(() => !!$('reader-hypo'));
    const once = readerAsks === 1 && (await autoReader()) === fake && readerAsks === 1;      // 받아 뒀으면 다시 부르지 않아요
    const folded = !!$('reader-more') && !$('reader-more').open && $('reader-more').contains($('reader-who'))      // 목록은 "자세히" 안 (2026-12-08)
      && !/가설|성립|임시|못 세움|추정|우리 기준|블록|끼니|쓰임/.test($('reader-card').textContent);                       // 안에서 쓰는 이름은 화면에 없어요 (2026-12-12: 화면이 붙이는 글도)
    // 2026-12-08 카티 결정: 가설 두 문장 아래에 읽을 사람·고를 이유를 또 쓰지 않고, 검색어가 비면 키워드 안내 한 줄. 첫 화면·찍을 사진·글 꼴·글 차례 한 줄·직접 확인할 것은 "자세히" 밖
    const outside = ['reader-click', 'reader-shots', 'reader-size', 'reader-layout', 'reader-order-line', 'reader-check'].every(id => !!$(id) && !$('reader-more').contains($(id)));
    const inside = ['reader-axes', 'reader-who', 'reader-why', 'reader-order'].every(id => $('reader-more').contains($(id)));
    $('reader-more').open = true;
    const shown = folded && outside && inside && $('reader-hypo').textContent === fake.hypothesis.sentence && !$('reader-lead') && !$('reader-sentence')
      && $('reader-words-hint').textContent === '키워드를 적으면 검색어도 추천해 드려요' && !$('reader-words')
      && all('#reader-who li').map(li => li.textContent).join('|') === '주 독자: 점심시간이 짧은 근처 직장인|곁 독자: 시장 구경 온 손님|곁 독자: 혼자 사는 사람' && !q('#reader-card .tag.from')      // 상황은 사람 앞의 꾸밈말로 한 줄 (2026-12-10) && !q('#reader-card .reader-fit')      // 출처 꼬리표·맞음 꼬리표 없음 (2026-12-10)
      && q('#reader-click [data-slot="title"]').textContent.includes('가이드대로 써요') && !q('#reader-click [data-slot="title"] [data-copy]')
      && q('#reader-click mark.example').textContent === '[예시] 점심이 짧은 날 찾았어요.' && !/짐작|내 메모|내가 적음/.test($('reader-card').textContent)
      && $('reader-order-line').textContent === '글 차례: 협찬 표시 → 반찬 소개' && all('#reader-order li').length === 2
      && all('#reader-check li').length === 2 && $('reader-check').previousElementSibling.previousElementSibling.textContent === '직접 확인할 것' && !q('#notes #reader-card')
      && !$('reader-card').textContent.includes('가서 확인할 것') && !$('reader-card').textContent.includes('초안을 그대로 점검한 결과')
      // PromReader (2026-12-05): 첫 줄에 쉬운 이름(네 글자 코드는 화면에 없어요. 2026-12-08), "자세히" 안에 기준마다 까닭 한 줄. 미리보기 첫 두 줄은 협찬 줄이 맨 위
      && $('reader-card').querySelector('.reader-type') === $('reader-type') && $('reader-type').textContent === '지어낸 유형 이름'
      && !$('reader-label') && !q('#reader-card .reader-code') && !$('reader-card').textContent.includes('QGVJ') && q('#reader-type-fold .reader-kicker').textContent === '이 글을 읽을 사람'
      && !$('reader-more').contains($('reader-type')) && all('#reader-axes li').length === 4
      && q('#reader-axes [data-axis="shape"]').textContent.includes('겪어 본 듯이') && q('#reader-axes [data-axis="shape"]').textContent.includes('가이드 문장: 방문 후기로 써 주세요')
      && all('#reader-layout li').length === 3 && q('#reader-layout li:last-child').textContent.includes('가이드대로')
      && $('reader-size').textContent === '전체 650자쯤 (가이드보다 조금 넘게) · 사진 5장 (어림)' && all('#reader-shots li').length === 1
      && all('#reader-click [data-slot="first_lines"] .reader-line').length === 2
      && q('#reader-click [data-slot="first_lines"] .reader-line').textContent.startsWith('지어낸 백반집에서 식사를 제공받아 썼어요.')
      && !!q('#reader-click [data-copy="first_lines"]');
    // PromReader 띠 (2026-12-06 카티 결정): 카드에는 처음에 띠 한 줄만 보여요 (쉬운 이름·네 기준 이름 한 줄). 누르면 가설과 남길 것, 자세히
    const typed = $('reader-type-line').textContent === '훑어봐요 · 지금 쓸 것 · 실속 · 글 꼴: 겪어 본 듯이' && $('reader-type-fold').contains($('reader-axes'))
      && $('reader-card').firstElementChild === $('reader-type-fold') && $('reader-card').children.length === 1
      && $('reader-type-fold').contains($('reader-hypo')) && $('reader-type-fold').contains($('reader-more')) && $('reader-type-fold').contains($('reader-note'));
    // 이 예시 가이드에는 키워드 항목이 있어서 키워드 칸을 채우지 않고 키워드 없이 가요 (전과 같아요)
    ok('글 방향 추천: 꺼져 있으면 카드가 없고, 켜면 단추 없이 한 번만 받아 추천 묶음 맨 위에 생기며(받는 동안 한 줄), 펼치면 가설과 남길 것만 보이고 나머지는 자세히 안·쉬운 말, 잠긴 자리는 가이드대로·[예시]는 노란색',
      off && placed && ready && once && shown && typed && !!asked && asked.version === '0.1' && asked.product_name === '지어낸 백반집' && !('keywords' in asked));
    {
      // 이름 다시 붙이기 (2026-12-06 카티 결정): 저장된 옛 추천(옛 글자·옛 이름)에 서버가 준 지금 이름표로 이름을 다시 붙여요. AI를 부르지 않고 저장된 것도 고치지 않아요
      const keep = S.reader, realNames = Api.readerNames, askedBefore = asked;
      const old = JSON.parse(JSON.stringify(fake));
      const names = { order: fake.promreader.axes.map(a => a.axis), axes: {}, types: { [fake.promreader.axes.map(a => a.side).join('.')]: '서둘러 고르는 사람' } };
      fake.promreader.axes.forEach((a, i) => { names.axes[a.axis] = { title: a.title, sides: { [a.side]: { letter: 'QGVJ'[i], label: a.label } } }; });
      Object.assign(old.promreader, { code: 'GHWV', name: '옛 이름' });
      old.promreader.axes.forEach(a => { a.label = '옛 말'; a.title = '옛 축'; });
      S.reader = { guide: readerGuide(), result: old };
      Api.readerNames = () => names;
      render();
      await settle();
      const sent = readerForDraft();
      const relabeled = $('reader-type').textContent === '서둘러 고르는 사람' && $('reader-type-line').textContent === '훑어봐요 · 지금 쓸 것 · 실속 · 글 꼴: 겪어 본 듯이'
        && !$('reader-card').textContent.includes('옛 말') && S.reader.result.promreader.code === 'GHWV' && sent.type.code === 'QGVJ' && sent.type.name === '서둘러 고르는 사람';
      Api.readerNames = () => null;
      render();
      await settle();
      const face = readerFace('QGVJ');
      ok('저장된 옛 추천은 서버가 준 이름표로 글자와 이름을 다시 붙이고(초안 요청에도), 이름표가 없으면 받은 그대로 보여 주며 AI를 다시 부르지 않음. 그림은 16가지 글자일 때만',
        relabeled && $('reader-type').textContent === '옛 이름' && !q('#reader-card img') && asked === askedBefore
        && face.tagName === 'IMG' && face.getAttribute('src') === 'assets/promreader/QGVJ.png' && face.alt === '' && readerFace('GHWV') === null && readerFace('../QGVJ') === null);
      Api.readerNames = realNames;
      S.reader = keep;
      render();
      await settle();
      $('reader-more').open = true;
    }
    {
      // 글자표 (2026-12-06): 추천의 제목·미리보기 첫 두 줄·대표 사진을 내 글의 자리와 이어요 (가·나·다). 추천을 받으면 내 글에도 바로 붙어요
      const want = [...recPlaces(S.res.request, fake)];
      const inText = all('#manuscript button.n.rec').map(b => b.dataset.rec), inCard = all('#reader-click button.n.rec').map(b => b.dataset.rec);
      $('reader-more').open = false;
      showGroup('result', 'fix');                          // 다른 묶음을 보고 있어도 추천 묶음으로 바꿔서 보여 줘요 (2026-12-07)
      q('#manuscript button.n.rec[data-rec="first_lines"]').click();
      const toCard = $('reader-type-fold').open && document.activeElement === q('#reader-click [data-slot="first_lines"] button.n.rec')
        && groupsShown() === 'rec' && await until(() => clearOfBar(q('#reader-click [data-slot="first_lines"] button.n.rec')));
      q('#reader-click [data-slot="title"] button.n.rec').click();
      ok('추천의 글자표(가·나·다)가 내 글과 추천 칸 양쪽에 붙고, 누르면 서로의 자리로 초점이 감',
        want.includes('title') && want.includes('first_lines') && inText.join() === want.join() && inCard.join() === want.join()
        && $('ms-title').firstElementChild.textContent === '가' && $('ms-body').firstElementChild.textContent === '나'
        && toCard && document.activeElement === q('#manuscript button.n.rec[data-rec="title"]') && document.activeElement.classList.contains('flash'));
      $('reader-more').open = true;
    }
    // 추천 제목 셋 (2026-12-06 밤 카티 결정): 점검 결과에서는 추천 카드에서 하나 고르고 제목 칸에서 고쳐서 복사해요. 고르지 않으면 첫째예요
    {
      const keptClick = fake.click;
      fake.click = { ...keptClick, title: slot('[예시] 지어낸 백반, 두 번 가 본 점심'),
        titles: [{ text: '지어낸 백반, 두 번 가 본 점심', marks: [{ start: 8, end: 11 }] }, { text: '점심이 짧은 날의 지어낸 백반', marks: [] }, { text: '지어낸 백반에서 고른 반찬', marks: [] }] };
      render();
      await until(() => !!$('reader-title-text'));
      const box = $('reader-title-text'), radios = all('#reader-title-picks input[type="radio"]');
      const first = radios.length === 3 && radios[0].checked && box.value === '지어낸 백반, 두 번 가 본 점심'
        && q('#reader-title-picks mark.example').textContent === '두 번' && $('reader-title-fix').textContent === '두 번 실제와 다르면 고쳐 주세요.';
      radios[1].checked = true;
      radios[1].dispatchEvent(new Event('change'));
      const picked = box.value === '점심이 짧은 날의 지어낸 백반' && $('reader-title-fix').hidden;
      ok('추천 제목 셋: 추천 카드에 세 개가 보이고 첫째가 골라져 있음. 고칠 자리는 노랗게, 다른 제목을 고르면 제목 칸이 바뀜',
        first && picked && $('reader-title-copy').textContent === '제목 복사');
      fake.click = keptClick;
      render();
      await until(() => !!$('reader-more'));
      $('reader-more').open = true;
    }
    // 메모 반영해서 다시 보기 (2026-12-12 카티 결정): 고를 이유가 가이드를 옮긴 말뿐이면 한 줄 적는 칸, 첫 초안 뒤 메모나 내 글이 들어오면 단추.
    // 누를 때만 가고, 받은 것은 지난 추천에 보탠 것이에요 (2026-12-12 카티 결정). 새 항목에만 "새로"가 붙어요
    {
      const keep = S.reader, realText = S.res.request.draft_text, none = !$('reader-own');
      const thin = JSON.parse(JSON.stringify(fake));
      thin.reasons_thin = true;
      thin.reasons = [{ text: '2인 정식 세트', source: 'guide', quote: '2인 정식 1회' }];
      const again = (text, source) => { const x = JSON.parse(JSON.stringify(thin)); x.reasons = [{ text, source, quote: null }, ...S.reader.result.reasons]; x.reasons_thin = false; return x; };
      let sent = [], next = null;
      Api.reader = async (doc, request) => { sent.push(request); return next; };
      const show_ = async () => { render(); await settle(); };
      S.reader = { guide: readerGuide(), result: thin };
      await show_();
      const asked1 = $('reader-own').textContent.includes('이 가게 대표 메뉴나 특징 한 줄 (선택)') && $('reader-own-why').textContent === '적으면 추천이 더 정확해져요.' && !$('reader-own-text').required && !$('reader-type-fold').contains($('reader-own'))
        && $('reader-own-again').hidden && sent.length === 0;
      $('reader-own-go').click();
      await settle();
      const empty = sent.length === 0 && $('reader-own-said').textContent === '적은 말이 없어요.';
      next = again('들기름에 무친 묵은지', 'blogger');
      $('reader-own-text').value = ' 들기름에 무친 묵은지 ';
      $('reader-own-go').click();
      await until(() => !$('reader-own-ask'));
      const a = (sent[0] || {}).again || {};
      const told = sent.length === 1 && sent[0].version === '0.4' && !('stages' in a) && a.said === '들기름에 무친 묵은지' && !('memo' in a) && !('post' in a)
        && a.keep.reasons[0].text === '2인 정식 세트' && !('redo' in sent[0]) && all('#reader-why li').map(li => li.textContent).join('|') === '새로 들기름에 무친 묵은지|2인 정식 세트' && !all('#reader-who li').some(li => li.textContent.startsWith('새로')) && $('reader-more').open
        && $('reader-own-said').textContent === '적은 말에서 나온 것만 더했어요. 나머지는 그대로예요.';
      // 첫 초안 뒤: 우리가 만든 초안의 문장과 [예시] 문장은 내 글로 보내지 않아요
      S.res.request.draft_text = '초안에 있던 문장이에요.\n창가 자리가 넓었어요. [예시] 맛있었어요.';
      Draft.restore({ result: { title: '지어낸 제목', blocks: [{ kind: 'text', text: '초안에 있던 문장이에요.', parts: [{ text: '초안에 있던 문장이에요.', from: ['c1'] }] }], examples: 1,
        progress: { items: 1, kept: 1, examples: 1, chars_short: 0, photos: 0 }, fix: [], left: [] }, memo: '뚝배기가 끓으면서 나옴' });
      await show_();
      const ready = !!$('reader-own-memo') && !$('reader-own-again').hidden && $('reader-own-memo').textContent === '메모 반영해서 다시 보기';
      next = again('끓으면서 나오는 뚝배기', 'memo');
      S.reader = { ...S.reader, liked: { who: true, why: true, click: true }, card: 'card000000000001' };
      await show_();
      $('reader-own-memo').click();
      await until(() => sent.length === 2 && $('reader-own-again') && $('reader-own-again').hidden);
      const b = (sent[1] || {}).again || {};
      const added = all('#reader-why li').map(li => li.textContent).join('|') === '새로 끓으면서 나오는 뚝배기|들기름에 무친 묵은지|2인 정식 세트';
      // 더할 것이 없으면 그대로 두고 알려요. 실패해도 원래 추천 그대로예요
      const same0 = JSON.stringify(S.reader.result), run = aiReader(true).own.run;
      next = JSON.parse(same0);
      await run(null);
      const nothing = JSON.stringify(S.reader.result) === same0 && $('reader-own-said').textContent === '새로 더할 것을 찾지 못해서 그대로 뒀어요.' && !all('#reader-why li').some(li => li.textContent.startsWith('새로'));
      // 추천 제목도 새로 받아요 (2026-12-12 카티 결정): 고르거나 고친 제목은 첫 자리에 그대로, 고르지 않았으면 새 첫째가 초안 제목이에요
      const named = (n, list) => { const x = again(`새 이유 ${n}`, 'memo'); x.click = { ...x.click, title: { text: list[0], locked: false, source: 'guess', note: null }, titles: list.map(text => ({ text, marks: [] })) }; return x; };
      const texts = r => titlesOf(r).map(t => t.text).join('|'), base0 = S.reader, d0 = Draft.current(), { keep: keep0, keepMade: made0 } = VAULT;
      VAULT.keep = VAULT.keepMade = async () => S.campaign;      // 지어낸 제목을 보관함에 남기지 않아요
      const restored = more => Draft.restore({ result: { ...d0, title: '옛 하나', title_marks: [], title_picks: ['옛 하나', '옛 둘', '옛 셋?'].map(text => ({ text, marks: [] })), ...more }, memo: '뚝배기가 끓으면서 나옴' });
      const oldOnes = named(0, ['옛 하나', '옛 둘', '옛 셋?']);
      const tryTitles = async (more, pick) => {
        S.reader = { ...base0, ownNext: false, result: oldOnes };
        restored(more);
        if (pick) TITLE_NOW.set(oldOnes.click, pick);
        next = named(1, ['새 하나', '새 둘', '새 셋?']);
        await run(null);
        const out = [texts(S.reader.result), Draft.titleText(Draft.current()), Draft.current().title_picks.map(t => t.text).join('|'), $('reader-own-said').textContent, S.reader.result.click.title.text].join(' / ');
        TITLE_NOW.delete(oldOnes.click);
        return out;
      };
      const say1 = '적은 말에서 나온 것을 더했어요. 추천 제목도 새로 받았어요.', say2 = '적은 말에서 나온 것을 더했어요. 고른 제목은 두고 나머지 제목만 바꿨어요.';
      // 새 이유가 들어오면 언제 초안에 들어가는지 한 줄로 알려요 (2026-12-13 카티 결정). 초안을 다시 만들면 사라져요
      const nextLine = () => ($('reader-own-next') || {}).textContent || '';
      await tryTitles({});
      const shownNext = nextLine(), realEvent = Api.event;
      Api.event = () => {};
      draftTools().event('draft_copy');
      render();
      const afterCopy = nextLine();
      draftTools().event('draft_make');
      render();
      const afterMake = nextLine();
      Api.event = realEvent;
      S.reader = { ...base0, ownNext: false, result: oldOnes };
      next = JSON.parse(JSON.stringify(oldOnes));
      await run(null);
      const noneNew = nextLine();
      ok('다시 보기로 새 이유가 들어오면 "새 이유는 초안을 다시 만들 때 들어가요." 한 줄이 보이고, 초안을 다시 만들거나 새 이유가 없으면 보이지 않음',
        shownNext === '새 이유는 초안을 다시 만들 때 들어가요.' && afterCopy === shownNext && afterMake === '' && noneNew === '');
      const t1 = await tryTitles({}), t2 = await tryTitles({ title: '옛 둘' }), t3 = await tryTitles({ title: '내가 고친 3일 제목', title_marks: ['3일'] });
      const marked = JSON.stringify(S.reader.result.click.titles[0].marks) === '[{"start":6,"end":8}]' && S.reader.result.click.title.text === '[예시] 내가 고친 3일 제목';
      const t4 = await tryTitles({ title_mine: true }), t5 = await tryTitles({ title: '옛 셋?' }), t6 = await tryTitles({}, { text: '카드에서 고친 제목', marks: [] });
      const carried = (TITLE_NOW.get(S.reader.result.click) || {}).text === '카드에서 고친 제목' && $('reader-title-text').value === '카드에서 고친 제목';
      ok('다시 보면 추천 제목도 새로 받음: 고르거나 고친 제목은 첫 자리에 그대로 두고 나머지만, 고르지 않았으면 초안 제목도 새 첫째',
        t1 === `새 하나|새 둘|새 셋? / 새 하나 / 새 하나|새 둘|새 셋? / ${say1} / 새 하나` && t2 === `옛 둘|새 하나|새 셋? / 옛 둘 / 옛 둘|새 하나|새 셋? / ${say2} / 옛 둘`
        && t3.startsWith('내가 고친 3일 제목|새 하나|새 셋? / 내가 고친 3일 제목 / ') && marked && t4.startsWith('옛 하나|새 하나|새 셋? / 옛 하나 / ') && t5.startsWith('옛 셋?|새 하나|새 둘 / 옛 셋? / ')
        && t6.startsWith('카드에서 고친 제목|새 하나|새 셋? / 새 하나 / 새 하나|새 둘|새 셋? / ') && carried);
      S.reader = base0;
      Object.assign(VAULT, { keep: keep0, keepMade: made0 });
      Draft.restore({ result: d0, memo: '뚝배기가 끓으면서 나옴' });
      await show_();
      const okReader = Api.reader;
      Api.reader = async () => { throw new Error('1분 뒤에 다시 해 주세요.'); };
      const failed = await run(null).then(() => false, () => JSON.stringify(S.reader.result) === same0);
      Api.reader = okReader;
      ok('다시 보기는 보태기: 새 이유만 "새로"가 붙어 맨 앞에 오고 나머지는 그대로, 더할 것이 없거나 실패하면 원래 추천 그대로',
        added && nothing && failed);
      const memoed = !('stages' in b) && b.memo === '뚝배기가 끓으면서 나옴' && b.post === '창가 자리가 넓었어요.' && b.card === 'card000000000001' && !('said' in b)
        && S.reader.result.reasons[0].source === 'memo' && JSON.stringify(S.reader.liked) === '{"who":false,"why":false,"click":true}' && !JSON.stringify(savedNow()).includes('창가 자리가 넓었어요');     // 내 글은 기기에도 저장하지 않아요
      // 초안 화면에서 메모를 고치고 칸을 떠나면 단추가 다시 나와요 (화면을 다시 그리지 않아요)
      S.reader = { ...S.reader, liked: {}, ownUsed: JSON.stringify(['뚝배기가 끓으면서 나옴', '']) };
      show('draft');
      await settle();
      const camp = S.campaign;
      S.campaign = null;                                 // 메모 칸을 떠나면 캠페인에 저장해요. 여기서는 지어낸 초안을 보관함에 남기지 않아요
      const area = $('draft-memo-text'), wasHidden = !!$('reader-own-again') && $('reader-own-again').hidden;
      area.value = '뚝배기가 끓으면서 나옴\n창가 자리가 넓음';
      area.dispatchEvent(new Event('input', { bubbles: true }));
      area.dispatchEvent(new Event('change', { bubbles: true }));
      const typedMemo = wasHidden && !$('reader-own-again').hidden && $('draft-memo-text') === area;
      S.campaign = camp;
      show('result');
      await settle();
      ok('고를 이유가 가이드를 옮긴 말뿐이면 한 줄 적는 칸이 카드 위에 나오고, 빈칸이면 보내지 않으며, 적으면 그 이유를 맨 앞에 보탬',
        none && asked1 && empty && told);
      ok('초안 뒤에 메모나 내 글이 들어오면 "메모 반영해서 다시 보기"가 나오고, 초안에 있던 문장과 [예시]는 보내지 않으며, 좋아요를 눌렀어도 보태고, 반영한 뒤에는 사라짐',
        ready && memoed && typedMemo);
      S.res.request.draft_text = realText;
      Draft.forget();
      Api.reader = async (doc, request) => { readerAsks += 1; asked = request; return fake; };
      S.reader = keep;
      await show_();
      $('reader-more').open = true;
    }
    // 글 방향 추천에 보내는 키워드 (2026-12-06 밤: 키워드 칸은 단추와 같이 없앴어요): 가이드에 키워드가 있으면 보내지 않아요.
    // 없으면 블로거가 확인 창에서 확인한 제품 이름만 키워드로 가요 (코드가 가이드에서 찾은 어림 이름은 키워드로 보내지 않아요). 적은 키워드가 있으면 그것이 가요
    {
      const keep = S.reader, conds = S.doc.conditions;
      const words = c => ['title_keyword', 'keyword_count'].includes(c.type);
      const askNow = async () => { asked = null; S.reader = null; S.readerRun = null; await autoReader(); await settle(); };
      // 금지 가이드 (2026-12-06 밤 카티 결정): 점검만 할 때는 경고 창 없이 받지 않고 한 줄로만 알려요. 경고 창은 초안을 만들 때만 떠요
      {
        const banKept = S.doc.ai_ban;
        S.doc.ai_ban = { banned: true, quotes: [{ text: '- 생성형 AI 이용 불가', start: 0, end: 14 }] };
        await askNow();
        ok('AI 금지 캠페인에서 점검만 하면 경고 창 없이 글 방향 추천을 받지 않고 결과 화면에 한 줄로 알림',
          !Draft.banAck() && asked === null && !$('ban-warn') && !!$('reader-hint')
          && $('reader-hint').textContent === 'AI 사용을 막는 가이드라서 글 방향 추천은 받지 않았어요.');
        if (banKept) S.doc.ai_ban = banKept; else delete S.doc.ai_ban;
      }
      setProduct('지어낸 백반집', false);
      await askNow();
      const guideWords = conds.some(words) && !!asked && !('keywords' in asked);                                    // 이 예시 가이드는 키워드가 있어요
      S.doc.conditions = conds.filter(c => !words(c));                                                              // 키워드 항목을 잠깐 빼요
      await askNow();
      const unsure = !Draft.named() && !!asked && asked.product_name === '지어낸 백반집' && !('keywords' in asked);
      let passed = false;
      const sure = confirmAi().then(v => { passed = v; });                                                          // 확인 창: 제품 이름 → 가이드 확인
      for (let i = 0; i < 3 && !passed; i++) {
        await until(() => passed || !!$('product-ok') || !!$('ban-ok-go'));
        if ($('product-ok')) $('product-ok').click();
        else if ($('ban-ok-go')) { if (!$('draft-ban-ok').checked) $('draft-ban-ok').click(); $('ban-ok-go').click(); }
        await settle();
      }
      await sure;
      await askNow();
      const sentName = passed && Draft.named() && !!asked && JSON.stringify(asked.keywords) === '["지어낸 백반집"]';
      S.extra.mine = '적은 키워드';
      await askNow();
      const typedWords = !!asked && JSON.stringify(asked.keywords) === '["적은 키워드"]';
      S.extra.mine = '';
      render();
      await settle();
      ok('글 방향 추천의 키워드: 가이드에 키워드가 있으면 보내지 않고, 없으면 확인한 제품 이름만 키워드로 감 (어림 이름은 안 감), 적은 키워드가 있으면 그것. 키워드 칸은 없음',
        guideWords && unsure && sentName && typedWords && !$('reader-keywords') && !$('reader-ask'));
      // 키워드 보기 칸 (2026-12-05): 가이드에 키워드가 없으면 제품 이름을 채워 두지만, 다시 세기를 누르기 전에는 점검 요청에 넣지 않아요 (결과가 그대로)
      const kwFilled = $('my-keywords').value === '지어낸 백반집' && $('my-keywords-from').textContent === '제품 이름을 채워 뒀어요. 다시 세기를 누르면 세어요.'
        && !('my_keywords' in finalRequest()) && S.extra.mine === '';
      S.extra.mineSet = true;                            // 다시 세기를 누른 뒤 비웠으면 다시 채우지 않아요
      render();
      await settle();
      const kwCleared = $('my-keywords').value === '' && !$('my-keywords-from');
      S.extra.mineSet = false;
      ok('키워드 보기 칸: 가이드에 키워드가 없으면 제품 이름을 채워 두고 한 줄 알림, 다시 세기 전에는 점검 요청에 넣지 않음, 세고 비우면 다시 채우지 않음',
        kwFilled && kwCleared);
      // 읽을 사람이 모자라면 나온 만큼 보여 주고 한 줄로 알려요 (2026-12-12 카티 결정). 고르는 칸은 없어요
      const fewEl = document.createElement('div');
      fewEl.append(...tidy(readerResult({ ...fake, readers: fake.readers.slice(0, 2) }, copyText, null, true)));
      ok('읽을 사람: 주 독자와 곁 독자 이름이 붙고, 셋보다 적으면 "더 찾지 못했어요" 한 줄, 고르는 칸 없음',
        [...fewEl.querySelectorAll('#reader-who li')].map(li => li.textContent).join('|') === '주 독자: 점심시간이 짧은 근처 직장인|곁 독자: 시장 구경 온 손님|더 찾지 못했어요'
        && !fewEl.querySelector('#reader-who input, #reader-who button') && !q('#reader-who-few'));
      // 검색어 줄 (2026-12-08 카티 결정): 검색어 칸과 키워드 안내를 한 줄로 합쳐요. 제품 이름이 있든 없든 같아요
      const noWordsEl = document.createElement('div');
      noWordsEl.append(...tidy(readerResult(fake, copyText, null, true)));
      ok('글 방향 추천의 검색어가 비면: 검색어 칸 없이 "키워드를 적으면 검색어도 추천해 드려요" 한 줄',
        noWordsEl.querySelector('#reader-words-hint').textContent === '키워드를 적으면 검색어도 추천해 드려요' && !noWordsEl.querySelector('#reader-words'));
      S.doc.conditions = conds;
      S.reader = keep;
      render();
      await settle();
    }
    const forDraft = readerForDraft();
    render();
    await settle();
    await until(() => !!S.campaign && !!VAULT.get(S.campaign) && !!VAULT.get(S.campaign).reader);
    const saved = VAULT.get(S.campaign);
    ok('받은 추천은 보관함 캠페인과 같이 이 기기에 두고(다시 그려도 그대로), 초안·제목 요청에는 읽을 사람 한 명·고를 이유·글 차례·AI가 쓴 미리보기 줄(잠긴 제목과 협찬 줄은 빼고)과 PromReader·글 꼴만 실음 (#162)',
      !!$('reader-hypo') && JSON.stringify(forDraft) === JSON.stringify({ who: '근처 직장인', situation: '점심시간이 짧은', reasons: ['매일 새로 무친 반찬'], order: ['협찬 표시', '반찬 소개'],
        first_lines: ['점심이 짧은 날 찾았어요.'], type: { code: 'QGVJ', name: '지어낸 유형 이름' },
        layout: [{ part: '협찬 문구', chars: 0, photos: 0 }, { part: '총평', chars: 50, photos: 0 }, { part: '대표 사진', chars: 0, photos: 1 }],
        shots: [{ scene: '가이드가 정한 대표 사진', count: 1 }] })
      && saved.reader.readers[0].who === '근처 직장인' && saved.guide === S.readGuide);
    // 보관함에서 다시 열면 AI를 다시 부르지 않고 저장한 카드를 보여 줘요. 가이드가 다른 캠페인에는 그 카드가 따라가지 않아요
    const calls = { n: 0 };
    Api.reader = async () => { calls.n++; return fake; };
    S.reader = null;
    openSaved(saved);
    await settle();
    S.res ? render() : await check();
    await settle();
    const reopened = !!$('reader-hypo') && !$('reader-ask') && calls.n === 0;
    const other = { ...saved, id: 'cother1', guide: saved.guide + '\n다른 줄', reader: undefined };
    openSaved(other);
    await check();
    await settle();
    const fresh = !$('reader-hypo') && !$('reader-card') && readerForDraft() === null;
    // 옛 판 추천을 둔 캠페인 (2026-12-11 카티 결정. 전에는 옛 추천도 다시 부르지 않고 그렸어요): 지금 서버와 판이 다르면 쓰지 않고 다시 받아요.
    // 같은 가이드로 새 캠페인을 넣는 길(VAULT.keep이 같은 가이드의 캠페인을 찾아 고쳐요)에서도 그래요. 옛 추천의 제목 잠금이 남았던 일이에요
    const lockedOld = { ...JSON.parse(JSON.stringify(fake)), version: '0.3' };          // fake.click.title은 잠긴 제목이에요
    const unlocked = JSON.parse(JSON.stringify(fake));
    unlocked.click.title = slot('지어낸 새 추천 제목');
    Api.reader = async () => { calls.n++; return JSON.parse(JSON.stringify(unlocked)); };
    await VAULT.keep(saved.id, { reader: lockedOld });
    const sameId = await VAULT.keep(null, { guide: saved.guide, doc: JSON.parse(JSON.stringify(saved.doc)), form: saved.form, full: true });
    const asked0 = calls.n, onBefore = Api.readerOn;
    Api.readerOn = () => true;
    S.reader = null;
    openSaved(VAULT.get(sameId));
    await autoReader();                                                   // 점검·초안이 추천을 청하는 길과 같아요
    await settle();
    const oldShown = sameId === saved.id && calls.n === asked0 + 1 && !!S.reader && S.reader.result.version === READER_VERSION
      && !S.reader.result.click.title.locked && !(($('reader-card') || {}).textContent || '').includes('가이드가 제목을 정했어요');
    await VAULT.keep(saved.id, { reader: saved.reader });
    Api.reader = async () => { calls.n++; return fake; };
    Api.readerOn = onBefore;
    Api.readerOn = realOn;
    openSaved(saved);
    await check();
    await settle();
    const hiddenOff = !$('reader-card') && readerForDraft() !== null;        // 꺼지면 카드를 그리지 않아요 (둔 것은 지우지 않아요)
    {
      // 초안 결과 (2026-12-05 카티 결정): 받아 둔 추천은 초안 요청에 실려 가니까, 오른쪽 맨 위에 점검 결과와 같은 카드로 보여요 (PromReader와 다섯 갈래 모두)
      const realDraft = Api.draft, before = calls.n;
      let sentDraft = null;
      Api.draft = async (doc, request) => { sentDraft = request; throw new Error('지어낸 실패'); };
      $('draft-go-result').click();
      for (let i = 0; i < 4 && S.view !== 'draft'; i++) {
        await until(() => S.view === 'draft' || !!$('product-ok') || !!$('ban-ok-go') || !!$('ban-warn-ok') || !!$('ai-notice-ok'));
        if ($('product-ok')) $('product-ok').click();
        else if ($('ban-warn-ok')) $('ban-warn-ok').click();
        else if ($('ban-ok-go')) { if (!$('draft-ban-ok').checked) $('draft-ban-ok').click(); $('ban-ok-go').click(); }
        else if ($('ai-notice-ok')) $('ai-notice-ok').click();
        await settle();
      }
      await until(() => !!$('draft-fail'));
      const parts = ['reader-type', 'reader-hypo', 'reader-who', 'reader-why', 'reader-words-hint', 'reader-click', 'reader-order'];
      ok('점검 결과에서 만든 초안: 결과 오른쪽 맨 위에 받아 둔 글 방향 추천이 점검 결과와 같은 카드(PromReader·읽을 사람·고를 이유·들어오는 길·첫 화면·글 차례)로 보이고 AI를 다시 부르지 않음',
        S.view === 'draft' && $('side').firstElementChild === $('reader-card') && parts.every(id => $('side').contains($(id)))
        && all('#reader-click [data-slot]').length === 3 && !$('reader-ask') && calls.n === before && !!sentDraft && !!sentDraft.reader && !$('reader-more').open);
      // 2026-12-06 카티 결정: 초안 결과에서는 띠 아래에 가설과 키워드 안내 한 줄만 펼쳐 두고 나머지는 접어요 (점검 결과에서는 가설도 띠 안)
      ok('초안 결과의 글 방향 추천: 띠는 접힌 채, 가설과 키워드 안내 한 줄만 띠 아래에 보이고 나머지는 띠 안에 접혀 있음',
        !$('reader-type-fold').open && $('reader-type-fold').nextElementSibling === $('reader-hypo') && $('reader-hypo').nextElementSibling === $('reader-words-hint')
        && $('reader-words-hint').nextElementSibling === $('reader-note') && $('reader-note').nextElementSibling === null && $('reader-note').className === 'hint'
        && $('reader-note').textContent === '참고용 추천이에요. 가이드가 먼저예요.' && $('reader-hypo').textContent === fake.hypothesis.sentence
        && $('reader-type-fold').contains($('reader-more')) && $('reader-type-fold').contains($('reader-axes')) && $('reader-type-fold').contains($('reader-click')));
      // 2026-12-10: 초안 결과의 카드는 줄여요. 찍을 사진·블록 목록·글 차례 한 줄은 빼고, 글 꼴은 꼬리표 없는 한 줄. 첫 화면·직접 확인할 것·자세히는 그대로
      ok('초안 결과의 글 방향 추천은 줄인 카드: 찍을 사진·블록 목록·글 차례 한 줄 없음, 글 꼴은 "전체 N자쯤 · 사진 M장" 한 줄',
        ['reader-shots', 'reader-shot-notes', 'reader-layout', 'reader-order-line'].every(id => !$(id))
        && !$('reader-card').textContent.includes('블록마다 글자 수는 우리 기준이에요.') && !!$('reader-size') && $('reader-size').textContent === '전체 650자쯤 · 사진 5장'
        && !!$('reader-click') && all('#reader-check li').length === 2 && !!$('reader-more') && $('reader-more').contains($('reader-order'))
        && !q('#reader-card .tag.from') && !q('#reader-card .reader-fit') && !q('#reader-card [data-step]'));
      Api.draft = realDraft;
      await toInput();
    }
    ok('보관함에서 다시 연 캠페인은 저장한 카드를 다시 부르지 않고 보여 주고, 가이드가 다른 캠페인에는 그 카드가 따라가지 않으며, 꺼지면 카드가 없음 (#162)',
      reopened && fresh && hiddenOff);
    ok('같은 가이드로 새 캠페인을 넣어도 보관함의 옛 판 추천(제목 잠금)은 쓰지 않고 다시 받아서 제목이 잠기지 않음 (2026-12-11)', oldShown);
    {
      // 단계별 확인 시험 (2026-12-05): 열쇠가 없거나 참여하지 않기로 했으면 카드가 바이트까지 같고 시험 요청도 없어요.
      // 참가 열쇠면 동의를 한 번 묻고, 동의한 뒤에만 카드 묶음마다 좋아요·다시 만들기가 생겨요 (들어오는 길은 좋아요만)
      Api.readerOn = () => true;
      const stepCalls = [], realStep = Api.step;
      let redoAsked = null;
      Api.step = async p => { stepCalls.push(p); return { saved: true }; };
      Api.reader = async (doc, request) => {
        redoAsked = request;
        const next = JSON.parse(JSON.stringify(fake));
        next.click.cover_photo = slot('새로 받은 대표 사진 장면');
        return next;
      };
      Object.assign(S, { role: null, testerOk: null });
      openSaved(saved);
      await check();
      await settle();
      const plain = new XMLSerializer().serializeToString($('reader-card'));
      Object.assign(S, { role: 'tester', testerOk: false });
      render();
      await settle();
      const declined = new XMLSerializer().serializeToString($('reader-card'));
      const quiet = plain === declined && !q('#reader-card [data-step]') && !$('step-consent') && stepCalls.length === 0 && redoAsked === null;
      S.testerOk = null;
      render();
      await settle();
      const asking = !!$('step-consent') && !q('#reader-card [data-step]')
        && $('reader-card').firstElementChild === $('step-consent') && $('reader-type-fold').open      // 동의 묻기는 카드 맨 위, 띠는 펼친 채 (2026-12-10)
        && !!plain && !plain.includes('open=""');                                 // 열쇠가 없을 때는 전처럼 접혀 있어요
      $('step-join').click();
      await until(() => !!q('#reader-card [data-step]'));
      const joined = stepCalls.length === 1 && JSON.stringify(stepCalls[0]) === '{"action":"join"}' && !$('step-consent')
        && all('#reader-card [data-step]').length === 5 && !q('[data-step="path"]') && S.testerOk === true
        && $('reader-type-fold').open && $('reader-more').open;                 // 참여를 누른 뒤 다시 그린 카드도 띠와 자세히가 펼쳐져 있어요 (2026-12-10)
      const tap = sel => { const b = q(sel); if (b) b.click(); };          // 단추가 없으면 멈추지 않고 아래 확인이 실패해요
      // 단계마다 네모 칸, 머리에 엔진 번호·이름, 단추는 칸 맨 아래예요. 검색어는 칸도 단추도 없어요 (2026-12-11 카티 결정)
      const boxes = all('#reader-card section.step-box');
      const boxed = boxes.map(b => `${b.dataset.box}:${b.firstElementChild.textContent}`).join('|')
          === 'click:엔진 1 · 첫 화면|type:엔진 2 · 독자 유형|who:엔진 3 · 읽을 사람|why:엔진 4 · 고를 이유|order:엔진 5 · 끝까지 읽히는 글 차례'
        && boxes.every(b => b.lastElementChild.matches('.step-bar') && b.lastElementChild.dataset.step === b.dataset.box)
        && all('#reader-card .step-bar').every(bar => bar.parentElement.matches('section.step-box')) && !q('[data-like="path"]')
        && !q('#reader-card section.step-box #reader-words') && !plain.includes('step-box');
      tap('[data-like="who"]');
      await settle();
      const liked = boxed && (stepCalls[1] || {}).action === 'like' && stepCalls[1].stage === 'who' && /^[0-9a-f]{16}$/.test(stepCalls[1].card || '');      // 카드 값도 같이 가요 (2026-12-11)
      // 다시 만들기는 그 추천을 받을 때 보낸 키워드로 해요. 다시 연 캠페인에서 가이드에 키워드가 없어도 제품 이름으로 돌아가지 않아요
      const condsKept = S.doc.conditions;
      S.doc.conditions = condsKept.filter(c => !['title_keyword', 'keyword_count'].includes(c.type));
      S.reader = { ...S.reader, result: { ...S.reader.result, search: { words: [{ word: '지어낸 골목 백반', source: 'blogger' }, { word: '지어낸 가이드 낱말', source: 'guide' }], note: null } } };
      const productKept = S.product;
      setProduct('지어낸 백반집', false);
      tap('[data-redo="click"]');
      // 까닭은 단계마다 3~4개이고 마지막은 "딱 맞는 까닭이 없어요"예요 (2026-12-11 감자님: 많아서 산만했어요)
      const reasonsOf = stage => all(`[data-step="${stage}"] [data-reason]`).map(b => `${b.dataset.reason}:${b.textContent}`).join('|');
      const fewReasons = reasonsOf('click') === 'title:제목이 아쉬워요|preview:미리보기가 아쉬워요|guide:가이드와 달라요|other:딱 맞는 까닭이 없어요'
        && ['why', 'order', 'type'].every(s => { const n = all(`[data-step="${s}"] [data-reason]`).length; return n >= 3 && n <= 4; })      // 읽을 사람은 좋아요를 눌러 단추가 없어요
        && ['why', 'order', 'type'].every(s => reasonsOf(s).endsWith('|other:딱 맞는 까닭이 없어요')) && !reasonsOf('click').includes('plain');
      tap('[data-step="click"] [data-reason="title"]');
      await until(() => $('reader-card').textContent.includes('새로 받은 대표 사진 장면'));
      S.doc.conditions = condsKept;
      S.product = productKept;
      const redoWords = !!redoAsked && JSON.stringify(redoAsked.keywords) === '["지어낸 골목 백반"]';
      const r = redoAsked && redoAsked.redo;
      const redone = !!r && redoAsked.version === '0.3' && r.stage === 'click' && r.reason === 'title' && fewReasons && !('participant' in r)
        && /^[0-9a-f]{16}$/.test(r.card) && r.keep.version === READER_VERSION && !('text' in r) && S.reader.redos.click === 1
        && !!q('[data-redo="click"]') && q('[data-redo="click"]').textContent === '다시 만들기 (남은 4번)' && $('reader-more').open
        && JSON.stringify(stepCalls.map(x => x.action)) === '["join","like"]' && redoWords;
      // 다시 만든 뒤 지난번과 달라진 것에만 "새로"가 붙고, 화면을 다시 그려도 남아요 (2026-12-11 감자님)
      const freshOnce = all('#reader-card .tag.new').length === 1 && !!q('#reader-click [data-slot="cover_photo"] .tag.new')
        && q('#reader-card .tag.new').textContent === '새로';
      render();
      await settle();
      ok('단계별 확인: 다시 만든 뒤 지난번과 달라진 항목(여기서는 대표 사진)에만 "새로"가 붙고, 다시 그려도 남음',
        freshOnce && all('#reader-card .tag.new').length === 1 && !!q('#reader-click [data-slot="cover_photo"] .tag.new'));
      S.reader.redos = { ...S.reader.redos, click: 5 };
      render();
      await settle();
      const capped = !!q('[data-redo="click"]') && q('[data-redo="click"]').disabled && !q('[data-redo="why"]').disabled;          // 읽을 사람은 위에서 좋아요를 눌러 다시 만들기가 없어요 (2026-12-11)
      Object.assign(S, { role: 'admin', testerOk: null });                // 관리자 열쇠: 동의를 묻지 않고, 횟수 없이 다시 만들기
      render();
      await settle();
      const admin = !$('step-consent') && !!q('[data-redo="click"]') && q('[data-redo="click"]').textContent === '다시 만들기' && !q('[data-redo="click"]').disabled
        && $('reader-type-fold').open && $('reader-more').open;                 // 시험 중이면 띠와 자세히가 처음부터 펼쳐져 있어요 (2026-12-10)
      // 초안 결과 화면에서도 단계 여섯 곳에 단추가 생겨요 (2026-12-10: 서버가 0.3을 내서 단추가 안 보였어요)
      let draftSteps = false;
      Object.assign(S, { role: 'tester', testerOk: true });              // 초안 결과 화면은 동의한 참가 열쇠로 봐요 (블로거가 겪은 길)
      {
        const realDraft = Api.draft;
        Api.draft = async () => { throw new Error('지어낸 실패'); };
        $('draft-go-result').click();
        for (let i = 0; i < 4 && S.view !== 'draft'; i++) {
          await until(() => S.view === 'draft' || !!$('product-ok') || !!$('ban-ok-go') || !!$('ban-warn-ok') || !!$('ai-notice-ok'));
          if ($('product-ok')) $('product-ok').click();
          else if ($('ban-warn-ok')) $('ban-warn-ok').click();
          else if ($('ban-ok-go')) { if (!$('draft-ban-ok').checked) $('draft-ban-ok').click(); $('ban-ok-go').click(); }
          else if ($('ai-notice-ok')) $('ai-notice-ok').click();
          await settle();
        }
        await until(() => !!$('draft-fail'));
        const stages = all('#reader-card [data-step]').map(b => b.dataset.step);
        draftSteps = S.view === 'draft' && stages.join() === 'click,type,who,why,order' && all('#reader-card [data-like]').length === 4
          && all('#reader-card [data-redo]').length === 4 && all('#reader-card section.step-box').length === 5 && q('[data-step="who"]').textContent === '좋아요를 눌렀어요'
          && !!$('reader-type-fold') && $('reader-type-fold').open && !!$('reader-more') && $('reader-more').open;
        Api.draft = realDraft;
        await toInput();
      }
      // 2026-12-11 감자님: 초안 결과에서 "첫 화면"만 다시 만들었는데 왼쪽 초안의 제목이 바뀌고 번호표가 ①부터 다시 붙었어요.
      // 다시 만들기는 오른쪽 카드의 그 단계만 바꿔요. 고른 제목과 초안, 바꿀 곳 번호표는 그대로예요
      let draftKept = false;
      {
        const realDraft = Api.draft, realReader = Api.reader, keptReader = S.reader;
        const titled = JSON.parse(JSON.stringify(fake));
        titled.click.title = slot('[예시] 지어낸 백반, 두 번 가 본 점심');
        titled.click.titles = [{ text: '지어낸 백반, 두 번 가 본 점심', marks: [{ start: 8, end: 11 }] },
          { text: '세 번 가 본 지어낸 백반 점심', marks: [{ start: 0, end: 3 }] }, { text: '지어낸 백반은 왜 점심에 붐빌까?', marks: [] }];
        openSaved({ ...saved, id: 'ctitle1', reader: titled });
        await check();
        await settle();
        const a = '[예시] 반찬이 맛있었어요.', b = '[예시] 다시 가고 싶어요.';
        let release = null;
        const gate = new Promise(r => { release = r; });
        Api.draft = async () => { await gate; return { version: '0.6', model: 'claude-sonnet-5-5', title: titled.click.titles[0].text, examples: 2,
          blocks: [{ kind: 'text', text: a, parts: [{ text: a, from: ['example'], example: true }] },
            { kind: 'text', text: b, parts: [{ text: b, from: ['example'], example: true }] }],
          progress: { items: 1, kept: 1, examples: 2, chars_short: 0, photos: 0 }, left: [] }; };
        let round = 0;
        Api.reader = async () => {
          round += 1;
          const next = JSON.parse(JSON.stringify(titled));
          next.click.title = slot(`새로 받은 제목 ${round}-1`);
          next.click.titles = [1, 2, 3].map(i => ({ text: `새로 받은 제목 ${round}-${i}`, marks: [] }));
          return next;
        };
        $('draft-go-result').click();
        for (let i = 0; i < 4 && S.view !== 'draft'; i++) {
          await until(() => S.view === 'draft' || !!$('product-ok') || !!$('ban-ok-go') || !!$('ban-warn-ok') || !!$('ai-notice-ok'));
          if ($('product-ok')) $('product-ok').click();
          else if ($('ban-warn-ok')) $('ban-warn-ok').click();
          else if ($('ban-ok-go')) { if (!$('draft-ban-ok').checked) $('draft-ban-ok').click(); $('ban-ok-go').click(); }
          else if ($('ai-notice-ok')) $('ai-notice-ok').click();
          await settle();
        }
        // 초안을 쓰는 동안 첫 화면을 다시 만들어요 (초안 결과 화면에는 그동안에도 카드가 있어요)
        await until(() => !!q('[data-redo="click"]'));
        tap('[data-redo="click"]');
        tap('[data-step="click"] [data-reason="other"]');
        await until(() => $('reader-card').textContent.includes('새로 받은 제목 1-1'));
        release();
        await until(() => !!$('draft-title-pick-1'));
        const look = () => JSON.stringify([$('draft-title-text') && $('draft-title-text').value, all('#draft-out button.n.ex').map(x => x.textContent),
          !!q('#draft-title .title-head button.n.ex'), all('#draft-title-picks input').map(x => x.checked), all('#draft-title-picks label').map(x => x.textContent)]);
        const oldTitles = titled.click.titles.map(t => t.text);
        const whileMaking = look() === JSON.stringify([oldTitles[0], ['1', '2', '3'], true, [true, false, false], oldTitles]);
        // 초안을 받은 뒤 둘째 제목을 고르고 다시 만들어요. 다시 그려도 고른 제목과 추천 셋, 번호표가 그대로예요
        const pick = $('draft-title-pick-1');
        if (pick) { pick.checked = true; pick.dispatchEvent(new Event('change')); }
        await settle();
        const before = look();
        tap('[data-redo="click"]');
        tap('[data-step="click"] [data-reason="other"]');
        await until(() => $('reader-card').textContent.includes('새로 받은 제목 2-1'));
        render();
        await settle();
        ok('단계별 확인: 첫 화면을 다시 만들면 지난번과 다른 추천 제목마다 "새로"가 붙음 (2026-12-11)',
          all('#reader-click [data-slot="title"] .tag.new').length === 3 && all('#reader-card .tag.new').length === 3);
        // 카드의 새 제목은 초안 제목 칸에 없어서 복사 단추와 한 줄 안내가 붙어요
        const card = $('reader-card').textContent.includes('새로 받은 제목 2-1') && all('#reader-click [data-slot="title"] [data-copy="title"]').length === 3
          && q('#reader-click [data-slot="title"] .hint').textContent === '새로 받은 제목이에요. 초안 제목은 그대로예요.';
        // 초안 결과에서는 미리보기 줄이 초안을 따라가서 "미리보기가 아쉬워요"가 없어요 (다시 만들어도 보이는 것이 같아요)
        const noPreview = !q('[data-step="click"] [data-reason="preview"]') && !!q('[data-step="click"] [data-reason="title"]');
        ok('단계별 확인: 초안 결과의 첫 화면 까닭에는 "미리보기가 아쉬워요"가 없음 (미리보기 줄이 초안을 따라가요)', noPreview);
        draftKept = whileMaking && card && before === JSON.stringify([oldTitles[1], ['1', '2', '3'], true, [false, true, false], oldTitles]) && look() === before;
        Api.draft = realDraft;
        Api.reader = realReader;
        S.reader = keptReader;
        await toInput();
      }
      ok('단계별 확인: 열쇠가 없거나 참여 안 하면 카드가 같고 요청이 없으며, 참가 열쇠는 동의한 뒤에만 좋아요·다시 만들기(단계마다 5번), 관리자 열쇠는 묻지 않고 횟수 없음',
        quiet && asking && joined && liked && redone && capped && admin);
      ok('단계별 확인: 초안 결과 화면에서도 단계 다섯 곳(첫 화면·유형·읽을 사람·고를 이유·글 차례)이 네모 칸이고 단추가 보이며 띠와 자세히가 펼쳐져 있음', draftSteps);
      ok('단계별 확인: 초안 결과에서 첫 화면을 다시 만들어도 오른쪽 카드만 바뀌고, 고른 제목·제목 칸의 추천 셋·바꿀 곳 번호표는 그대로', draftKept);
      // 다시 만들기를 누르면 그 칸만 바뀌어요 (2026-12-11 카티 결정). 단계마다 새 캠페인을 열고 그 단계의 칸만 다르게 돌려줘요
      const changes = {
        click: ['새로 받은 대표 사진 장면', (x, s) => { x.click.cover_photo = slot(s); }], type: ['새로 받은 유형 까닭', (x, s) => { x.promreader.axes[0].say = s; }],
        who: ['새로 받은 읽을 사람', (x, s) => { x.readers[0].who = s; }], why: ['새로 받은 고를 이유', (x, s) => { x.reasons[0].text = s; }],
        order: ['새로 받은 차례', (x, s) => { x.read_to_end.order[0].part = s; }] };
      const onlyBox = [];
      Object.assign(S, { role: 'tester', testerOk: true });
      for (const [stage, [said, change]] of Object.entries(changes)) {
        Api.reader = async () => { const next = JSON.parse(JSON.stringify(fake)); change(next, said); return next; };
        openSaved({ ...saved, id: `cbox-${stage}`, reader: JSON.parse(JSON.stringify(fake)) });
        await check();
        await settle();
        const look = () => {
          const card = $('reader-card').cloneNode(true);
          const inBox = Object.fromEntries([...card.querySelectorAll('section.step-box')].map(b => [b.dataset.box, b.textContent]));
          card.querySelectorAll('section.step-box').forEach(b => b.remove());
          if (stage === 'order') card.querySelector('#reader-order-line').remove();        // 띠 위의 "글 차례" 한 줄은 엔진 5의 요약이라 같이 바뀌어요
          return { inBox, rest: card.textContent };
        };
        const was = look();
        tap(`[data-redo="${stage}"]`);
        tap(`[data-step="${stage}"] [data-reason="other"]`);
        await until(() => !!q(`[data-box="${stage}"]`) && q(`[data-box="${stage}"]`).textContent.includes(said));
        const now = look();
        const moved = Object.keys(was.inBox).filter(k => was.inBox[k] !== now.inBox[k]);
        onlyBox.push(`${stage}:${moved.join('+')}:${was.rest === now.rest}`);
      }
      ok('단계별 확인: 다시 만들기를 누르면 그 단계의 네모 칸만 바뀌고 다른 칸과 칸 밖은 그대로 (2026-12-11)',
        onlyBox.join('|') === 'click:click:true|type:type:true|who:who:true|why:why:true|order:order:true');
      // 아래 두 시험은 짧게 기다려요: 고치기 전 코드에서 기다림이 길면 시험 시간(가상 6초)을 넘겨 결과가 안 나와요
      const soon = async test => { for (let i = 0; i < 40 && !test(); i++) await new Promise(r => setTimeout(r, 25)); return test(); };
      // 좋아요를 누른 단계는 다시 만들 수 없어요 (2026-12-11 카티 결정). 단추 자리에 "좋아요를 눌렀어요"가 보이고 다시 그려도 그대로예요.
      // 좋아요에는 카드 값이 같이 가요 (서버가 같은 카드의 그 단계 다시 만들기를 막아요). 다시 만든 단계의 새 결과에는 좋아요를 누를 수 있어요
      {
        Api.reader = async () => { const next = JSON.parse(JSON.stringify(fake)); next.reasons[0].text = '좋아요 시험의 새 고를 이유'; return next; };
        Object.assign(S, { role: 'tester', testerOk: true });
        openSaved({ ...saved, id: 'clike1', reader: JSON.parse(JSON.stringify(fake)) });
        await check();
        await settle();
        const before = stepCalls.length;
        tap('[data-like="who"]');
        await soon(() => !!q('[data-step="who"]') && ((q('[data-step="who"]') || {}).textContent || '').includes('좋아요를 눌렀어요'));
        const sent = stepCalls[before] || {};
        const blocked = !q('[data-redo="who"]') && !q('[data-like="who"]') && ((q('[data-step="who"]') || {}).textContent || '').trim() === '좋아요를 눌렀어요'
          && sent.action === 'like' && sent.stage === 'who' && /^[0-9a-f]{16}$/.test(sent.card || '') && !!q('[data-redo="why"]') && !!q('[data-like="why"]');
        render();
        await settle();
        const kept = !q('[data-redo="who"]') && ((q('[data-step="who"]') || {}).textContent || '').trim() === '좋아요를 눌렀어요';
        tap('[data-redo="why"]');
        tap('[data-step="why"] [data-reason="other"]');
        await soon(() => (($('reader-card') || {}).textContent || '').includes('좋아요 시험의 새 고를 이유'));
        const again = !!q('[data-like="why"]') && !q('[data-like="why"]').disabled && !q('[data-redo="who"]')
          && (S.reader || {}).card === sent.card;
        tap('[data-like="why"]');
        await soon(() => ((q('[data-step="why"]') || {}).textContent || '').includes('좋아요를 눌렀어요'));
        ok('단계별 확인: 좋아요를 누르면 그 단계의 다시 만들기가 막히고 "좋아요를 눌렀어요"가 보이며, 다시 만든 단계의 새 결과에는 좋아요를 누를 수 있음',
          blocked && kept && again && !q('[data-redo="why"]') && (stepCalls[stepCalls.length - 1] || {}).card === sent.card);
      }
      // AI 금지 캠페인 (2026-12-11 급한 버그): 초안 때 경고를 확인했는데, 보관함에서 다시 연 뒤 다시 만들기를 누르면 경고 없이 가서 서버가 막았어요.
      // 경고를 이 캠페인에서 확인했으면 AI 요청마다 확인 표시(ban_ack)가 가고, 확인하지 않았으면 경고 창이 먼저 떠요
      {
        const BAN = { banned: true, quotes: [{ text: '- 지어낸 금지 줄: 생성형 AI 쓰지 않기', start: 0, end: 20 }] };
        const realDraft = Api.draft, realTitle = Api.title;
        const sentAi = [];
        const gate = (kind, req) => {
          sentAi.push(`${kind}:${req.ban_ack === true}`);
          if (req.ban_ack !== true) { const e = new Error('이 캠페인은 가이드가 AI 사용을 막고 있어요. 까닭을 보고 다시 눌러 주세요.'); e.ai_ban = BAN; throw e; }
        };
        const one = '[예시] 지어낸 문장이에요.';
        const drafted = () => ({ version: '0.7', ai_banned: true, model: 'claude-sonnet-5-5', title: '지어낸 금지 캠페인 제목', examples: 1,
          blocks: [{ kind: 'text', text: one, parts: [{ text: one, from: ['example'], example: true }] }], progress: { items: 1, kept: 1, examples: 1, chars_short: 0, photos: 0 }, left: [] });
        Api.draft = async (doc, req) => { gate(req.memo ? 'memo' : 'draft', req); return drafted(); };
        Api.reader = async (doc, req) => { gate(req.redo ? 'redo' : 'reader', req); const next = JSON.parse(JSON.stringify(fake)); next.click.cover_photo = slot('금지 캠페인의 새 사진 장면'); return next; };
        Api.title = async (doc, req) => { gate('title', req); return { title: '지어낸 금지 캠페인 추천 제목' }; };
        Object.assign(S, { role: 'admin', testerOk: null });
        // 가이드 글을 달리해서 보관함에 따로 들어가요 (다른 시험의 캠페인에 초안이 남지 않게. 끝에 지워요)
        openSaved({ ...saved, id: 'cban11', guide: `${saved.guide}\n- 지어낸 금지 줄: 생성형 AI 쓰지 않기`, doc: { ...JSON.parse(JSON.stringify(saved.doc)), ai_ban: BAN },
          reader: JSON.parse(JSON.stringify(fake)) });
        await check();
        await settle();
        let warns = 0;
        const pass = async done => {
          for (let i = 0; i < 6 && !done(); i++) {
            await soon(() => done() || !!$('product-ok') || !!$('ban-warn-ok') || !!$('ai-notice-ok') || !!$('ban-ok-go'));
            if ($('product-ok')) $('product-ok').click();
            else if ($('ban-warn-ok')) { warns += 1; $('ban-warn-ok').click(); }
            else if ($('ai-notice-ok')) $('ai-notice-ok').click();
            else if ($('ban-ok-go')) { $('draft-ban-ok').click(); $('ban-ok-go').click(); }
            await settle();
          }
        };
        $('draft-go-result').click();
        await pass(() => S.view === 'draft' && !!$('draft-text'));
        const firstWarn = warns === 1 && S.view === 'draft' && !!$('draft-text');
        // 금지 캠페인의 초안 (2026-12-11 카티 결정): "AI로 만든 초안이에요" 줄 대신 경고이고, "이 초안으로 점검"으로 넘어가도 같은 경고가 위에 있어요.
        // 서버의 금지 판단(ai_banned)을 쓰고, 그 칸이 없는 옛 초안은 조건 목록의 ai_ban으로 봐요. 표시는 data-level="warn"뿐이에요
        const banLine = !!$('draft-ai-mark') && $('draft-ai-mark').textContent === '이 캠페인은 AI 사용을 막고 있어요. 초안은 참고만 하고 내 글로 다시 써 주세요.'
          && $('draft-ai-mark').dataset.level === 'warn';
        const before = { draft: S.draft, base: S.base, pasted: S.pasted, pasteInfo: S.pasteInfo, scenario: S.scenario, title: S.extra.title };
        $('draft-to-check').click();
        await settle();
        const banOnCheck = S.view === 'input' && !!$('check-ban-mark') && $('check-ban-mark').textContent === Draft.AI_BAN_MARK && $('check-ban-mark').dataset.level === 'warn'
          && $('work').firstElementChild.nextElementSibling === $('check-ban-mark');
        Object.assign(S, { draft: before.draft, base: before.base, pasted: before.pasted, pasteInfo: before.pasteInfo, scenario: before.scenario, fromDraft: null });
        S.extra.title = before.title;
        show('draft', 'draft-page-title');
        await settle();
        ok('AI 금지 캠페인의 초안: 위 줄이 경고 문구(경고 표시)로 바뀌고, 그 초안으로 점검하는 화면 위에도 같은 경고. 금지 판단이 없는 옛 초안은 가이드의 금지 칸으로 봄',
          banLine && banOnCheck && Draft.banMarked({}, { ai_ban: { banned: true } }) === true && Draft.banMarked({ ai_banned: false }, { ai_ban: { banned: true } }) === false
          && Draft.banMarked({}, {}) === false);
        // 보관함에서 다시 열어요 (확인한 것은 저장하지 않아서 다시 물어요)
        await soon(() => S.campaign !== 'cban11' && !!PromPatchVault.get(S.campaign));
        const back = PromPatchVault.get(S.campaign);
        if (back) openSaved(back, true);
        await settle();
        tap('[data-redo="click"]');
        tap('[data-step="click"] [data-reason="other"]');
        await pass(() => (($('reader-card') || {}).textContent || '').includes('금지 캠페인의 새 사진 장면') || (q('[data-step="click"] .step-msg') || {}).textContent === '이 캠페인은 가이드가 AI 사용을 막고 있어요. 까닭을 보고 다시 눌러 주세요.');
        const redone = (($('reader-card') || {}).textContent || '').includes('금지 캠페인의 새 사진 장면') && warns === 2;
        if ($('draft-memo-text')) { type($('draft-memo-text'), '지어낸 메모 한 줄'); $('draft-memo-go').click(); }
        await pass(() => sentAi.some(x => x.startsWith('memo:')));
        await settle();
        // 추천 제목 받기는 점검 결과에서 aiTitle()이 만드는 것과 같은 길이에요: 확인 창(confirmAi) 다음에 askAi로 가요
        const titleAsk = Object.assign(() => askAi(Api.title, { version: '0.1', title: null, text: '지어낸 내 글 한 줄' }), { confirm: () => confirmAi() });
        const titleOk = await titleAsk.confirm();
        const titleGot = titleOk ? await titleAsk().catch(e => ({ title: e.message })) : null;
        await settle();
        ok('AI 금지 캠페인: 경고 확인 → 초안 → (보관함에서 다시 열고) 다시 만들기 → 메모로 다듬기 → 추천 제목이 끊기지 않고, 모든 AI 요청에 확인 표시가 가며 다시 연 뒤에는 경고가 한 번 더 뜸',
          !!back && firstWarn && redone && warns === 2 && !!titleGot && titleGot.title === '지어낸 금지 캠페인 추천 제목' && sentAi.every(x => x.endsWith(':true')) && ['draft', 'redo', 'memo', 'title'].every(k => sentAi.some(x => x.startsWith(`${k}:`))));
        Api.draft = realDraft;
        Api.title = realTitle;
        Draft.forget();
        if (back) forgetSaved(back.id);
        await toInput();
        openSaved(saved);                                                  // 아래 시험은 이 캠페인의 점검 결과 화면에서 이어져요
        await check();
        await settle();
      }
      Api.step = realStep;
      Object.assign(S, { role: null, testerOk: null });
      Api.readerOn = realOn;
    }
    delete VAULT.get(saved.id).reader;                                         // 다른 시험에 남지 않게 지워요
    await VAULT.keep(saved.id, {});
    Object.assign(S, { reader: null, product: keptProduct });
    Api.readerOn = realOn;
    Api.reader = realReader;
    Draft.forget();
    render();
    await settle();
  }
  ok('고칠 곳 메모에 번호가 있으면 원고에도 같은 번호가 붙음',
    all('#notes .note-card[data-n]').every(c => !!q(`#manuscript button.n[data-n="${c.dataset.n}"]`)));
  // 2026-12-02 카티 결정: 숫자를 우리가 정한 원칙 점검(키워드 반복 등)은 고칠 것이 아니라서 빨간 표시를 하지 않아요. 2026-12-08: 묶음은 "더 다듬기"예요
  ok('키워드 반복(우리 기준)은 더 다듬기이고 원고에 빨간 표시가 없음', all('#ms-body mark.m-miss').length === 0
    && !!q('#polish [data-key="principle:p3"]') && !q('#look [data-key="principle:p3"]') && !q('#notes [data-key="principle:p3"]')
    && $('polish-title').textContent === `더 다듬기 ${all('#polish > li').length}개`);
  ok('잘 지킨 것은 칩을 누르기 전에는 안 보임', $('kept-list') && $('group-kept').hidden && $('group-kept').contains($('kept-list')) && all('#kept .row').length === S.res.result.results.filter(r => r.status === 'kept').length
    + S.res.result.principles.filter(p => p.status === 'kept').length);
  // 결과 차례 (2026-12-05 카티 결정): 고칠 것 → 직접 볼 것 → 추천(글 방향, 조언) → 잘 지킨 것. 묶음 이름표(가이드 점검·조언)는 없어요.
  // 2026-12-07 카티 결정: 한 줄로 이어 보이지 않고, 요약 숫자 칩을 누르면 그 묶음만 보여요. 할 일 단추는 아래 막대에 있어요
  {
    const lookN = Number($('summary').textContent.match(/직접 확인할 것 (\d+)개/)[1]);
    const photoP = $('group-photo-check') ? 'photo-check,' : '';      // 사진 항목(장수를 정한 것도)이 있으면 고칠 것 다음이에요 (2026-12-08)
    const order = [...$('side').children].map(e => e.dataset.panel || e.id).join() === (realMedia('(max-width: 1080px)').matches ? `result-groups,fix,${photoP}look,polish,rec,kept,guide,needs` : `result-groups,needs,fix,${photoP}look,polish,rec,kept,guide`) && !q('.bundle')
      && $('look-fold').lastElementChild === $('bait-line') && !$('edit-side') && [...$('result-bar').children].map(e => e.id).join() === 'edit,draft-go-result,reset'
      && $('main').lastElementChild === $('result-bar') && getComputedStyle($('result-bar')).position === 'sticky'
      && chip('look').textContent === `직접 확인할 것 ${lookN}` && $('look-title').textContent === `직접 확인할 것 ${lookN}개` && $('recommend-title').textContent === '추천'
      && all('#recommend > details.advice').length === 2 && !!$('advice-search') && !!$('advice-title') && !$('advice-click') && all('#recommend > details.advice').every(d => !d.open);      // 예시 2도 제목 추천 틀이 나와요 (2026-12-10)
    chip('look').click();
    const picked = groupsShown() === 'look' && chip('look').getAttribute('aria-pressed') === 'true' && chip('fix').getAttribute('aria-pressed') === 'false'
      && chip('look').getAttribute('aria-controls') === 'group-look' && await until(() => clearOfBar($('look-title')));
    render();
    const stays = groupsShown() === 'look';                     // 다시 그려도(가이드의 나머지가 올 때처럼) 고른 묶음이 남아요
    chip('fix').click();
    ok('결과 차례: 고칠 것 → 직접 확인할 것(개수는 칩과 같음) → 더 다듬기 → 추천 → 잘 지킨 것 → 가이드·키워드. 칩을 누르면 그 묶음만 보이고 다시 그려도 남으며, 할 일 단추는 아래 막대에 있음',
      order && picked && stays && groupsShown() === 'fix');
    // "더 많이 눌리게" 카드는 숨겨요 (2026-12-05 카티 결정). 코드는 남겨 둬서 묶음 표에는 있어요. 제목 추천(추천 제목 받기)만 따로 보여요
    // 이 예시 결과에는 조언 카드가 없어서 지어낸 카드 둘(첫 두세 줄, 제목 추천)을 잠깐 넣어 봐요
    {
      const res = shownResult(), keptTips = res.tips;
      res.tips = [...(keptTips || []),
        { tip_id: 'a91', kind: 'first_lines', group: 'click', grade: 'C', label: '첫 두세 줄에 결론', note: '지어낸 조언이에요', templates: [], draft_spans: [{ field: 'body', start: 0, end: 3 }] },
        { tip_id: 'a92', kind: 'title_pick', group: 'click', grade: 'C', label: '제목 추천', note: '지어낸 틀이에요', templates: [], draft_spans: [], suggest: { field: 'title', text: '○○ 후기' } }];
      S.tipsOpen = true;
      render();
      const marks = all('#ms-body mark.m-tip').length;
      ok('"더 많이 눌리게" 묶음은 화면에 없고(코드는 남음), 제목 추천 카드는 따로 남고, 숨긴 카드는 팁 목록에서 빠져서 원고에도 자리 표시가 없음',
        ADVICE.some(([k]) => k === 'click') && ADVICE_HIDDEN.includes('click') && !$('advice-click') && !q('[data-tip="a91"]') && marks === 0
        && !shownTips().some(t => t.tip_id === 'a91') && !!q('#title-pick [data-tip="a92"] [data-suggest="title_pick"]'));
      res.tips = keptTips;
      S.tipsOpen = false;
      render();
    }
    ok('고칠 것 카드는 항목 이름과 한 줄만 먼저 보이고, 근거와 단추는 눌러서 펼침',
      all('#notes details.card-fold').length > 0 && all('#notes details.card-fold').every(d => !d.open && !!d.querySelector(':scope > summary .label')
        && !!d.querySelector(':scope > summary .say') && !d.querySelector(':scope > summary .more, :scope > summary button')));
    const same = sameNote([{ r: { note: '사진 내용은 직접 확인해 주세요 (가이드 3장)', label: '외관' } }, { r: { note: '다른 말이에요', label: '맛' } },
      { r: { note: '사진 내용은 직접 확인해 주세요 (가이드 5장)', label: '메뉴' } }]);
    ok('직접 볼 것은 같은 말(괄호 속 숫자만 다른 말도)끼리 묶고 항목 이름은 하나하나 둠', same.map(l => l.map(e => e.r.label).join('+')).join() === '외관+메뉴,맛');
  }
  ok('원고 밖 조건은 따로 접어 두고 개수에서 뺌', $('outside-list') && !$('outside-list').open
    && q('#outside-list summary').textContent === '글 밖에서 확인할 것 1개' && !key('condition:c14'));
  const lookNotes = all('#look > li:not(.basis-head), #photo-check > li:not(.basis-head)').map(n => n.textContent);
  ok('직접 볼 것마다 "직접 확인해 주세요"가 카드에 보임', lookNotes.length >= 2 && lookNotes.every(t => t.includes('직접 확인해 주세요')));
  ok('네이버·공정위 점검은 근거 이름표와 근거가 있음', all('[data-key^="principle:"] .tag').some(t => t.textContent === '공정위')
    && all('[data-key^="principle:"] .tag').some(t => t.textContent === '네이버 안내')
    && all('[data-key^="principle:"] .basis').length === S.res.result.principles.length && S.res.result.principles.length === 6);
  {
    // 결과의 세 묶음 (2026-12-01): 칸마다 가이드 항목 → 네이버·공정위가 밝힌 것 → 참고 차례, 묶음 이름 줄 아래에는 그 묶음의 카드만
    const lists = ['notes', 'look', 'kept'].map(id => all(`#${id} > li`));
    const order = ['guide', 'official', 'ours'];
    const tidyOrder = lists.every(items => {
      let now = null, last = -1;
      return items.every(li => {
        if (li.classList.contains('basis-head')) { const at = order.indexOf(li.dataset.basis); const up = at > last; last = at; now = li.dataset.basis; return up; }
        const keys = [li.dataset.key, ...[...li.querySelectorAll('[data-key]')].map(e => e.dataset.key)].filter(Boolean);
        const ours = ['p3', 'p4', 'p5', 'p7', 'p8'];      // 숫자를 우리가 정한 것은 "참고 (우리 기준)" 묶음
        return !!now && keys.every(k => (k.startsWith('condition:') ? 'guide' : ours.includes(k.split(':')[1]) ? 'ours' : 'official') === now);
      });
    });
    const names = all('#kept .basis-head h3').map(e => e.textContent);
    ok('결과가 근거 종류 묶음으로 나뉨 (가이드 항목 → 네이버·공정위가 밝힌 것 → 참고)', tidyOrder
      && names.join() === '가이드 항목,네이버·공정위가 밝힌 것,참고 (우리 기준)' && q('#notes > li').classList.contains('basis-head')
      && key('principle:p8').closest('li').previousElementSibling !== null
      && all('#kept > li.basis-head[data-basis="ours"] ~ li [data-key], #kept > li.basis-head[data-basis="ours"] ~ li[data-key]')
        .some(e => e.dataset.key === 'principle:p8'));
    const copied = key('principle:p8');
    ok('가이드 문장을 그대로 옮긴 곳은 근거 이름표가 "네이버 안내"와 "우리 기준(20자)"로 나뉨', !!copied
      && [...copied.querySelectorAll('.tag')].map(t => t.textContent).join() === '네이버 안내,우리 기준(20자)'
      && copied.querySelector('.tag.ours').textContent === '우리 기준(20자)' && !all('.tag').some(t => t.textContent === '네이버·공정위'));
    ok('"내 경험이 들어갔나요" 목록은 없음 (2026-12-02 카티 결정: 남은 [예시] 안내가 그 일을 해요)', !$('experience') && !q('.experience'));
    // 서버의 안내(notices)는 결과 위에 한 줄로 보여요. 안내가 없으면 줄도 없어요
    const noNotice = !q('[data-notice]');
    S.res.result.notices = [{ kind: 'flat_paste', note: '줄바꿈과 사진 정보가 빠진 채로 붙여 넣어졌어요. 글쓰기 화면에서 다시 복사하거나 확장으로 점검해 주세요.' }];
    render();
    const shown = q('[data-notice="flat_paste"]');
    ok('줄바꿈이 빠진 붙여넣기 안내가 결과 위에 보이고, 안내가 없으면 줄도 없음', noNotice && !!shown
      && shown.textContent.startsWith('줄바꿈과 사진 정보가 빠진 채로 붙여 넣어졌어요.')
      && !!(shown.compareDocumentPosition($('side')) & Node.DOCUMENT_POSITION_FOLLOWING));
    delete S.res.result.notices;
    render();
  }
  ok('기준 숫자를 확인하지 못한 조건은 "점검에 필요한 것"에서만 물어봄', !!$('needs') && !!$('need-min-c12') && !$('need-title'));
  ok('화면 글자에 개발 용어가 없음', !/\b(hold|missing|kept|countable)\b|정적 분석/.test($('main').textContent));
  showGroup('result', 'kept');
  key('condition:c3').querySelector('.pick').click();
  const marks = all('#ms-body mark.on').map(m => m.textContent);
  ok('항목을 누르면 원고에서 그 자리가 강조됨 (이모지 뒤에서도 글자가 맞음)',
    marks.length === 5 && marks.every(t => t === '바다숲녹차') && key('condition:c3').classList.contains('on'));
  key('condition:c1').querySelector('.pick').click();
  ok('제목 위치는 제목 줄에서 강조됨', all('#ms-title mark.on').length === 1 && all('#ms-body mark.on').length === 0);
  ok('사진 자리는 글자로만 표시됨', all('#ms-body .media').some(m => m.textContent === '[사진]') && !q('#manuscript img'));
  const kwLinks = all('#keyword-links a[data-keyword]');
  ok('키워드를 누르면 네이버 검색을 새 탭으로 여는 링크만 있음 (접혀 있음)', !$('keyword-links').open && kwLinks.length > 0
    && kwLinks.every(a => a.target === '_blank' && a.rel === 'noopener noreferrer' && a.href === NAVER_SEARCH + encodeURIComponent(a.dataset.keyword)));
  ok('데이터랩 검색어트렌드 링크도 새 탭으로 열림', $('datalab-link') && $('datalab-link').target === '_blank'
    && $('datalab-link').rel === 'noopener noreferrer');

  key('condition:c3').querySelector('.more').open = true;
  q('[data-wrong="c3"]').click();
  const send = q('[data-send="c3"]');
  ok('"판정이 틀렸어요"는 동의하기 전에는 보낼 수 없음', send.disabled && logs.length === 0);
  $('agree-condition-c3').click();
  send.click();
  await settle();
  const sent = logs[0] && logs[0][1];
  ok('동의하면 조건 이름과 판정만 남김 (원고 글과 note 없음)',
    logs.length === 1 && Object.keys(sent).join() === 'consent,kind,id,label,status' && sent.status === 'kept'
    && sent.consent === true && !JSON.stringify(sent).includes('마셔') && !!q('[data-sent="c3"]'));
  ok('원고를 내려받거나 통째로 복사하는 버튼이 배포 화면에 없음',
    !q('[download]:not([data-cal="ics"])') && !all('button, a').some(b => /내려받|다운로드|JSON/.test(b.textContent)));     // 마감일 일정(.ics)만 빼고
  ok('대가성 문구 예시(고정 문구)와 복사 버튼', $('disclosure-example').textContent === DISCLOSURE_EXAMPLE && !!$('copy-disclosure'));
  ok('하단 고지', q('.notice').textContent === '점검 결과는 참고용이며 노출·법규 준수를 보장하지 않아요.');
  ok('아래 안내문은 두 줄 이내이고 자세한 것은 개인정보 안내로', all('.foot p').length <= 2 && !!q('.foot a[href="privacy.html"]'));
  const words = document.body.textContent.replace(q('.notice').textContent, '');
  ok('보장하는 말이 화면에 없음', !/상위\s?노출|노출 보장|준수 보장|보장해|보장돼/.test(words));
  ok('누를 수 있는 것은 모두 키보드로 닿음 (버튼·링크·입력칸·접는 칸 머리)',
    all('main [data-key] .pick, main summary, main button, main a').every(el => el.tabIndex >= 0));

  // ── 4. 기준 숫자를 고쳐 다시 점검 (예시 모드: 미리 계산한 값이라 안내가 나와야 함) ──
  type($('need-min-c12'), '16');
  $('recheck').click();
  await settle();
  ok('값을 고쳐 다시 점검하면, 예시 모드라 반영되지 않았다고 알려 줌', S.view === 'result' && !!$('mock-banner')
    && !S.doc.conditions.find(c => c.id === 'c12').params.needs_review);

  // ── 5. 다른 예시들 ──
  $('reset').click();
  await settle();
  ok('새로 점검하면 두 칸이 비고 처음 화면으로', S.view === 'input' && $('guide').value === '' && $('draft').value === '');
  await run('sample-1');
  ok('예시 1 (글만 붙여 넣은 원고): 안내 없이 고칠 곳 4개, 숫자를 이미 넣었으면 더 묻지 않음',
    !$('mock-banner') && $('summary').textContent.startsWith('고칠 것 4개 ·') && !$('needs'));
  ok('원고의 고칠 곳은 빨간 표시로 보임 (예시 1의 키워드 3곳)', all('#ms-body mark.m-miss').length === 3);
  ok('예시 1: 형식을 못 알아보면 묻지 않고 일반 가이드로 점검함', $('form-line').textContent.startsWith('일반 가이드로 읽었어요')
    && !$('form-pick') && !q('select'));
  ok('예시 1: 가이드에 등록기간이 없으면 캘린더 버튼이 없음', !$('due-line') && !q('[data-cal]'));

  // ── 도움이 될 팁: 결과와 고칠 것 개수를 바꾸지 않아요. 관련 항목 카드 바로 밑에 작게, "자리 보기"를 누르면 내 글에 차분한 색으로 ──
  {
    const tipN = S.res.result.tips.filter(t => !t.group || t.group === 'guide').length;      // 조언 카드(제목 추천 등)는 조언 묶음에 따로 있어요
    const verdict = () => [$('summary').textContent, all('#notes [data-key]').length,
      all('#manuscript mark.m-miss').length, all('#manuscript button.n').length].join('|');
    const before = verdict();
    const tipCard = q('.card-tips .tip') && q('.card-tips .tip').closest('[data-key]');
    ok('팁은 관련 항목 카드 바로 밑에 작게 붙고, 관련 항목이 없는 팁 묶음은 없음', tipN === 1 && all('.card-tips .tip').length === tipN
      && !!tipCard && tipCard.closest('#notes') && !$('tips') && !q('#manuscript mark.m-tip') && !S.tipsOpen
      && !q('.card-tips details') && tipCard.querySelectorAll('details.more').length === 1);      // 2026-12-06: 카드 안의 "자세히"는 하나
    ok('팁은 카드 개수와 고칠 것 개수에 들어가지 않음', !q('.tip[data-key]') && all('#notes [data-key]').length === Number($('summary').textContent.match(/고칠 것 (\d+)개/)[1]));
    q('[data-tip-show]').click();
    await settle();
    ok('"자리 보기"를 누르면 내 글에 차분한 색 표시가 생기고, 고칠 것 개수와 빨간 표시는 그대로', S.tipsOpen && all('#manuscript mark.m-tip').length > 0
      && verdict() === before && !q('#manuscript mark.m-tip.m-miss'));
    ok('팁 표시는 빨강이 아님 (팁 색 면, 밑줄·번호 없음)', (() => {
      const style = getComputedStyle(q('#manuscript mark.m-tip'));
      const fix = getComputedStyle(document.documentElement).getPropertyValue('--c-fix').trim();
      const probe = h('span', { style: `color: ${fix}` });
      document.body.append(probe);
      const red = getComputedStyle(probe).color;
      probe.remove();
      return style.backgroundColor !== red && style.backgroundColor !== 'rgba(0, 0, 0, 0)' && !style.textDecorationLine.includes('underline');
    })());
    ok('팁의 틀은 빈칸(○○)이 있는 짧은 조각이고, 복사·결과 단추가 없음', all('.card-tips .tip-frames li').length >= 2
      && all('.card-tips .tip-frames li').every(li => li.textContent.includes('○○') && !/[.!?]|[다요]$/.test(li.textContent))
      && !q('.card-tips [data-wrong], .card-tips [data-edit], .card-tips .quiet') && !all('.card-tips button').some(b => b.textContent.includes('복사')));
    ok('팁 글은 권하는 말 ("자연스러워요")이고 "고쳐야" 같은 말이 없음', q('.card-tips .tip').textContent.includes('자연스러워요')
      && !/고쳐야 해요|빠졌어요|필요해요\./.test(q('.card-tips').textContent));
    render();                                             // 가이드의 나머지가 도착할 때처럼 화면을 다시 그려도
    await settle();
    ok('화면을 다시 그려도 팁 자리 표시가 남음', all('#manuscript mark.m-tip').length > 0 && verdict() === before);
    q('#notes .pick').click();
    ok('팁 자리를 켠 채 고칠 것을 골라도 팁 표시가 남음', all('#manuscript mark.m-tip').length > 0 && !!q('#notes .on'));
    ok('팁은 끄는 설정 없이 늘 보임 (2026-12-04)', !$('opt-tips') && !!q('.card-tips') && verdict() === before);
  }
  chip('guide').click();                                  // 가이드 항목 칸은 "가이드·키워드" 묶음 안에 있어요 (2026-12-07)
  $('change-form').click();
  ok('"바꾸기"를 누르면 접힌 가이드 항목 칸이 펼쳐진 채 형식을 고를 수 있고, 초점이 누른 단추에 남음', !!$('form-pick') && $('form-pick').value === 'general'
    && $('conds-list').open && $('conds-list').contains($('form-pick')) && $('conds-list').contains($('reread')) && document.activeElement === $('change-form'));
  $('form-pick').value = 'gangnam';
  $('reread').click();
  await settle();
  await ready();
  ok('고른 형식으로 다시 읽고 결과 위에 적음', S.formPick === 'gangnam' && $('form-line').textContent.startsWith('강남맛집 가이드로 읽었어요'));
  showGroup('result', 'kept');
  q('#notes .pick') && q('#notes .pick').click();
  ok('"글에서 보기"를 누르면 그 카드가 표시됨', !!q('#notes .on'));
  $('edit').click();                                      // 아래 막대의 단추 (2026-12-07: 오른쪽 칸 끝에 하나 더 있던 단추는 막대와 겹쳐서 뺐어요)
  await settle();
  ok('원고 고쳐서 다시 점검: 처음 화면으로 돌아가고 두 칸은 그대로', S.view === 'input' && $('guide').value.length > 0 && $('draft').value.length > 0);
  await run('sample-3');
  ok('예시 3: 같은 조건을 말하는 가이드 원문 두 곳이 조건 목록에 모두 보임',
    all('#conds-list .cond').filter(li => li.querySelector('.kind').textContent === '링크').length === 1
    && all('#conds-list .cond[data-id="c8"] .quote').length === 2);
  {
    // 번호표 (2026-12-06 카티 결정): 글과 카드 양쪽에 같은 번호가 붙고, 누르면 서로의 자리로 가요
    S.selected = null;
    render();
    await settle();
    const first = fixNotes().find(x => x.n && x.r.draft_spans.length > 1) || fixNotes().find(x => x.n);
    const n = first ? String(first.n) : '', badges = () => all(`#manuscript button.n[data-n="${n}"]`);
    const li = q(`#notes [data-n="${n}"]`), fold = li && li.querySelector(':scope > details.card-fold');
    ok('글 속 번호표는 누를 수 있는 단추이고, 자리가 여럿이면 자리마다 같은 번호가 붙음', !!first && badges().length === first.r.draft_spans.length
      && badges().every(b => b.tagName === 'BUTTON' && b.type === 'button' && b.textContent === n && !b.hasAttribute('aria-hidden')) && !q('#manuscript sup')
      && !!fold && !fold.open && $('pick-bar').hidden);
    showGroup('result', 'kept');                          // 다른 묶음을 보고 있어도 고칠 것 묶음으로 바꿔서 보여 줘요 (2026-12-07)
    badges()[badges().length - 1].click();
    ok('글의 번호표를 누르면 그 카드가 펼쳐지면서 골라지고, 초점이 카드로 가며 가려진 묶음이면 그 묶음을 보여 줌',
      await until(() => li.classList.contains('on')) && fold.open && document.activeElement === fold.querySelector('summary') && all('#manuscript mark.on').length > 0
      && groupsShown() === 'fix' && chip('fix').getAttribute('aria-pressed') === 'true' && await until(() => clearOfBar(fold.querySelector('summary'))));
    li.querySelector('.pick').click();
    ok('"글에서 보기"를 누르면 초점이 글의 같은 번호표로 가고, 간 자리가 머리 띠와 아래 막대에 가리지 않음 (키보드로 오갈 수 있음)',
      document.activeElement === badges()[0] && await until(() => clearOfBar(badges()[0])));
    // 붙박이 머리 띠 (2026-12-09): 결과 화면을 내려도 따라오는 결과 칸(넓은 화면)의 위쪽이 띠에 가리지 않아요. 좁은 화면의 결과 칸은 따라오지 않아요
    // 결과 칸이 따라오는 중간쯤(글과 결과 칸을 담은 칸의 가운데)까지 내려요. 끝까지 내리면 담은 칸이 끝나서 결과 칸도 같이 올라가요
    const proof = $('side').parentElement.getBoundingClientRect();
    window.scrollTo(0, scrollY + proof.top + (proof.height - $('side').offsetHeight) / 2);
    await settle();
    const sticks = getComputedStyle($('side')).position === 'sticky';
    ok('결과 화면을 내려도 따라오는 결과 칸의 위쪽이 머리 띠에 가리지 않음', !sticks || (scrollY > 0 && clearOfHead($('side'))));
    window.scrollTo(0, 0);
    // 좁은 화면의 아래 띠: 고른 항목 한 줄, 앞·뒤, 목록으로
    const total = fixNotes().filter(x => x.n).length, at = fixNotes().filter(x => x.n).findIndex(x => String(x.n) === n);
    const barText = q('#pick-bar .pick-bar-text').textContent;
    fold.open = false;
    $('pick-bar-list').click();
    ok('아래 띠에 고른 항목과 앞·뒤·목록 단추가 있고, "목록"을 누르면 그 카드로 돌아감', !$('pick-bar').hidden
      && barText === `고칠 것 ${at + 1} / ${total} · 글에서 ${first.r.draft_spans.length}곳` && all('#pick-bar [data-step]').length === 2
      && q('#pick-bar [data-step="-1"]').disabled === (at === 0) && fold.open && document.activeElement === fold.querySelector('summary'));
    // 카드 머리를 눌러 펼치면 "글에서 보기"를 누르지 않아도 글의 자리가 강조돼요
    showGroup('result', 'look');
    const other = all('#side details.card-fold').find(d => !d.open && d.querySelector('.pick'));
    other.querySelector('summary').click();
    ok('카드 머리를 눌러 펼치면 바로 그 카드가 골라지고 글의 자리가 강조됨', await until(() => other.closest('[data-key]').classList.contains('on'))
      && !li.classList.contains('on') && all('#manuscript mark.on').length > 0);
    // 글에 자리가 없는 고칠 것(글 전체)은 펼치면 가이드의 그 문장을 보여 줘요
    const whole = all('#notes details.card-fold').find(d => !d.querySelector('.pick') && d.querySelector('.guide-quote') && d.querySelector('.num.whole'));
    if (whole) { whole.open = false; whole.querySelector('summary').click(); }
    ok('글 전체에 대한 고칠 것은 펼치면 가이드 문장이 보임', !whole || (await until(() => !whole.querySelector('.guide-quote').hidden)
      && whole.querySelector('[data-guide]').getAttribute('aria-expanded') === 'true'));
    S.selected = null;
    render();
    await settle();
  }
  await run('sample-4');
  const lost = all('#conds-list .cond').filter(li => li.querySelector('.kind').textContent === '자동 확인 어려움');
  ok('예시 4: 자동으로 확인하기 어려운 부분이 가이드 항목 목록에 안내로 보임', lost.length === 1
    && lost[0].querySelector('strong').textContent === '자동으로 확인하기 어려운 부분 (글자 수). 가이드의 이 부분을 다시 읽고 확인해 주세요');
  // 확인하지 못한 조건은 한 카드로 묶어요 (2026-11-29 실제 글 1건에서 8장 넘게 반복됐어요)
  const lostItem = all('#look > li:not(.basis-head)').find(li => li.textContent.includes('가이드에서 읽지 못한 부분 1개'));
  ok('읽지 못한 부분은 "가이드에서 읽지 못한 부분 N개" 한 카드로, "결과가 이상해요" 없이 가이드 문장과 함께',
    !!lostItem && !lostItem.querySelector('[data-wrong]') && !!lostItem.querySelector('#unread-quotes q')
    // 2026-12-08: 하나면 카드의 한 줄이 서버가 준 설명이에요 (전에는 고정 문구)
    && lostItem.querySelector('.say').textContent === splitNote(S.res.result.results.find(r => (S.res.doc.conditions.find(c => c.id === r.condition_id) || { params: {} }).params.unverified).note).head[0]);
  ok('예시 4: 해시태그가 빠졌으면 태그 칸 태그를 물어봄', !!$('need-tags'));
  {
    const base = S.res.doc.conditions.find(c => c.params.unverified);
    const baseRow = S.res.result.results.find(r => r.condition_id === base.id);
    const more = ['u2', 'u3'].map(id => ({ ...clone(base), id, guide_quote: { text: '', start: 0, end: 0 } }));   // 가이드에서 줄을 못 찾은 것 둘
    for (const d of new Set([S.doc, S.res.doc])) d.conditions.push(...clone(more));      // 화면은 지금 조건(S.doc)에 있는 것만 보여 줘요
    S.res.result.results.push(...more.map(c => ({ ...clone(baseRow), condition_id: c.id })));
    render();
    const group = all('#look > li:not(.basis-head)').filter(li => li.textContent.includes('가이드에서 읽지 못한 부분'));
    const quotes = all('#unread-quotes li').map(li => li.textContent);
    // 2026-12-08: 무엇을 볼지는 서버가 항목마다 준 설명 그대로예요 (전에는 고정 문구 하나). 가이드 문장을 못 찾은 항목은 그렇다고 적어요
    ok('읽지 못한 부분 3개도 한 카드, 자세히에 항목마다 서버 설명과 가이드 문장(못 찾았으면 "가이드에서 위치를 찾지 못했어요")', group.length === 1
      && group[0].querySelector('.label').textContent === '가이드에서 읽지 못한 부분 3개' && group[0].querySelector('.say').textContent === '자세히에 항목마다 볼 것을 적었어요'
      && quotes.length === 3 && quotes.filter(t => t.endsWith('가이드에서 위치를 찾지 못했어요')).length === 2 && quotes.every(t => t.startsWith(baseRow.note))
      && $('summary').textContent.includes(`직접 확인할 것 ${all('#look > li:not(.basis-head)').length}개`));
    for (const d of new Set([S.doc, S.res.doc])) d.conditions = d.conditions.filter(c => !['u2', 'u3'].includes(c.id));
    render();
  }
  all('#conds-list .cond').find(li => li.querySelector('.kind').textContent === '자동 확인 어려움').querySelector('[data-remove]').click();
  await settle();
  ok('항목이 아니면 빼고 다시 확인할 수 있음', S.view === 'result' && !all('#conds-list .kind').some(k => k.textContent === '자동 확인 어려움') && !!$('undo'));

  // ── 조건 고치기 (가볍게): 값만 고치고, 지우고, 다시 점검해도 남아요 ──
  $('reset').click();
  await settle();
  await run('sample-2');
  {
    // 캘린더로 보내기: 등록기간(12.02 ~ 12.09)의 뒤 날짜가 마감일. 일정에는 캠페인 이름과 "리뷰 마감"만 들어가요
    const file = q('[data-cal="ics"]'), web = q('[data-cal="google"]');
    const text = file ? decodeURIComponent(file.getAttribute('href').split(',')[1]) : '';
    const name = Calendar.nameOf(S.readGuide);
    ok('마감일을 읽으면 "캘린더에 추가"(.ics)와 "구글 캘린더에 추가"가 보임', $('due-line').textContent.startsWith('리뷰 마감 12월 9일 · 캘린더에 추가')
      && /^review-deadline-\d{4}-12-09\.ics$/.test(file.getAttribute('download')) && web.target === '_blank'
      && web.getAttribute('href') === Calendar.google(name, Calendar.deadline(S.readGuide)) && /dates=\d{4}1209\/\d{4}1210$/.test(web.href));
    ok('일정 제목은 "캠페인 이름 · 리뷰 마감"뿐이고, 내 글과 가이드 글은 들어가지 않음',
      text.includes(`SUMMARY:${name} · 리뷰 마감\r\n`) && /DTSTART;VALUE=DATE:\d{4}1209\r\nDTEND;VALUE=DATE:\d{4}1210\r\n/.test(text)
      && !/DESCRIPTION|LOCATION|ATTENDEE|ORGANIZER/.test(text) && text.split('\r\n').length === 12
      && decodeURIComponent(web.href).includes(`text=${name} · 리뷰 마감&dates=`) && !text.includes(S.draft.slice(0, 12)));
  }
  const c3 = () => S.doc.conditions.find(c => c.id === 'c3');
  showGroup('result', 'kept');
  q('[data-edit="c3"]').click();
  ok('고치기를 누르면 그 조건의 값(횟수, 키워드)만 고치는 칸이 열림', !$('edit-c3').hidden && !!$('edit-c3-min')
    && !!$('edit-c3-keywords') && all('#edit-c3 input').length === 2);
  type($('edit-c3-min'), '-1');
  q('[data-save="c3"]').click();
  ok('잘못된 값은 받지 않음', c3().params.min === 4 && $('edit-c3').querySelector('.field-err').textContent !== '');
  type($('edit-c3-min'), '6');
  q('[data-save="c3"]').click();
  await settle();
  ok('고친 값으로 다시 점검하고 "고쳤어요"가 붙음', c3().params.min === 6
    && [...key('condition:c3').querySelectorAll('.tag')].some(t => t.textContent === '고쳤어요'));
  $('edit').click();
  await settle();
  type($('draft'), $('draft').value + '\n덧붙인 문장이에요.');
  await run();
  ok('원고를 고쳐 다시 점검해도 고친 값이 남음', c3() && c3().params.min === 6);
  q('[data-delete="c3"]').click();
  await settle();
  ok('조건을 지울 수 있음', !c3() && !key('condition:c3'));
  $('edit').click();
  await settle();
  await run();
  ok('지운 조건은 다시 점검해도 빠진 채로 남음', !c3());
  $('reset').click();
  await settle();
  await sample('sample-3');
  await pressCheck();
  const early = S.doc.conditions.find(c => c.countable && Number.isInteger(c.params.min) && c.source === 'rule');
  const earlySig = sig(early);
  q(`[data-edit="${early.id}"]`).click();
  type($(`edit-${early.id}-min`), '99');
  q(`[data-save="${early.id}"]`).click();
  await ready();
  const later = S.doc.conditions.find(c => sig(c) === earlySig);
  ok('코드가 읽은 조건을 먼저 고쳐도 가이드의 나머지가 온 뒤 고친 값이 남음', S.aiState === 'done' && later && later.params.min === 99);

  // ── 나머지 조건을 읽지 못하면: 코드 결과는 그대로, "다시 시도" ──
  const realExtract = Api.extract;
  Api.extract = async (g, o) => { if (o && o.ai) throw new Error('시간이 너무 오래 걸려서 멈췄어요. 다시 시도해 주세요.'); return realExtract(g, o); };
  $('reset').click();
  await settle();
  await run('sample-2');
  ok('가이드의 나머지를 읽지 못하면 먼저 읽은 결과는 그대로 두고 "다시 시도"가 나옴', S.view === 'result' && S.aiState === 'failed'
    && $('ai-failed').textContent.includes('가이드의 나머지를 읽지 못했어요') && !!$('retry-ai') && all('#notes .note-card').length > 0);
  Api.extract = realExtract;
  $('retry-ai').click();
  await ready();
  ok('다시 시도하면 나머지 조건을 이어 붙임', S.aiState === 'done' && !$('ai-failed') && S.doc.conditions.some(c => c.source !== 'rule'));

  // ── 발행된 글(보기 화면) 복사 (2026-11-29): 링크 카드는 "링크 카드 N개 (도메인)", 아래 태그가 접혀 있으면 태그를 직접 받아요 ──
  $('reset').click();
  await settle();
  const two = Api.scenarios.find(x => x.id === 'sample-2');
  type($('guide'), two.guide);
  const VIEWER = `<div class="se-viewer"><div class="se-main-container">`
    + `<div class="se-component se-text"><div class="se-module se-module-text"><p>발행된 글을 복사한 지어낸 글이에요. 녹차가 향긋했어요.</p></div></div>`
    + `<div class="se-component se-oglink"><div class="se-module se-module-oglink"><a class="se-oglink-info" href="${A}shop/1">`
    + `<strong class="se-oglink-title">예시 상품</strong><p class="se-oglink-url">example.invalid</p></a></div></div>`
    + `<div class="se-component se-image"><div class="se-module se-module-image"><video class="_gifmp4" data-gif-url="${A}m.gif"></video></div></div>`
    + `<div class="ad_slot"><iframe title="광고"></iframe></div></div></div>`
    + `<div class="tag_wrap"><ul><li><a href="${A}t1"><span>#</span>녹차</a></li><li><button class="tag_more">+10</button></li></ul></div>`;
  paste($('draft'), VIEWER, '발행된 글을 복사한 지어낸 글이에요.');
  await settle();
  ok('발행된 글 복사: 광고 칸은 동영상이 아니고, 링크 카드는 "링크 카드 N개 (도메인)"으로 보임',
    S.base.video_count === 0 && S.base.photo_count === 1 && $('draft-read').textContent.includes('사진 1장(GIF 1개 포함)')
    && $('draft-read').textContent.includes('링크 카드 1개 (example.invalid)')
    && JSON.stringify(S.base.tag_area) === '["#녹차"]');
  await pressCheck();
  await ready();
  ok('결과에도 "링크 카드 N개 (도메인)"이 보이고, 아래 태그가 접혀 있으면 "하단 태그는 직접 붙여 넣어 주세요"와 태그 칸을 보여 줌',
    S.view === 'result' && $('paste-line').textContent === 'GIF 1개 (사진 수에 포함) · 링크 카드 1개 (example.invalid)' && !!$('need-tags')
    && $('needs').textContent.includes('하단 태그는 직접 붙여 넣어 주세요'));

  // ── 결과 화면의 "이 가이드로 초안 만들기" (2026-12-05): 확인 창을 지나면 초안 결과 화면으로 가요. 처음 화면에는 "만든 초안 보기"가 생기고, 가이드를 고치면 한 줄을 남겨요 ──
  {
    $('reset').click();
    await settle();
    await run('sample-2');
    await settle();
    Draft.forget();
    const passAll = async () => {
      await until(() => !!$('product-ok'));
      if (!$('draft-product').value.trim()) type($('draft-product'), '지어낸 녹차');
      $('product-ok').click();
      await until(() => !!$('ban-ok-go'));
      $('draft-ban-ok').click();
      $('ban-ok-go').click();
      await until(() => !!$('ai-notice-ok') || !!$('draft-fail'));
      if ($('ai-notice-ok')) $('ai-notice-ok').click();
    };
    $('draft-go-result').click();
    const fromResult = await until(() => !!$('product-ask')) && S.view === 'result';
    await passAll();
    ok('결과 화면의 "이 가이드로 초안 만들기"는 확인 창을 하나씩 지난 뒤 초안 결과 화면을 보여 줌 (예시 모드는 만들 수 없다고 알려 줌)',
      fromResult && await until(() => S.view === 'draft' && !!$('draft-fail')) && !!$('draft-box') && $('draft-fail').textContent.includes('예시 모드'));
    $('back-input').click();
    await settle();
    const keptFields = S.view === 'input' && $('guide').value === S.guide && S.guide.length > 0 && $('draft').value.length > 0;
    $('draft-open').click();
    await settle();
    const reopened = S.view === 'draft' && !!$('draft-fail');
    $('back-input').click();
    await settle();
    ok('초안 결과 화면의 "입력으로 돌아가기"는 적은 가이드와 글을 그대로 두고, 처음 화면의 "만든 초안 보기"로 다시 열 수 있음', keptFields && reopened);
    type($('guide'), S.guide + '\n지어낸 한 줄');
    ok('가이드를 고치면 "만든 초안 보기" 대신 "가이드가 바뀌었어요" 한 줄이 보이고 보관함 칸은 그대로 있음', !$('draft-open') && $('vault').tagName === 'SECTION' && $('draft-stale').textContent === '가이드가 바뀌었어요. 다시 읽은 뒤 초안을 만들 수 있어요.');
    render();
    ok('화면을 다시 그려도 그 한 줄이 남음', !$('draft-open') && !!$('draft-stale'));
    $('clear-fields').click();
    type($('guide'), Api.scenarios.find(x => x.id === 'sample-2').guide);
    await pickDraft();
    await passAll();
    ok('읽지 않은 가이드로 초안 만들기를 고르면 가이드를 읽어 보관함에 넣은 뒤 확인 창을 띄우고 초안 결과 화면을 보여 줌',
      await until(() => !!$('draft-fail')) && S.view === 'draft' && !!S.campaign && PromPatchVault.get(S.campaign).guide === S.readGuide && !!$('draft-box') && !$('draft-stale'));
  }

  const local = location.protocol === 'file:' ? 'file:' : location.origin;
  ok('밖으로 나간 요청이 없음', performance.getEntriesByType('resource').every(e => e.name.startsWith(local)));
  } catch (why) {
    ok(`시험이 중간에 멈춤: ${why.message} (${checks.length}번째 확인 뒤) ${String(why.stack).split(/\n/).slice(1, 3).join(' ')}`, false);
  }

  console.log = realLog;
  const pass = checks.filter(c => c[1]).length;
  document.body.append(h('section', { id: 'selftest-report' },
    h('h2', { id: 'selftest', class: pass === checks.length ? 'ok' : 'bad', text: `자체 시험 ${pass}/${checks.length} 통과` }),
    h('ol', {}, checks.map(([name, good]) => h('li', { 'data-pass': String(good), text: `${good ? '통과' : '실패'}: ${name}` })))));
})();
