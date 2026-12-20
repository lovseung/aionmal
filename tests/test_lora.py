"""맞춤 학습(F2) 순수 논리 시험 — 모델 없이."""
import json

from onmal import lora, lora_eval, lora_train, paths
from onmal.translate import build_prompt


class FakeSettings(dict):
    def value(self, k, d=""):
        return self.get(k, d)

    def setValue(self, k, v):
        self[k] = v


def test_examples_use_only_approved_and_same_prompt(tmp_path):
    recs = [{"status": "ok", "lang": "en", "tgt": "ko", "src": "Hi.", "final": "안녕하세요.", "context": {"prev": ["Yo."]}},
            {"status": "new", "lang": "en", "tgt": "ko", "src": "No.", "final": "아니요."},
            {"status": "skip", "lang": "ja", "tgt": "ko", "src": "嫌", "final": "싫어요."},
            {"status": "ok", "lang": "en", "tgt": "ja", "src": "Hi.", "final": "やあ"},
            {"status": "ok", "lang": "en", "tgt": "ko", "src": "Go.", "final": " "}]
    f = tmp_path / "d.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs) + "깨진 줄\n", encoding="utf-8")
    ex = lora_train.examples(f, "ko", {"polish": True})
    assert len(ex) == 1 and ex[0]["answer"] == "안녕하세요."
    assert ex[0]["prompt"] == build_prompt("Hi.", "ko", ["Yo."], {"polish": True, "src": "en", "use_glossary": False})


def test_adapters_unfinished_active_and_base_ready(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "MODELS_W", tmp_path)
    a = lora.root("hy-mt3-7b") / "새 결과"
    (a / "adapter").mkdir(parents=True)
    (a / "adapter" / "adapter_config.json").write_text("{}", encoding="utf-8")
    (a / "meta.json").write_text(json.dumps({"created": "2026-12-20 10:00:00", "records": 5}), encoding="utf-8")
    old = lora.root("hy-mt3-7b") / "옛 결과"
    (old / "adapter").mkdir(parents=True)
    (old / "adapter" / "adapter_config.json").write_text("{}", encoding="utf-8")
    (old / "adapter.gguf").write_bytes(b"x")
    (old / "meta.json").write_text(json.dumps({"created": "2026-12-01 10:00:00"}), encoding="utf-8")
    half = lora.root("hy-mt3-7b") / "멈춘 것"
    (half / "checkpoint").mkdir(parents=True)
    (half / "checkpoint" / "state.json").write_text("{}", encoding="utf-8")
    ads = lora.adapters("hy-mt3-7b")
    assert [x["name"] for x in ads] == ["새 결과", "옛 결과"] and ads[0]["gguf"] is None and ads[1]["gguf"] is not None
    assert lora.unfinished("hy-mt3-7b") == [half]
    s = FakeSettings()
    assert lora.active(s, "hy-mt3-7b") is None
    s["lora/hy-mt3-7b"] = str(old / "adapter.gguf")
    assert lora.active(s, "hy-mt3-7b") == old / "adapter.gguf"
    s["lora/hy-mt3-7b"] = str(tmp_path / "지워진.gguf")
    assert lora.active(s, "hy-mt3-7b") is None                     # 파일이 사라지면 원본 모델로
    lora.set_active(s, "hy-mt3-7b", old / "adapter.gguf")
    assert s["lora/hy-mt3-7b"] == "옛 결과" and lora.active(s, "hy-mt3-7b") == old / "adapter.gguf"   # 이름만 저장
    s["lora/hy-mt3-7b"] = r"Z:\옮기기 전 폴더\models\lora\hy-mt3-7b\옛 결과\adapter.gguf"
    assert lora.active(s, "hy-mt3-7b") == old / "adapter.gguf"     # 예전 절대 경로 → 옮긴 폴더에서 같은 이름 결과
    b = lora.base_dir("hy-mt3-7b")
    b.mkdir(parents=True)
    (b / "model.safetensors.index.json").write_text(json.dumps({"weight_map": {"a": "m1.safetensors", "b": "m2.safetensors"}}), encoding="utf-8")
    (b / "m1.safetensors").write_bytes(b"x")
    assert not lora.base_ready("hy-mt3-7b")                        # 조각 하나가 없음
    (b / "m2.safetensors").write_bytes(b"x")
    assert lora.base_ready("hy-mt3-7b")


def test_eval_metrics():
    assert lora_eval.polite("문 닫아요.") and lora_eval.polite("갑니다!") and not lora_eval.polite("문 닫아")
    assert lora_eval.like("문 닫아요", "문 닫아요.") > 0.85 and lora_eval.like("", "가") == 0
