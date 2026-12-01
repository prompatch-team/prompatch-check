// 확장 아이콘을 누르면 옆 패널이 열려요. 아이콘 누름을 확장이 직접 받아요 (2026-12-01).
// 그래야 그 탭에서 화면을 찍을 권한(activeTab)이 주어져요. 크롬이 대신 열게 하면(openPanelOnActionClick: true) 권한이 생기지 않아요.
// - false를 꼭 적어요. 전에 켜 둔 값이 남아 있을 수 있어요.
// - 패널을 여는 줄 앞에 기다리는 일을 두지 않아요. 사용자 동작으로 인정되지 않으면 패널이 열리지 않아요.
// - 패널이 이미 열려 있으면 "아이콘을 눌렀어요"만 알려요 (권한이 없어 건너뛴 사진 확인을 패널이 이어서 해요). 받을 패널이 없으면 그냥 지나가요.
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false });
chrome.action.onClicked.addListener(tab => {
  chrome.sidePanel.open({ tabId: tab.id });
  chrome.runtime.sendMessage({ type: 'pp-icon', tabId: tab.id }).catch(() => {});
});
