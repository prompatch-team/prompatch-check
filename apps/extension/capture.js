// 크롬 확장의 옆 패널에서만 도는 코드예요: 사진 확인 (2026-12-01).
// 블로거가 "AI로 확인하기"를 켜고 "점검하기"를 눌렀을 때만, 글쓰기 화면의 사진·스티커·배너 자리를 찍어 fe/app.js에 넘겨요.
//
// 지키는 선 (extension/README.md):
// - 켰을 때만, 누를 때만. 네이버 화면에 늘 넣어 두는 코드가 없어요. 글쓰기 화면(편집 영역이 있는 화면)에서만 해요.
// - 읽기만 해요. 단, 사진 자리로 스크롤했다가 원래 자리로 되돌리는 것만 해요. 화면의 요소를 고치거나 누르거나 입력하지 않아요.
// - 화면을 움직이기 전에 한 번 찍어 봐요. 권한(activeTab)이 없으면 화면을 움직이지 않고 그만둬요.
// - 블로거가 글을 치거나 화면을 움직이면, 또는 탭이 바뀌면 바로 멈춰요. 찍기 직전마다 같은 탭인지 다시 봐요.
// - 네이버 서버에 따로 요청하지 않아요. 사진 주소는 읽기만 하고 불러오지 않아요 (종류를 알아보고, 같은 사진인지 보는 데만 써요).
// - 찍어 둔 사진은 자리가 아니라 사진 주소로 기억해요. 주소가 새로 생겼거나 바뀐 사진만 다시 찍고, 글에서 사라진 사진은 버려요.
//   진짜 주소가 없는 임시 그림(늦게 불러오기)끼리 주소가 같으면 같은 사진으로 보지 않고 따로 찍어요.
// - 찍은 전체 화면은 자르자마자 버려요. 잘라 둔 사진은 패널이 열려 있는 동안 메모리에만 있고, 어디에도 저장하지 않아요.
'use strict';

// ── 네이버 화면 안에서 도는 함수들 (chrome.scripting이 그대로 옮겨 넣어요. 그래서 바깥의 값을 쓰지 않아요) ──────────

// 사진·스티커·배너 자리의 목록. 편집 영역이 없는 틀(다른 페이지, 발행된 글)에서는 null이에요. 읽기만 해요.
// top: 글 맨 위인지. 배너 규칙과 같아요 (첫 사진 블록이나 첫 3블록 안, 우리 기준. fe/analyze.js의 TOP_BLOCKS)
function ppList() {
  const body = document.querySelector('.se-main-container') || document.querySelector('.se-content');
  if (!body || body.closest('.se-viewer') || !document.querySelector('.__se-unit, .se-drop-indicator')) return null;
  const els = [...body.querySelectorAll('img.se-image-resource, img.se-sticker-image, video._gifmp4, video[data-gif-url]')];
  const isBlock = el => /(^|\s)se-component(\s|$)/.test(el.getAttribute('class') || '');
  const outer = el => { let found = null; for (let p = el; p && p !== body; p = p.parentElement) if (isBlock(p)) found = p; return found; };
  const blocks = [...body.querySelectorAll('*')].filter(el => isBlock(el) && outer(el) === el);
  const firstPhoto = blocks.find(b => b.querySelector('img.se-image-resource'));
  // 같은 사진인지 알아보는 표시: 주소를 통째로 섞어 만든 짧은 글자예요 (앞부분만 같고 뒤가 다른 긴 주소를 같은 사진으로 보지 않게).
  // 주소가 들어가는 속성을 모두 봐요. 사진을 불러오지는 않아요
  const mark = text => {
    let a = 0xdeadbeef, b = 0x41c6ce57;
    for (let i = 0; i < text.length; i++) { const c = text.charCodeAt(i); a = Math.imul(a ^ c, 2654435761); b = Math.imul(b ^ c, 1597334677); }
    a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909);
    b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909);
    return (4294967296 * (2097151 & b) + (a >>> 0)).toString(36);
  };
  const WHERE = ['src', 'srcset', 'data-lazy-src', 'data-src', 'data-gif-url', 'poster'];
  const address = els.map(el => WHERE.map(name => el.getAttribute(name) || '').join('|'));
  // 임시 그림인지: 위 여섯 속성 어디에도 진짜 주소가 없는 것 (비었거나, 그림을 주소 안에 담은 data: 주소뿐인 것).
  // 늦게 불러오기가 모든 사진에 같은 임시 그림을 걸어 두고 진짜 주소를 다른 곳에 두면, 서로 다른 사진의 주소가 같아져요.
  const placeholder = el => !WHERE.some(name => { const v = (el.getAttribute(name) || '').trim(); return v && !/^(data|about):/i.test(v); });
  // 그런 임시 그림끼리 주소가 같을 때만: 요소와 감싼 요소(블록까지)의 다른 속성 값과 자리 번호를 더해 따로 알아봐요.
  // class와 style은 빼요 (고르기만 해도 바뀌어서요). 진짜 주소가 같은 사진(같은 사진을 여러 번 넣은 것)은 그대로 같은 사진이에요.
  const around = el => {
    const out = [], last = outer(el);
    for (let p = el; p && p !== body; p = p.parentElement) {
      for (const name of p.getAttributeNames()) if (name !== 'class' && name !== 'style') out.push(name + '=' + p.getAttribute(name));
      if (p === last) break;
    }
    return out.join('|');
  };
  const same = i => placeholder(els[i]) && address.some((other, j) => j !== i && other === address[i] && placeholder(els[j]));
  return els.map((el, i) => {
    const block = outer(el), box = el.getBoundingClientRect();
    return {
      id: mark(same(i) ? `${address[i]}|${around(el)}|${i}` : address[i]),
      src: String(el.getAttribute('src') || el.getAttribute('data-gif-url') || '').slice(0, 300),
      sticker: /sticker/i.test(el.getAttribute('class') || ''),
      w: Math.round(box.width), h: Math.round(box.height),
      top: block ? blocks.indexOf(block) < 3 || block === firstPhoto : i === 0,
    };
  });
}

