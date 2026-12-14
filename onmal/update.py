"""모델 무결성 검사 · 모델 업데이트 · 프로그램 업데이트.

모델 폴더마다 manifest.json 을 둔다: {"key", "repo", "revision", "files": {상대경로: {"size", "sha256"}}, "source", "installed_at"}
- 무결성: 크기 비교(빠름) / SHA-256 전체 비교(정밀). 기준값은 Hugging Face 원본의 해시에서 왔다(make_manifest).
- 모델 업데이트: Hugging Face 최신 커밋과 비교 → 바뀐 파일만 임시 폴더에 받기 → 원본 해시로 검사 → 새 폴더 완성·검사
  → 기존 폴더는 models/_backup/ 으로 옮겨 보관(지우지 않음) → 새 폴더를 제자리에. 어느 단계든 실패하면 기존 폴더를 되돌린다.
- 프로그램 업데이트: 설정의 업데이트 정보 주소(onmal_update.json)를 읽어 새 버전이면 알림.
  코드만 바뀐 업데이트(code_zip)는 프로그램 안에서 받아 검사 후 onmal/ 을 교체(기존은 _backup/ 에 보관, 실패 시 복구).
  실행 환경까지 바뀐 업데이트는 새 Setup/Portable 을 받도록 안내만 한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

from . import models, paths
from .version import VERSION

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
    return tuple(int(x) for x in str(v).split(".") if x.isdigit())


def model_files(d: Path) -> list[Path]:
    return sorted(p for p in d.rglob("*") if p.is_file() and not set(p.relative_to(d).parts) & set(SKIP)
                  and p.name != "manifest.json")


def _hf_offline(off: bool):
    import huggingface_hub.constants as c
    os.environ["HF_HUB_OFFLINE"] = "1" if off else "0"
    c.HF_HUB_OFFLINE = off


# ---------------- manifest 만들기·검사 ----------------
def make_manifest(key: str, d: Path, source: str = "bundled") -> dict:
    """설치된 모델 폴더의 manifest 를 만든다. Hugging Face 내려받기 기록(.cache/.../*.metadata)이 있으면
    그 원본 해시와 대조해 하나라도 다르면 예외(손상된 채로 배포·설치하지 않기 위해)."""
    meta = d / ".cache" / "huggingface" / "download"
    files, revision = {}, ""
    for f in model_files(d):
        rel = f.relative_to(d).as_posix()
        digest = sha256(f)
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


def apply_model_update(key: str, upd: dict, progress=None, log=print) -> Path:
    """바뀐 파일만 받아 새 폴더를 만들고 검사한 뒤 교체. 실패하면 기존 폴더를 그대로 두거나 되돌린다."""
    m = models.CATALOG[key]
    cur_dir = paths.model_dir(m["dir"])
    dest = paths.MODELS_W / m["dir"]
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    stage = paths.MODELS_W / "_staging" / f"{m['dir']}_{stamp}"
    new = paths.MODELS_W / "_staging" / f"{m['dir']}_{stamp}_new"
    backup = paths.MODELS_W / "_backup" / f"{m['dir']}_{(read_manifest(key) or {}).get('revision', 'old')[:8]}_{stamp}"
    _hf_offline(False)
    try:
        from huggingface_hub import hf_hub_download
        # 1) 바뀐 파일만 임시 폴더에 받기 → 원본 해시로 검사
        for i, f in enumerate(upd["files"]):
            log(f"받는 중: {f['file']} ({f['size'] / 2**20:.0f}MB)")
            p = Path(hf_hub_download(m["repo"], f["file"], revision=upd["revision"], local_dir=str(stage)))
            if p.stat().st_size != f["size"] or (f["sha256"] and sha256(p) != f["sha256"]):
                raise RuntimeError(f"받은 파일이 원본과 다릅니다: {f['file']}")
            if progress:
                progress(i + 1, len(upd["files"]))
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
        man = make_manifest(key, new, source="update")
        if man["revision"] != upd["revision"]:
            raise RuntimeError("새 폴더의 커밋 정보가 예상과 다릅니다.")
        bad = verify(key, full=True, d=new)
        if bad:
            raise RuntimeError("새 모델 검사 실패: " + "; ".join(bad[:3]))
    except BaseException:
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
    req = urllib.request.Request(url, headers={"User-Agent": "StacyOnmalAI-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check_app(info: dict) -> dict | None:
    app = info.get("app") or {}
    if not app.get("version") or vtuple(app["version"]) <= vtuple(VERSION):
        return None
    return app


def apply_code_update(app: dict, progress=None, log=print) -> Path:
    """코드만 바뀐 업데이트: zip 받기 → SHA-256 검사 → 압축 풀어 버전 확인 → onmal/ 교체(기존은 _backup 에 보관)."""
    cz = app.get("code_zip")
    if not cz:
        raise RuntimeError("이 업데이트는 프로그램 안에서 설치할 수 없습니다. 새 설치 파일을 받아 주세요.")
    if not os.access(paths.ROOT, os.W_OK):
        raise RuntimeError("프로그램 폴더에 쓸 권한이 없습니다. 새 설치 파일로 업데이트해 주세요.")
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    (paths.CACHE / "update").mkdir(parents=True, exist_ok=True)
    import tempfile
    work = Path(tempfile.mkdtemp(prefix=stamp + "_", dir=paths.CACHE / "update"))   # 실패 직후 다시 시도해도 이름이 겹치지 않게
    zf = work / "code.zip"
    log(f"받는 중: Ver {app['version']} 코드 ({cz.get('size', 0) / 2**20:.1f}MB)")
    req = urllib.request.Request(cz["url"], headers={"User-Agent": "StacyOnmalAI-updater"})
    with urllib.request.urlopen(req, timeout=60) as r, open(zf, "wb") as out:
        shutil.copyfileobj(r, out)
    if sha256(zf) != cz["sha256"]:
        raise RuntimeError("받은 업데이트 파일이 손상되었습니다(해시 불일치). 다시 시도하세요.")
    ex = work / "x"
    with zipfile.ZipFile(zf) as z:
        if any(n.startswith(("/", "..")) or ".." in Path(n).parts for n in z.namelist()):
            raise RuntimeError("업데이트 파일 구조가 올바르지 않습니다.")
        z.extractall(ex)
    vfile = ex / "onmal" / "version.py"
    got = {}
    exec(compile(vfile.read_text(encoding="utf-8"), str(vfile), "exec"), got)   # 우리 배포 파일(해시 검사 통과)만 실행
    if got.get("VERSION") != app["version"]:
        raise RuntimeError(f"업데이트 파일 버전({got.get('VERSION')})이 안내된 버전({app['version']})과 다릅니다.")
    backup = paths.ROOT / "_backup" / f"onmal_v{VERSION}_{stamp}"
    backup.parent.mkdir(exist_ok=True)
    os.replace(paths.ROOT / "onmal", backup)
    try:
        shutil.copytree(ex / "onmal", paths.ROOT / "onmal")
    except BaseException:
        shutil.rmtree(paths.ROOT / "onmal", ignore_errors=True)
        os.replace(backup, paths.ROOT / "onmal")
        raise
    if progress:
        progress(1, 1)
    log(f"Ver {app['version']} 로 교체했습니다. 이전 코드 보관: {backup}. 프로그램을 다시 시작하면 적용됩니다.")
    return backup


def rollback_code(backup: Path) -> None:
    failed = paths.ROOT / "_backup" / f"onmal_실패본_{time.strftime('%Y-%m-%d_%H-%M-%S')}"
    os.replace(paths.ROOT / "onmal", failed)
    os.replace(backup, paths.ROOT / "onmal")
