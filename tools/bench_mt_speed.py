"""번역 속도 측정: 프로그램과 같은 흐름(문장 묶음 → translate_segments)으로 SRT 전체를 번역하며 시간·자원 사용량을 잰다.
사용: python tools/bench_mt_speed.py <원문 srt> <번역 언어> <모델 키> <결과 json> [원문 언어] [new | 개선 전 translate.py 경로] [앞 N줄만]
new = 지금 코드. 개선 전과 비교할 때는 `git show <커밋>:onmal/translate.py > 파일` 로 꺼낸 파일 경로를 준다.
기록: 전체 시간, 서버 시작 시간, 줄당 평균, GPU 사용률·VRAM·CPU·RAM(1초 간격), llama-server 로그의 입력/출력 토큰·속도."""
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from onmal import glossary, models, paths, subtitle  # noqa: E402
from onmal import translate as T  # noqa: E402

VARIANT = sys.argv[6] if len(sys.argv) > 6 else "new"
if VARIANT != "new":                      # 개선 전 코드 파일(git show 로 꺼낸 translate.py)로 같은 흐름을 잰다
    import importlib.util
    spec = importlib.util.spec_from_file_location("onmal.translate_base", VARIANT)
    T = importlib.util.module_from_spec(spec)
    T.__package__ = "onmal"
    spec.loader.exec_module(T)

srt, tgt, key, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
src_lang = sys.argv[5] if len(sys.argv) > 5 else ""
LIMIT = int(sys.argv[7]) if len(sys.argv) > 7 else 0
segs = subtitle.parse_srt(Path(srt).read_text(encoding="utf-8-sig"))
segs = segs[:LIMIT] if LIMIT else segs
for s in segs:
    s["lang"] = src_lang
m = models.CATALOG[key]

samples, stop = [], [False]


def sample():
    while not stop[0]:
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True)
        g, v = (int(x) for x in r.stdout.strip().splitlines()[0].split(","))
        samples.append({"t": time.time(), "gpu": g, "vram": v, "cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().used >> 20})
        time.sleep(1)


th = threading.Thread(target=sample, daemon=True)
th.start()
t0 = time.time()
layers = None if m.get("fit") else 99
srv = T.LlamaServer(models.path(key), gpu_layers=layers, gen=m.get("gen"), system=T.SYSTEM_LLM if m.get("engine") == "llm" else "")
srv.start()
t_load = time.time() - t0
t1 = time.time()
T.translate_segments(srv, segs, tgt, opts={"use_glossary": True, "glossary": glossary.STARTER})
t_mt = time.time() - t1
srv.stop()
stop[0] = True
th.join()

log = (paths.LOGS / "llama-server.log").read_text(encoding="utf-8", errors="ignore")
pe = [(float(a), int(b)) for a, b in re.findall(r"prompt eval time =\s+([\d.]+) ms /\s+(\d+) tokens", log)]
ev = [(float(a), int(b)) for a, b in re.findall(r"\s eval time =\s+([\d.]+) ms /\s+(\d+) tokens", log)]
busy = [x for x in samples if t1 <= x["t"] <= t1 + t_mt]


def avg(k):
    return round(sum(x[k] for x in busy) / max(1, len(busy)), 1)


res = {"model": key, "lines": len(segs), "requests": len(pe), "load_s": round(t_load, 1), "mt_s": round(t_mt, 1),
       "per_line_s": round(t_mt / max(1, len(segs)), 3),
       "prompt_tokens": sum(b for _, b in pe), "prompt_tok_s": round(sum(b for _, b in pe) / max(1e-9, sum(a for a, _ in pe) / 1000), 1),
       "gen_tokens": sum(b for _, b in ev), "gen_tok_s": round(sum(b for _, b in ev) / max(1e-9, sum(a for a, _ in ev) / 1000), 1),
       "server_ms": round(sum(a for a, _ in pe) + sum(a for a, _ in ev)),
       "gpu_avg": avg("gpu"), "vram_max": max((x["vram"] for x in busy), default=0), "cpu_avg": avg("cpu"),
       "ram_max": max((x["ram"] for x in busy), default=0),
       "empty": sum(1 for s in segs if (s.get("text") or "").strip() and not (s.get("tr") or "").strip()),
       "flags": sum(1 for s in segs if s.get("tr_flag")),
       "segments": [{"text": s.get("text"), "tr": s.get("tr"), "flag": s.get("tr_flag", "")} for s in segs]}
out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in res.items() if k != "segments"}, ensure_ascii=False))
