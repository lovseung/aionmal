"""번역 모델 맞춤 학습(QLoRA) — 별도 학습 환경(tools/train/venv)에서만 실행한다(runtime 의 transformers 고정판과 분리).
실행: tools\\train\\venv\\Scripts\\python.exe -m onmal.lora_train <job.json>
job: {"base": 원본(비양자화) 모델 폴더, "data": 수정 데이터 jsonl(승인 기록), "out": 어댑터 폴더, "tgt": "ko",
      "epochs": 3, "lr": 2e-4, "rank": 16, "max_len": 512, "accum": 4, "save_every": 20, "stop_file": 경로, "opts": 번역 설정}
원본 모델은 읽기만 하고, 결과는 out 안에 어댑터(LoRA)로만 저장한다. stop_file 이 생기면 체크포인트를 남기고 멈춘다(다음에 이어서).
출력: 한 줄에 JSON 하나 {"t": "log"|"progress"|"result"|"error", ...} — worker 와 같은 방식."""
from __future__ import annotations

import json
import math
import os
import random
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("USE_HUB_KERNELS", "NO")        # transformers 5 가 인터넷에서 가속 커널을 받으려 함(오프라인이면 실패, 2026-12-20 실측) → 끔
os.environ.setdefault("HF_HUB_OFFLINE", "1")          # 학습 중에는 인터넷을 쓰지 않음


def emit(**kw):
    print(json.dumps(kw, ensure_ascii=False), flush=True)


def examples(data: Path, tgt: str, opts: dict) -> list[dict]:
    """승인한 수정 기록 → (지시문, 정답). 지시문은 실제 번역 때와 같은 build_prompt(앞 줄 문맥 포함)."""
    from onmal.translate import build_prompt
    out = []
    for ln in data.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("status", "ok") != "ok" or not (r.get("src") or "").strip() or not (r.get("final") or "").strip():
            continue
        if (r.get("tgt") or tgt) != tgt:
            continue
        ctx = (r.get("context") or {}).get("prev") or []
        out.append({"prompt": build_prompt(r["src"], tgt, ctx, {**opts, "src": r.get("lang", ""), "use_glossary": False}),
                    "answer": r["final"].strip()})
    return out


def usage() -> dict:
    import psutil
    import torch
    free, total = torch.cuda.mem_get_info()
    return {"vram_gb": round((total - free) / 1e9, 2), "vram_peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
            "ram_gb": round(psutil.Process().memory_info().rss / 1e9, 2), "cpu": psutil.cpu_percent()}


