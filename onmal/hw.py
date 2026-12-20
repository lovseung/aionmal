"""이 PC 의 하드웨어 감지(CPU·RAM·NVIDIA 그래픽 카드·그래픽 메모리·드라이버). Qt·torch 없이(가볍게, 몇 번 불러도 한 번만 잰다).
Portable 을 다른 PC 로 옮겨도 그 PC 에 맞게: GPU 가 없으면 CPU 로, 그래픽 메모리가 작으면 큰 번역 모델은 나눠 싣는다고 알리고,
맞춤 학습은 조건(NVIDIA·그래픽 메모리·드라이버)이 안 되면 미리 막는다."""
from __future__ import annotations

import ctypes
import functools
import os
import platform
import re
import subprocess

NOWIN = 0x08000000
MIN_DRIVER = 570        # 이 프로그램의 PyTorch(CUDA 12.8)·llama.cpp(CUDA 12) 가 쓰는 NVIDIA 드라이버 하한(이보다 낮으면 GPU 를 못 쓸 수 있음)


def _ram_gb() -> tuple[float, float]:
    class MS(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                    ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                    ("ae", ctypes.c_ulonglong)]
    m = MS()
    m.len = ctypes.sizeof(MS)
    try:
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.total / 2**30, m.avail / 2**30
    except Exception:  # noqa: BLE001 — Windows 가 아니면 모름
        return 0.0, 0.0


def _cpu() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return " ".join(str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).split())
    except OSError:
        return platform.processor() or "알 수 없음"


def _gpus() -> list[dict]:
    """NVIDIA 그래픽 카드 목록. nvidia-smi 는 NVIDIA 드라이버와 함께 설치된다(없으면 GPU 없음으로 봄).
    CUDA_VISIBLE_DEVICES 로 GPU 를 끈 경우도 따른다(PyTorch·llama.cpp 와 같은 판단)."""
    if os.environ.get("CUDA_VISIBLE_DEVICES", None) in ("", "-1"):
        return []
    try:
        # NVML 은 ProgramFiles 변수가 없으면 초기화에 실패한다(2026-12-21 실측) → 없을 때만 기본값을 넣어 실행
        env = {**os.environ, "ProgramFiles": os.environ.get("ProgramFiles", r"C:\Program Files")}
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5, creationflags=NOWIN, env=env)
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for line in r.stdout.strip().splitlines() if r.returncode == 0 else []:
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 3 and p[1].replace(".", "").isdigit():
            out.append({"name": p[0], "vram_gb": int(float(p[1])) / 1024, "driver": p[2]})
    return out


@functools.lru_cache(maxsize=None)
def info() -> dict:
    total, avail = _ram_gb()
    return {"cpu": _cpu(), "cores": os.cpu_count() or 1, "ram_gb": total, "ram_free_gb": avail, "gpus": _gpus()}


def gpu() -> dict | None:
    """그래픽 메모리가 가장 큰 NVIDIA 카드(없으면 None)."""
    g = info()["gpus"]
    return max(g, key=lambda x: x["vram_gb"]) if g else None


def driver_major(g: dict | None) -> int:
    m = re.match(r"(\d+)", (g or {}).get("driver", ""))
    return int(m.group(1)) if m else 0


def summary() -> str:
    i, g = info(), gpu()
    s = f"이 PC: CPU {i['cpu']}({i['cores']}스레드) · RAM {i['ram_gb']:.0f}GB · "
    if not g:
        return s + "NVIDIA 그래픽 카드 없음 → 인식·번역을 CPU 로 처리합니다(느림). 맞춤 학습은 할 수 없습니다."
    s += f"그래픽 카드 {g['name']} {g['vram_gb']:.0f}GB(드라이버 {g['driver']})"
    if driver_major(g) < MIN_DRIVER:
        s += f" ⚠ 드라이버가 오래되어 GPU 를 못 쓸 수 있습니다 — NVIDIA 드라이버를 {MIN_DRIVER} 이상으로 업데이트하세요."
    return s


def size_gb(text: str) -> float:
    """모델 목록의 크기 글자('18.2GB') → 숫자."""
    m = re.search(r"([\d.]+)\s*GB", text or "")
    return float(m.group(1)) if m else 0.0


def fit_note(model_gb: float) -> str:
    """번역·인식 모델이 이 PC 의 그래픽 메모리에 들어가는지 쉬운 안내(문제없으면 빈 글자)."""
    g = gpu()
    if not g:
        return "NVIDIA 그래픽 카드가 없어 CPU 로 처리합니다(GPU 보다 많이 느림)."
    if model_gb and model_gb + 1.0 > g["vram_gb"]:
        return (f"모델({model_gb:.1f}GB)이 그래픽 메모리({g['vram_gb']:.0f}GB)보다 커서 일부를 CPU 메모리에 나눠 싣습니다(느려짐, 자동). "
                f"RAM 이 약 {model_gb - g['vram_gb'] + 2:.0f}GB 이상 남아 있어야 합니다.")
    return ""


def train_check(need_gb: float) -> tuple[bool, str]:
    """맞춤 학습 가능 여부와 이유. need_gb = 그 모델의 실측 그래픽 메모리 필요량."""
    g = gpu()
    if not g:
        return False, "NVIDIA 그래픽 카드가 없어 학습할 수 없습니다(4비트 학습은 NVIDIA GPU 가 필요)."
    if driver_major(g) < MIN_DRIVER:
        return False, f"그래픽 드라이버({g['driver']})가 오래되었습니다. NVIDIA 드라이버를 {MIN_DRIVER} 이상으로 업데이트하세요."
    if g["vram_gb"] + 0.3 < need_gb:
        return False, f"그래픽 메모리 {g['vram_gb']:.0f}GB — 이 모델은 {need_gb:.0f}GB 이상 필요합니다(더 작은 모델을 고르세요)."
    msg = f"{g['name']} {g['vram_gb']:.0f}GB"
    if info()["ram_gb"] and info()["ram_gb"] < 16:
        msg += f" · RAM {info()['ram_gb']:.0f}GB(16GB 미만이라 원본 불러오기가 느리거나 실패할 수 있음)"
    return True, msg
