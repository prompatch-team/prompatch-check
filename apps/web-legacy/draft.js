// 초안. 가이드 항목 + (있으면) 말투 카드로 블로거가 고쳐 쓸 초안을 만들어요.
//
// - AI 말투 초안: 서버(ai/draft.py)가 만들어요. 경험·느낌·평가 문장은 블로거가 고쳐 쓸 예시예요. "[예시] "로 시작하고 노란색으로 보여요.
//   [예시] 표시는 서버의 코드가 붙여요 (가이드 안내 문장과 말투 카드의 인사·마무리만 빼고 모두). 복사한 글에도 남아요.
// - 가이드에 생성형 AI 금지 항목이 있는 캠페인도 AI 말투 초안을 만들어요. 고르면 금지로 본 가이드 문장과 함께 먼저 경고하고,
//   "알겠습니다"를 눌러야 만들어요 (2026-12-04 밤 카티 결정. 전에는 이런 캠페인에서 AI 없이 만드는 가이드 뼈대를 줬어요).
// - 2026-12-05 카티 결정: 초안 탭은 없어요. "점검하기"를 누르고 "초안 만들기"를 고르면 확인 창(confirm)이 하나씩 뜬 뒤 만들어요.
//   이 파일의 view는 만든 초안만 보여 줘요.
// - 메모가 없거나 모자라면 고쳐 쓸 예시를 [예시]로 표시해 제안하고, 블로거가 자기 경험으로 바꿔 쓰게 해요.
//   남은 예시 문장은 초안 점검에서 "고칠 것"으로 보여 주고(서버의 p9), 복사할 때도 한 줄 알려요.
// - 바꿀 곳 (2026-12-06 카티 결정): 초안 결과에서는 남은 [예시]를 "고칠 것"이 아니라 "바꿀 곳"으로 따로 보여 주고 문단으로 세요.
//   번호표와 왼쪽 띠는 문단마다 하나, 연한 노랑은 예시 문장에만 칠해요. 서버의 상태 값(p9는 빠짐)과 내 글 점검 결과의 "고칠 것"은 그대로예요.
// - 할 일 (2026-12-06 카티 결정): 초안 위에는 진행 줄 대신 남은 일을 칸으로 보여 줘요 (고칠 것, 예시 문장, 사진 자리, 직접 볼 것. 0인 것은 빼요).
//   복사 단추는 초안 위에 하나예요. 초안을 못 만들었으면 "다시 만들기"로 확인 창을 다시 지나지 않고 한 번 더 해요.
// - 경험 메모로 다듬기 (2026-12-06 카티 결정. 전에는 입력 화면의 접힌 메모 칸과 "더 다듬기" 단추): 메모는 초안 바로 아래에서만 받아요.
//   "메모로 다듬기"를 누를 때만 이 초안과 메모가 AI 서비스로 가요 (AI는 한 번). 메모와 맞는 예시 문장만 그 경험으로 바뀌고 [예시] 없이 나와요
//   (맞는지는 서버의 코드가 메모와 대조해서 정해요). 메모로 못 채운 자리는 [예시]로 남아요. 메모를 고쳐서 다시 다듬을 수 있어요.
//   처음 초안을 만들 때는 메모를 보내지 않아요.
// - 마지막 초안과 메모는 그 캠페인에 같이 둬요 (2026-12-06 카티 결정. 전에는 저장하지 않았어요). 기기 안에만 있고 캠페인과 같이 지워져요.
//   저장은 받은 도구(tools.keep)가 해요. 이 파일은 저장소를 몰라요. 캠페인을 다시 열면 app.js가 restore로 돌려줘요.
// - 네이버 화면에 자동으로 넣지 않아요. 블로거가 복사해서 직접 붙여 넣어요.
// - AI 기본법 제31조(투명성): 초안을 처음 만들 때 생성형 AI로 만든다고 먼저 알려요(한 번 보면 기억).
//   AI가 만든 초안에는 화면에 늘 "AI로 만든 초안이에요"를 붙여요. 복사한 글에는 그 줄을 넣지 않고(2026-12-01 카티 결정: 그대로 올리면
//   발행 글에 남아요), 복사 단추를 누를 때 "AI로 만든 초안을 복사했어요. 내 경험으로 고쳐 쓴 뒤 올려 주세요."라고 알려요.
// 상태(S)와 서버를 몰라요. 서버에 보내는 일과 복사, 생성형 AI 안내를 봤는지 기억하는 일은 받은 도구(tools)로만 해요.
// 로그인·유료 틀은 없어요 (2026-12-01에 되살리면서 뺐어요. 사용량은 서버가 IP 한도로 막아요).
'use strict';

