"""관리자 지표: 날마다 일의 개수만 세요 (누가 했는지, 무슨 글인지는 없어요).

- 서버 기록(events.log_event)이 부를 때마다 정해진 이름만 하루 단위로 1씩 올려요.
- 12/28 발표 숫자: 점검 수, 고칠 것이 1개 이상 나온 점검 수, 두 번째 캠페인을 점검한 기기 수, 초안 수와 복사 수,
  "유료 출시 알림 받기"를 누른 수, 가입·탈퇴 수.
- 세다가 실패해도 본래 일(점검, 초안)은 그대로 돌아요.
"""
from __future__ import annotations

import time

from . import db

ROUTES = {"check": "check", "extract": "extract", "judge": "judge", "signup": "signup", "login": "login", "account_deleted": "account_deleted",
          "subscribed": "subscribed", "unsubscribed": "unsubscribed"}


def names(event: str, fields: dict) -> list[str]:
    """서버 기록 한 줄 → 셀 이름들"""
    if event == "check" and fields.get("route") == "check":
        return ["check"] + (["check_fix"] if (fields.get("missing") or 0) > 0 else [])
    if event == "draft":
        return ["draft_polish" if fields.get("fixing") else "draft"]
    if event == "ui" and isinstance(fields.get("what"), str):
        return ["ui:" + fields["what"]]
    return [ROUTES[event]] if event in ROUTES and event != "check" else []


def bump(event: str, fields: dict) -> None:
    got = names(event, fields)
    if not got:
        return
    day = time.strftime("%Y-%m-%d", time.gmtime())
    try:
        with db.get().tx() as q:
            for name in got:
                q("INSERT INTO daily_counts (day, name, count) VALUES (?, ?, 1) "
                  "ON CONFLICT (day, name) DO UPDATE SET count = daily_counts.count + 1", (day, name))
    except Exception:                       # ponytail: 지표는 놓쳐도 돼요. 점검·초안을 막지 않아요
        pass


def report(days: int = 30) -> dict:
    """최근 days일의 이름별 합계와 날마다의 개수, 발표용 비율."""
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - (days - 1) * 86400))
    with db.get().tx() as q:
        rows = q("SELECT day, name, count FROM daily_counts WHERE day >= ? ORDER BY day, name", (since,))
    total: dict[str, int] = {}
    for _, name, n in rows:
        total[name] = total.get(name, 0) + n
    ratio = lambda a, b: round(total.get(a, 0) / total[b], 3) if total.get(b) else None
    return {"since": since, "total": total, "days": [{"day": d, "name": n, "count": c} for d, n, c in rows],
            "ratios": {"check_fix": ratio("check_fix", "check"),                         # 고칠 것이 1개 이상 나온 점검 비율
                       "reuse": ratio("ui:campaign_second", "ui:campaign_first"),        # 두 번째 캠페인까지 쓴 기기 비율 (우리 기준)
                       "notify": ratio("ui:pass_notify_click", "ui:pass_notice_show"),   # 점검 패스 안내를 본 수 가운데 알림 받기를 누른 비율
                       "copy": ratio("ui:draft_copy", "draft")}}
