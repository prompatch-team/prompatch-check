# icp 평가 묶음 자리

- 사례 하나는 세 파일이에요: 지어낸 가이드(`samples/reader/<이름>.md`), 그 조건 목록(`samples/reader/conditions/<이름>.json`), 저장한 AI 답(`samples/reader/answers/<이름>.json`, `{"data": AI 답}`).
- 재는 명령(`python -m ai.subengines icp`)은 지금 위 폴더만 읽어요. 다른 답 폴더는 `--answers 폴더`로 줘요 (파일 이름은 가이드 이름과 같게).
- 정답지는 담당이 직접 써서 이 폴더의 `answer-key.json`에 둬요 (Claude가 만들거나 고치지 않아요).
- 정답지와 견주는 명령: `python -m ai.subengines.icp.eval.score` (AI를 부르지 않아요. `--key`, `--answers`로 다른 파일·폴더를 줄 수 있어요)

## 정답지 칸 (`answer-key.json`)

가이드 이름(파일 이름에서 `.md`를 뺀 것)마다 칸 셋이에요.

```json
{"01-visit-food": {"target_quote": "", "readers_ok": [], "readers_bad": []}}
```

| 칸 | 넣을 것 |
| --- | --- |
| `target_quote` | 가이드에서 대상 고객을 말한 문장(글자 그대로). 없으면 `""` |
| `readers_ok` | 맞는 읽을 사람을 가리키는 핵심 낱말. 읽을 사람의 `who`·`situation`에 있으면 "맞음" |
| `readers_bad` | 어디에나 맞아서 나오면 안 되는 꼴의 낱말 |

낱말로 견줘요 (띄어쓰기는 보지 않아요). AI가 같은 사람을 매번 조금씩 다르게 써서 문장째로는 거의 안 맞아요.

## 재는 숫자

- 맨 앞 사람 맞음: 맨 앞 읽을 사람이 `readers_ok`에 맞는 가이드 수
- 맞는 사람: 나온 읽을 사람 가운데 `readers_ok`에 맞는 수
- 어디에나 맞는 사람: `readers_bad`에 걸리는 수
- 근거 틀림: "가이드 근거"로 나온 사람 가운데 인용이 `target_quote`도 아니고 `readers_ok` 낱말도 없는 수 (인용이 그 사람을 말하지 않음)
- 실제 가이드와 글은 넣지 않아요. 지어낸 것만 둬요.
