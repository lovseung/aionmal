"""맞춤 학습(LoRA) 환경 만들기: tools/train/python(약 4.7GB) + llama.cpp b13171 변환 스크립트. runtime 과 분리(transformers 버전이 다름).
- tools/train/python 은 runtime 의 내장형 파이썬 3.12 를 복사해 만든다 → 시스템 파이썬 없이, 폴더째 다른 PC 로 옮겨도 동작(venv 는 만든 PC 의 파이썬에 묶임).
- 패키지는 이 스크립트를 실행한 파이썬 3.12 의 pip 로 그 안에 설치(--target).
실행: py -3.12 installer\\setup_train.py [대상 폴더(기본 tools/train)]
- 이미 있으면 건너뜀. 내려받기 임시 파일은 작업 폴더 cache/pip 에(C 드라이브 여유가 적은 PC 대비).
- 2026-12-20 이 PC 에서 이 버전으로 Hy-MT3 7B·Gemma 4 12B 학습 실측(작업기록 lora_bench/비교표.md)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAG = "b13171"                       # bin/llama 의 llama-server 와 같은 빌드
PKGS = ["transformers==5.27.1", "peft==0.22.0", "bitsandbytes==0.51.0", "accelerate==1.16.0", "safetensors==0.8.0",
        "sentencepiece==0.2.3", "psutil==7.2.2", "huggingface_hub==2.8.0", "numpy==2.5.5"]


def run(cmd, env):
    print("실행:", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def main(dst: Path) -> None:
    if sys.version_info[:2] != (3, 12):
        sys.exit("파이썬 3.12 로 실행하세요(py -3.12). 패키지가 runtime 의 파이썬 3.12 와 맞아야 합니다.")
    home = dst / "python"
    py = home / "python.exe"
    site = home / "Lib" / "site-packages"
    cache = ROOT / "cache" / "pip"
    cache.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PIP_CACHE_DIR": str(cache), "TMP": str(cache), "TEMP": str(cache), "PYTHONUTF8": "1"}
    if not py.exists():
        site.mkdir(parents=True)
        for f in (ROOT / "runtime").iterdir():            # 파이썬 본체만(runtime 의 패키지는 넣지 않음)
            if f.is_file() and f.name != "python312._pth":
                shutil.copy2(f, home / f.name)
        # ..\..\.. = 프로그램 폴더(onmal), ..\llama.cpp-<TAG> = 변환 스크립트의 conversion 패키지.
        # 내장형 파이썬은 PYTHONPATH 도, 실행한 스크립트의 폴더도 검색하지 않으므로 여기서 정한다
        (home / "python312._pth").write_text(f"python312.zip\n.\nLib\\site-packages\n..\\..\\..\n..\\llama.cpp-{TAG}\nimport site\n",
                                             encoding="utf-8")
        pip = [sys.executable, "-m", "pip", "install", "-q", "--target", str(site)]
        run([*pip, "torch==2.11.0", "--index-url", "https://download.pytorch.org/whl/cu128"], env)
        run([*pip, *PKGS], env)
    else:
        print("학습 환경이 이미 있습니다:", py)
    src = dst / f"llama.cpp-{TAG}"
    if not (src / "convert_lora_to_gguf.py").exists():
        z = dst / "llama_src.zip"
        if not z.exists():
            print("llama.cpp 소스 받는 중…", flush=True)
            urllib.request.urlretrieve(f"https://github.com/ggml-org/llama.cpp/archive/refs/tags/{TAG}.zip", z)
        with zipfile.ZipFile(z) as f:
            root = f"llama.cpp-{TAG}/"
            want = [n for n in f.namelist() if n.startswith((root + "gguf-py/", root + "conversion/"))
                    or n in (root + "convert_lora_to_gguf.py", root + "convert_hf_to_gguf.py")]
            f.extractall(dst, want)
    (site / "gguf.pth").write_text(f"..\\..\\..\\llama.cpp-{TAG}\\gguf-py\n", encoding="utf-8")   # 상대 경로(폴더째 옮겨도 동작)
    r = subprocess.run([py, "-c", "import torch, transformers, peft, bitsandbytes, gguf; print('확인:', torch.__version__, "
                        "'CUDA', torch.cuda.is_available(), transformers.__version__, peft.__version__, bitsandbytes.__version__)"],
                       env=env, capture_output=True, text=True, encoding="utf-8")
    print(r.stdout.strip() or r.stderr.strip()[-500:])
    if r.returncode != 0:
        sys.exit(1)
    print("끝. 학습용 원본 모델은 프로그램의 ‘번역 맞춤 학습’ 창에서 ‘원본 받기’로 받습니다.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "tools" / "train")
