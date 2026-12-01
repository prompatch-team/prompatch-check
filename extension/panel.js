// 크롬 확장의 옆 패널에서만 도는 코드예요. 화면과 점검은 fe/의 파일을 그대로 써요 (make.py가 모아요).
// 여기서는 "점검하기"를 누른 그때, 네이버 블로그 글쓰기 화면의 편집 중인 글을 읽어 fe/app.js에 넘기는 일만 해요.
//
// 지키는 선 (extension/README.md):
// - 누를 때만 읽어요. 네이버 화면에 늘 넣어 두는 코드(content_scripts)가 없어요.
// - 글쓰기 화면의 편집 영역(제목, 본문)만 읽어요. 발행된 글(보기 화면)은 읽지 않아요. 읽기만 하고, 화면을 고치거나 누르거나 입력하지 않아요.
// - 읽은 글은 점검 요청으로만 보내요. 확장 안에 저장하지 않아요.
'use strict';

// 네이버 화면 안에서 도는 함수예요 (chrome.scripting이 그대로 옮겨 넣어요. 그래서 바깥의 값을 쓰지 않아요).
// 편집 영역의 서식 글자만 돌려줘요. 편집 영역이 없는 틀(다른 페이지, 광고 틀)에서는 null이에요.
// 발행된 글(보기 화면)도 같은 class를 쓰지만 읽지 않아요: 보기 화면 틀(se-viewer) 안이 아니고,
// 글쓰기 화면에만 있는 편집 도구 자리(__se-unit, se-drop-indicator)가 있을 때만 읽어요. 남의 글과 발행된 글은 여기서 걸러져요.
// doc은 시험에서만 넘겨요 (지어낸 화면으로 이 함수를 그대로 시험하려고).
function grabEditor(doc = document) {
  const body = doc.querySelector('.se-main-container') || doc.querySelector('.se-content');
  if (!body || body.closest('.se-viewer') || !doc.querySelector('.__se-unit, .se-drop-indicator')) return null;
  const title = doc.querySelector('.se-documentTitle');
  return { title: title ? title.outerHTML : '', body: body.outerHTML };
}

const Panel = {
  NOT_EDITOR: '글쓰기 화면을 찾지 못했어요. 네이버 블로그 글쓰기 화면을 연 탭에서 눌러 주세요.',

  // 편집 화면에서 읽은 서식 → { html, title, tags }. DOMParser로 분석만 해요 (화면에 넣지 않아서 사진을 불러오지 않아요).
  // 제목 칸이 비어 있을 때의 안내 글자(se-placeholder)는 블로거가 쓴 제목이 아니라서 빼요. 본문의 안내 글자는 analyze.js가 빼요.
  // 제목 배경 사진의 단추 글자(se-cover-button…: "위치이동", "취소" 등)도 빼요. 제목 글은 __se-node 안의 글자만 이어 붙여요
  // (겹쳐 있으면 바깥 것만 읽어요). __se-node가 하나도 없으면 전처럼 제목 칸 전체를 읽어요. 글꼴·크기 class는 바뀔 수 있어서 보지 않아요.
  // tags: 아래 태그 칸. 아직 읽지 못해서 null이에요 (필요하면 결과 화면이 "정확히 보려면 알려 주세요"에서 받아요)
  clean(found) {
    const doc = new DOMParser().parseFromString(found.title || '', 'text/html');
    doc.querySelectorAll('.se-placeholder, [class^="se-cover-button"], [class*=" se-cover-button"]').forEach(e => e.remove());
    const nodes = [...doc.querySelectorAll('.__se-node')].filter(n => !n.parentElement.closest('.__se-node'));
    const raw = nodes.length ? nodes.map(n => n.textContent).join('') : doc.body.textContent;
    const title = raw.replace(/[​⁠﻿]/g, '').replace(/\s+/g, ' ').trim();
    return { html: found.body, title, tags: null };
  },

  // 지금 보고 있는 탭의 편집 중인 글. 못 읽으면 { error: 블로거에게 보여 줄 말 }
  async read() {
    let frames, tab;
    try {
      [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      frames = await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: grabEditor });
    } catch {
      return { error: Panel.NOT_EDITOR };            // 네이버 블로그가 아닌 탭은 권한이 없어서 읽지 못해요
    }
    const found = frames.map(f => f.result).find(Boolean);
    // 글쓰기 화면은 주인만 열 수 있어요. 그 탭의 주소에서 내 블로그 아이디를 기억해 둬요 (말투 등록에서 본인 글인지 볼 때 써요. 기기 안에만 둬요)
    if (found && typeof PromPatchVoice === 'object') PromPatchVoice.rememberMe(tab.url || '');
    return found ? Panel.clean(found) : { error: Panel.NOT_EDITOR };
  },
};

// fe/app.js가 이 이름을 찾아요. 있으면 붙여 넣기 칸 대신 이 함수로 글을 받아요.
const PromPatchSource = () => Panel.read();

// 개인정보 안내는 웹 화면의 것을 새 탭으로 열어요
const privacy = document.getElementById('privacy-link');
if (privacy) privacy.href = PROMPATCH_SERVER + '/privacy.html';
