"""오프라인 시험: 배포본 런타임으로 ① 배포본에 든 모델 전부 자체 점검(실제 불러오기·처리) ② 화면 경로 처음부터 끝까지(인식+정렬+번역+저장)를
인터넷을 막은 상태에서 돌리고, 시험 프로세스와 모든 자식 프로세스(llama-server 포함)의 네트워크 연결을 1초마다 기록해
외부(127.0.0.1·::1 이외) 연결이 0건인지 확인한다.
인터넷 막기: 관리자 권한 없이 할 수 있는 방법 — 모든 HTTP 접속을 닿지 않는 프록시(127.0.0.1:9)로 보내고 Hugging Face·transformers 오프라인 설정을 켠다.
사용: python tests\\offline_check.py <배포 폴더> <결과 폴더> <미디어...>"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

dist, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()          # 자식 프로세스는 cwd=dist 에서 돌아 상대 경로가 어긋남
media = [str(Path(m).resolve()) for m in sys.argv[3:]]
out.mkdir(parents=True, exist_ok=True)
py = dist / "runtime" / "python.exe"
ROOT = Path(__file__).resolve().parent.parent
env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
       "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9", "ALL_PROXY": "http://127.0.0.1:9",
       "NO_PROXY": "127.0.0.1,localhost", "QT_QPA_PLATFORM": "offscreen", "QT_QPA_FONTDIR": "C:/Windows/Fonts"}
env.pop("PYTHONHOME", None)
env.pop("PYTHONPATH", None)

external, seen_pids, stop = [], set(), [False]


def watch(root_pid):
    while not stop[0]:
        try:
            tree = {root_pid} | {c.pid for c in psutil.Process(root_pid).children(recursive=True)}
        except psutil.Error:
            tree = {root_pid}
        seen_pids.update(tree)
        for c in psutil.net_connections(kind="inet"):
            if c.pid in tree and c.raddr and c.raddr.ip not in ("127.0.0.1", "::1"):
                external.append({"pid": c.pid, "remote": f"{c.raddr.ip}:{c.raddr.port}", "status": c.status})
        time.sleep(1)


def run(label, args):
    stop[0] = False
    t0 = time.time()
    p = subprocess.Popen(args, cwd=str(dist), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    th = threading.Thread(target=watch, args=(p.pid,), daemon=True)
    th.start()
    text = p.communicate()[0].decode("utf-8", "ignore")
    stop[0] = True
    th.join()
    return p.returncode, text, time.time() - t0


results = {}
sys.path.insert(0, str(dist))
from onmal import models as _models  # noqa: E402  배포본에 실제로 들어 있는 모델을 모두 점검(기본 묶음·전부 포함 공통)
from_key = [] if os.environ.get("ONMAL_E2E_ONLY") == "1" else [k for k, m in _models.CATALOG.items() if (dist / "models" / m["dir"] / m["check"]).exists()]   # 1 이면 모델 점검을 건너뛰고 처음부터 끝까지만
print("점검할 모델:", from_key)
for key in from_key:
    jf = out / f"selftest_{key}.json"
    jf.write_text(json.dumps({"mode": "selftest", "key": key}), encoding="utf-8")
    code, text, sec = run(key, [str(py), "-m", "onmal.worker", str(jf)])
    msg = [json.loads(x)["msg"] for x in text.splitlines() if x.startswith("{") and '"t": "log"' in x]
    ok = code == 0 and any("통과" in m for m in msg)
    results[key] = ok
    print(f"[자체 점검] {key}: {'통과' if ok else '실패'} ({sec:.0f}초) {msg[-1] if msg else text[-300:]}", flush=True)

code, text, sec = run("e2e", [str(py), str(ROOT / "tests" / "gui_e2e.py"), str(dist), str(out / "결과"), "en", *media])
last = [x for x in text.splitlines() if "처음부터 끝까지 시험" in x or x.startswith("[")]
results["e2e"] = code == 0
print(f"[처음부터 끝까지] {'통과' if code == 0 else '실패'} ({sec:.0f}초)", flush=True)
for x in last:
    print("   ", x, flush=True)

print(f"\n감시한 프로세스 {len(seen_pids)}개, 외부 네트워크 연결 {len(external)}건", flush=True)
for e in external[:10]:
    print("   외부 연결:", e, flush=True)
ok = all(results.values()) and not external
(out / "offline_summary.json").write_text(json.dumps({"results": results, "external": external, "pids": len(seen_pids)},
                                                     ensure_ascii=False, indent=1), encoding="utf-8")
print("오프라인 시험:", "통과" if ok else "실패", flush=True)
sys.exit(0 if ok else 1)
