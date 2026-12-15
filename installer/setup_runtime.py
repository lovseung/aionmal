"""개발·배포용 runtime(embeddable Python 3.12) 만들기: python installer/setup_runtime.py
runtime/ 이 없으면 python.org 공식 embeddable zip을 받아 풀고 pip을 넣은 뒤 requirements.txt 를 설치한다.
이미 있으면 requirements.txt 만 다시 맞춘다. pip 캐시는 작업 폴더 cache/pip 에 둔다(C: 공간 부족, 사용자 결정 2026-12-14).
"""
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RT = ROOT / "runtime"
CACHE = ROOT / "cache"
PY_VER = "3.12.10"
EMBED_URL = f"https://www.python.org/ftp/python/{PY_VER}/python-{PY_VER}-embed-amd64.zip"
GETPIP_URL = "https://bootstrap.pypa.io/get-pip.py"
# 번역 서버: llama.cpp 공식 Windows CUDA 12.4 빌드(MIT). 12.4 판이 13.x 보다 오래된 드라이버(Win10)에서도 동작
LLAMA_TAG = "b13171"
LLAMA_ZIPS = [f"llama-{LLAMA_TAG}-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"]


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        print("내려받는 중:", url)
        urllib.request.urlretrieve(url, dest)
    return dest


def make_runtime() -> None:
    z = fetch(EMBED_URL, CACHE / "downloads" / Path(EMBED_URL).name)
    RT.mkdir()
    zipfile.ZipFile(z).extractall(RT)
    # embeddable 은 기본으로 site-packages 를 안 읽는다 → ._pth 에 경로와 import site 를 넣는다
    pth = next(RT.glob("python3*._pth"))
    pth.write_text(f"python{PY_VER.replace('.', '')[:3]}.zip\n.\nLib\\site-packages\n..\nimport site\n", encoding="ascii")
    gp = fetch(GETPIP_URL, CACHE / "downloads" / "get-pip.py")
    subprocess.run([str(RT / "python.exe"), str(gp), "--no-warn-script-location"], check=True, env=pip_env())


def pip_env() -> dict:
    tmp = CACHE / "tmp"   # pip 은 %TEMP%(C:)에서 휠을 푼다 → torch(약 3GB)에서 C: 공간 부족으로 실패했음
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PIP_CACHE_DIR=str(CACHE / "pip"), PYTHONUTF8="1", TMP=str(tmp), TEMP=str(tmp))
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    return env


def make_bin() -> None:
    """bin/ffmpeg.exe·ffprobe.exe(PATH 의 FFmpeg 복사, 개발 PC 기준 gyan.dev 9.0.1 full build)와 bin/llama/ 를 만든다."""
    import shutil
    b = ROOT / "bin"
    b.mkdir(exist_ok=True)
    for exe in ("ffmpeg", "ffprobe"):
        if not (b / f"{exe}.exe").exists():
            src = shutil.which(exe)
            if not src:
                sys.exit(f"{exe} 를 PATH 에서 찾지 못했습니다. https://www.gyan.dev/ffmpeg/builds/ full build 를 bin/ 에 넣으세요.")
            shutil.copy(src, b / f"{exe}.exe")
    if not (b / "llama" / "llama-server.exe").exists():
        for z in LLAMA_ZIPS:
            f = fetch(f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}/{z}", CACHE / "downloads" / z)
            zipfile.ZipFile(f).extractall(b / "llama")


if __name__ == "__main__":
    make_bin()
    if not RT.exists():
        make_runtime()
    req = ROOT / "requirements.txt"
    subprocess.run([str(RT / "python.exe"), "-m", "pip", "install", "--no-warn-script-location", "-r", str(req)],
                   check=True, env=pip_env())
    # qwen-asr 는 transformers 4.57.6 을 고정 요구하지만 Qwen3-ASR 은 5.13+ 에서 지원 → 의존성 없이 설치(issue #220)
    nodeps = ROOT / "requirements-nodeps.txt"
    if nodeps.exists():
        subprocess.run([str(RT / "python.exe"), "-m", "pip", "install", "--no-deps", "--no-warn-script-location", "-r", str(nodeps)],
                       check=True, env=pip_env())
    # 화자 분리(pyannote.audio): 그대로 설치하면 torch 를 올리므로 실제 설치 결과를 고정한 목록을 의존성 없이 설치
    diar = ROOT / "requirements-diar.txt"
    if diar.exists():
        subprocess.run([str(RT / "python.exe"), "-m", "pip", "install", "--no-deps", "--no-warn-script-location", "-r", str(diar)],
                       check=True, env=pip_env())
    # Cohere Transcribe 2.0: transformers 5.27 을 별도 폴더에(Qwen 은 4.57.6 이 필요해 같은 곳에 둘 수 없음)
    extra = RT / "extra" / "cohere"
    py = [str(RT / "python.exe"), "-m", "pip", "install", "--no-deps", "--no-warn-script-location", "--upgrade"]
    subprocess.run(py + ["--target", str(extra), "-r", str(ROOT / "requirements-cohere.txt")], check=True, env=pip_env())
    subprocess.run(py + ["--target", str(extra / "_deps"), "-r", str(ROOT / "requirements-cohere-deps.txt")], check=True, env=pip_env())
    subprocess.run(py + ["--target", str(extra / "_deps"), "torchaudio==2.11.0+cu128", "--index-url",
                         "https://download.pytorch.org/whl/cu128"], check=True, env=pip_env())
    print("runtime 준비 완료:", RT)
    sys.exit(0)