// 찍기 전에: 지금 스크롤 자리를 기억하고, 블로거가 글을 치거나 화면을 움직이면 멈추게 귀를 달아요.
// 기억하는 곳은 이 확장만 보는 자리예요 (화면의 요소나 화면 쪽 스크립트에는 아무것도 남기지 않아요).
function ppBegin() {
  const saved = [];
  for (let w = window; ; w = w.parent) {               // 이 틀과 바깥 틀 (같은 사이트일 때만 닿아요)
    try {
      const moved = [...w.document.querySelectorAll('*')].filter(e => e.scrollHeight > e.clientHeight || e.scrollWidth > e.clientWidth);
      saved.push({ w, x: w.scrollX, y: w.scrollY, els: moved.map(e => [e, e.scrollTop, e.scrollLeft]) });
    } catch { break; }
    if (w === w.top) break;
  }
  const stop = () => { window.__ppStop = true; };
  const kinds = ['keydown', 'wheel', 'mousedown', 'touchstart'];
  for (const s of saved) for (const k of kinds) s.w.addEventListener(k, stop, { capture: true, passive: true });
  window.__pp = { saved, stop, kinds };
  window.__ppStop = false;
  return saved.length;
}

// 끝난 뒤에: 귀를 떼고, back이 참이면 처음 스크롤 자리로 되돌려요 (블로거가 직접 움직였으면 되돌리지 않아요).
function ppEnd(back) {
  const kept = window.__pp;
  if (!kept) return false;
  for (const s of kept.saved) {
    for (const k of kept.kinds) s.w.removeEventListener(k, kept.stop, { capture: true });
    if (!back) continue;
    for (const [e, top, left] of s.els) { if (e.scrollTop !== top) e.scrollTop = top; if (e.scrollLeft !== left) e.scrollLeft = left; }
    s.w.scrollTo(s.x, s.y);
  }
  delete window.__pp;
  delete window.__ppStop;
  return true;
}

