import os
import sys
from pathlib import Path

# pythonw 에는 출력 통로가 없어(None) 모델을 받을 때 진행 막대(tqdm)가 쓰다가 멈춘다
sys.stdout = sys.stdout or open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
sys.stderr = sys.stderr or open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115

keep = open(Path(__file__).with_name("version.py"), "rb")   # 켜지는 중부터 끝날 때까지 업데이트가 onmal 폴더를 바꾸지 못하게  # noqa: SIM115

from .gui import main  # noqa: E402

main()
