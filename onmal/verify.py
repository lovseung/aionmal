"""설치된 AI 모델 무결성 검사(명령줄): runtime\\python.exe -m onmal.verify [--pause]
모든 모델 파일을 원본 해시(SHA-256)와 비교한다. 문제가 없으면 종료 코드 0, 있으면 1.
설치 프로그램 마지막 화면의 '무결성 검사' 항목과 빌드 스크립트가 쓴다."""
import sys
import time

from . import models, update


def main() -> int:
    print("Stacy Onmal AI — 설치된 AI 모델 무결성 검사(원본 해시와 비교, 1~3분)\n", flush=True)
    bad_total, t0 = 0, time.time()
    for key, m in models.CATALOG.items():
        if not models.installed(key):
            print(f"· {m['name']}: 설치되어 있지 않음", flush=True)
            bad_total += 1
            continue
        bad = update.verify(key, full=True)
        bad_total += len(bad)
        print(f"· {m['name']}: {'정상' if not bad else '문제 ' + str(len(bad)) + '개'}", flush=True)
        for b in bad[:5]:
            print("    -", b, flush=True)
    print(f"\n결과: {'모두 정상입니다' if not bad_total else '문제가 있습니다. 프로그램을 다시 설치하거나 업데이트 창에서 모델을 다시 받으세요'}"
          f" ({time.time() - t0:.0f}초)", flush=True)
    if "--pause" in sys.argv:
        input("\n창을 닫으려면 Enter 키를 누르세요.")
    return 0 if not bad_total else 1


if __name__ == "__main__":
    sys.exit(main())
