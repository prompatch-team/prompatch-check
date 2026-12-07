"""실제 화면 캡처 (디자인 적용 전·후 비교용). 지어낸 예시만 써요.

    python docs/ui/launch/shoot_app.py before     # 또는 after

- 웹: apps/web-legacy/index.html을 파일로 열어 예시 모드로 찍어요 (#shot-0 보관함이 있는 처음 화면, #shot-3 결과).
- 확장: 만든 확장을 엣지에 넣고 옆 패널 화면(panel.html)을 찍어요. 보관함에는 지어낸 캠페인 셋을 넣어요.
"""
import base64, hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from apps.extension import make                                   # noqa: E402
from tests.extension.test_extension import TEST_KEY, find_browser  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
tag = sys.argv[1] if len(sys.argv) > 1 else "after"
tmp = Path(tempfile.mkdtemp())


def shot(browser, url, name, size, extra=()):
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp / ('p-' + name)}",
                    "--hide-scrollbars", "--allow-file-access-from-files", f"--window-size={size}", "--virtual-time-budget=8000",
                    *extra, f"--screenshot={OUT / f'app-{tag}-{name}.png'}", url], capture_output=True, timeout=120)


fe = (ROOT / "apps/web-legacy" / "index.html").as_uri()
shot(CHROME, fe + "#shot-0", "first-pc", "1366,1300")
shot(CHROME, fe + "#shot-3", "result-pc", "1366,1500")
frame = tmp / "frame.html"
frame.write_text(f'<!doctype html><body style="margin:0;background:#ccc"><iframe src="{fe}#shot-3" style="width:390px;height:1700px;border:0;display:block;margin:0 auto"></iframe>', encoding="utf-8")
shot(CHROME, frame.as_uri(), "result-mobile", "480,1700")

# 확장 옆 패널
mock = (ROOT / "apps/web-legacy" / "mock-data.js").read_text(encoding="utf-8")
scen = {s["id"]: s for s in json.loads(mock[mock.index("{"):mock.rindex("}") + 1])["scenarios"]}
import os, socket, time  # noqa: E401
with socket.socket() as so:
    so.bind(("127.0.0.1", 0))
    port = so.getsockname()[1]
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "apps.api.server:app", "--port", str(port)], cwd=ROOT,
                       env={**os.environ, "PROMPATCH_AI_MODE": "recorded"},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)                                                  # 옆 패널이 부르는 진짜 서버
out = make.build(f"http://127.0.0.1:{port}", tmp / "dist").with_suffix("")
man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
(out / "manifest.json").write_text(json.dumps({**man, "key": TEST_KEY}), encoding="utf-8")
camps = {f"cshot{i}aaaa": {"id": f"cshot{i}aaaa", "savedAt": "2026-11-29", "name": name, "deadline": d, "deadlineFrom": "manual",
                           "guide": scen[sid]["guide"], "doc": scen[sid]["doc"], "form": scen[sid]["form"], "full": True,
                           "edits": {}, "gone": [], "last": None}
         for i, (sid, name, d) in enumerate([("sample-2", "바다숲 녹차 스틱", "2026-12-09"), ("sample-1", "봄날 브런치 카페", "2026-12-03"),
                                             ("sample-3", "물결 수분 크림", "2026-12-15")])}
(out / "shot-data.js").write_text("const SHOT = " + json.dumps({"camps": camps}, ensure_ascii=False) + ";", encoding="utf-8")
(out / "shot.js").write_text("""
(async () => { try {
  document.documentElement.style.maxWidth = '400px';
  // 가상 시간으로 찍어서, 확장 저장소를 기다리는 동안 서버를 불러 시간을 멈춰 둬요 (안 그러면 저장 전에 찍혀요)
  const tick = () => fetch(PROMPATCH_SERVER + '/api/health', { cache: 'no-store' }).then(() => {}, () => {});
  const during = async promise => { let done = false; promise.then(() => { done = true; }, () => { done = true; }); while (!done) await tick(); return promise; };
  await during(chrome.storage.local.set({ 'pp.campaigns': SHOT.camps, 'pp.onboarded': true }));
  S.onboarded = true;                                   // 캡처에서는 첫 사용 안내를 닫은 상태로
  await during(PromPatchVault.load());
  render();
  document.querySelector('[data-campaign="cshot0aaaa"] .vault-name').click();
  window.scrollTo(0, 0);
  document.title = 'SHOT-OK';
} catch (e) { document.title = 'SHOT-ERR ' + e; document.body.prepend(String(e)); } })();
""", encoding="utf-8")
page = (out / "panel.html").read_text(encoding="utf-8")
(out / "panel.html").write_text(page.replace("</body>", '<script src="shot-data.js"></script><script src="shot.js"></script></body>'), encoding="utf-8")
ext = "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(base64.b64decode(TEST_KEY)).hexdigest()[:32])
edge = find_browser()
for name, hash_ in (("panel-vault", ""),):
    shot(edge, f"chrome-extension://{ext}/panel.html{hash_}", name, "500,1300", (f"--load-extension={out}",))
srv.terminate()
srv.wait()
# 시안과 나란히: 왼쪽 시안 나(na-first-pc.png), 오른쪽 이번에 찍은 처음 화면 (둘 다 PC 1366px를 반으로 줄여요)
if tag == "after":
    pair = tmp / "pair.html"
    pair.write_text(
        '<!doctype html><meta charset="utf-8"><body style="margin:0;padding:16px;background:#fff;font:600 15px sans-serif;color:#222;display:flex;gap:16px">'
        + "".join(f'<figure style="margin:0;width:683px"><figcaption style="margin-bottom:8px">{cap}</figcaption>'
                  f'<img src="{(OUT / img).as_uri()}" style="width:683px;border:1px solid #bbb;display:block"></figure>'
                  for cap, img in (("시안 나 (na-first-pc.png)", "na-first-pc.png"), ("적용 후 (app-after-first-pc.png)", "app-after-first-pc.png")))
        + "</body>", encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={tmp / 'p-pair'}", "--hide-scrollbars",
                    "--allow-file-access-from-files", "--window-size=1414,720", "--virtual-time-budget=4000",
                    f"--screenshot={OUT / 'compare-first-pc.png'}", pair.as_uri()], capture_output=True, timeout=120)
shutil.rmtree(tmp, ignore_errors=True)
print("찍었어요:", sorted(p.name for p in OUT.glob(f"app-{tag}-*.png")))
