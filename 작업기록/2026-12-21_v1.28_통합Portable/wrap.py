"""감시 실행기: 파이썬 모듈을 그대로 실행하면서, Portable 폴더 바깥의 파일을 열거나 바깥 프로그램을 실행하면 기록한다.
사용: <portable 의 python.exe> wrap.py <기록 파일> <모듈 이름> [모듈 인자...]
허용: Portable 폴더, Windows 폴더, 임시 폴더, C:\\ProgramData\\StacyOnmalAI(MFA 영문 연결 폴더), 시험 자료 폴더(이 파일이 있는 곳)."""
import atexit
import json
import os
import runpy
import sys

LOG, MOD = sys.argv[1], sys.argv[2]
sys.argv = [MOD] + sys.argv[3:]
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.abspath(os.path.join(os.path.dirname(sys.executable), *([".."] * (3 if "tools" in sys.executable.lower() else 1))))
allow = [os.path.normcase(os.path.abspath(p)) for p in (root, os.environ.get("SYSTEMROOT", r"C:\Windows"), os.environ.get("TEMP", ""),
                                                        os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "StacyOnmalAI"), here) if p]
seen, outside = set(), []


def check(kind, p):
    try:
        p = os.fspath(p)
    except TypeError:
        return
    if isinstance(p, bytes):
        p = p.decode("utf-8", "ignore")
    if not isinstance(p, str) or len(p) < 3 or p[1:3] not in (":\\", ":/"):
        return                                            # 상대 경로·파이프·장치는 제외
    n = os.path.normcase(os.path.abspath(p))
    if any(n == a or n.startswith(a + os.sep) for a in allow):
        return
    if (kind, n) not in seen:
        seen.add((kind, n))
        outside.append([kind, p])


def hook(event, args):
    if event == "open" and args:
        check("열기", args[0])
    elif event == "subprocess.Popen" and args:
        check("실행", args[0] if isinstance(args[0], (str, bytes, os.PathLike)) else (args[1][0] if args[1] else ""))
    elif event in ("os.add_dll_directory", "ctypes.dlopen") and args:
        check("DLL", args[0])


@atexit.register
def save():
    json.dump({"root": root, "outside": outside}, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


sys.addaudithook(hook)
sys.path.insert(0, here)                 # 시험 스크립트(같은 폴더)를 모듈로 부를 수 있게
if MOD.endswith(".py"):
    sys.argv[0] = MOD
    runpy.run_path(MOD, run_name="__main__")
else:
    runpy.run_module(MOD, run_name="__main__", alter_sys=True)
