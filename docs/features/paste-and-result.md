# 붙여넣기 화면과 결과 화면

- 상태: 만든 것
- owner(설계·책임): gimg72407-alt (FE, 연결 ②)
- 지금까지 구현: 첫 버전: kartee-dev ([#29](https://github.com/prompatch-team/prompatch-check/pull/29))

## 문제와 목표

블로거는 개발자가 아니에요. 가입이나 설치 없이, 붙여넣기 두 번으로 빠진 조건과 그 자리를 볼 수 있어야 해요. 결과는 "무엇을 고쳐야 하는지"부터 보여야 해요.

## 사용자 시나리오

1. 처음 화면에 "가이드"와 "원고" 두 칸, "점검하기" 단추가 있어요. 제목 칸은 선택이에요.
2. 원고를 서식째 붙여 넣으면 사진·동영상·지도 수를 화면이 읽어요.
3. 결과 맨 위에 요약 한 줄이 나오고, 고칠 것, 직접 볼 것, 잘 지킨 것 차례로 보여요. 고칠 곳은 원고 위에 표시돼요.
4. 제목을 모르거나 사진 수가 없을 때만 묻는 칸이 나와요.
5. 원고를 고쳐 다시 붙여 넣고 다시 점검해요.

## 설계와 이유

- 붙여 넣은 서식(HTML)은 화면에 넣지 않고 분석만 해요. 사진을 불러오지 않고 개수와 위치만 세요.
- 서버로 가는 요청은 `fe/api.js` 한 곳에서만 보내요. 주소 입력칸이 없어요.
- 결과 문구는 서버가 준 그대로 보여 줘요. 화면이 글을 대신 고쳐 주지 않아요.
- 코드가 읽은 조건의 결과를 먼저 보여 주고 AI 몫은 도착하면 이어 붙여요. AI를 기다리는 동안 빈 화면을 보지 않게 하려는 것이에요.
- 결과는 고칠 것 → 직접 볼 것(한 줄로 접힘) → 추천(글 방향, 검색에 잘 뜨게, 더 많이 눌리게) → 잘 지킨 것 차례예요 (2026-12-05). 조언은 "고칠 것" 개수에 넣지 않아요.
- 화면 글자는 [plain-words.md](../plain-words.md)의 용어 표를 따라요. 결과 화면은 처음에 보이는 것이 너무 많아서 다시 짰어요. 전후 숫자는 [docs/metrics.md](../metrics.md)에 있어요.
- 서버 없이 `fe/index.html`만 열어도 지어낸 예시로 화면 전체가 돌아요. FE가 BE를 기다리지 않게 하려는 것이에요.
- 프레임워크 없이 HTML, CSS, 자바스크립트 파일 그대로예요. 설치와 빌드가 없어요.

## 완료 기준

- 크롬에서 `fe/index.html`을 열고 예시를 고르면 서버 없이 결과 화면까지 나와요.
- 서버를 켜고 `http://127.0.0.1:8000`에서 `samples/`의 가이드와 원고를 붙여 넣으면 결과 화면까지 나와요 (자동 시험은 `be/test_server.py`의 `Browser`).
- `python -m unittest fe.test_fe`가 통과해요 (2026-12-03: 98개).

## 관련 자료

- 코드: `fe/index.html`, `fe/app.js`, `fe/reader.js`, `fe/analyze.js`, `fe/results.js`, `fe/api.js`, `fe/web.js`, `fe/style.css`, `fe/web.css`
- 예시 모드: `fe/mock-data.js` (`python fe/make_mock.py`로 만들어요)
- 테스트: `fe/test_fe.py`, `fe/selftest.js`
- 화면 캡처: `docs/ui/launch/` (2026-11-29 디자인을 고를 때 찍은 것이라 지금 화면과 다를 수 있어요)
- 이슈: [#9](https://github.com/prompatch-team/prompatch-check/issues/9), [#11](https://github.com/prompatch-team/prompatch-check/issues/11), [#28](https://github.com/prompatch-team/prompatch-check/issues/28), [#36](https://github.com/prompatch-team/prompatch-check/issues/36), [#38](https://github.com/prompatch-team/prompatch-check/issues/38), [#39](https://github.com/prompatch-team/prompatch-check/issues/39), [#40](https://github.com/prompatch-team/prompatch-check/issues/40), [#42](https://github.com/prompatch-team/prompatch-check/issues/42), [#48](https://github.com/prompatch-team/prompatch-check/issues/48)
- PR: [#29](https://github.com/prompatch-team/prompatch-check/pull/29), [#37](https://github.com/prompatch-team/prompatch-check/pull/37), [#44](https://github.com/prompatch-team/prompatch-check/pull/44), [#49](https://github.com/prompatch-team/prompatch-check/pull/49), [#71](https://github.com/prompatch-team/prompatch-check/pull/71), [#72](https://github.com/prompatch-team/prompatch-check/pull/72), [#88](https://github.com/prompatch-team/prompatch-check/pull/88), [#93](https://github.com/prompatch-team/prompatch-check/pull/93), [#94](https://github.com/prompatch-team/prompatch-check/pull/94), [#99](https://github.com/prompatch-team/prompatch-check/pull/99)
- 열린 이슈: 디자인 이어받기 [#10](https://github.com/prompatch-team/prompatch-check/issues/10), 글 맨 위 협찬 배지가 붙여넣기에 들어오지 않음 [#41](https://github.com/prompatch-team/prompatch-check/issues/41)
