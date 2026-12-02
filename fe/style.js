// 말투 카드. 블로거의 본인 글 몇 개에서 말투 특징만 코드로 세요 (AI를 부르지 않아요).
//
// - 상태(S)와 서버(Api)와 화면(DOM)을 몰라요. 받은 글자만 봐요. 그래서 원문은 이 기기 밖으로 나가지 않아요.
// - 카드에는 숫자와 짧은 조각만 남아요: 어미 버릇, 문장 길이, 이모지·ㅋㅋ·느낌표, 자주 쓰는 짧은 표현, 문단 방식,
//   사진 사이 글 길이, 인사·마무리(여러 글에 똑같이 나온 첫 줄·끝 줄만). 길이 한도(PHRASE, LINE)로 긴 문장은 못 들어가요.
// - 받는 글은 analyze.js가 만든 본문 글자예요. 사진·동영상·지도 자리는 "[사진]" 같은 한 줄로 와요.
// - 제목 습관 (2026-12-02 카티 결정): 붙여 넣은 글에 제목이 있으면 제목에서 습관만 모아요. 대괄호를 쓴 비율, 이모지를 쓴 비율,
//   정해 둔 구분 기호(TITLE_SEPARATORS)와 정해 둔 끝맺음(TITLE_TAILS) 가운데 쓴 것만 남겨요. 제목 글자는 카드에 남지 않아요.
'use strict';

