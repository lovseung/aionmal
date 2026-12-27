"""프로그램 업데이트의 받기·검증·폴더 교체 시험(인터넷·화면 불필요, 시험 서버는 127.0.0.1). 실제 프로그램 폴더는 건드리지 않는다.
사용: runtime\\python.exe tests\\update_app_check.py"""
import hashlib
import http.server
import json
import shutil
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from onmal import apply_update, paths, update  # noqa: E402
from onmal.version import OLD_VERSION, VERSION  # noqa: E402

NEW = "99.1"
base = Path(tempfile.mkdtemp(prefix="onmal_upd_"))
fake = base / "프로그램 폴더"
www = base / "www"
www.mkdir()
hits = []


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a):
        super().__init__(*a, directory=str(www))

    def log_message(self, *a):
        hits.append(a)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_port}/"


def reset():
    shutil.rmtree(fake, ignore_errors=True)
    shutil.copytree(ROOT / "onmal", fake / "onmal", ignore=shutil.ignore_patterns("__pycache__", "assets"))


def make(name, ver, extra=None):
    z = www / f"{name}.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for f in (fake / "onmal").glob("*.py"):
            t = f.read_text(encoding="utf-8")
            zf.writestr(f"onmal/{f.name}", t.replace(f'VERSION = "{VERSION}"', f'VERSION = "{ver}"') if f.name == "version.py" else t)
        if extra:
            zf.writestr(extra, "x")
    return {"url": url + z.name, "sha256": hashlib.sha256(z.read_bytes()).hexdigest(), "size": z.stat().st_size}


def ver():
    return (fake / "onmal" / "version.py").read_text(encoding="utf-8").split('VERSION = "')[1].split('"')[0]


def ok(name, cond):
    print("통과" if cond else "실패", name)
    if not cond:
        sys.exit(1)


reset()
paths.ROOT, paths.CACHE = fake, base
good = make("good", NEW)
app = {"version": NEW, "date": "2026-12-27", "notes": ["요약"], "code_zip": good,
       "history": [{"version": v, "date": "", "changes": []} for v in (NEW, "99.0", VERSION, "1.0")]}
(www / "i.json").write_text(json.dumps({"app": app}), encoding="utf-8")
ok("새 버전 감지", update.check_app(update.auto_info(url + "i.json"))["version"] == NEW)
n = len(hits)
update.auto_info(url + "i.json")
ok("1시간 안에는 다시 요청하지 않음", len(hits) == n)
ok("건너뛴 버전의 내역도 포함, 지금 버전 이하는 뺌", [h["version"] for h in update.news(app)] == [NEW, "99.0"])
ok("같은 버전이면 알리지 않음", update.check_app({"app": {"version": VERSION}}) is None)
ok("1.9 보다 1.29 가 새 버전", update.vtuple("1.29") > update.vtuple("1.9"))
sys.path.insert(0, str(ROOT / "installer"))
from build import old_number  # noqa: E402
seq = ["1.9", "1.10", "1.29", "1.32", "1.3.3", "1.3.9", "1.4.0", "1.9.9", "2.0.0", "2.0.1"]
ok("번호 방식이 바뀌어도 순서가 맞음", all(update.vtuple(a) < update.vtuple(b) for a, b in zip(seq, seq[1:])))
ok("안내하는 번호 = 켜졌음 표시 = 같은 버전", old_number(VERSION) == OLD_VERSION and update.vtuple(OLD_VERSION) == update.vtuple(VERSION) and update.show(OLD_VERSION) == VERSION)
before = lambda v: tuple(int(x) for x in v.split("."))  # noqa: E731    1.29~1.32 의 비교 방식
ok("1.32 도 새 번호를 새 버전으로 봄", all(before(old_number(v)) > before("1.32") for v in seq[4:]))

for label, cz in (("손상 파일", dict(good, sha256="0" * 64)), ("버전 불일치", make("wrong", "99.2")), ("폴더 밖 경로", make("evil", NEW, "../evil.txt")),
                  ("http 주소", dict(good, url="http://example.com/a.zip")), ("없는 파일", dict(good, url=url + "none.zip"))):
    try:
        update.prepare_code_update(dict(app, code_zip=cz), log=lambda m: None)
        ok(label + " 거부", False)
    except Exception as e:  # noqa: BLE001
        ok(f"{label} 거부: {e}", ver() == VERSION and not list((fake / "_update").glob("x_*")) and not (base / "evil.txt").exists())
try:
    update.prepare_code_update(app, log=lambda m: None, cancelled=lambda: True)
    ok("취소", False)
except update.Cancelled:
    ok("취소하면 찌꺼기 없음", not list((fake / "_update").glob("x_*")))


class P:                       # 새 버전 과정 흉내
    def __init__(self, alive):
        self.alive = alive

    def poll(self):
        return None if self.alive else 3

    def kill(self):
        self.alive = False

    def wait(self):
        pass


def swap(started):
    stage = update.prepare_code_update(app, log=lambda m: None)

    def start(root, **env):
        if started and "ONMAL_UPDATE_MARK" in env:
            Path(env["ONMAL_UPDATE_MARK"]).write_text(NEW, encoding="utf-8")
        return P(started)
    apply_update.start = start
    return apply_update.run(fake, stage, VERSION, NEW, 0, NEW)


ok("켜지지 않는 새 버전 → 되돌림: " + (r := swap(False)), r and ver() == VERSION and not (fake / "_update" / "backup.txt").exists())
hold = open(fake / "onmal" / "version.py", "rb")
_mv = apply_update.move
apply_update.move = lambda a, b, sec=1: _mv(a, b, 1)
ok("창이 하나 더 켜져 있음 → 바꾸지 않음", swap(True) and ver() == VERSION)
hold.close()
ok("적용하고 이전 버전 보관", swap(True) == "" and ver() == NEW and any((fake / "_backup").glob(f"onmal_v{VERSION}_*")))
srv.shutdown()
shutil.rmtree(base)
print("프로그램 업데이트 시험: 모두 통과")