// i번째 자리가 보이게 움직인 뒤, 모든 자리의 지금 위치를 돌려줘요 (맨 바깥 화면 기준).
// from~to: 그 자리의 세로 가운데 지금 실제로 보이는 부분 (위에 떠 있는 편집 도구 줄에 가린 곳은 빼요).
function ppMove(i, block) {
  const body = document.querySelector('.se-main-container') || document.querySelector('.se-content');
  if (!body || !window.__pp) return null;
  if (window.__ppStop) return { stopped: true };
  const els = [...body.querySelectorAll('img.se-image-resource, img.se-sticker-image, video._gifmp4, video[data-gif-url]')];
  const el = els[i];
  if (!el) return null;
  el.scrollIntoView({ block, inline: 'nearest', behavior: 'instant' });
  const frames = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  const loaded = () => el.localName !== 'img' || (el.complete && el.naturalWidth > 0);
  const waitLoad = async () => { for (let t = 0; t < 15 && !loaded(); t++) await new Promise(done => setTimeout(done, 100)); };
  return frames().then(waitLoad).then(frames).then(() => {
    // 이 틀이 맨 바깥 화면의 어디에 있는지, 이 틀에서 지금 보이는 부분이 어디인지 (같은 사이트의 틀만 닿아요)
    let dx = 0, dy = 0, view = { l: 0, t: 0, r: innerWidth, b: innerHeight }, top = window;
    try {
      for (let w = window; w !== w.top; w = w.parent) {
        const f = w.frameElement;
        if (!f) return { error: 'frame' };
        const box = f.getBoundingClientRect(), ox = box.left + f.clientLeft, oy = box.top + f.clientTop;
        dx += ox; dy += oy;
        view = { l: Math.max(view.l + ox, 0), t: Math.max(view.t + oy, 0), r: Math.min(view.r + ox, w.parent.innerWidth), b: Math.min(view.b + oy, w.parent.innerHeight) };
        top = w.parent;
      }
    } catch { return { error: 'frame' }; }
    const seen = (e, x, y) => { const hit = document.elementFromPoint(x, y); return !!hit && (hit === e || e.contains(hit) || hit.contains(e)); };
    const rects = els.map(e => {
      const box = e.getBoundingClientRect(), x = box.left + dx, y = box.top + dy;
      const none = { x, y, w: box.width, h: box.height, from: 0, to: 0 };
      if (box.width < 2 || box.height < 2 || x < view.l - 1 || x + box.width > view.r + 1) return none;
      let from = Math.max(0, view.t - y), to = Math.min(box.height, view.b - y);
      const mid = box.left + box.width / 2;
      while (from < to && !seen(e, mid, box.top + from + 1)) from += 8;          // 위쪽에 가린 것
      while (to > from && !seen(e, mid, box.top + to - 1)) to -= 8;              // 아래쪽에 가린 것
      return to - from < 4 ? none : { x, y, w: box.width, h: box.height, from, to };
    });
    return { stopped: !!window.__ppStop, rects, vw: top.innerWidth, vh: top.innerHeight };
  });
}

// ── 패널 쪽 ───────────────────────────────────────────────────────────────────

