# 커밋 전 대조

- 상태: 만든 것
- owner(설계·책임): 공용 (`tools/`). 이슈 담당은 kartee-dev
- 지금까지 구현: 첫 버전: kartee-dev ([#20](https://github.com/prompatch-team/prompatch-check/pull/20))

## 문제와 목표

이 저장소는 공개예요. 개발하면서 실제 가이드와 글로 시험하다 보면 그 문장이 테스트나 문서에 섞여 들어가기 쉬워요. 커밋하기 전에 자동으로 걸러서, 실제 글의 문장과 블로그 주소, 키가 저장소에 들어가지 않게 하는 것이 목표예요.

## 사용자 시나리오

여기서 사용자는 팀원이에요.

1. 한 번만 설치해요: `python tools/leak_check.py --install`.
2. 커밋할 때마다 대조와 테스트가 자동으로 돌아요.
3. 실제 글의 문장이 섞여 있으면 커밋이 멈추고, 걸린 곳의 앞 20글자만 보여요.
4. 이슈나 PR에 올릴 글은 올리기 전에 `--text`로 봐요.

## 설계와 이유

- 원문은 각자 컴퓨터의 폴더에만 있어요. 도구는 그 폴더를 읽어 대조만 하고, 원문을 어디에도 보내거나 쓰지 않아요.
- 원문 폴더가 없는 컴퓨터에서도 돌아요. 그때는 블로그 주소와 키 모양만 봐요.
- 공백을 빼고 8글자 이상 이어진 원문 구절을 막아요. 여러 글에 똑같이 나오는 구절과 지어낸 예시에도 있는 구절은 흔한 말로 보고 빼요. 화면 글자까지 막으면 쓸 수 없기 때문이에요.
- 걸려도 괜찮은 화면 글자는 허용 목록(`tools/leak-allow.txt`)에 적어요. 실제 글 문장은 적지 않아요.
- 표준 라이브러리만 써요. 패키지를 깔지 않은 컴퓨터에서도 훅이 돌아야 해요.

## 완료 기준

- `python -m unittest tools.test_leak_check`가 통과해요 (2026-12-03: 14개).
- 원문 폴더에 있는 문장을 파일에 넣고 커밋하려고 하면 종료 코드 1로 멈춰요 (테스트가 지어낸 원문으로 이 경우를 봐요).

## 관련 자료

- 코드: `tools/leak_check.py`, `tools/leak_measure.py`, `tools/leak-allow.txt`
- 테스트: `tools/test_leak_check.py`
- 이슈: [#19](https://github.com/prompatch-team/prompatch-check/issues/19), [#43](https://github.com/prompatch-team/prompatch-check/issues/43)
- PR: [#20](https://github.com/prompatch-team/prompatch-check/pull/20), [#26](https://github.com/prompatch-team/prompatch-check/pull/26), [#98](https://github.com/prompatch-team/prompatch-check/pull/98)
