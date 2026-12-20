"""모델 상세 정보·생각 모드 전환 시험(모델을 띄우지 않음)."""
from onmal import model_info, models
from onmal.translate import THINK_BUDGET, LlamaServer


def test_every_model_has_info_and_card():
    for key, m in models.CATALOG.items():
        assert key in model_info.INFO, key
        c = model_info.card(key, m)
        assert m["name"] in c and "근거" in c


def test_think_only_on_models_that_support_it():
    assert {k for k in models.CATALOG if model_info.supports_think(k)} == {"gemma4-12b", "gemma4-26b", "qwen4-35b"}
    assert "생각 모드" in model_info.card("hy-mt3-7b", models.CATALOG["hy-mt3-7b"])


def test_server_think_flag_and_budget():
    off, on = LlamaServer("x.gguf"), LlamaServer("x.gguf", think=True)
    assert off.think is False and on.think is True and THINK_BUDGET > 0


def test_recommend_and_ja_only_point_to_real_models():
    for lang, r in model_info.RECOMMEND.items():
        assert models.CATALOG[r["asr"]]["kind"] == "asr" and models.CATALOG[r["mt"]]["kind"] == "mt", lang
        assert r["asr"] not in model_info.JA_ONLY or lang == "ja"
    assert model_info.JA_ONLY | model_info.ALIGN_OK <= {k for k, m in models.CATALOG.items() if m["kind"] == "asr"}
    assert all("일본어 전용" in models.CATALOG[k]["name"] for k in model_info.JA_ONLY)
