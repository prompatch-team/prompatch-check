// 리뷰 마감일. 가이드의 등록기간 줄에서 날짜를 읽어요 (코드로만 읽어요. AI를 부르지 않아요).
//
// 마감일이 있으면 캘린더로 보낼 수 있어요: .ics 파일 내려받기, 구글 캘린더 추가 링크.
//
// - 상태(S)와 서버(Api)를 몰라요. 받은 글자만 봐요. 내 글은 받지 않아요.
// - 날짜는 'YYYY-MM-DD' 글자로 주고받아요 (블로거 컴퓨터의 날짜 기준).
'use strict';

const Calendar = (() => {
  const pad = n => String(n).padStart(2, '0');
  const day = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const parts = s => s.split('-').map(Number);
  const addDays = (s, n) => { const [y, m, d] = parts(s); return day(new Date(y, m - 1, d + n)); };
  const real = (y, m, d) => { const t = new Date(y, m - 1, d); return t.getFullYear() === y && t.getMonth() === m - 1 && t.getDate() === d; };

  // 등록기간·마감을 말하는 줄만 봐요. "체험 기간", "유지기간"의 날짜는 마감일이 아니에요
  const LINE = /(등록|작성|제출|업로드)\s*(기간|마감|기한)|리뷰\s*마감|마감일/;
  // 2026.12.05 / 26-12-05 / 12.05 / 12/5 / 12월 5일. 앞뒤가 숫자면 날짜가 아니에요 (전화번호, 금액)
  const DATE = /(?<![\d.])(?:(\d{4}|\d{2})\s*[.\-\/년]\s*)?(\d{1,2})\s*[.\-\/월]\s*(\d{1,2})(?!\d)/g;
  const gap = (a, b) => Math.abs(new Date(...parts(a).map((n, i) => (i === 1 ? n - 1 : n))) - new Date(...parts(b).map((n, i) => (i === 1 ? n - 1 : n))));

  function datesIn(line, today) {
    const out = [];
    for (const m of line.matchAll(DATE)) {
      const mo = Number(m[2]), d = Number(m[3]);
      let y = m[1] ? Number(m[1].length === 2 ? '20' + m[1] : m[1]) : null;
      if (y === null) {             // 연도가 없으면 작년·올해·내년 가운데 오늘과 가장 가까운 날로 봐요 (우리 기준)
        const t = parts(today)[0];
        y = [t - 1, t, t + 1].filter(c => real(c, mo, d)).sort((a, b) => gap(`${a}-${pad(mo)}-${pad(d)}`, today) - gap(`${b}-${pad(mo)}-${pad(d)}`, today))[0];
        if (!y) continue;
      }
      if (real(y, mo, d)) out.push(`${y}-${pad(mo)}-${pad(d)}`);
    }
    return out;
  }

  // ── 캘린더로 보내기 ──
  // 일정 제목은 "캠페인 이름 · 리뷰 마감"뿐이에요. 내 글, 가이드 글, 개인정보는 넣지 않아요.
  const title = name => `${name} · 리뷰 마감`;
  const compact = s => s.replace(/-/g, '');
  const hash = s => { let n = 5381; for (const ch of s) n = (n * 33 + ch.codePointAt(0)) >>> 0; return n.toString(36); };
  // .ics 파일 글자 (종일 일정 하루). 같은 캠페인·같은 날은 UID가 같아서, 다시 넣어도 캘린더가 같은 일정으로 알아봐요
  // ponytail: 긴 줄 접기(75바이트)는 하지 않아요. 이름이 30자까지라 한 줄로 두고, 캘린더 앱이 못 읽는다는 보고가 오면 접어요
  function ics(name, due, now = new Date()) {
    const text = title(name).replace(/[\\;,]/g, m => '\\' + m).replace(/\s+/g, ' ');
    const stamp = now.toISOString().replace(/[-:]|\.\d+/g, '');
    return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PromPatch//KO', 'BEGIN:VEVENT', `UID:pp-${due}-${hash(name)}@prompatch`,
      `DTSTAMP:${stamp}`, `DTSTART;VALUE=DATE:${compact(due)}`, `DTEND;VALUE=DATE:${compact(addDays(due, 1))}`, `SUMMARY:${text}`,
      'END:VEVENT', 'END:VCALENDAR', ''].join('\r\n');
  }
  // 구글 캘린더의 "일정 만들기" 화면을 새 탭으로 여는 주소. 우리가 요청을 보내지 않아요 (블로거가 누르면 브라우저가 열어요)
  const GOOGLE = 'https://calendar.google.com/calendar/render?action=TEMPLATE';
  const google = (name, due) => `${GOOGLE}&text=${encodeURIComponent(title(name))}&dates=${compact(due)}/${compact(addDays(due, 1))}`;

  return {
    day, addDays, title, ics, google,

    // "캘린더에 추가"(.ics 내려받기)와 "구글 캘린더에 추가"(새 탭). 마감일을 모르면 부르지 않아요 (버튼이 없어요)
    buttons(name, due) {
      return h('span', { class: 'cal-links' },
        h('a', { class: 'link', 'data-cal': 'ics', download: `review-deadline-${due}.ics`,
          href: 'data:text/calendar;charset=utf-8,' + encodeURIComponent(ics(name, due)), text: '캘린더에 추가' }), ' · ',
        h('a', { class: 'link', 'data-cal': 'google', href: google(name, due), target: '_blank', rel: 'noopener noreferrer', text: '구글 캘린더에 추가' }));
    },

    today: () => day(new Date()),

    // 가이드 글 → 리뷰 마감일('YYYY-MM-DD'), 못 찾으면 null. 등록기간이 "12.05 ~ 12.12"면 뒤의 날짜예요.
    // ponytail: "선정 후 14일 이내"처럼 날짜가 없는 줄, "12.05~12"처럼 달을 줄인 줄은 못 읽어요. 그때는 블로거가 날짜를 골라요
    deadline(guide, today = day(new Date())) {
      const lines = String(guide || '').split('\n');
      for (let i = 0; i < lines.length; i++) {
        if (!LINE.test(lines[i])) continue;
        const found = datesIn(lines[i], today);
        const dates = found.length ? found : datesIn(lines[i + 1] || '', today);     // 칸 이름 다음 줄에 날짜가 오기도 해요
        if (dates.length) return dates.sort().pop();
      }
      return null;
    },

    // 캠페인 이름을 안 적었을 때: 가이드의 첫 줄 (30자까지)
    nameOf(guide) {
      const first = String(guide || '').split('\n').map(s => s.replace(/^[\s#*\-]+/, '').trim()).find(Boolean) || '';
      return Array.from(first).slice(0, 30).join('') || '이름 없는 캠페인';
    },

    // 마감까지 남은 날 → "D-10", 오늘이면 "D-day", 지났으면 "D+2". 마감일을 모르면 null (2026-11-29, 다이어리 화면의 큰 D-day)
    dday(due, today = day(new Date())) {
      if (!due) return null;
      const n = Math.round((Date.parse(due) - Date.parse(today)) / 86400000);
      return n === 0 ? 'D-day' : n > 0 ? `D-${n}` : `D+${-n}`;
    },

    // '2026-12-05' → '12월 5일'
    say(s) { const [, m, d] = parts(s); return `${m}월 ${d}일`; },
  };
})();
