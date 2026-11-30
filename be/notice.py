"""서비스 공지 한 줄 (점검 예정, 장애, 출시 소식). 화면 맨 위 띠로 보여요 (fe/account.js).

- 공지는 저장소 밖 설정 파일에서 읽어요: PROMPATCH_NOTICE_FILE. 모양:
  {"id": "2026-12-01-maint", "text": "12월 1일 밤 10시에 10분 동안 점검해요.", "level": "info", "until": "2026-12-02"}
  - id: 블로거가 "닫기"를 누르면 이 값을 기억해서 같은 공지를 다시 안 보여요. 공지를 바꾸면 id도 바꿔요.
  - level: info(알림) 또는 warn(장애·주의). until: 이 날까지 보여요 (그날 포함, 비우면 계속).
- 파일이 없거나 비면 공지가 없어요. 모양이 틀리면 공지를 보이지 않고 서버 기록에 코드만 남겨요 (서버는 그대로 돌아요).
- 글자는 화면에 글자(textContent)로만 넣어요. 링크·서식은 쓰지 않아요.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from .events import log_event

MAX_TEXT = 120


def current(today: str | None = None) -> dict | None:
    path = os.environ.get("PROMPATCH_NOTICE_FILE", "").strip()
    if not path or not Path(path).is_file():
        return None
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        nid, text, level, until = raw.get("id"), raw.get("text"), raw.get("level", "info"), raw.get("until")
        if not (isinstance(nid, str) and re.fullmatch(r"[\w.-]{1,40}", nid) and isinstance(text, str) and 0 < len(text.strip()) <= MAX_TEXT
                and level in ("info", "warn") and (until in (None, "") or (isinstance(until, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", until)))):
            raise ValueError("shape")
    except (ValueError, OSError):
        log_event("notice_bad", code="SHAPE")
        return None
    if until and until < (today or time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600))):      # 한국 날짜로
        return None
    return {"id": nid, "text": text.strip(), "level": level}
