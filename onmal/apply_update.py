"""프로그램 업데이트 실행기. 본체와 따로 돌며, 본체가 끝난 뒤 onmal 폴더를 바꾸고 새 버전을 켠다.
본체가 이 파일을 _update/ 로 복사해 runtime/pythonw.exe 로 실행한다(바뀌는 폴더 안의 파일을 쓰지 않게). 표준 라이브러리만 쓴다.
사용: pythonw apply_update.py <프로그램 폴더> <새 onmal 폴더> <지금 버전> <새 버전> <본체 PID> <화면에 보일 새 버전>
<새 버전>은 예전 번호 방식(1.33)이다. 새 프로그램이 켜졌을 때 남기는 표시와 같아야 한다(version.py 의 OLD_VERSION).

폴더 이름 바꾸기 두 번으로 끝나므로 반쯤 섞인 상태가 없다. 새 버전이 켜진 것을 확인하기 전에 꺼지면 _update/backup.txt 가 남고,
실행기(HoDol_Onmal_AI_v<버전>.exe)가 다음에 켤 때 이전 버전으로 되돌린다. 도는 동안 _update/lock 을 잡아 실행기의 복구나 다른 업데이트와 겹치지 않는다.
켜져 있는 창은 onmal/version.py 를 열어 두어 폴더가 바뀌지 않는다."""
import ctypes
import msvcrt
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

START_LIMIT = 180           # 새 버전이 화면을 띄울 때까지 기다리는 시간(초). 느린 하드디스크 고려


def wait_exit(pid: int, sec: int) -> bool:
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)
    if not h:
        return True
    try:
        return k.WaitForSingleObject(ctypes.c_void_p(h), sec * 1000) == 0
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


def move(a: Path, b: Path, sec: float = 10) -> None:
    """백신 등이 잠깐 잡고 있을 수 있어 몇 초간 다시 해 본다."""
    end = time.time() + sec
    while True:
        try:
            return os.rename(a, b)
        except OSError:
            if time.time() > end:
                raise
            time.sleep(0.3)


def start(root: Path, **env) -> subprocess.Popen:
    e = {k: v for k, v in os.environ.items() if not k.startswith("ONMAL_UPDATE_") or k == "ONMAL_UPDATE_URL"}
    return subprocess.Popen([str(root / "runtime" / "pythonw.exe"), "-m", "onmal"], cwd=root, env={**e, **env})


def run(root: Path, stage: Path, old: str, new: str, pid: int, label: str) -> str:
    """'' = 성공, 아니면 사용자에게 보일 이유(이전 버전이 그대로 있음)."""
    work, cur = root / "_update", root / "onmal"
    if not wait_exit(pid, 60):
        return "프로그램이 닫히지 않아 업데이트하지 않았습니다."
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    backup = root / "_backup" / f"onmal_v{old}_{stamp}"
    backup.parent.mkdir(exist_ok=True)
    note, mark = work / "backup.txt", work / "started.txt"
    mark.unlink(missing_ok=True)
    note.write_text(str(backup.relative_to(root)), encoding="utf-8")
    try:
        move(cur, backup)
    except OSError:
        note.unlink()
        return "프로그램 창이 하나 더 켜져 있거나 다른 프로그램이 파일을 쓰고 있어 업데이트하지 않았습니다. 모두 닫고 다시 시도하세요."
    p = None
    try:
        move(stage, cur)
        p = start(root, ONMAL_UPDATE_MARK=str(mark), ONMAL_UPDATE_RESULT="ok")
    except OSError:
        pass
    end = time.time() + START_LIMIT
    while p and time.time() < end:
        try:
            started = mark.read_text(encoding="utf-8") == new
        except OSError:
            started = False
        if started:                       # 여기부터는 무엇이 실패해도 되돌리지 않는다(started.txt 가 있으면 실행기도 되돌리지 않음)
            try:
                note.unlink()
            except OSError:
                pass
            return ""
        if p.poll() is not None:
            break
        time.sleep(0.3)
    if p and p.poll() is None:
        p.kill()
        p.wait()
    if backup.exists():
        if cur.exists():
            move(cur, root / "_backup" / f"onmal_v{label}_실패본_{stamp}")
        move(backup, cur)
    note.unlink()
    return f"새 버전(Ver {label})이 제대로 켜지지 않아 이전 버전으로 되돌렸습니다."


def main() -> None:
    root, stage, old, new, pid = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5])
    label = sys.argv[6]
    lock = open(root / "_update" / "lock", "a+b")          # 과정이 끝나면 저절로 풀림  # noqa: SIM115
    try:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return                                             # 다른 창이 시작한 업데이트가 이미 진행 중: 그쪽이 끝내고 다시 켠다
    try:
        why = run(root, stage, old, new, pid, label)
    except Exception as e:  # noqa: BLE001
        why = f"업데이트하지 못했습니다({e})."
    try:
        with open(root / "_update" / "update.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Ver {old} → {label}: {why or '완료'}\n")
    except OSError:
        pass
    shutil.rmtree(stage.parent, ignore_errors=True)
    if why and (root / "onmal").exists():
        start(root, ONMAL_UPDATE_RESULT=why)


if __name__ == "__main__":
    main()