const PromPatchPhotos = (() => {
  const LIMITS = { pictures: 40, total: 60000, step: 8000, gap: 550 };   // 사진 수, 전체 시간, 한 단계 시간, 찍는 사이 (크롬은 1초에 2번까지)
  const MASTER = 1024;                    // 잘라 둔 사진의 긴 쪽 (이보다 크게는 두지 않아요)
  // 같은 사진은 다시 찍지 않아요: 사진 주소로 만든 표시 → { blob: 잘라 둔 사진(JPEG), edge: 찍을 때 화면에 보이던 긴 쪽 }. 패널을 닫으면 사라져요
  const cache = new Map();
  const GROWN = 1.5;                      // 주소가 같으면 크기가 달라도 같은 사진이에요. 화면에서 이만큼 넘게 커졌을 때만 다시 찍어요 (작게 찍어 둔 것이 흐릴까 봐)
  const have = t => { const kept = cache.get(t.key); return !!kept && t.edge <= kept.edge * GROWN; };
  const STOP = new Error('stop');         // 블로거가 글을 치거나 화면을 움직였어요 (되돌리지 않아요)
  const AWAY = new Error('away');         // 탭이 바뀌었어요 (찍지 않고, 스크롤은 되돌려요)
  const sleep = ms => new Promise(done => setTimeout(done, ms));
  const within = (promise, ms) => Promise.race([promise, sleep(ms).then(() => { throw new Error('timeout'); })]);
  let lastShot = 0;

  // 지금 보이는 화면을 찍어요. 권한이 없으면 여기서 오류가 나요
  async function shot(windowId) {
    const wait = LIMITS.gap - (Date.now() - lastShot);
    if (wait > 0) await sleep(wait);
    lastShot = Date.now();
    const url = await within(chrome.tabs.captureVisibleTab(windowId, { format: 'jpeg', quality: 92 }), LIMITS.step);
    const bin = atob(url.slice(url.indexOf(',') + 1));          // 패널의 보안 설정(CSP) 때문에 주소로 다시 불러오지 않고 바이트로 풀어요
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return createImageBitmap(new Blob([bytes], { type: 'image/jpeg' }));
  }
  const toBlob = (canvas, quality) => canvas.convertToBlob({ type: 'image/jpeg', quality });
  async function toBase64(blob) {
    const bytes = new Uint8Array(await blob.arrayBuffer());
    let bin = '';
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }
  // 잘라 둔 사진을 긴 쪽 px 안으로 줄여 base64로. 바이트가 maxBytes를 넘으면 화질을 낮춰요
  async function image(key, px, maxBytes) {
    const bmp = await createImageBitmap(cache.get(key).blob);
    const k = Math.min(1, px / Math.max(bmp.width, bmp.height));
    const canvas = new OffscreenCanvas(Math.max(1, Math.round(bmp.width * k)), Math.max(1, Math.round(bmp.height * k)));
    canvas.getContext('2d').drawImage(bmp, 0, 0, canvas.width, canvas.height);
    bmp.close();
    let blob = await toBlob(canvas, 0.85);
    for (const q of [0.7, 0.55, 0.4, 0.25]) { if (blob.size <= maxBytes) break; blob = await toBlob(canvas, q); }
    if (blob.size > maxBytes) throw new Error('too big');
    return toBase64(blob);
  }
  const inFrame = async (at, func, args = []) => (await within(
    chrome.scripting.executeScript({ target: { tabId: at.tab.id, frameIds: [at.frameId] }, func, args }), LIMITS.step))[0].result;
  // 찍기 직전마다: 처음 그 탭이 여전히 앞에 있는지 (탭이 바뀌었으면 다른 화면이 찍힐 수 있어요)
  async function sameTab(tab) {
    const [now] = await chrome.tabs.query({ active: true, windowId: tab.windowId });
    return !!now && now.id === tab.id && now.url === tab.url;
  }
  const covered = parts => {                                      // 세로로 찍은 부분을 합친 길이
    let total = 0, end = -1;
    for (const [a, b] of [...parts].sort((p, q) => p[0] - q[0])) { if (b > end) { total += b - Math.max(a, end); end = b; } }
    return total;
  };

  // i번째 자리를 찍어 잘라 둬요. 창보다 길면 가운데·위·아래로 나눠 찍어 이어 붙여요. 같은 화면에 다 보이는 다른 자리도 같이 잘라 둬요.
  async function grab(at, i) {
    let canvas = null, k = 1, height = 0;
    const parts = [];
    for (const block of ['center', 'start', 'end']) {
      const got = await inFrame(at, ppMove, [i, block]);
      if (!got || got.error) return false;
      if (got.stopped) throw STOP;
      if (!(await sameTab(at.tab))) throw AWAY;
      const r = got.rects[i];
      if (r.to - r.from < 4) continue;
      const bmp = await shot(at.tab.windowId);
      if (!(await sameTab(at.tab))) { bmp.close(); throw AWAY; }       // 찍는 사이에 탭이 바뀌었으면 그 화면은 쓰지 않고 버려요
      const scale = bmp.width / got.vw;                           // 화면 배율과 브라우저 확대·축소가 여기에 다 들어 있어요
      const fit = b => Math.min(1, MASTER / (Math.max(b.w, b.h) * scale));
      for (const [j, o] of got.rects.entries()) {                 // 다 보이는 다른 자리
        const other = at.targets[j];
        if (j === i || !other || have(other) || o.from > 1 || o.to < o.h - 1) continue;
        const kj = fit(o), c = new OffscreenCanvas(Math.max(1, Math.round(o.w * scale * kj)), Math.max(1, Math.round(o.h * scale * kj)));
        c.getContext('2d').drawImage(bmp, o.x * scale, o.y * scale, o.w * scale, o.h * scale, 0, 0, c.width, c.height);
        cache.set(other.key, { blob: await toBlob(c, 0.9), edge: Math.max(o.w, o.h) });
      }
      if (!canvas) {
        k = fit(r); height = r.h;
        canvas = new OffscreenCanvas(Math.max(1, Math.round(r.w * scale * k)), Math.max(1, Math.round(r.h * scale * k)));
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#808080';                                // 못 찍은 부분은 회색으로 둬요
        ctx.fillRect(0, 0, canvas.width, canvas.height);
      }
      canvas.getContext('2d').drawImage(bmp, r.x * scale, (r.y + r.from) * scale, r.w * scale, (r.to - r.from) * scale,
        0, r.from * scale * k, canvas.width, (r.to - r.from) * scale * k);
      bmp.close();                                                // 찍은 전체 화면은 여기서 버려요
      parts.push([r.from, r.to]);
      if (covered(parts) >= height - 2) break;                    // 다 찍었어요 (보통 한 번에)
    }
    if (!canvas || covered(parts) < height * 0.6) return false;   // 너무 조금 보였으면 못 본 것으로 해요
    cache.set(at.targets[i].key, { blob: await toBlob(canvas, 0.9), edge: at.targets[i].edge });
    return true;
  }

  const api = {
    LIMITS,
    onIcon: null,           // fe/app.js가 넣어요: 블로거가 확장 아이콘을 눌렀을 때 (권한이 없어 건너뛴 사진 확인을 이어서 하게)
    kept: () => cache.size, // 찍어 둔 사진 수 (숫자만)

    // 지금 탭의 사진·스티커·배너 자리. 찍지 않고 읽기만 해요. → { status: 'ok' | 'none' | 'failed', ... }
    async list() {
      let tab, frames;
      try {
        [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        frames = await within(chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: ppList }), LIMITS.step);
      } catch {
        return { status: 'failed' };
      }
      const hit = frames.find(f => f.result);
      if (!hit) return { status: 'failed' };
      const now = new Set(hit.result.map(t => t.id));
      for (const key of [...cache.keys()]) if (!now.has(key)) cache.delete(key);      // 글에서 사라진 사진은 버려요
      const targets = hit.result.slice(0, LIMITS.pictures).map((t, i) => ({
        n: i + 1, kind: t.sticker ? 'sticker' : isBanner(t.src) ? 'banner' : 'photo', top: t.top, key: t.id, edge: Math.max(t.w, t.h) }));
      if (!targets.length) return { status: 'none' };
      // cut: 사진이 정한 수(40장)를 넘어서 앞의 것만 볼 때 그 수. 넘지 않으면 0
      return { status: 'ok', tab, frameId: hit.frameId, targets, cut: hit.result.length > LIMITS.pictures ? LIMITS.pictures : 0,
        signature: JSON.stringify(targets.map(t => [t.key, t.kind, t.top])) };
    },

    // 사진 자리를 찍어 잘라 둬요. → { status: 'ok' | 'no-permission' | 'stopped' | 'failed', pictures, skipped, tabId }
    // pictures: [{ n, kind, top, image(px, maxBytes) → base64 }]. skipped: 못 찍은 번호
    async capture(at) {
      const tabId = at.tab.id;
      const packed = () => at.targets.filter(t => cache.has(t.key)).map(t => ({ n: t.n, kind: t.kind, top: t.top, image: (px, maxBytes) => image(t.key, px, maxBytes) }));
      // 모두 찍어 둔 사진이면 찍지 않아요 (화면도 움직이지 않고, 권한도 필요 없어요)
      if (at.targets.every(have)) return { status: 'ok', pictures: packed(), skipped: [], tabId };
      // 0. 화면을 움직이기 전에 한 번 찍어 봐요. 권한이 없으면 여기서 그만둬요 (이때 찍힌 것은 없어요)
      try {
        (await shot(at.tab.windowId)).close();
      } catch (why) {
        return { status: /activeTab|all_urls|permission/i.test(String(why && why.message)) ? 'no-permission' : 'failed', tabId };
      }
      const until = Date.now() + LIMITS.total;
      let back = true, status = 'ok', began = false;
      try {
        began = !!(await inFrame(at, ppBegin));
        for (let i = 0; i < at.targets.length; i++) {
          if (have(at.targets[i])) continue;                      // 이미 찍어 둔 사진은 다시 찍지 않아요
          if (Date.now() > until) throw new Error('timeout');
          await grab(at, i);
        }
      } catch (why) {
        status = why === STOP || why === AWAY ? 'stopped' : 'failed';
        back = why !== STOP;                                      // 블로거가 직접 움직였으면 되돌리지 않아요
      } finally {
        if (began) await inFrame(at, ppEnd, [back]).catch(() => {});
      }
      if (status !== 'ok') return { status, tabId };
      const pictures = packed();
      const skipped = at.targets.filter(t => !cache.has(t.key)).map(t => t.n);
      return pictures.length ? { status: 'ok', pictures, skipped, tabId } : { status: 'failed', tabId };
    },
  };

  // 확장 아이콘을 누르면 background.js가 알려 줘요
  chrome.runtime.onMessage.addListener(message => {
    if (message && message.type === 'pp-icon' && typeof api.onIcon === 'function') api.onIcon(message.tabId);
  });
  return api;
})();
