"""FFprobe/FFmpeg: 길이 조회, 16kHz 모노 wav 추출."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import paths

FFMPEG = paths.exe("ffmpeg")
FFPROBE = paths.exe("ffprobe")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # pythonw 에서 콘솔 창이 뜨지 않게


def probe(path: str) -> dict:
    """{'duration': 초, 'audio': 오디오 스트림 수}. 읽을 수 없으면 RuntimeError."""
    r = subprocess.run([FFPROBE, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
                       capture_output=True, creationflags=NOWIN)
    if r.returncode != 0:
        raise RuntimeError("파일을 읽을 수 없습니다(ffprobe 실패): " + r.stderr.decode("utf-8", "ignore")[:300])
    j = json.loads(r.stdout)
    audio = [s for s in j.get("streams", []) if s.get("codec_type") == "audio"]
    if not audio:
        raise RuntimeError("오디오 트랙이 없는 파일입니다.")
    return {"duration": float(j.get("format", {}).get("duration") or 0), "audio": len(audio)}


def extract_wav(src: str, dst: Path, track: int = 0) -> Path:
    """음성 인식용 16kHz 모노 PCM wav 로 변환."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([FFMPEG, "-nostdin", "-y", "-v", "error", "-i", src, "-map", f"0:a:{track}", "-vn",
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)],
                       capture_output=True, creationflags=NOWIN)
    if r.returncode != 0 or not dst.exists():
        raise RuntimeError("음성 추출 실패(ffmpeg): " + r.stderr.decode("utf-8", "ignore")[:300])
    return dst
