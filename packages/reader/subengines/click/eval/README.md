# click 평가 묶음 자리

- 사례 하나는 세 파일이에요: 지어낸 가이드(`samples/reader/<이름>.md`), 그 조건 목록(`samples/reader/conditions/<이름>.json`), 저장한 AI 답(`samples/reader/answers/<이름>.json`, `{"data": AI 답}`).
- 재는 명령(`python -m ai.subengines click`)은 지금 위 폴더만 읽어요. 다른 답 폴더는 `--answers 폴더`로 줘요 (파일 이름은 가이드 이름과 같게).
- 정답지는 아직 없어요. 담당이 직접 써서 이 폴더에 둬요 (Claude가 만들거나 고치지 않아요). 재는 명령도 아직 정답지와 견주지 않아요.
- 실제 가이드와 글은 넣지 않아요. 지어낸 것만 둬요.
