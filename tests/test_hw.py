"""하드웨어 감지에 따른 판단(그래픽 카드 정보는 가짜로 바꿔 넣어 시험 — 어떤 PC 에서 돌려도 같은 결과)."""
from onmal import hw


def _fake(monkeypatch, gpus, ram=32.0):
    monkeypatch.setattr(hw, "info", lambda: {"cpu": "x", "cores": 8, "ram_gb": ram, "ram_free_gb": ram, "gpus": gpus})


def test_no_gpu(monkeypatch):
    _fake(monkeypatch, [])
    assert hw.gpu() is None and "CPU" in hw.summary()
    ok, msg = hw.train_check(8)
    assert not ok and "NVIDIA" in msg and "CPU" in hw.fit_note(4.8)


def test_vram_and_driver(monkeypatch):
    _fake(monkeypatch, [{"name": "작은 카드", "vram_gb": 6.0, "driver": "580.1"}, {"name": "큰 카드", "vram_gb": 11.99, "driver": "621.01"}])
    assert hw.gpu()["name"] == "큰 카드"
    assert hw.train_check(12)[0] and hw.train_check(8)[0]          # 12GB 카드(11.99 로 보고됨)는 12B 학습 가능(실측)
    assert hw.fit_note(6.9) == ""
    note = hw.fit_note(35.4)
    assert "나눠" in note and "약 25GB" in note                     # 그래픽 메모리에 못 들어간 부분만 RAM 에
    _fake(monkeypatch, [{"name": "8GB", "vram_gb": 8.0, "driver": "560.9"}], ram=12)
    ok, msg = hw.train_check(8)
    assert not ok and "드라이버" in msg                              # 오래된 드라이버
    _fake(monkeypatch, [{"name": "8GB", "vram_gb": 8.0, "driver": "600.0"}], ram=12)
    assert hw.train_check(8)[0] and "RAM" in hw.train_check(8)[1] and not hw.train_check(12)[0]
    assert hw.size_gb("18.2GB") == 18.2 and hw.size_gb("") == 0
