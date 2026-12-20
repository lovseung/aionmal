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


def av_offset(path: str) -> float | None:
    """영상과 음성 스트림의 시작 시각 차이(초, 음성 - 영상). 영상이 없거나 읽지 못하면 None. 싱크 보정 전 검사용."""
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-print_format", "json", "-show_streams", path],
                           capture_output=True, creationflags=NOWIN, timeout=20)
        st = json.loads(r.stdout).get("streams", [])
    except Exception:  # noqa: BLE001
        return None
    v = next((x for x in st if x.get("codec_type") == "video" and x.get("disposition", {}).get("attached_pic") != 1), None)
    a = next((x for x in st if x.get("codec_type") == "audio"), None)
    if not v or not a:
        return None
    return round(float(a.get("start_time") or 0) - float(v.get("start_time") or 0), 3)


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


# ---------- 오디오 편집(비파괴): 원본은 읽기만 하고 결과는 항상 새 파일 ----------
def audio_filter(ops: list[dict]) -> str:
    """편집 목록 → FFmpeg -af 문자열. 화면 파형(wave.gain_curve)과 같은 규칙. 편집이 없으면 ''."""
    fs = []
    for o in ops:
        a, b = float(o["start"]), float(o["end"])
        en = f"enable='between(t,{a:.3f},{b:.3f})'"
        if o["op"] == "gain":
            fs.append(f"volume=volume={10 ** (o.get('db', 0) / 20):.4f}:{en}")
        elif o["op"] == "mute":
            fs.append(f"volume=volume=0:{en}")
        elif o["op"] == "fade_in":
            fs.append(f"volume=volume='(t-{a:.3f})/{max(b - a, 1e-3):.3f}':eval=frame:{en}")
        elif o["op"] == "fade_out":
            fs.append(f"volume=volume='({b:.3f}-t)/{max(b - a, 1e-3):.3f}':eval=frame:{en}")
    return ",".join(fs)


def free_name(p: Path) -> Path:
    """같은 이름이 있으면 (2), (3)… 을 붙인다(덮어쓰지 않음)."""
    p, n = Path(p), 2
    out = p
    while out.exists():
        out = p.with_name(f"{p.stem} ({n}){p.suffix}")
        n += 1
    return out


def render_audio(src: str, ops: list[dict], dst: Path, start: float | None = None, end: float | None = None, track: int = 0) -> Path:
    """편집을 반영한 wav(48kHz, 원본 채널). start/end 를 주면 그 구간만(미리 듣기용, -copyts 로 원래 시각 유지)."""
    if Path(dst).resolve() == Path(src).resolve():
        raise RuntimeError("원본 파일에는 쓸 수 없습니다.")
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    cmd = [FFMPEG, "-nostdin", "-y", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{max(start, 0):.3f}", "-to", f"{end:.3f}", "-copyts"]
    cmd += ["-i", src, "-map", f"0:a:{track}", "-vn", "-ar", "48000"]          # 채널 수는 원본 그대로(모노→스테레오 변환 시 -3dB 줄어듦)
    af = audio_filter(ops)
    if af:
        cmd += ["-af", af]
    cmd += ["-c:a", "pcm_s16le", str(dst)]
    r = subprocess.run(cmd, capture_output=True, creationflags=NOWIN)
    if r.returncode != 0 or not Path(dst).exists():
        raise RuntimeError("오디오 만들기 실패(ffmpeg): " + r.stderr.decode("utf-8", "ignore")[:300])
    return Path(dst)


def remux_with_audio(src: str, ops: list[dict], dst: Path, new_audio: str | None = None, offset: float = 0.0) -> Path:
    """영상은 다시 인코딩하지 않고 복사, 소리만 바꾼 새 파일. new_audio 를 주면 그 파일 소리로 교체(offset 초 만큼 늦게 시작)."""
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    dst = free_name(Path(dst))
    if dst.resolve() == Path(src).resolve():
        raise RuntimeError("원본 파일에는 쓸 수 없습니다.")
    cmd = [FFMPEG, "-nostdin", "-v", "error", "-i", src]
    if new_audio:
        cmd += ["-itsoffset", f"{offset:.3f}", "-i", new_audio, "-map", "0:v?", "-map", "1:a:0"]
    else:
        cmd += ["-map", "0:v?", "-map", "0:a:0"]
    af = audio_filter(ops)
    if af:
        cmd += ["-af", af]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest" if new_audio else "-sn", str(dst)]
    r = subprocess.run(cmd, capture_output=True, creationflags=NOWIN)
    if r.returncode != 0 or not dst.exists():
        dst.unlink(missing_ok=True)
        raise RuntimeError("영상 만들기 실패(ffmpeg): " + r.stderr.decode("utf-8", "ignore")[:300])
    return dst
