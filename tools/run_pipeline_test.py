"""전체 파이프라인 시험(runtime python): worker 를 실제 GUI 와 같은 방식(자식 프로세스 + JSON 줄)으로 돌리고
VRAM·RAM 을 2초마다 기록, 끝나면 타임스탬프 오차와 저장 결과를 계산한다.
사용: runtime\\python.exe tools\\run_pipeline_test.py <미디어> <offsets.json|-> <tgt|-> <결과 폴더> [asr=qwen]"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from onmal import models, paths, subtitle  # noqa: E402

media, offs, tgt, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
asr = sys.argv[5] if len(sys.argv) > 5 else "qwen"
out.mkdir(parents=True, exist_ok=True)
tag = f"{Path(media).stem}_{asr}" + (f"_{sys.argv[6]}" if len(sys.argv) > 6 else "")
job = {"mode": "all" if tgt != "-" else "asr", "input": media, "src": None, "tgt": None if tgt == "-" else tgt, "asr": asr,
       "aligner": True, "device": "auto", "mt_model": str(models.path("hy-mt3-7b")), "work": str(paths.CACHE / "work_test")}
jf = paths.CACHE / f"job_{tag}.json"
jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")

samples, stop = [], [False]


def gpu():
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True)
    return int(r.stdout.split()[0])


t0 = time.time()
p = subprocess.Popen([sys.executable, "-m", "onmal.worker", str(jf)], cwd=str(ROOT), stdout=subprocess.PIPE,
                     stderr=open(out / f"{tag}_stderr.log", "w", encoding="utf-8"), env={**__import__("os").environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"})
stage = [""]


def sampler():
    proc = psutil.Process(p.pid)
    while not stop[0]:
        try:
            rss = sum(c.memory_info().rss for c in [proc] + proc.children(recursive=True)) / 2**20
        except psutil.Error:
            rss = 0
        samples.append({"t": round(time.time() - t0, 1), "vram_mb": gpu(), "ram_mb": round(rss), "stage": stage[0]})
        time.sleep(2)


threading.Thread(target=sampler, daemon=True).start()
result, logs, stage_times = None, [], {}
for line in p.stdout:
    m = json.loads(line.decode("utf-8"))
    if m["t"] == "stage":
        stage[0] = m["stage"]
        stage_times[m["stage"]] = round(time.time() - t0, 1)
    elif m["t"] == "log":
        logs.append(m["msg"])
        print(m["msg"], flush=True)
    elif m["t"] == "result":
        result = m
    elif m["t"] == "error":
        print("오류:", m["msg"], m.get("trace", "")[-1500:], flush=True)
p.wait()
stop[0] = True
total = time.time() - t0
segs = result["segments"] if result else []

summary = {"media": Path(media).name, "asr": asr, "tgt": tgt, "exit": p.returncode, "total_s": round(total, 1), "segments": len(segs),
           "lang": result.get("lang") if result else None, "stage_start_s": stage_times, "logs": logs,
           "vram_peak_mb": max(s["vram_mb"] for s in samples) if samples else None,
           "ram_peak_mb": max(s["ram_mb"] for s in samples) if samples else None,
           "uncertain": sum(1 for s in segs if s.get("uncertain")), "tr_flag": sum(1 for s in segs if s.get("tr_flag")),
           "vram_after_exit_mb": gpu()}
# ASR 단계 RAM 기울기(누수 확인): asr 단계 표본의 처음 1/4 평균 대비 마지막 1/4 평균
asr_s = [s["ram_mb"] for s in samples if s["stage"] in ("asr",) and s["ram_mb"]]
if len(asr_s) >= 8:
    q = len(asr_s) // 4
    summary["asr_ram_first_q_mb"], summary["asr_ram_last_q_mb"] = round(sum(asr_s[:q]) / q), round(sum(asr_s[-q:]) / q)

if offs != "-" and segs:
    ref = json.load(open(offs, encoding="utf-8"))
    # 정답 시각은 클립 시작이 아니라 클립 안 실제 말 시작(VAD)으로 잡는다: FLEURS 녹음은 앞에 무음이 평균 1.8초 있음(1차 시험에서 확인)
    import soundfile as sf
    from silero_vad import get_speech_timestamps, load_silero_vad
    vad, (wav, sr) = load_silero_vad(onnx=True), sf.read(Path(job["work"]) / "audio16k.wav", dtype="float32")
    for r in ref:
        ts = get_speech_timestamps(wav[int(r["start"] * sr):int(r["end"] * sr)], vad, sampling_rate=sr)
        r["clip_start"], r["start"] = r["start"], r["start"] + (ts[0]["start"] / sr if ts else 0)
    # 각 정답 문장 시작 시각에 가장 가까운 자막 시작 시각과의 차이(문장 경계 기준 타임스탬프 오차)
    starts = sorted(s["start"] for s in segs if s.get("text"))
    import bisect
    errs = []
    for r in ref:
        i = bisect.bisect_left(starts, r["start"])
        cand = [abs(starts[j] - r["start"]) for j in (i - 1, i) if 0 <= j < len(starts)]
        errs.append(min(cand))
    worst = sorted(zip(errs, ref), key=lambda x: -x[0])[:3]
    summary["ts_worst"] = [{"err_ms": round(1000 * e), "at": r["start"], "ref": r["ref"][:40]} for e, r in worst]
    errs.sort()
    summary["ts_sentence_start_err_ms"] = {"median": round(1000 * errs[len(errs) // 2]), "p90": round(1000 * errs[int(len(errs) * 0.9)]),
                                           "within_300ms_pct": round(100 * sum(e <= 0.3 for e in errs) / len(errs), 1)}
    # 전체 원문 CER(구간을 이어 붙여 정답 전체와 비교)
    sys.path.insert(0, str(ROOT / "tools"))
    from metrics import cer_counts
    e, n = cer_counts(" ".join(r["ref"] for r in ref), " ".join(s.get("text", "") for s in segs))
    summary["cer_whole_pct"] = round(100 * e / n, 2)

for which, suf in (("text", "orig"), ("tr", "tr"), ("both", "both")):
    if which == "text" or any(s.get("tr") for s in segs):
        subtitle.save(segs, out / f"{tag}.{suf}.srt", which)
(out / f"{tag}.segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=0), encoding="utf-8")
(out / f"{tag}.samples.json").write_text(json.dumps(samples), encoding="utf-8")
(out / f"{tag}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False))