const Draft = (() => {
  // 가이드가 생성형 AI를 막는지는 조건 목록의 ai_ban 칸으로만 알아요 (2026-12-03). 판단은 가이드를 읽는 서버 코드 한 곳(ai/extract.py)에서 해요.
  // 칸이 없는 옛 저장 캠페인은 화면이 채우지 않아요 (2026-12-04): AI 초안·제목을 청할 때 서버가 가이드 글로 판단하고, 금지면 그 칸을 돌려줘요
  const BAN_NO_QUOTE = '금지로 본 문장은 못 찾았어요. 가이드를 직접 봐 주세요.';     // 걸린 문장 없이 금지로 온 캠페인
  const EXAMPLE_MARK = '[예시] ';      // 예시 문장의 맨 앞 (ai/draft.py의 EXAMPLE_MARK)
  const EXAMPLE_NOTE = '내 경험으로 바꿔 쓸 예시 문장이에요';
  const KEYWORD_KEEP = '굵은 글자는 가이드 키워드예요. 바꿔 쓸 때도 남겨 주세요.';     // [예시] 안에 키워드가 있을 때 (2026-12-02 저녁)
  const AI_NOTICE = '이 기능은 생성형 AI(Claude)로 초안을 만들어요.';
  const AI_MARK = 'AI로 만든 초안이에요.';
  // AI 금지 캠페인의 초안 (2026-12-11 카티 결정): 위 줄 대신 이 경고를 보여 줘요. 서버의 금지 판단(초안 결과의 ai_banned)을 써요.
  // 그 칸이 없는 옛 저장 초안은 조건 목록의 ai_ban으로 봐요. "경고" 표시(data-level="warn")만 달고 색은 리릭님이 정해요
  const AI_BAN_MARK = '이 캠페인은 AI 사용을 막고 있어요. 초안은 참고만 하고 내 글로 다시 써 주세요.';
  const banMarked = (d, doc) => (typeof (d && d.ai_banned) === 'boolean' ? d.ai_banned : banned(doc));
  const aiMark = (d, doc, id = 'draft-ai-mark') => (banMarked(d, doc)
    ? h('p', { class: 'ai-mark', id, 'data-level': 'warn', role: 'note', text: AI_BAN_MARK }) : h('p', { class: 'ai-mark', id, text: AI_MARK }));
  const AI_COPIED = 'AI로 만든 초안을 복사했어요. 내 경험으로 고쳐 쓴 뒤 올려 주세요.';       // AI 초안을 복사할 때 띄우는 안내
  const examplesLeft = n => `예시 문장이 ${n}곳 남아 있어요. 내 경험으로 바꿔 주세요.`;      // 복사할 때 (be/engine.py의 p9와 같은 말)
  // 만든 초안, 진행 글자, 실패 까닭. 초안과 메모는 캠페인에도 둬요 (tools.keep)
  let made = null, busy = '', error = '';
  let memo = '';                       // 아래 막대에 적은 경험 메모
  let memoOpen = false, memoNode = null;      // 좁은 화면에서 메모 칸을 펴 뒀는지, 방금 그린 메모 막대 (view가 만들고 app.js가 memoBar()로 받아 화면 아래에 둬요)
  let said = null;                     // "메모로 다듬기" 옆에 띄울 한 줄 { text, bad }
  let turn = 0;                        // forget()마다 하나씩 올라요. AI를 부른 뒤 달라져 있으면 그새 다른 가이드·캠페인으로 간 것이라 받은 초안을 버려요
  const REFINING = '메모로 초안을 다듬고 있어요. 조금 걸려요.';
  // 글 길이 (2026-12-11 카티 결정): 서버가 가이드 글자 수(공백 빼고)보다 10% 넉넉하게 쓰고, 모자라면 한 번 이어 써요. 그래도 모자라면
  // "○자 모자라요" 옆의 "더 길게 쓰기"로 모자란 만큼만 이어 써요. 가이드에 글자 수가 없을 때만 길이를 골라요 (저장하지 않아요. 기본 1,000자)
  const SIZES = [1000, 1500, 2000];
  let size = SIZES[0];
  let grown = null;                    // "더 길게 쓰기" 옆에 띄울 한 줄 { text, bad }
  const GROWING = '모자란 만큼 이어 쓰고 있어요. 조금 걸려요.';
  // 가이드 확인 칸 (2026-12-04 카티 결정): AI 금지로 잡히지 않은 캠페인에서도, AI 초안·추천 제목을 만들기 전에 블로거가 가이드를 봤다고 눌러요.
  // 우리 판단이 금지를 놓칠 수 있어서예요. 이 캠페인을 보는 동안만 기억하고 저장하지 않아요 (다른 가이드·캠페인으로 가면 다시 눌러요)
  let banOk = false;
  const BAN_OK = '가이드에 AI 사용 금지가 없는지 확인했어요';
  // AI 금지 캠페인의 경고 (2026-12-04 밤 카티 결정): 금지로 잡힌 캠페인도 AI 초안·추천 제목을 막지 않아요. 단추를 누르면 금지로 본 가이드 문장과 함께
  // 먼저 경고하고, "알겠습니다"를 눌러야 만들어요. 누른 것은 이 캠페인을 보는 동안만 기억하고 저장하지 않아요 (다른 가이드·캠페인으로 가면 다시 물어요)
  let banAck = false;
  let nameOk = false;                  // 이 캠페인에서 제품 이름을 확인했는지 (저장하지 않아요)
  const BAN_WARN = '이 캠페인은 가이드가 AI 사용을 막고 있어요.';
  const BAN_WARN_MORE = 'AI로 만든 글은 가이드에 어긋날 수 있어요. 그래도 만들려면 눌러 주세요.';
  const MEMO_MAX = 1000;               // contracts/draft-request의 memo 한도
  const hasMemo = () => !!memo.trim();
  const memoPart = () => (hasMemo() ? { memo: Array.from(memo.trim()).slice(0, MEMO_MAX).join('') } : {});
  const MEMO_HELP = '좋았던 점, 아쉬운 점을 짧게 적어 주세요. 메모에 있는 경험만 [예시] 자리에 넣어요.';
  const MEMO_SENT = '누를 때만 이 초안과 메모가 AI 서비스(Anthropic)로 가요.';
  const MEMO_NONE = '남은 [예시] 문장이 없어요.';
  // 대가를 받지 않았다는 말 (2026-12-11 카티 결정): 메모에 있으면 메모 칸 아래에 알려요. 서버는 그 줄을 AI로 보내지 않고 초안에도 넣지 않아요.
  // 무늬는 서버(packages/draft/draft.py의 DENIAL)와 글자 그대로 같아요 (시험이 대조해요)
  const DENIAL = /내\s*돈\s*내\s*산|[내제]\s*돈\s*(?:을\s*)?(?:주고|내고|들여)\s*(?:직접\s*)?(?:산|샀|사|구매|구입|결제)|[내제]\s*돈\s*으로|(?:광고|협찬|체험단)\s*(?:이|가|은|는|도|글이|글은|글도)?\s*(?:절대\s*|전혀\s*)?(?:아님|아니|아닙|아닌)|(?:광고|협찬)\s*(?:은|는|도)?\s*(?:없|X|x|ㄴㄴ)|(?:광고|협찬|제공|대가)\s*(?:을|를|은|는|도)?\s*(?:전혀\s*)?(?:안\s*받|받지\s*(?:않|못)|받은\s*(?:게|것이|건)\s*아니)|대가\s*(?:가|는|도)?\s*없|사비로|자비로|직접\s*(?:구매|샀|사서)|구[매입]\s*(?:후기|리뷰|기)/;
  const DENIED = '협찬 글에는 이 말을 쓸 수 없어요. 초안에는 넣지 않아요.';
  const denialOf = text => { const m = DENIAL.exec(text || ''); return m ? `메모의 "${m[0].trim()}" · ${DENIED}` : ''; };

  const params = c => c.params || {};
  const of = (doc, type) => doc.conditions.filter(c => c.type === type && c.countable !== false);
  // 가이드에 글자 수 항목(min이나 max)이 하나라도 있으면 길이를 고르지 않아요 (서버의 length_items와 같아요)
  const hasLength = doc => !!doc && of(doc, 'length').some(c => Number.isInteger((c.params || {}).min) || Number.isInteger((c.params || {}).max));
  const sizePart = doc => (hasLength(doc) ? {} : { size });
  // "○자 모자라요"와 "더 길게 쓰기" (2026-12-11 카티 결정): 공백 뺀 목표(가이드 글자 수 × 1.1, 서버의 progress.goal)와 본문 글자 수(chars)로 정해요.
  // 가이드에 글자 수가 없으면 고른 길이 × 1.1이에요. "고칠 것" 칩은 지금처럼 가이드 조건대로(chars_short)예요.
  // chars가 없는 옛 초안은 가이드 조건대로 세요
  const goalOf = (doc, p) => (hasLength(doc) ? p.goal : size + Math.ceil(size / 10));
  const shortOf = (doc, d) => {
    const p = (d && d.progress) || {};
    if (typeof p.chars !== 'number') return p.chars_short || 0;
    const goal = goalOf(doc, p);
    return Number.isInteger(goal) ? Math.max(0, goal - p.chars) : 0;
  };

  // 제품 이름 칸 (#142, 2026-12-04): 초안과 추천 제목을 만들기 전에 제품·가게 이름을 확인받아요. 가이드에서 이름을 못 뽑으면 AI가 엉뚱한 이름을 지어낼 수 있어서예요.
  // 가이드의 "제품명:", "상품명:", "업체명:" 같은 줄 → 정한 이름 표기(이름 표기 항목) 차례로 찾아 채워 두고(AI는 부르지 않아요), 못 찾으면 적어야 만들어요.
  // 빈자리(○○)가 든 이름은 채우지 않아요. 적은 이름은 보관함 캠페인에 같이 두고(app.js), 초안·제목 요청에 실어요
  const PRODUCT_MAX = 60;              // contracts/draft-request의 product_name 한도
  const NAME_LINE = /^[\s\-*•·▶■□◆◇>#]*(?:[[(【]\s*(?:제품|상품|업체|매장|가게|브랜드|캠페인)\s*(?:명|이름)\s*[\])】]\s*[:：\-]?|(?:제품|상품|업체|매장|가게|브랜드|캠페인)\s*(?:명|이름)\s*[:：\-])[ \t]*(.+)$/m;
  const GUIDE_BLANK = /[○◯△□]{2,}|ㅇㅇ|(?<![A-Za-z])(?:OO|XX)(?![A-Za-z])/;     // ai/draft.py의 GUIDE_BLANK와 같아요
  const PRODUCT_HELP = '초안과 제목에는 이 이름만 써요. 가이드와 다르면 고쳐 주세요.';
  const PRODUCT_NEED = '가이드에서 이름을 못 찾았어요. 적어야 초안을 만들 수 있어요.';
  function guessProduct(guide, doc) {
    const line = String(guide || '').match(NAME_LINE);
    const named = ((doc && doc.conditions) || []).filter(c => c.type === 'exact_phrase').map(c => params(c).allowed);
    const pick = [line && line[1], ...named].map(s => (typeof s === 'string' ? s.trim().replace(/[\s.,·]+$/, '') : '')).find(s => s && !GUIDE_BLANK.test(s));
    return pick ? Array.from(pick).slice(0, PRODUCT_MAX).join('') : '';
  }
  const productPart = name => { const s = String(name || '').trim(); return s ? { product_name: Array.from(s).slice(0, PRODUCT_MAX).join('') } : {}; };
  // 이름 칸 하나 (확인 창 안에 들어가요). at: { product() 지금 이름, setProduct(이름, 저장할지) }. 비우면 창의 확인 단추가 꺼져요
  function productBox(id, at) {
    const help = h('p', { class: 'hint', id: `${id}-help`, text: at.product().trim() ? PRODUCT_HELP : PRODUCT_NEED });
    const input = h('input', { type: 'text', id, class: 'title-input', autocomplete: 'off', maxlength: String(PRODUCT_MAX),
      placeholder: '가게 이름이나 제품 이름', 'aria-describedby': `${id}-help` });
    input.value = at.product();
    input.addEventListener('input', () => { at.setProduct(input.value, false); help.textContent = input.value.trim() ? PRODUCT_HELP : PRODUCT_NEED; });
    input.addEventListener('change', () => at.setProduct(input.value, true));
    return h('div', { class: 'need product-name' }, h('label', { for: id, text: '제품·가게 이름' }), input, help);
  }

  // 가이드가 생성형 AI를 막는지: 조건 목록의 ai_ban 칸만 읽어요. 여기서 판단하지 않아요
  const banned = doc => !!(doc && doc.ai_ban && doc.ai_ban.banned === true);
  // 금지로 본 까닭 (결정 21): 걸린 가이드 문장
  function banReason(doc) {
    const q = banned(doc) ? (doc.ai_ban.quotes || []).find(x => x && typeof x.text === 'string' && x.text.trim()) : null;
    return !banned(doc) ? '' : q ? `금지로 본 까닭: "${q.text.trim()}"` : BAN_NO_QUOTE;
  }
  const textOf = draft => draft.blocks.map(b => b.text).join('\n\n');

  // 할 일 (2026-12-06 카티 결정. 전에는 "가이드 항목 N개 중 M개 반영 · 남은 일" 한 줄): 초안 결과의 progress와 left로 남은 일만 만들어요.
  // 2026-12-07 카티 결정: 초안 위의 칸이 아니라 초안 옆 목록 위의 칩이에요. 칩을 누르면 그 묶음만 보여요 (checkView).
  // 0인 것은 빼요. 고칠 것은 남은 예시(p9)를 뺀 개수이고, 글자 수가 모자라면 같은 칸에 붙여요. 다 됐다는 표시는 쓰지 않아요
  function todo(p, left = [], where = '') {
    const n = status => left.filter(x => x.status === status && x.rule_id !== 'p9').length;
    const short = p.chars_short ? `글 ${p.chars_short.toLocaleString()}자 더` : '';
    const list = [
      n('missing') || short ? { key: 'fix', do: '가이드에 맞게 고치기', what: [n('missing') ? `고칠 것 ${n('missing')}개` : '', short].filter(Boolean).join(' · ') } : null,
      p.examples ? { key: 'examples', do: '내 경험으로 바꾸기', what: where ? `바꿀 곳 ${where} · 예시 ${p.examples}곳` : `예시 문장 ${p.examples}곳` } : null,
      p.photos ? { key: 'photos', do: '사진 넣기', what: `사진 자리 ${p.photos}곳` } : null,
      n('hold') ? { key: 'look', do: '직접 확인하기', what: `직접 볼 것 ${n('hold')}개` } : null].filter(Boolean);
    return list.length ? list : [{ key: 'none', do: '할 일', what: '남은 일 없음' }];
  }
  // 초안을 점검한 결과와, 고르거나 고친 제목을 다시 본 결과(title_left)를 한 목록으로 봐요
  const leftOf = d => [...((d && d.left) || []), ...((d && d.title_left) || [])];
  // 서버에 보낼 초안 요청 (contracts/draft-request 0.7: 말투 카드와, 메모로 다듬을 때만 memo·previous, 이어 쓸 때 grow, 가이드에 글자 수가 없을 때 size)
  const requestOf = (card, more = {}) => ({ version: '0.7', style_card: card || null, ...more });

  // 가이드 키워드 (키워드 횟수 항목의 낱말. 긴 것부터 찾아요)
  const keywordsOf = doc => [...new Set(of(doc, 'keyword_count').flatMap(c => params(c).keywords || []).filter(w => typeof w === 'string' && w.trim()))]
    .sort((a, b) => b.length - a.length);
  // 예시 문장 하나: 노란색(mark), 그 안의 가이드 키워드는 굵게 (2026-12-02 저녁: 바꿔 쓰다 키워드를 지우지 않게)
  function exampleMark(text, words) {
    const at = words.length ? text.split(new RegExp(`(${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`)) : [text];
    return h('mark', { class: 'example', title: EXAMPLE_NOTE }, at.map(s => words.includes(s) ? h('strong', { class: 'keyword', text: s }) : s));
  }
  const keywordInExample = (draft, words) => draft.blocks.some(b => b.parts.some(p => p.example && words.some(w => p.text.includes(w))));

  // 바꿀 곳 (2026-12-06): 예시 문장이 든 문단마다 하나예요. 제목이 예시면 제목도 하나. 이름은 바로 위 소제목이에요
  const isHead = b => b.kind === 'text' && b.parts.length > 0 && b.parts.every(p => (p.from || []).includes('head'));
  // 제목과 그 안의 고칠 자리 (2026-12-06 밤 카티 결정): 고른 추천 제목의 고칠 자리(글귀)는 초안의 title_marks에 둬요.
  // 없는데 제목이 "[예시]"로 시작하면(서버가 경험·평가 말을 본 제목, 옛 초안) 제목 전체가 고칠 자리예요. 제목 칸에는 표시 글자 없이 보여 줘요
  function titleNow(draft) {
    const text = String(draft.title || '').replace(/^\[예시\]\s*/, '');
    const marks = (draft.title_marks || []).filter(p => p && text.includes(p));
    return { text, marks: marks.length ? marks : String(draft.title).startsWith(EXAMPLE_MARK) ? [text] : [] };
  }
  // 다듬거나 늘린 초안에 옮길 제목 쪽 칸. 기다리는 동안 제목이 바뀌었으면(고르기, 다시 보기) 지금 것을 써요
  const titlePart = d0 => {
    const d = made.draft, out = d.title === d0.title ? {} : { title: d.title };
    for (const k of ['title_marks', 'title_left', 'title_picks', 'title_mine']) if (d[k]) out[k] = d[k];
    return out;
  };
  // 블로거가 고르거나 고친 초안 제목 (없으면 null). title_mine이 없던 초안은 첫째와 다르면 고른 것으로 봐요
  function titleKept() {
    const d = made && made.draft, picks = (d && d.title_picks) || [];
    return picks.length && (d.title_mine || titleNow(d).text !== picks[0].text) ? titleNow(d) : null;
  }
  // 글 방향 추천을 다시 봐서 추천 제목이 바뀌었을 때 (2026-12-12 카티 결정): 고르거나 고친 제목은 그대로, 고르지 않았으면 새 첫째가 초안 제목이에요
  function retitle(tools, pick) {
    const d = made && made.draft, kept = titleKept(), picks = d && d.title_picks ? pick(kept) : [];
    if (!picks.length) return;
    made = { ...made, draft: { ...d, title_picks: picks, ...(kept ? {} : { title: picks[0].text, title_marks: picks[0].marks }) } };
    tools.keep(made.draft, memo);
    if (!kept) recheckTitle(tools, picks[0].text);
  }
  function places(draft) {
    const out = [];
    let head = '첫머리';
    if (titleNow(draft).marks.length) out.push({ n: 1, name: '제목', examples: 1, title: true });
    for (const b of draft.blocks) {
      if (isHead(b)) head = b.text;
      const k = b.parts.filter(p => p.example).length;
      if (k) out.push({ n: out.length + 1, name: head, examples: k, block: b });
    }
    return out;
  }
  // "8문단", "8문단과 제목", "제목"
  const placeSay = list => { const n = list.filter(p => !p.title).length, t = list.some(p => p.title); return n ? `${n}문단${t ? '과 제목' : ''}` : t ? '제목' : ''; };
  // 사진 자리: "[사진 1: 설명]" 블록마다 하나 (번호는 차례대로 코드가 세요)
  const PHOTO_AT = /^\[사진(?: \d+)?(?:: (.*))?\]$/;
  const photos = draft => draft.blocks.filter(b => b.kind === 'photo').map((b, i) => ({ n: i + 1, what: (PHOTO_AT.exec(b.text.trim()) || [])[1] || '', block: b }));
  // 번호표: 글과 오른쪽 목록에 같은 번호를 붙여요. 바꿀 곳은 노란 동그라미, 사진 자리는 회색 네모 (results.js의 번호표와 같은 모양 규칙)
  const BADGE = { ex: '바꿀 곳', photo: '사진 자리' };
  const badge = (kind, n, to) => h('button', { type: 'button', class: `n ${kind}`, 'data-go': `${kind}:${n}`,
    'aria-label': `${BADGE[kind]} ${n}번 ${to === 'list' ? '목록에서' : '글에서'} 보기`, text: String(n) });
  // 번호표를 누르면 같은 번호의 다른 쪽(글 ↔ 오른쪽 목록)으로 가서 한 번 반짝여요 (results.js의 flashAt). 이 화면 안에서만 움직여요
  function goBadge(e) {
    const b = e.target.closest('button.n[data-go]');
    const other = b && [...document.querySelectorAll(`button.n[data-go="${b.dataset.go}"]`)].find(x => x !== b);
    if (!other) return;
    if (typeof reveal === 'function') reveal(other);            // 가려진 묶음 안의 번호면 그 묶음을 먼저 보여 줘요 (2026-12-07)
    flashAt(other.parentElement, other);
  }

  // 초안 글: 문장을 글자로만 넣어요. 예시 문장은 노란색(mark)으로 ("[예시] " 글자도 그대로 보여요).
  // 2026-12-06: 예시가 든 문단에는 번호표와 왼쪽 띠, 소제목은 굵게, 사진·지도·동영상·링크 자리는 칩, 코드가 넣은 줄(협찬 문구·태그)은 회색 "그대로 둬요".
  // 인사나 메모와 맞는 문장은 예시와 한 문단에 있어도 칠하지 않아요. 복사하는 글(textOf)은 그대로예요
  function body(draft, words = []) {
    const at = new Map(places(draft).filter(p => p.block).map(p => [p.block, p.n]));
    const shot = new Map(photos(draft).map(p => [p.block, p]));
    return h('div', { class: 'draft-text', id: 'draft-text' }, draft.blocks.map(b => {
      if (b.kind === 'photo') return h('p', { class: 'draft-block photo spot', title: b.text }, badge('photo', shot.get(b).n, 'list'),
        shot.get(b).what ? `사진 자리 · ${shot.get(b).what}` : '사진 자리');
      if (b.kind !== 'text') return h('p', { class: `draft-block ${b.kind} spot`, text: b.text });
      const n = at.get(b), keep = b.fixed && !n;
      return h('p', { class: `draft-block text${n ? ' place' : ''}${isHead(b) ? ' head' : ''}${keep ? ' fixed' : ''}` },
        n ? [badge('ex', n, 'list'), ' '] : null,
        b.parts.length ? b.parts.map((p, i) => [i ? ' ' : null, p.example ? exampleMark(p.text, words) : p.text]) : b.text,
        keep ? h('small', { class: 'keep', text: '그대로 둬요' }) : null);
    }));
  }

  // 확인 창을 한 번에 하나씩 띄워요 (2026-12-05 카티 결정: 칸이 늘어나는 대신 가운데 뜨는 창으로). 초안·추천 제목·글 방향 추천이 같이 써요.
  // 1) 제품·가게 이름: 가이드에서 찾은 이름을 채워 두고, 이 캠페인을 보는 동안 한 번만 물어요 (적어야 다음으로 가요)
  // 2) AI 금지 캠페인이면 금지로 본 가이드 문장과 경고("알겠습니다"), 아니면 "가이드에 AI 사용 금지가 없는지 확인했어요"
  // 3) notice가 있으면(초안만) 생성형 AI 안내를 처음 한 번. 누른 것은 저장하지 않고 다른 캠페인으로 가면 다시 물어요 (안내를 본 것만 기기에 기억해요)
  // at: { product() 지금 이름, setProduct(이름, 저장할지) }. 모두 지나면 true, 하나라도 취소하면 false
  // notice.memo: 메모로 다듬을 때예요. 이 초안과 메모도 간다고 말해요
  // 금지 캠페인의 경고만 (2026-12-06 밤): 초안을 쓰기 전 독자 엔진을 돌릴 때도 써요 (서버가 금지로 새로 알려 줬을 때). 금지가 아니거나 이 캠페인에서 이미 알겠다고 했으면 바로 true
  async function warnBan(doc) {
    if (!banned(doc) || banAck) return true;
    const opener = document.activeElement && document.activeElement.id;
    if (!await modal({ id: 'ban-warn', title: BAN_WARN, lines: [banReason(doc), BAN_WARN_MORE], opener, ok: { label: '알겠습니다', id: 'ban-warn-ok' } })) return false;
    banAck = true;
    return true;
  }
  async function confirm(doc, at, notice = null) {
    const opener = document.activeElement && document.activeElement.id;
    if (!nameOk) {
      const ok = await modal({ id: 'product-ask', title: '제품·가게 이름을 확인해 주세요', lines: ['가이드와 다르면 고쳐 주세요.'], opener,
        body: [productBox('draft-product', at)], ok: { label: '이 이름으로', id: 'product-ok', on: () => !!at.product().trim() } });
      if (!ok) return false;
      at.setProduct(at.product(), true);
      nameOk = true;
    }
    if (banned(doc)) {
      if (!await warnBan(doc)) return false;
    } else if (!banOk) {
      const box = h('input', { type: 'checkbox', id: 'draft-ban-ok' });
      const ok = await modal({ id: 'ban-ok', title: '가이드를 한 번 봐 주세요', lines: ['AI 사용을 막는 가이드도 있어요.', '우리가 놓칠 수 있어서 직접 봐 주세요.'], opener,
        body: [h('label', { class: 'opt', for: 'draft-ban-ok' }, box, h('span', { text: BAN_OK }))], ok: { label: '확인', id: 'ban-ok-go', on: () => box.checked } });
      if (!ok) return false;
      banOk = true;
    }
    if (notice && !notice.seen()) {
      if (!await modal({ id: 'ai-notice', title: AI_NOTICE, lines: [notice.memo ? '가이드 항목과 말투 카드, 이 초안과 메모가 AI 서비스(Anthropic)로 가요.' : '가이드와 제품 이름, 말투 카드가 AI 서비스(Anthropic)로 가요.'],
        opener, ok: { label: '알겠어요', id: 'ai-notice-ok' } })) return false;
      await notice.see();
    }
    return true;
  }

  // AI 말투 초안: AI를 한 번 불러요. 확인 창(confirm)을 다 지난 뒤에 app.js가 불러요. 가이드 항목 가운데 셀 수 있는 것은 서버의 코드가 채워요
  // tools: { draft(request) → 초안 결과, event(name), product(), reader() 받은 글 방향 추천, redraw(), keep(초안, 메모) 캠페인에 두기 }
  const DRAFT_BUSY = '가이드에 맞춰 초안을 쓰고 있어요. 조금 걸려요.';
  const readerPart = tools => { const r = tools.reader && tools.reader(); return r ? { reader: r } : {}; };
  async function make(card, tools) {
    error = '';
    said = null;
    busy = tools.prepare ? '읽을 사람과 글 방향을 먼저 잡고 있어요.' : DRAFT_BUSY;
    tools.redraw();
    const mine = turn;
    try {
      // 독자 엔진을 먼저 돌리고 그 결과를 실어 만들어요 (2026-12-06 밤 카티 결정). 못 받으면 추천 없이 그대로 만들어요 (prepare는 실패를 던지지 않아요)
      if (tools.prepare) {
        await tools.prepare();
        if (mine !== turn) return;
        busy = DRAFT_BUSY;
        tools.redraw();
      }
      const reader = readerPart(tools);                // 받은 글 방향 추천을 같이 보냈는지는 만들 때 적어 둬요 (나중에 받아도 바뀌지 않게)
      // 추천 제목 셋도 보낼 때의 것을 초안에 둬요 (2026-12-11 감자님: 받는 동안이나 뒤에 카드를 다시 만들면 제목 칸과 번호표가 바뀌었어요)
      const picks = tools.titles ? tools.titles() : [];
      const got = await tools.draft(requestOf(card, { ...productPart(tools.product()), ...reader, ...sizePart(tools.doc && tools.doc()) }));
      if (mine !== turn) return;
      // 추천 제목의 첫째가 초안 제목이에요 (서버가 요청의 reader.title을 제목으로 써요). 그 제목의 고칠 자리를 같이 둬요
      made = { kind: 'ai', draft: picks.length ? { ...got, title_marks: picks[0].marks, title_picks: picks } : got, sentReader: !!reader.reader };
      tools.event('draft_make');
      tools.keep(made.draft, memo);
    } catch (why) {
      if (mine !== turn) return;
      error = why.message;
    }
    busy = '';
    tools.redraw();
  }

  // 초안 칸 (2026-12-05): 만든 초안, 만드는 중, 실패만 보여 줘요. 아무것도 없으면 null이에요.
  // 초안 결과 화면의 왼쪽이에요. 초안을 점검한 결과와 조언은 오른쪽 칸(checkView)에 따로 그려요
  // tools: make와 같고 + copy(text, button, done), ask() 메모로 다듬기 전의 확인 창
  function view(doc, card, tools) {
    memoNode = null;
    if (!made && !busy && !error) return null;
    const redraw = tools.redraw;
    // "메모로 다듬기" (2026-12-06 카티 결정): 누를 때만 AI를 한 번 불러요. 지난 초안과 메모를 보내고, 메모와 맞는 예시 문장만 바뀐 초안을 받아요.
    // 확인 창은 이 캠페인에서 아직 안 본 것만 떠요 (다시 연 캠페인의 금지 경고 등). 못 받으면 지난 초안을 그대로 보여 줘요.
    // 다듬는 동안에도 단추를 끄지 않아요 (초점을 잃지 않게 aria-disabled로만 알리고 누름은 무시해요)
    const refine = async () => {
      const d0 = made.draft;
      if (busy || !d0.examples) return;
      if (!hasMemo()) {
        said = { text: '메모를 먼저 적어 주세요.', bad: true };
        redraw();
        const area = document.getElementById('draft-memo-text');
        if (area) area.focus();
        return;
      }
      if (tools.ask && !await tools.ask()) return;
      said = null;
      busy = REFINING;
      redraw();
      const mine = turn;
      try {
        const got = await tools.draft(requestOf(card, { ...memoPart(), ...productPart(tools.product()), previous: { title: d0.title, blocks: d0.blocks } }));
        if (mine !== turn) return;
        // 제목은 지난 초안 그대로라 고칠 자리와 제목을 다시 본 결과도 그대로예요
        made = { ...made, draft: { ...got, ...titlePart(d0) } };
        // 메모와 맞는지는 서버의 코드가 지금 메모로만 봐요. 메모에서 지운 경험의 문장은 다시 [예시]가 돼요
        const plain = d => d.blocks.filter(b => b.kind === 'text' && !b.fixed).reduce((n, b) => n + (b.parts || []).filter(p => !p.example).length, 0);
        const added = plain(got) - plain(d0);
        said = { text: got.examples < d0.examples ? `예시 문장이 ${d0.examples}곳에서 ${got.examples}곳으로 줄었어요.`
          : got.examples > d0.examples ? `예시 문장이 ${d0.examples}곳에서 ${got.examples}곳으로 늘었어요. 메모에서 뺀 경험은 [예시]로 돌아가요.`
            // 예시 문장을 바꾸지 않고 새 문장으로 넣었으면 예시 수가 그대로예요 (2026-12-06 밤). 그때는 넣었다고 알려요
            : added > 0 ? `메모의 경험을 ${added}곳에 넣었어요. 예시 문장은 ${got.examples}곳 남아 있어요.`
              : `예시 문장이 ${got.examples}곳 남아 있어요. 메모를 더 적으면 더 바꿀 수 있어요.` };
        tools.keep(made.draft, memo);
      } catch (why) {
        if (mine !== turn) return;
        said = { text: why.message, bad: true };
      }
      busy = '';
      redraw();
    };
    // "더 길게 쓰기" (2026-12-11 카티 결정): 지금 초안(고른 제목과 메모로 쓴 문장 그대로)을 보내고, 모자란 만큼 새 문단만 받아요.
    // 서버가 새 문단을 마무리 문단 앞에 넣어요. 확인 창은 메모로 다듬기와 같아요. 못 받으면 지금 초안을 그대로 둬요
    const growMore = async () => {
      const d0 = made.draft;
      if (busy) return;
      if (tools.ask && !await tools.ask()) return;
      grown = null;
      busy = GROWING;
      redraw();
      const mine = turn;
      try {
        const got = await tools.draft(requestOf(card, { ...memoPart(), ...productPart(tools.product()), ...sizePart(doc), grow: true,
          previous: { title: d0.title, blocks: d0.blocks } }));
        if (mine !== turn) return;
        made = { ...made, draft: { ...got, ...titlePart(d0) } };
        const more = ((got.progress || {}).chars || 0) - ((d0.progress || {}).chars || 0);
        grown = { text: more > 0 ? `글을 ${more.toLocaleString()}자 늘렸어요. 새 문단은 마무리 앞에 넣었어요.` : '더 늘리지 못했어요. 한 번 더 눌러 주세요.' };
        tools.keep(made.draft, memo);
      } catch (why) {
        if (mine !== turn) return;
        grown = { text: why.message, bad: true };
      }
      busy = '';
      redraw();
    };
    const d = made && made.draft;
    // 글 길이 줄 (2026-12-11): 가이드에 글자 수가 없을 때만 길이를 고르고, 모자라면 "○자 모자라요" 옆에 "더 길게 쓰기"
    const lengthRow = () => {
      const short = shortOf(doc, d);
      let pick = null;
      if (!hasLength(doc)) {
        const select = h('select', { id: 'draft-size', class: 'paper-input' }, SIZES.map(n => h('option', { value: String(n), text: `${n.toLocaleString()}자` })));
        select.value = String(size);
        select.addEventListener('change', () => { size = Number(select.value); grown = null; redraw(); });
        pick = h('label', { class: 'draft-size', for: 'draft-size' }, '글 길이 ', select);
      }
      const asks = short > 0 ? [h('span', { class: 'hint', id: 'draft-short', text: `${short.toLocaleString()}자 모자라요` }),
        button(busy === GROWING ? '이어 쓰고 있어요' : '더 길게 쓰기', 'quiet', growMore, { id: 'draft-grow', 'aria-disabled': busy ? 'true' : null })] : [];
      const line = grown ? h('p', { class: grown.bad ? 'field-err' : 'hint copied', id: 'draft-grow-said', role: grown.bad ? 'alert' : 'status', text: grown.text }) : null;
      return pick || asks.length || line ? h('div', { class: 'draft-length', id: 'draft-length' }, pick, ...asks, line) : null;
    };
    // 복사하는 글은 초안 그대로예요 ("[예시]" 표시도 남아서 올리기 전에 눈에 띄어요. AI 표시 줄은 넣지 않아요).
    // 복사한 뒤 안내를 그 단추 가까이에 띄우고, 예시 문장이 남았으면 한 줄 더 알려요. 단추는 초안 위에 하나예요 (2026-12-06 카티 결정. 전에는 아래에도 있었어요)
    const copier = () => {
      const copied = h('p', { class: 'hint copied', id: 'draft-copied', role: 'status' });
      const still = h('p', { class: 'hint copied', id: 'draft-copied-examples', role: 'status' });
      const btn = button('복사', 'quiet', () => {
        tools.event('draft_copy');
        tools.copy(textOf(d), btn, '복사했어요');
        copied.textContent = AI_COPIED;
        if (d.examples) still.textContent = examplesLeft(d.examples);
      }, { id: 'draft-copy' });
      return [btn, copied, still];
    };
    const [topCopy, ...topSaid] = d ? copier() : [];
    const titled = d && places(d).find(p => p.title);
    const out = d && h('div', { class: 'draft-out', id: 'draft-out', 'data-kind': made.kind, onclick: goBadge },
      // 제목 (2026-12-06 밤 카티 결정): 추천 제목 셋 가운데 하나를 고르고 제목 칸에서 바로 고쳐요. 고른 제목이 초안 제목이고 복사할 제목이에요.
      // 고르면 다시 그려요 (바꿀 곳 수가 바뀌어요). 칸에서 고칠 때는 초점을 잃지 않게 다시 그리지 않고 그 캠페인에 두기만 해요
      h('div', { class: 'draft-title-row' }, h('div', { class: 'draft-title', id: 'draft-title' },
        h('div', { class: 'title-head' }, titled ? badge('ex', titled.n, 'list') : null, h('label', { for: 'draft-title-text', text: '제목' })),
        typeof titlePicker !== 'function' ? titleNow(d).text
          : titlePicker('draft-title', d.title_picks || (tools.titles ? tools.titles() : []), titleNow(d), { copy: tools.copy, change: (text, marks, picked) => {
            if (!text) return;
            made = { ...made, draft: { ...made.draft, title: text, title_marks: marks, title_mine: true } };
            tools.keep(made.draft, memo);
            if (picked) redraw();
            recheckTitle(tools, text);
          } })), topCopy),
      topSaid,
      lengthRow(),
      body(d, keywordsOf(doc)),
      keywordInExample(d, keywordsOf(doc)) ? h('p', { class: 'hint', id: 'draft-keyword-keep', text: KEYWORD_KEEP }) : null,
      h('p', { class: 'hint', text: '노란색 [예시] 문장은 내 경험으로 바꾸고, 복사한 글의 [사진] 표시는 사진을 넣은 뒤 지워 주세요.' }));
    // 경험 메모 칸 (2026-12-07 카티 결정: 초안 화면의 아래 막대. 12/6에는 초안 바로 아래였어요). 적은 메모는 칸을 떠날 때 이 캠페인에 같이 둬요.
    // 좁은 화면에서는 "메모 적고 다듬기" 단추로 펴요 (화면을 다시 그리지 않고 펴서 초점이 그대로예요). 넓은 화면에서는 늘 펴져 있어요
    const memoBox = () => {
      const toggle = e => {
        memoOpen = !memoOpen;
        e.currentTarget.setAttribute('aria-expanded', String(memoOpen));
        e.currentTarget.closest('.draft-memo').toggleAttribute('data-open', memoOpen);
        if (typeof watchBar === 'function') watchBar();        // 막대 높이가 바뀌었어요: 자리로 갈 때 멈추는 여백을 바로 맞춰요 (app.js)
        if (memoOpen) area.focus();
      };
      const area = h('textarea', { id: 'draft-memo-text', class: 'paper-input memo-input', spellcheck: 'false', maxlength: String(MEMO_MAX),
        'aria-describedby': 'draft-memo-help draft-memo-denial draft-memo-said', placeholder: '맛있었음, 직원 친절, 주차 불편' });
      area.value = memo;
      const denial = h('p', { class: 'field-err', id: 'draft-memo-denial', role: 'alert', text: denialOf(memo) });
      area.addEventListener('input', () => { memo = area.value; const now = denialOf(memo); if (denial.textContent !== now) denial.textContent = now; });
      area.addEventListener('change', () => tools.keep(made.draft, memo));
      const off = !!busy || !d.examples;
      return h('section', { class: 'bar draft-memo', id: 'draft-memo', 'aria-labelledby': 'draft-memo-title', 'data-open': memoOpen },
        button('메모 적고 다듬기', 'quiet memo-toggle', toggle, { id: 'draft-memo-toggle', 'aria-expanded': String(memoOpen), 'aria-controls': 'draft-memo-body' }),
        h('div', { class: 'draft-memo-body', id: 'draft-memo-body' },
          h('div', { class: 'draft-memo-field' },
            h('h3', { id: 'draft-memo-title' }, h('label', { for: 'draft-memo-text', text: '내 경험·느낌 메모' })),
            h('p', { class: 'hint', id: 'draft-memo-help', text: MEMO_HELP }),
            area, denial),
          h('div', { class: 'draft-memo-go' },
            button(busy === REFINING ? '다듬고 있어요' : '메모로 다듬기', 'primary', refine, { id: 'draft-memo-go', 'aria-disabled': off ? 'true' : null, 'aria-describedby': 'draft-memo-sent' }),
            h('p', { class: 'hint', id: 'draft-memo-sent', text: d.examples ? MEMO_SENT : MEMO_NONE }),
            h('p', { class: said && said.bad ? 'field-err' : 'hint copied', id: 'draft-memo-said', role: said && said.bad ? 'alert' : 'status', text: said ? said.text : '' }))));
    };
    memoNode = d ? memoBox() : null;
    // 못 만들었을 때 (2026-12-06): "다시 만들기"로 입력 화면에 돌아가지 않고 한 번 더 해요. 이미 본 확인 창은 다시 뜨지 않아요 (app.js의 retry)
    const retry = error && !made && !busy && tools.retry ? button('다시 만들기', 'quiet', tools.retry, { id: 'draft-retry' }) : null;
    const box = h('section', { class: 'draft-box', id: 'draft-box', 'aria-labelledby': 'draft-box-title', tabindex: '-1' },
      h('div', { class: 'draft-box-head' },
        h('h2', { id: 'draft-box-title', text: banned(doc) ? '초안 · 이 캠페인은 AI 사용이 금지돼 있어요' : '초안' }),
        d ? aiMark(d, doc) : null,
        topCopy, topSaid),
      busy && h('p', { class: 'banner reading', id: 'draft-busy', role: 'status', text: busy }),
      // 처음 만드는 동안에는 빈 글 모양을 보여 줘요 (2026-12-06. 멈춘 것처럼 보이지 않게). 꾸밈이라 읽어 주지 않아요
      busy && !made ? h('div', { class: 'waiting', id: 'draft-waiting', 'aria-hidden': 'true' }, Array.from({ length: 9 }, () => h('span'))) : null,
      error && h('p', { class: 'field-err', id: 'draft-fail', role: 'alert', text: error }),
      retry,
      out,
      (made ? made.sentReader : !!readerPart(tools).reader) ? h('p', { class: 'hint', id: 'draft-reader', text: '글 방향 추천(읽을 사람·고를 이유·제목·글 꼴)도 같이 보냈어요.' })
        : tools.readerNote && tools.readerNote() ? h('p', { class: 'hint', id: 'draft-reader-off', role: 'status', text: tools.readerNote() }) : null);
    return box;                                  // 메모 칸은 아래 막대에 있어요 (memoBar. 2026-12-07)
  }

  // 제목 다시 점검 (2026-12-06 밤 카티 결정): 추천 제목의 둘째·셋째를 고르거나 제목을 직접 고치면 제목 쪽만 다시 봐요
  // (메인 키워드, 막는 말, 가이드의 금지어). 서버의 코드가 보고 AI는 부르지 않아요. 걸린 것은 초안의 title_left에 두고 "고칠 것"·"직접 볼 것"에 같이 보여 줘요.
  // 달라졌을 때만 다시 그려요 (쓰던 칸의 초점은 되돌려요). 못 받았거나 그 사이 제목이 또 바뀌었으면 그대로 둬요
  async function recheckTitle(tools, text) {
    if (!tools.checkTitle) return;
    const items = await tools.checkTitle(text);
    if (!items || !made || !made.draft || titleNow(made.draft).text !== text) return;
    if (JSON.stringify(items) === JSON.stringify(made.draft.title_left || [])) return;
    made = { ...made, draft: { ...made.draft, title_left: items } };
    tools.keep(made.draft, memo);
    const at = document.activeElement, id = at && at.id;
    tools.redraw();
    const again = id && document.getElementById(id);
    if (again && again !== at) again.focus();
  }

  // 초안 결과 화면의 오른쪽 (2026-12-05): 초안을 그대로 점검한 결과(초안 결과의 left)와 검색 조언. 새로 서버를 부르지 않아요.
  // 2026-12-07 카티 결정: 남은 일이 칩이에요 (0인 것은 빼요). 칩을 누르면 그 묶음만 보여요. reader: 글 방향 추천 카드 (app.js가 만들어 넘겨요. "추천" 묶음에 들어가요)
  function checkView(tools, reader = null) {
    if (!made) return [reader];
    const d = made.draft, redraw = tools.redraw;
    // 초안을 점검기로 본 결과 (초안 결과의 left): 잘 지킨 것이 아닌 항목만 보여 줘요. 다 됐다는 표시는 쓰지 않아요
    const left = leftOf(d), of = status => left.filter(x => x.status === status);
    // 숫자를 우리가 정한 항목에는 결과 화면과 같은 이름표를 붙여요 (results.js의 묶음 규칙. 개수는 결과 화면처럼 상태로 세요)
    const ours = x => x.rule_id && typeof basisGroup === 'function' && basisGroup('principle', x) === 'ours' ? h('span', { class: 'hint', text: ' · 참고 (우리 기준)' }) : null;
    // 묶음 이름(고칠 것·직접 확인할 것 등)은 묶음 제목에만 써요. 항목 앞에 붙이지 않아요 (2026-12-08 카티 결정)
    const item = x => h('li', { 'data-status': x.status, 'data-rule': x.rule_id || null },
      h('strong', { text: x.label }), ours(x), h('br'), x.note);
    // 직접 확인할 것 (2026-12-06): 점검 결과 화면처럼 한 줄로 접고, 같은 말을 하는 항목은 묶어서 그 말을 한 번만 써요 (results.js의 sameNote). 항목 이름은 하나하나 그대로예요.
    // 묶음 이름("같은 말 N개")은 쓰지 않고 그 말 한 번과 항목 이름만 보여 줘요 (2026-12-10)
    const same = list => {
      if (list.length === 1) return item(list[0].r);
      const exact = list.every(e => e.r.note === list[0].r.note);
      return h('li', { class: 'same-note', 'data-status': 'hold' },
        exact ? list[0].r.note : splitNote(list[0].r.note).head[0],
        h('ul', { class: 'same-labels' }, list.map(e => h('li', { 'data-rule': e.r.rule_id || null }, e.r.label, ours(e.r), exact ? null : [h('br'), h('span', { class: 'hint', text: e.r.note })]))));
    };
    // 차례 (2026-12-06): 고칠 것(있을 때만, 빨강) → 바꿀 곳 → 사진 자리 → 직접 볼 것. 남은 [예시](p9)는 고칠 것이 아니라 바꿀 곳에서 문단으로 보여 줘요
    // 네 묶음 (2026-12-08 카티 결정, results.js의 checkGroup): 초안 점검의 항목에는 조건 번호가 없어서 이름으로 조건을 찾아요
    const conds = ((tools.doc && tools.doc()) || {}).conditions || [];
    const groupOf = x => (typeof checkGroup === 'function' ? checkGroup(x, conds) : 'look');
    const miss = of('missing').filter(x => x.rule_id !== 'p9'), holds = of('hold');
    const photoHolds = holds.filter(x => groupOf(x) === 'photo'), polish = holds.filter(x => groupOf(x) === 'polish');
    const look = holds.filter(x => !photoHolds.includes(x) && !polish.includes(x));
    const where = places(d), shots = photos(d);
    // 초안 아래 조언 (2026-12-02 밤): 초안을 점검한 결과의 조언 카드. 제안 제목은 누르면 위 제목과 바꿔요(이 화면 안에서만)
    // "더 많이 눌리게" 카드는 숨겨요 (2026-12-05 카티 결정, 결과 화면과 같아요. 클릭률 서브 엔진으로 옮길 후보). 서버 카드는 그대로예요
    const advice = (d.advice || []).filter(a => a.group === 'search');
    const tips = advice.length ? h('details', { class: 'fold draft-advice', id: 'draft-advice' },
        h('summary', { text: `검색에 잘 뜨게 조언 ${advice.length}개` }),
        h('p', { class: 'hint', text: typeof ADVICE_LINE === 'string' ? ADVICE_LINE : '' }),
        h('ul', { class: 'tip-list' }, advice.map(a => h('li', { class: 'tip', 'data-advice': a.kind },
          h('strong', { text: a.label }), ' ', h('span', { class: 'hint', text: a.grade === 'A' ? 'A · 네이버 안내' : 'C · 업계 글' }), h('br'), a.note,
          typeof suggestBox === 'function' ? suggestBox(a, (t, btn) => {
            if (t.suggest.field === 'title') { made = { ...made, draft: { ...d, title: t.suggest.text, title_marks: [] } }; tools.keep(made.draft, memo); redraw(); recheckTitle(tools, t.suggest.text); }
            else tools.copy(t.suggest.text, btn, '복사했어요');
          }) : null)))) : null;
    if (!Array.isArray(d.left)) return [reader, tips];
    // 묶음: 고칠 것 / 바꿀 곳 / 사진 자리 / 사진에서 확인할 것 / 직접 확인할 것 / 더 다듬기 / 추천. 칩의 말은 할 일(todo)과 같아요 (글자 수가 모자라면 "고칠 것"에 붙어요)
    const says = Object.fromEntries(todo(d.progress, leftOf(d), placeSay(where)).map(t => [t.key, t.what]));
    const groups = [
      miss.length || says.fix ? ['fix', says.fix || `고칠 것 ${miss.length}개`, 'has-fix',
        h('h3', { class: 'fix-head', id: 'draft-fix-title', text: miss.length ? `고칠 것 ${miss.length}개` : says.fix }),
        miss.length ? h('ul', { class: 'draft-left', id: 'draft-fix' }, miss.map(item)) : null] : null,
      where.length ? ['examples', says.examples || `바꿀 곳 ${placeSay(where)}`, '',
        h('h3', { id: 'draft-places-title', text: `바꿀 곳 ${placeSay(where)} · 예시 문장 ${d.examples}곳` }),
        h('p', { class: 'hint', text: '노란 번호가 붙은 곳이에요. 내 경험으로 바꿔 써 주세요.' }),
        h('ol', { class: 'place-list', id: 'draft-places' }, where.map(p => h('li', {}, badge('ex', p.n, 'text'), ` ${p.name}${p.title ? '' : ` · 예시 ${p.examples}곳`}`)))] : null,
      shots.length ? ['photos', `사진 자리 ${shots.length}곳`, '', h('section', { id: 'draft-photos', 'aria-labelledby': 'draft-photos-title' },
        h('h3', { id: 'draft-photos-title', text: `사진 자리 ${shots.length}곳` }),
        h('ol', { class: 'place-list' }, shots.map(s => h('li', {}, badge('photo', s.n, 'text'), ` ${s.what || '사진'}`))))] : null,
      photoHolds.length ? ['photo-check', `사진에서 확인할 것 ${photoHolds.length}개`, '', h('section', { id: 'draft-photo-check', 'aria-labelledby': 'draft-photo-check-title' },
        h('h3', { id: 'draft-photo-check-title', text: `사진에서 확인할 것 ${photoHolds.length}개` }),
        h('ul', { class: 'draft-left' }, sameNote(photoHolds.map(r => ({ r }))).map(same)))] : null,
      look.length ? ['look', `직접 확인할 것 ${look.length}개`, '', h('section', { id: 'draft-look', 'aria-labelledby': 'draft-look-title' },
        h('h3', { id: 'draft-look-title', text: `직접 확인할 것 ${look.length}개` }),
        h('ul', { class: 'draft-left' }, sameNote(look.map(r => ({ r }))).map(same)))] : null,
      polish.length ? ['polish', `더 다듬기 ${polish.length}개`, '', h('section', { id: 'draft-polish-list', 'aria-labelledby': 'draft-polish-title' },
        h('h3', { id: 'draft-polish-title', text: `더 다듬기 ${polish.length}개` }),
        h('p', { class: 'hint', text: '가이드 항목이 아니에요. 우리 기준으로 본 참고예요.' }),
        h('ul', { class: 'draft-left' }, sameNote(polish.map(r => ({ r }))).map(same)))] : null,
      reader || tips ? ['rec', '추천', '', reader, tips] : null].filter(Boolean);
    const todoLeft = groups.some(([id]) => id !== 'rec');
    // "초안을 그대로 점검한 결과예요" 줄은 맨 위에 한 번만 둬요 (2026-12-10. 전에는 점검 묶음마다 붙였어요)
    const checked = h('p', { class: 'hint draft-checked', text: '초안을 그대로 점검한 결과예요. 글을 채운 뒤 "점검하기"로 한 번 더 확인해 주세요.' });
    return [h('section', { class: 'side-group draft-check', id: 'draft-check', 'aria-labelledby': 'draft-check-title', onclick: goBadge },
      h('h2', { id: 'draft-check-title', class: 'offscreen', text: '초안을 점검한 결과' }),      // 보이는 제목은 뺐어요 (2026-12-07: 칸 전체가 그 결과라서요. 묶음 아래 안내 줄이 같은 말을 해요)
      todoLeft ? null : h('p', { class: 'hint', text: '고칠 것과 직접 확인할 것이 없어요.' }), checked,
      groupChips('draft', '남은 일', groups.map(([id, label, cls]) => ({ id, label, cls }))),
      groups.map(([id, , , ...kids]) => groupPanel('draft', id, kids)))];
  }

  return { EXAMPLE_MARK, AI_MARK, AI_BAN_MARK, banMarked, aiMark, AI_COPIED, MEMO_MAX, PRODUCT_MAX, guessProduct, productBox, productPart, banned, banReason, BAN_OK, banOk: () => banOk, BAN_WARN,
    banAck: () => banAck, textOf, todo, places, placeSay, requestOf, confirm, warnBan, named: () => nameOk, make, view, checkView, memoBar: () => memoNode, memo: () => memo, has: () => !!(made || busy || error), examplesLeft,
    current: () => (made ? made.draft : null), titleKept, retitle,
    titleText: d => titleNow(d).text,                 // 초안 제목 ("[예시]" 표시 없이). "이 초안으로 점검"이 제목 칸에 넣어요 (2026-12-11)      // 지금 보이는 초안 (다듬은 것도). 글 방향 추천의 미리보기 줄이 따라가요 (2026-12-10)
    // forget(): 다른 가이드·캠페인으로 가면 화면의 초안과 메모, 확인한 것을 잊어요. 캠페인에 둔 것은 그대로예요
    forget() { turn += 1; made = null; error = ''; busy = ''; memo = ''; said = null; grown = null; banOk = false; banAck = false; nameOk = false; },
    // restore(): 캠페인에 둔 마지막 초안과 메모를 다시 보여 줘요 (app.js가 캠페인을 열 때 불러요. 모양은 vault.js가 봐요)
    restore(saved) { if (saved && saved.result) { made = { kind: 'ai', draft: saved.result, sentReader: false }; memo = saved.memo || ''; } } };
})();
