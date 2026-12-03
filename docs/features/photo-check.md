# 사진 확인

- 상태: 만든 것 (확장에서만. 진짜 글쓰기 화면에서의 손 확인은 확인 필요)
- owner(설계·책임): kartee-dev (연결 ③)
- 지금까지 구현: 첫 버전: kartee-dev ([#80](https://github.com/prompatch-team/prompatch-check/pull/80))

## 문제와 목표

협찬 표시가 글자가 아니라 배너나 스티커 그림 안에만 있는 글이 있어요. 글자만 보면 표시가 없다고 잘못 알려 주게 돼요. 가이드가 "이런 장면의 사진을 넣어 주세요"라고 한 항목도 글자로는 볼 수 없어요. 블로거가 켰을 때만 사진 속 글자와 내용을 AI가 참고로 봐 주는 것이 목표예요.

## 사용자 시나리오

1. 확장 패널에서 "AI로 확인하기"를 켜요. 내 글과 글 속 사진이 AI 서비스로 간다는 안내가 보여요.
2. "점검하기"를 누르면 화면이 사진 자리로 잠깐 움직였다가 제자리로 돌아와요.
3. 결과의 협찬 표시 항목과 사진 내용 항목에 "AI 참고"로 시작하는 설명과 "N번째 그림"이 붙어요.
4. 얼굴이나 차 번호가 보이는 사진이 있으면 팁으로 알려 줘요.

## 설계와 이유

- AI는 그림 번호, 읽은 글자, 또렷한지만 말해요. 맨 위인지, 협찬 문구로 볼 수 있는지는 코드가 정해요.
- AI만으로 지킴도 빠짐도 만들지 않아요. 판단 보류(직접 볼 것)까지예요.
- 사진 내용 항목의 장수는 코드가 세요. 사람이 누구인지는 판단하게 하지 않아요.
- 사진 주소를 불러오지 않아요. 글쓰기 화면에 보이는 사진 자리를 찍어서 잘라 보내요.
- 두 번에 나눠 보내요. 먼저 전부 작게 보내 다시 볼 그림을 고르고, 그 그림만 크게 보내 글자를 읽어요.
- 서버는 사진과 거기서 읽은 글자를 남기지 않아요. 기록은 그림 수, 오류 종류, 토큰 수, 걸린 시간뿐이에요.
- 꺼져 있으면 이 요청은 가지 않고 사진은 개수와 위치만 세요.

## 완료 기준

- 지어낸 글쓰기 화면(`samples/photos/`의 그려서 만든 그림)에서 AI 확인을 켜고 점검하면, 협찬 표시 항목의 설명에 그림 번호가 붙어요.
- `python -m unittest ai.test_photos be.test_photos`가 통과해요 (2026-12-03: 10개, 28개).

## 관련 자료

- 코드: `extension/capture.js`, `ai/photos.py`, `be/photos.py`, `be/server.py`의 `/api/photos`
- 형식: `contracts/photo-request.schema.json`, `contracts/photo-result.schema.json`
- 테스트: `ai/test_photos.py`, `be/test_photos.py`, `extension/test_extension.py`의 `InBrowserPhotos`, `PhotoMarks`, `fe/test_fe.py`의 `PhotoCheck`
- PR: [#80](https://github.com/prompatch-team/prompatch-check/pull/80), [#86](https://github.com/prompatch-team/prompatch-check/pull/86)
- 확인 필요: extension/README.md에 "패널의 진짜 단추로 찍는 것은 블로거 시험 전에 한 번 더 봐요"라고 적혀 있어요. 실제 AI로 잰 정확도는 저장소에 없어요.
