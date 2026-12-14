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


def info(path: str) -> list[str]:
    """플레이어 정보 꼬리표용: [영상 코덱, 음성 코덱, 채널] 예) ['AVC1', 'AAC', '2.0']. 읽지 못하면 빈 목록."""
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-print_format", "json", "-show_streams", path],
                           capture_output=True, creationflags=NOWIN, timeout=10)
        st = json.loads(r.stdout).get("streams", [])
    except Exception:  # noqa: BLE001
        return []
    tags = []
    v = next((s for s in st if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    a = next((s for s in st if s.get("codec_type") == "audio"), None)
    if v:
        tags.append((v.get("codec_tag_string") if v.get("codec_tag_string", "").isalnum() else v.get("codec_name", "")).upper())
    if a:
        tags.append(a.get("codec_name", "").upper())
        ch = a.get("channels") or 0
        tags.append({1: "1.0", 2: "2.0", 6: "5.1", 8: "7.1"}.get(ch, f"{ch}ch"))
    return [x for x in tags if x]


def extract_wav(src: str, dst: Path, track: int = 0) -> Path:
    """음성 인식용 16kHz 모노 PCM wav 로 변환."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([FFMPEG, "-nostdin", "-y", "-v", "error", "-i", src, "-map", f"0:a:{track}", "-vn",
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)],
                       capture_output=True, creationflags=NOWIN)
    if r.returncode != 0 or not dst.exists():
        raise RuntimeError("음성 추출 실패(ffmpeg): " + r.stderr.decode("utf-8", "ignore")[:300])
    return dst