def main(job: dict) -> dict:
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    base, out = Path(job["base"]), Path(job["out"])
    ck = out / "checkpoint"
    stop = Path(job["stop_file"]) if job.get("stop_file") else None
    out.mkdir(parents=True, exist_ok=True)
    ex = examples(Path(job["data"]), job.get("tgt", "ko"), job.get("opts") or {})
    if len(ex) < 2:
        raise RuntimeError(f"학습할 승인 기록이 {len(ex)}개뿐입니다. 수정 데이터 창에서 기록을 더 승인하세요(최소 2개, 권장 100개 이상).")
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(str(base))
    rows = []
    max_len = int(job.get("max_len", 512))
    head = [{"role": "system", "content": job["system"]}] if job.get("system") else []   # 범용 AI 모델: 실제 번역 때와 같은 시스템 지시문
    for e in ex:
        msgs = head + [{"role": "user", "content": e["prompt"]}]
        text = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
        full = tok.apply_chat_template(msgs + [{"role": "assistant", "content": e["answer"]}], tokenize=False)
        # 지시문 = 실제 번역 때와 같은 '답 시작' 틀(Gemma 4 는 빈 생각 칸 포함). 답 뒤 차례 끝 표시(Hy-MT3 <|eos|>, Gemma 4 <turn|>)는
        # 완성된 대화 틀에서 답 바로 뒤를 잘라 씀(2026-12-20 두 모델 확인)
        i = full.rfind(e["answer"])
        ans = e["answer"] + (full[i + len(e["answer"]):].rstrip("\n") if i >= 0 else (tok.eos_token or ""))
        p = tok(text, add_special_tokens=False)["input_ids"]     # 대화 틀 글자에 이미 시작 토큰이 들어 있음
        a = tok(ans, add_special_tokens=False)["input_ids"]
        ids = (p + a)[-max_len:]
        lab = ([-100] * len(p) + a)[-max_len:]                  # 지시문 부분은 학습하지 않음(답만)
        rows.append((ids, lab))
    emit(t="log", msg=f"학습 자료 {len(rows)}개(최대 {max(len(r[0]) for r in rows)}토큰) 준비")
    q = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                           bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(str(base), quantization_config=q, device_map={"": 0}, dtype=torch.bfloat16)
    # prepare_model_for_kbit_training 은 압축 안 된 부분(임베딩 등)을 32비트로 늘려 Gemma 4 12B 가 12GB 를 넘김(2026-12-20 실측) → 필요한 것만
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    if (ck / "adapter_config.json").exists():
        model = PeftModel.from_pretrained(model, str(ck), is_trainable=True)
        emit(t="log", msg="지난번 멈춘 곳(체크포인트)에서 이어서 학습합니다")
    else:
        r = int(job.get("rank", 16))
        names = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")
        multi = any("language_model" in n for n, _ in model.named_modules())     # Gemma 4: 이미지·소리 부분 빼고 언어 부분에만
        target = rf".*language_model.*\.({'|'.join(names)})$" if multi else list(names)
        model = get_peft_model(model, LoraConfig(r=r, lora_alpha=2 * r, lora_dropout=0.05, task_type="CAUSAL_LM", target_modules=target))
    n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)
    emit(t="log", msg=f"원본 모델 4비트로 불러옴 {time.time() - t0:.0f}초 · 학습하는 값 {n_train / 1e6:.1f}M개 · " + json.dumps(usage()))
    import bitsandbytes as bnb
    opt = bnb.optim.PagedAdamW8bit([p for p in model.parameters() if p.requires_grad], lr=float(job.get("lr", 2e-4)))
    accum, epochs = int(job.get("accum", 4)), int(job.get("epochs", 3))
    total = math.ceil(len(rows) / accum) * epochs
    state = {"step": 0, "losses": []}
    if (ck / "state.json").exists():
        state = json.loads((ck / "state.json").read_text(encoding="utf-8"))
        if (ck / "optimizer.pt").exists():
            opt.load_state_dict(torch.load(ck / "optimizer.pt", weights_only=False))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 5) * max(0.05, 1 - s / max(total, 1)))
    for _ in range(state["step"]):
        sched.step()

    def save_ck():
        model.save_pretrained(str(ck))
        torch.save(opt.state_dict(), ck / "optimizer.pt")
        (ck / "state.json").write_text(json.dumps(state), encoding="utf-8")

    model.train()
    rng = random.Random(1)
    t1, step0 = time.time(), state["step"]
    order = [i for _ in range(epochs) for i in rng.sample(range(len(rows)), len(rows))]   # 순서 고정(이어 하기에도 같음)
    k = state["step"] * accum
    while state["step"] < total:
        loss_sum = 0.0
        for j in order[k:k + accum]:
            ids, lab = rows[j]
            o = model(input_ids=torch.tensor([ids], device="cuda"), labels=torch.tensor([lab], device="cuda"))
            (o.loss / accum).backward()
            loss_sum += o.loss.item() / accum
        k += accum
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        state["step"] += 1
        state["losses"].append(round(loss_sum, 4))
        el = time.time() - t1
        speed = (state["step"] - step0) / el if el > 0 else 0
        emit(t="progress", stage="train", done=state["step"], total=total, loss=round(loss_sum, 4),
             eta=round((total - state["step"]) / speed) if speed else None, **usage())
        if stop and stop.exists():
            save_ck()
            emit(t="stopped", step=state["step"], total=total)
            return {"stopped": True, "step": state["step"], "total": total}
        if state["step"] % int(job.get("save_every", 20)) == 0:
            save_ck()
    final = out / "adapter"
    model.save_pretrained(str(final))
    meta = {"base": base.name, "records": len(rows), "epochs": epochs, "steps": total, "rank": int(job.get("rank", 16)),
            "lr": float(job.get("lr", 2e-4)), "losses": state["losses"], "minutes": round((time.time() - t0) / 60, 1),
            "created": time.strftime("%Y-%m-%d %H:%M:%S"), **{k: v for k, v in usage().items() if k != "cpu"}}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"adapter": str(final), **meta}


if __name__ == "__main__":
    try:
        res = main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
        emit(t="result", **res)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "out of memory" in msg.lower():
            msg = "그래픽 메모리가 부족합니다. 다른 프로그램을 닫거나 '최대 길이'를 줄여 보세요. (" + msg[:200] + ")"
        emit(t="error", msg=msg, trace=traceback.format_exc())
        sys.exit(1)
