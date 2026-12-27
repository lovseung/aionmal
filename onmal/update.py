"""모델 무결성 검사 · 모델 업데이트 · 프로그램 업데이트.

모델 폴더마다 manifest.json 을 둔다: {"key", "repo", "revision", "files": {상대경로: {"size", "sha256"}}, "source", "installed_at"}
- 무결성: 크기 비교(빠름) / SHA-256 전체 비교(정밀). 기준값은 Hugging Face 원본의 해시에서 왔다(make_manifest).
- 모델 업데이트: Hugging Face 최신 커밋과 비교 → 바뀐 파일만 임시 폴더에 받기 → 원본 해시로 검사 → 새 폴더 완성·검사
  → 기존 폴더는 models/_backup/ 으로 옮겨 보관(지우지 않음) → 새 폴더를 제자리에. 어느 단계든 실패하면 기존 폴더를 되돌린다.
- 프로그램 업데이트: 설정의 업데이트 정보 주소(onmal_update.json)를 읽어 새 버전이면 알림.
  코드만 바뀐 업데이트(code_zip)는 받아 검사한 뒤 프로그램을 끄고 apply_update.py 가 onmal/ 을 교체한다(기존은 _backup/ 에 보관, 실패 시 복구).
  실행 환경까지 바뀐 업데이트는 새 Setup/Portable 을 받도록 안내만 한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from . import models, paths
from .version import DIST_ID, EXE, VERSION

DEFAULT_UPDATE_URL = "https://github.com/lovseung/aionmal/releases/latest/download/onmal_update.json"
SKIP = (".cache",)                      # 내려받기 도구의 기록 폴더는 검사·배포 대상이 아니다


# ---------------- 공통 ----------------
def sha256(f: Path, chunk: int = 8 << 20) -> str:
    h = hashlib.sha256()
    with open(f, "rb") as fp:
        while b := fp.read(chunk):
            h.update(b)
    return h.hexdigest()


def git_blob_sha1(f: Path) -> str:
    """Hugging Face 가 작은(비 LFS) 파일에 주는 해시 = git blob SHA-1."""
    data = f.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def vtuple(v: str) -> tuple:
    """예전 번호 방식도 같은 버전으로 본다: 1.32 = 1.3.2"""
    t = tuple(int(x) for x in str(v).split(".") if x.isdigit())
    return (t[0], *divmod(t[1], 10)) if len(t) == 2 else t


def show(v: str) -> str:
    return ".".join(map(str, vtuple(v)))


def model_files(d: Path) -> list[Path]:
    return sorted(p for p in d.rglob("*") if p.is_file() and not set(p.relative_to(d).parts) & set(SKIP)
                  and p.name != "manifest.json")


def _hf_offline(off: bool):
    import huggingface_hub.constants as c
    os.environ["HF_HUB_OFFLINE"] = "1" if off else "0"
    c.HF_HUB_OFFLINE = off


# ---------------- manifest 만들기·검사 ----------------
def make_manifest(key: str, d: Path, source: str = "bundled", known: dict | None = None) -> dict:
    """설치된 모델 폴더의 manifest 를 만든다. Hugging Face 내려받기 기록(.cache/.../*.metadata)이 있으면
    그 원본 해시와 대조해 하나라도 다르면 예외(손상된 채로 배포·설치하지 않기 위해).
    known = {파일: 해시} 는 이미 확인된 파일이라 다시 계산하지 않는다(35GB 모델에서 몇 분씩 걸림)."""
    meta = d / ".cache" / "huggingface" / "download"
    files, revision = {}, ""
    for f in model_files(d):
        rel = f.relative_to(d).as_posix()
        digest = (known or {}).get(rel) or sha256(f)
        mf = meta / (rel + ".metadata")
        if mf.exists():
            rev, etag = mf.read_text(encoding="utf-8").split("\n")[:2]
            revision = revision or rev.strip()
            etag = etag.strip().strip('"')
            ok = etag == digest if len(etag) == 64 else etag == git_blob_sha1(f)
            if not ok:
                raise RuntimeError(f"원본과 해시가 다른 파일: {d.name}/{rel}")
        files[rel] = {"size": f.stat().st_size, "sha256": digest}
    m = {"key": key, "repo": models.CATALOG[key]["repo"], "revision": revision, "files": files,
         "source": source, "installed_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    (d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return m


def read_manifest(key: str) -> dict | None:
    f = paths.model_dir(models.CATALOG[key]["dir"]) / "manifest.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def verify(key: str, full: bool = False, d: Path | None = None, progress=None) -> list[str]:
    """문제 목록을 돌려준다(빈 목록 = 정상). full=False 는 파일 유무·크기만, True 는 SHA-256 까지."""
    d = d or paths.model_dir(models.CATALOG[key]["dir"])
    try:
        man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["manifest.json 없음(무결성 기준 없음)"]
    bad = []
    items = list(man["files"].items())
    for i, (rel, info) in enumerate(items):
        f = d / rel
        if not f.exists():
            bad.append(f"없음: {rel}")
        elif f.stat().st_size != info["size"]:
            bad.append(f"크기 다름: {rel}")
        elif full and sha256(f) != info["sha256"]:
            bad.append(f"내용 손상(해시 불일치): {rel}")
        if progress:
            progress(i + 1, len(items))
    return bad


# ---------------- 모델 업데이트 ----------------
def check_model(key: str) -> dict | None:
    """Hugging Face 최신 커밋과 비교. 새 버전이 있으면 {대상·버전·용량·변경 사항·바뀐 파일} 을, 없으면 None."""
    m = models.CATALOG[key]
    cur = read_manifest(key) or {"revision": "", "files": {}}
    _hf_offline(False)
    try:
        from huggingface_hub import HfApi
        api = HfApi()
        info = api.model_info(m["repo"], files_metadata=True)
        if info.sha == cur.get("revision"):
            return None
        want = set(m.get("files") or [])
        changed, total = [], 0
        for s in info.siblings:
            if want and s.rfilename not in want:
                continue
            sha = s.lfs.sha256 if s.lfs else None
            old = cur["files"].get(s.rfilename)
            # 작은 파일은 Hugging Face 가 SHA-256 을 주지 않으므로 크기로만 비교하고, 크기가 같아도 커밋이 바뀌면 다시 받는다
            if old is None or old["size"] != s.size or (sha and old["sha256"] != sha) or not sha:
                changed.append({"file": s.rfilename, "size": s.size or 0, "sha256": sha})
                total += s.size or 0
        notes = []
        for c in api.list_repo_commits(m["repo"]):
            if c.commit_id == cur.get("revision"):
                break
            notes.append(f"{c.created_at:%Y-%m-%d} {c.title}")
            if len(notes) >= 10:
                break
        return {"key": key, "name": m["name"], "current": (cur.get("revision") or "없음")[:8], "new": info.sha[:8],
                "revision": info.sha, "size": total, "files": changed, "notes": notes}
    finally:
        _hf_offline(True)


def docs_only(upd: dict, got: Path | None = None, cur: Path | None = None) -> bool:
    """바뀐 것이 설명 문서·그림뿐인지(모델 동작에 영향이 없어 실행 검사가 필요 없음).
    작은 파일은 커밋이 바뀌면 모두 다시 받으므로, 받은 뒤(got)에는 지금 파일(cur)과 내용까지 비교한다."""
    def same(f: dict) -> bool:
        n = f["file"]
        if Path(n).name in ("LICENSE", ".gitattributes") or n.lower().endswith((".md", ".png", ".jpg")):
            return True
        return bool(got and cur and not f["sha256"] and (cur / n).exists() and (cur / n).read_bytes() == (got / n).read_bytes())
    return all(same(f) for f in upd["files"])


def _watch(stage: Path, total: int, progress, stop: threading.Event) -> None:
    """받는 동안 임시 폴더 크기로 진행률을 알린다(MB)."""
    while not stop.wait(1):
        try:
            got = sum(f.stat().st_size for f in stage.rglob("*") if f.is_file())
        except OSError:                     # 받은 파일이 막 이름을 바꾸는 중
            continue
        progress(min(got, total) >> 20, max(total >> 20, 1))


def apply_model_update(key: str, upd: dict, progress=None, log=print, cancelled=lambda: False) -> Path:
    """바뀐 파일만 받아 새 폴더를 만들고 검사한 뒤 교체. 실패하면 기존 폴더를 그대로 두거나 되돌린다."""
    m = models.CATALOG[key]
    cur_dir = paths.model_dir(m["dir"])
    dest = paths.MODELS_W / m["dir"]
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    stage = paths.MODELS_W / "_staging" / f"{m['dir']}_{stamp}"
    new = paths.MODELS_W / "_staging" / f"{m['dir']}_{stamp}_new"
    backup = paths.MODELS_W / "_backup" / f"{m['dir']}_{(read_manifest(key) or {}).get('revision', 'old')[:8]}_{stamp}"
    old = (read_manifest(key) or {}).get("files", {})
    _hf_offline(False)
    got = threading.Event()
    try:
        from huggingface_hub import hf_hub_download
        if progress:
            threading.Thread(target=_watch, args=(stage, upd["size"], progress, got), daemon=True).start()
        # 1) 바뀐 파일만 임시 폴더에 받기 → 원본 해시로 검사
        for f in upd["files"]:
            if cancelled():
                raise Cancelled("멈췄습니다.")
            log(f"받는 중: {f['file']} ({f['size'] / 2**20:.0f}MB)")
            p = Path(hf_hub_download(m["repo"], f["file"], revision=upd["revision"], local_dir=str(stage)))
            if p.stat().st_size != f["size"] or (f["sha256"] and sha256(p) != f["sha256"]):
                raise RuntimeError(f"받은 파일이 원본과 다릅니다: {f['file']}")
        got.set()
        upd["same_model"] = docs_only(upd, stage, cur_dir)
        if progress:
            progress(0, 0)                         # 남은 시간을 알 수 없는 단계: 막대를 100% 에 세워 두지 않는다
        log("받기 끝. 새 모델 폴더를 만들고 검사하는 중…")
        # 2) 새 폴더 = 기존 파일(안 바뀐 것) + 받은 파일
        new.mkdir(parents=True)
        changed = {f["file"] for f in upd["files"]}
        if cur_dir.exists():
            for f in model_files(cur_dir):
                rel = f.relative_to(cur_dir).as_posix()
                if rel not in changed:
                    (new / rel).parent.mkdir(parents=True, exist_ok=True)
                    try:
                        os.link(f, new / rel)          # 같은 드라이브면 하드링크(공간·시간 절약)
                    except OSError:
                        shutil.copy2(f, new / rel)
        for rel in changed:
            (new / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stage / rel), new / rel)
        shutil.copytree(stage / ".cache", new / ".cache", dirs_exist_ok=True)
        # 안 바뀐 파일은 check_model 이 원본 해시와 같다고 확인한 것이라 크기만 보고 다시 읽지 않는다
        known = {r: x["sha256"] for r, x in old.items()
                 if r not in changed and (new / r).exists() and (new / r).stat().st_size == x["size"]}
        man = make_manifest(key, new, source="update", known=known)
        if man["revision"] != upd["revision"]:
            raise RuntimeError("새 폴더의 커밋 정보가 예상과 다릅니다.")
        bad = verify(key, d=new)                   # 해시는 바로 위에서 계산했으므로 유무·크기만
        if bad:
            raise RuntimeError("새 모델 검사 실패: " + "; ".join(bad[:3]))
        if cancelled():
            raise Cancelled("멈췄습니다.")
    except BaseException:
        got.set()
        _cleanup(stage, new)
        raise
    finally:
        _hf_offline(True)
    # 3) 교체: 기존 → _backup(보관), 새 → 제자리. 중간에 실패하면 되돌림
    moved = False
    try:
        if dest.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            os.replace(dest, backup)
            moved = True
        os.replace(new, dest)
    except BaseException:
        if moved and not dest.exists():
            os.replace(backup, dest)
        _cleanup(stage, new)
        raise
    _cleanup(stage)
    log(f"교체 완료. 이전 버전 보관: {backup if moved else '(이전 버전은 읽기 전용 설치 폴더에 그대로 있음)'}")
    return backup if moved else cur_dir


def rollback_model(key: str, backup: Path, log=print) -> None:
    """업데이트 뒤 검증에 실패했을 때: 새 폴더를 _backup 으로 비키고 이전 폴더를 제자리로."""
    m = models.CATALOG[key]
    dest = paths.MODELS_W / m["dir"]
    failed = paths.MODELS_W / "_backup" / f"{m['dir']}_실패본_{time.strftime('%Y-%m-%d_%H-%M-%S')}"
    if dest.exists():
        os.replace(dest, failed)
    if backup.exists() and backup.parent.name == "_backup":
        os.replace(backup, dest)
    log(f"이전 버전으로 되돌렸습니다. 실패한 새 버전은 {failed} 에 보관했습니다.")


def _cleanup(*dirs: Path) -> None:
    """업데이트 중 프로그램이 만든 임시 폴더만 지운다(사용자 파일·기존 모델은 건드리지 않음)."""
    for d in dirs:
        if d.exists() and "_staging" in d.parts:
            shutil.rmtree(d, ignore_errors=True)


# ---------------- 프로그램 업데이트 ----------------
def fetch_update_info(url: str, timeout: float = 15) -> dict:
    if not _safe_url(url):
        raise RuntimeError("https:// 로 시작하는 주소만 쓸 수 있습니다.")
    req = urllib.request.Request(url, headers={"User-Agent": f"{DIST_ID}-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if not _safe_url(r.geturl()):
            raise RuntimeError("안전하지 않은 주소로 넘겨져 받지 않았습니다.")
        return json.loads(r.read().decode("utf-8"))


def check_app(info: dict) -> dict | None:
    app = info.get("app") or {}
    if not app.get("version") or vtuple(app["version"]) <= vtuple(VERSION):
        return None
    return app


def news(app: dict) -> list[dict]:
    """지금 버전보다 새로운 버전들의 변경 내역(최신 먼저). 여러 버전을 건너뛰어도 사이 내역을 모두 보여 준다."""
    h = [x for x in app.get("history") or [] if vtuple(x["version"]) > vtuple(VERSION)]
    return h or [{"version": app["version"], "date": app.get("date", ""), "changes": app.get("notes") or []}]


def auto_info(url: str) -> dict:
    """켤 때 확인: 1시간 안에 다시 켜면 저장해 둔 결과를 쓴다."""
    f = paths.CACHE / "update_info.json"
    try:
        c = json.loads(f.read_text(encoding="utf-8"))
        if c["url"] == url and 0 <= time.time() - c["time"] < 3600:
            return c["info"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    info = fetch_update_info(url)
    f.write_text(json.dumps({"url": url, "time": time.time(), "info": info}, ensure_ascii=False), encoding="utf-8")
    return info


def _safe_url(u: str) -> bool:
    return u.startswith(("https://", "http://127.0.0.1:"))          # 127.0.0.1 은 시험 서버


class Cancelled(Exception):
    pass


def prepare_code_update(app: dict, progress=None, log=print, cancelled=lambda: False) -> Path:
    """코드만 바뀐 업데이트 준비: zip 받기 → SHA-256 검사 → 풀어서 버전 확인. 지금 프로그램은 건드리지 않는다.
    돌려준 폴더를 launch_apply 에 넘기면 프로그램이 끝난 뒤 바뀐다."""
    cz = app.get("code_zip")
    if not cz:
        raise RuntimeError("이 업데이트는 프로그램 안에서 설치할 수 없습니다. 새 설치 파일을 받아 주세요.")
    if not _safe_url(cz["url"]):
        raise RuntimeError("안전하지 않은 주소라 받지 않았습니다.")
    base = paths.ROOT / "_update"
    try:
        base.mkdir(exist_ok=True)
        (base / ".write_test").write_text("x")
        (base / ".write_test").unlink()
    except OSError:
        raise RuntimeError("프로그램 폴더에 쓸 권한이 없어 업데이트할 수 없습니다. 프로그램을 권한이 필요 없는 폴더(예: D 드라이브의 새 폴더)에 설치하거나 옮긴 뒤 다시 시도해 주세요.") from None
    for d in base.glob("x_*"):                 # 받다가 꺼져 남은 폴더(다른 창이 지금 받는 것은 건드리지 않게 하루 지난 것만)
        if time.time() - d.stat().st_mtime > 86400:
            shutil.rmtree(d, ignore_errors=True)
    import tempfile
    work = Path(tempfile.mkdtemp(prefix="x_", dir=base))
    try:
        zf = work / "code.zip"
        log(f"받는 중: Ver {show(app['version'])} ({cz.get('size', 0) / 2**20:.1f}MB)")
        req = urllib.request.Request(cz["url"], headers={"User-Agent": f"{DIST_ID}-updater"})
        got = 0
        with urllib.request.urlopen(req, timeout=20) as r, open(zf, "wb") as out:
            if not _safe_url(r.geturl()):
                raise RuntimeError("안전하지 않은 주소라 받지 않았습니다.")
            while b := r.read(1 << 16):
                if cancelled():
                    raise Cancelled("취소했습니다.")
                out.write(b)
                got += len(b)
                if progress:
                    progress(got, max(got, cz.get("size", 0)))
        if sha256(zf) != cz["sha256"]:
            raise RuntimeError("받은 업데이트 파일이 원본과 달라 적용하지 않았습니다. 지금 버전은 그대로 쓸 수 있습니다. 다시 시도해 주세요.")
        with zipfile.ZipFile(zf) as z:
            if any(n.startswith("/") or ":" in n or ".." in Path(n).parts for n in z.namelist()):
                raise RuntimeError("업데이트 파일 구조가 올바르지 않습니다.")
            z.extractall(work)
        new = work / "onmal"
        m = re.search(r'^VERSION = "([\d.]+)"', (new / "version.py").read_text(encoding="utf-8"), re.M)
        if not m or vtuple(m[1]) != vtuple(app["version"]) or not (new / "__main__.py").exists():
            raise RuntimeError(f"업데이트 파일 버전({m and show(m[1])})이 안내된 버전({show(app['version'])})과 다릅니다.")
        zf.unlink()
        return new
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def launch_apply(stage: Path, version: str) -> None:
    """업데이트 실행기를 켠다. 부른 쪽은 바로 프로그램을 끝내야 한다."""
    exe = paths.ROOT / "_update" / "apply_update.py"
    shutil.copy2(Path(__file__).with_name("apply_update.py"), exe)
    subprocess.Popen([str(paths.ROOT / "runtime" / "pythonw.exe"), str(exe), str(paths.ROOT), str(stage), VERSION, version, str(os.getpid()), show(version)],
                     cwd=paths.ROOT)


# 바탕 화면·시작 메뉴·작업 표시줄의 바로 가기가 옛 실행 파일을 가리키면 새 파일로 바꾼다. 하나라도 못 바꾸면 오류로 끝난다(옛 파일을 남김)
_LINKS = r"""$ErrorActionPreference = 'Stop'; $old = $env:ONMAL_OLD_EXE -split '\|'; $sh = New-Object -ComObject WScript.Shell
$dirs = @('Desktop', 'Programs', 'CommonDesktopDirectory', 'CommonPrograms' | ForEach-Object { [Environment]::GetFolderPath($_) }) + "$env:APPDATA\Microsoft\Internet Explorer\Quick Launch"
foreach ($f in @(Get-ChildItem -LiteralPath ($dirs | Where-Object { $_ -and (Test-Path -LiteralPath $_) }) -Filter *.lnk -Recurse -ErrorAction SilentlyContinue)) {
    $l = $sh.CreateShortcut($f.FullName); if ($old -notcontains $l.TargetPath) { continue }
    if ($old -contains ($l.IconLocation -replace ',-?\d+$')) { $l.IconLocation = "$env:ONMAL_NEW_EXE,0" }
    $l.TargetPath = $env:ONMAL_NEW_EXE; $l.Save()
    $n = $f.Name -replace '^Stacy Onmal', 'HoDol Onmal'
    if ($n -ne $f.Name -and $f.FullName -notlike '*User Pinned*' -and -not (Test-Path -LiteralPath (Join-Path $f.DirectoryName $n))) { Rename-Item -LiteralPath $f.FullName -NewName $n }
}"""


def refresh_launcher() -> None:
    """업데이트에 함께 온 실행기를 버전이 붙은 이름(HoDol_Onmal_AI_v<버전>.exe)으로 놓고, 바로 가기를 옮긴 뒤 옛 실행 파일을 지운다.
    중간에 못 하면 옛 파일이 그대로 남아 계속 쓸 수 있고, 다음에 켤 때 다시 한다."""
    src, dst = Path(__file__).with_name("launcher.exe"), paths.ROOT / EXE
    if not src.exists():                       # 개발 폴더
        return
    try:
        if not dst.exists() or src.read_bytes() != dst.read_bytes():
            tmp = dst.with_suffix(".new")
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
        old = [p for p in paths.ROOT.glob("*.exe") if p != dst and re.fullmatch(rf"StacyOnmalAI|{DIST_ID}_v[\d.]+", p.stem)]
        if old:
            env = {**os.environ, "ONMAL_OLD_EXE": "|".join(map(str, old)), "ONMAL_NEW_EXE": str(dst)}
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _LINKS], env=env, check=True,
                           capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
            for p in old:
                p.unlink()
    except (OSError, subprocess.SubprocessError):
        pass
