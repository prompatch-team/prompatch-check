# 크롬 확장 (시험용)

- 상태: 만든 것 (시험용. 크롬 웹 스토어에는 올리지 않았어요)
- owner(설계·책임): kartee-dev
- 지금까지 구현: 첫 버전: kartee-dev ([#51](https://github.com/prompatch-team/prompatch-check/pull/51))

## 문제와 목표

웹에서는 글을 복사해 붙여 넣어야 해요. 글을 고칠 때마다 다시 붙여 넣는 것이 번거로워요. 네이버 블로그 글쓰기 화면 옆 패널에서, 지금 쓰는 글을 단추 한 번으로 점검하는 것이 목표예요.

## 사용자 시나리오

1. 웹 화면의 "확장 프로그램 받기"로 zip을 받아 크롬에 설치해요 ([설치 안내](../extension-install.md)).
2. 글쓰기 화면에서 PromPatch 아이콘을 누르면 옆에 패널이 열려요.
3. 패널에 가이드를 붙여 넣고 "점검하기"를 눌러요. 그때 편집 중인 글을 읽어 점검해요.
4. 글을 고친 뒤 "다시 확인"을 눌러요.

## 설계와 이유

- 블로거가 단추를 누를 때만, 지금 쓰는 본인 글만 읽어요. 네이버 화면에 늘 넣어 두는 코드(`content_scripts`)가 없어요.
- 네이버 화면을 고치거나 자동으로 입력하지 않아요. 읽기만 해요.
- 내 글은 확장에도 서버에도 저장하지 않아요.
- 권한은 여섯이고 `<all_urls>`는 쓰지 않아요. 권한마다 왜 필요한지 [extension/README.md](../../extension/README.md)에 적었어요.
- 새 점검 규칙은 없어요. 화면과 점검 요청 만들기는 `fe/`의 파일을 그대로 쓰고(`extension/make.py`가 모아요), 점검은 같은 서버가 해요. 웹과 확장의 결과가 달라지지 않게 하려는 것이에요.
- 지키는 선 전체는 extension/README.md의 "지키는 선" 표에 있고, `extension/test_extension.py`가 그 선을 시험해요.
- 네이버의 사전 허락이나 법률 검토를 받은 것은 아니에요.

## 완료 기준

- `python extension/make.py`로 만든 폴더를 크롬에 설치하고, 글쓰기 화면에서 지어낸 글로 "점검하기"를 누르면 패널에 결과가 나와요.
- `python -m unittest extension.test_extension`이 통과해요 (2026-12-03: 14개. 브라우저 시험은 엣지나 크로미움이 있을 때만 돌아요).

## 관련 자료

- 코드: `extension/make.py`, `extension/panel.html`, `extension/panel.js`, `extension/background.js`, `be/server.py`의 `/extension.zip`
- 테스트: `extension/test_extension.py`, `be/test_extension_zip.py`
- 이슈: [#50](https://github.com/prompatch-team/prompatch-check/issues/50)
- PR: [#51](https://github.com/prompatch-team/prompatch-check/pull/51), [#65](https://github.com/prompatch-team/prompatch-check/pull/65), [#75](https://github.com/prompatch-team/prompatch-check/pull/75), [#81](https://github.com/prompatch-team/prompatch-check/pull/81)
- 아직 없는 것 (extension/README.md): 아래 태그 칸 읽기, 네이버 편집 화면 안에 표시하기, 크롬 웹 스토어 등록