const Style = (() => {
  const VERSION = '0.5';
  const PHRASE = 12, PHRASES = 10;     // 자주 쓰는 표현: 한 개 12자까지, 10개까지
  const LINE = 30;                     // 인사·마무리: 30자까지
  const ENDINGS = 5, TAILS = 3;        // 어미 버릇: 끝 두 글자는 5개까지, 끝 한 글자는 3개까지
  const PLACE = new Set(['[사진]', '[동영상]', '[지도]']);
  // 제목 습관으로 모으는 것 (정해 둔 목록 안에서만). "내돈내산" 같은 말도 습관으로는 모으지만, 협찬 글 초안에는 쓰지 않아요 (ai/draft.py가 막아요)
  const TITLE_SEPARATORS = ['|', '·', ':', '/', '~', '-'];
  const TITLE_TAILS = ['솔직 후기', '솔직 리뷰', '내돈내산', '후기', '리뷰', '방문기', '사용기', '체험기', '다녀왔어요', '추천'];
  const EMOJI = /\p{Extended_Pictographic}/gu;
  const median = a => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : Math.round((s[m - 1] + s[m]) / 2); };
  const per100 = (n, total) => (total ? Math.round(n * 100 / total) : 0);
  const count = (s, re) => (s.match(re) || []).length;
  const cut = (s, n) => Array.from(String(s || '').trim()).slice(0, n).join('');
  const top = (map, n) => Object.entries(map).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).slice(0, n);
  const shares = (map, total, n, min) => top(map, n).map(([form, c]) => ({ form, share: Math.round(c * 100 / total) / 100 })).filter(e => e.share >= min);
  const hangul = w => (w.match(/[가-힣]+/) || [''])[0];

  // 글 → 문단(빈 줄, 사진 자리로 나뉜 덩어리)마다의 문장들. 태그만 있는 줄과 주소 줄은 말투가 아니라서 빼요
  function blocks(text) {
    const out = [[]];
    for (const raw of String(text || '').replace(/\r\n?/g, '\n').split('\n')) {
      const line = raw.trim();
      if (!line || PLACE.has(line)) { if (out[out.length - 1].length) out.push([]); continue; }
      if (/^(#[^\s#]+\s*)+$/.test(line) || /^https?:\/\/\S+$/.test(line)) continue;
      out[out.length - 1].push(...line.split(/(?<=[.!?…~]|ㅋ{2,}|ㅎ{2,})\s+/).map(s => s.trim()).filter(s => Array.from(s).length >= 2));
    }
    return out.filter(b => b.length);
  }
  // 문장 끝 두 글자 (끝의 문장 부호, 이모지, ㅋㅋ는 떼고). 한글로 끝나지 않으면 null
  function ending(sentence) {
    const word = sentence.replace(/[^가-힣]+$/u, '').split(/\s+/).pop() || '';
    const tail = (word.match(/[가-힣]+$/) || [''])[0];
    return tail ? tail.slice(-2) : null;
  }
  // 사진과 사진 사이의 글자 수 (띄어쓰기 빼고)
  function betweenPhotos(text) {
    const parts = String(text || '').split('\n').reduce((acc, l) => { if (l.trim() === '[사진]') acc.push(''); else acc[acc.length - 1] += l; return acc; }, ['']);
    return parts.slice(1, -1).map(p => Array.from(p.replace(/\s/g, '')).length);
  }

  // 글 하나에서 센 것 (숫자와 낱말 표. 카드를 만들 때와, 초안이 카드와 얼마나 다른지 볼 때 써요)
  function measure(text) {
    const bs = blocks(text), all = bs.flat();
    const ends = {}, tails = {}, emojis = {}, words = {};
    for (const s of all) {
      const e = ending(s);
      if (e) { ends[e] = (ends[e] || 0) + 1; tails[e.slice(-1)] = (tails[e.slice(-1)] || 0) + 1; }
      for (const m of s.match(EMOJI) || []) emojis[m] = (emojis[m] || 0) + 1;
      for (const w of s.split(/\s+/).map(hangul).filter(w => w.length >= 2 && w.length <= 6)) words[w] = (words[w] || 0) + 1;
    }
    const joined = all.join('\n');
    const lines = String(text || '').split('\n').map(l => l.trim()).filter(l => l && !PLACE.has(l));
    return { sentences: all.length, ends, tails, emojis, words, lengths: all.map(s => Array.from(s).length), blocks: bs.map(b => b.length),
      between: betweenPhotos(text), firstLine: lines[0] || '', lastLine: lines[lines.length - 1] || '',
      marks: { emoji: count(joined, EMOJI), laugh: count(joined, /ㅋ{2,}|ㅎ{2,}/g), exclaim: count(joined, /!/g), tilde: count(joined, /~/g), cry: count(joined, /[ㅠㅜ]+/g),
        period: all.filter(s => /\.$/.test(s.replace(EMOJI, '').trim())).length } };      // 마침표로 끝난 문장 수 (끝의 이모지는 떼고 봐요)
  }

  // 인사·마무리: 글 두 개 이상에서 똑같이 나온 첫(끝) 줄만 남겨요. 한 번만 쓴 줄은 그 글의 내용이라 남기지 않아요
  function repeated(lines) {
    const seen = {};
    for (const l of lines.filter(Boolean)) seen[l] = (seen[l] || 0) + 1;
    const hit = top(seen, 1)[0];
    return hit && hit[1] >= 2 ? hit[0] : '';
  }

  // 제목들 → 제목 습관 (없으면 null). 글 절반 이상(1개면 그 1개)에 나온 구분 기호·끝맺음만 남겨요
  function titleHabits(titles) {
    const ts = (Array.isArray(titles) ? titles : []).map(s => String(s || '').replace(/\s+/g, ' ').trim()).filter(Boolean);
    if (!ts.length) return null;
    const need = Math.max(1, Math.ceil(ts.length / 2)), share = n => Math.round(n * 100 / ts.length) / 100;
    const bare = s => s.replace(EMOJI, '').replace(/[\s.!~]+$/u, '');
    return cleanTitle({
      made_from: ts.length,
      bracket: share(ts.filter(s => /[\[【]/.test(s)).length),
      emoji: share(ts.filter(s => count(s, EMOJI) > 0).length),
      separators: TITLE_SEPARATORS.filter(sep => ts.filter(s => s.includes(` ${sep} `) || (sep === '|' && s.includes('|'))).length >= need),
      tails: TITLE_TAILS.filter(w => ts.filter(s => bare(s).endsWith(w)).length >= need).filter((w, i, all) => !all.some(o => o !== w && o.endsWith(w) && o.length > w.length)),
    });
  }
  function cleanTitle(h) {
    if (!h || typeof h !== 'object') return null;
    const ratio = v => Math.min(1, Math.max(0, Math.round((Number(v) || 0) * 100) / 100));
    const n = Number.isFinite(Number(h.made_from)) && Number(h.made_from) > 0 ? Math.round(Number(h.made_from)) : 0;
    if (!n) return null;
    return { made_from: n, bracket: ratio(h.bracket), emoji: ratio(h.emoji),
      separators: (Array.isArray(h.separators) ? h.separators : []).filter(s => TITLE_SEPARATORS.includes(s)).slice(0, 3),
      tails: (Array.isArray(h.tails) ? h.tails : []).filter(s => TITLE_TAILS.includes(s)).slice(0, 3) };
  }

  // 한도를 넘는 값은 잘라요. 블로거가 카드를 고친 뒤와, 초안 요청에 싣기 전에 한 번 더 거쳐요
  function clean(card) {
    const num = v => (Number.isFinite(Number(v)) && Number(v) >= 0 ? Math.round(Number(v)) : 0);
    const list = (v, n, len) => [...new Set((Array.isArray(v) ? v : []).map(s => cut(s, len)).filter(Boolean))].slice(0, n);
    const forms = (v, n) => (Array.isArray(v) ? v : []).map(e => ({ form: cut(e.form, 4), share: Math.min(1, Math.max(0, Number(e.share) || 0)) }))
      .filter(e => e.form).slice(0, n);
    const m = card.marks || {};
    return {
      version: VERSION, made_from: num(card.made_from), sentences: num(card.sentences),
      endings: forms(card.endings, ENDINGS), tails: forms(card.tails, TAILS),
      sentence_length: { median: num((card.sentence_length || {}).median) },
      paragraph: { sentences_median: num((card.paragraph || {}).sentences_median) },
      between_photos: { chars_median: (card.between_photos || {}).chars_median == null ? null : num(card.between_photos.chars_median) },
      marks: { emoji_per_100: num(m.emoji_per_100), laugh_per_100: num(m.laugh_per_100), exclaim_per_100: num(m.exclaim_per_100),
        tilde_per_100: num(m.tilde_per_100), cry_per_100: num(m.cry_per_100), favorite_emoji: list(m.favorite_emoji, 3, 2),
        // 2026-12-02 저녁: 마침표 습관과 본문(인사·마무리 줄 빼고) 이모지. 예전 카드에는 없어서 null로 둬요 (초안이 맞추지 않아요)
        period_per_100: m.period_per_100 == null ? null : num(m.period_per_100), emoji_body_per_100: m.emoji_body_per_100 == null ? null : num(m.emoji_body_per_100) },
      phrases: list(card.phrases, PHRASES, PHRASE), opening: cut(card.opening, LINE), closing: cut(card.closing, LINE),
      ...(cleanTitle(card.title) ? { title: cleanTitle(card.title) } : {}),
    };
  }

  return {
    VERSION, PHRASE, PHRASES, LINE, TITLE_SEPARATORS, TITLE_TAILS, measure, clean, titleHabits,

    // 글이 카드와 얼마나 다른지 (0이면 같고 1이면 아주 달라요). 초안의 말투를 숫자로 볼 때 써요. 빈칸(○○) 문장은 빼고 봐요.
    // 네 가지의 평균이에요: 어미(문장 끝 글자의 비율 차이), 문장 길이, 이모지, ㅋㅋ (뒤의 셋은 카드 숫자와의 차이)
    gap(card, text) {
      const m = measure(String(text || '').split('\n').filter(l => !l.includes('○○')).join('\n'));
      if (!m.sentences) return null;
      // 어미: 문장 끝 글자의 비율이 카드와 얼마나 다른지 (두 비율표의 차이를 반으로)
      const want = Object.fromEntries((card.tails || []).map(t => [t.form, t.share]));
      const forms = new Set([...Object.keys(want), ...Object.keys(m.tails)]);
      const apart = [...forms].reduce((n, t) => n + Math.abs((m.tails[t] || 0) / m.sentences - (want[t] || 0)), 0) / 2;
      const off = (now, target, scale) => Math.min(1, Math.abs(now - target) / scale);
      const parts = {
        ending: Object.keys(want).length ? Math.min(1, apart) : 0,
        length: off(median(m.lengths), card.sentence_length.median, Math.max(1, card.sentence_length.median)),
        emoji: off(per100(m.marks.emoji, m.sentences), card.marks.emoji_per_100, 100),
        laugh: off(per100(m.marks.laugh, m.sentences), card.marks.laugh_per_100, 100),
      };
      const round = v => Math.round(v * 100) / 100;
      return { total: round((parts.ending + parts.length + parts.emoji + parts.laugh) / 4), ending: round(parts.ending), length: round(parts.length),
        emoji: round(parts.emoji), laugh: round(parts.laugh) };
    },

    // 본인 글들(글자) → 말투 카드. 글이 없거나 문장이 없으면 null. titles: 그 글들의 제목(있는 것만). 제목 습관만 모아요
    card(texts, titles = []) {
      const ms = texts.map(measure).filter(m => m.sentences);
      if (!ms.length) return null;
      const total = ms.reduce((n, m) => n + m.sentences, 0);
      const sum = key => { const out = {}; for (const m of ms) for (const [k, v] of Object.entries(m[key])) out[k] = (out[k] || 0) + v; return out; };
      const marks = sum('marks');
      const opening = repeated(ms.map(m => m.firstLine)), closing = repeated(ms.map(m => m.lastLine));
      // 끝맺음·마침표·본문 이모지는 인사·마무리 줄을 빼고 본문 문장만 세요 (2026-12-02 저녁: 마무리 "오늘 기록 끝"의 "끝"을 어미로 셌어요)
      // 글 두 개 이상에 똑같이 나온 줄(인사·마무리 같은 틀)도 빼요. 첫 줄이 제목이라 인사가 둘째 줄일 때도 빠져요
      const seenIn = {};
      for (const t of texts) for (const l of new Set(String(t || '').split('\n').map(x => x.trim()).filter(x => x && !PLACE.has(x)))) seenIn[l] = (seenIn[l] || 0) + 1;
      const bodyMs = texts.map(t => String(t || '').split('\n').filter(l => !l.trim() || PLACE.has(l.trim()) || (l.trim() !== opening && l.trim() !== closing && !(seenIn[l.trim()] >= 2))).join('\n'))
        .map(measure).filter(m => m.sentences);
      const body = bodyMs.length ? bodyMs : ms, bodyTotal = body.reduce((n, m) => n + m.sentences, 0);
      const bodySum = key => { const out = {}; for (const m of body) for (const [k, v] of Object.entries(m[key])) out[k] = (out[k] || 0) + v; return out; };
      const bodyMarks = bodySum('marks');
      const tails = shares(bodySum('tails'), bodyTotal, TAILS, 0.1);
      // 자주 쓰는 표현: 글 두 개 이상(글의 절반 이상)에 나온 짧은 낱말만. 한 글에만 나온 낱말은 그 글의 주제라서 빼요.
      // 인사·마무리에 든 낱말과, 문장을 끝내는 낱말("좋았어요", "많음")은 다른 칸에 이미 있어서 빼요
      const need = Math.max(2, Math.ceil(ms.length / 2)), words = sum('words');
      const skip = new Set(`${opening} ${closing}`.split(/\s+/).map(hangul));
      const phrases = top(Object.fromEntries(Object.entries(words).filter(([w]) => ms.filter(m => m.words[w]).length >= need
        && !skip.has(w) && !tails.some(t => w.endsWith(t.form)))), PHRASES).map(([w]) => w);
      return clean({
        made_from: ms.length, sentences: total,
        endings: shares(bodySum('ends'), bodyTotal, ENDINGS, 0.05), tails,
        sentence_length: { median: median(ms.flatMap(m => m.lengths)) },
        paragraph: { sentences_median: median(ms.flatMap(m => m.blocks)) },
        between_photos: { chars_median: median(ms.flatMap(m => m.between)) },
        marks: { emoji_per_100: per100(marks.emoji, total), laugh_per_100: per100(marks.laugh, total), exclaim_per_100: per100(marks.exclaim, total),
          tilde_per_100: per100(marks.tilde, total), cry_per_100: per100(marks.cry, total), favorite_emoji: top(sum('emojis'), 3).map(([e]) => e),
          period_per_100: per100(bodyMarks.period, bodyTotal), emoji_body_per_100: per100(bodyMarks.emoji, bodyTotal) },
        phrases, opening, closing, title: titleHabits(titles),
      });
    },
  };
})();
