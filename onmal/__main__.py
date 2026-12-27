from pathlib import Path

keep = open(Path(__file__).with_name("version.py"), "rb")   # 켜지는 중부터 끝날 때까지 업데이트가 onmal 폴더를 바꾸지 못하게  # noqa: SIM115

from .gui import main  # noqa: E402

main()
