"""번역 속도 개선(동시 번역·되풀이 즉시 멈춤) 시험: 실제 모델 없이 가짜 서버로 순서·누락·정지·한도를 확인한다."""
import random
import threading
import time


class FakeServer:
    """요청마다 걸리는 시간을 무작위로 해서 끝나는 순서를 뒤섞는다. 번역 = '[원문]'."""
    parallel = 4

    def __init__(self):
        self.lock, self.now, self.peak, self.limits = threading.Lock(), 0, 0, []

    def chat_ex(self, prompt, max_tokens=512):
        src = prompt.split("[Source Text]\n", 1)[1].split("\n\n[Translation Tasks]", 1)[0]
        with self.lock:
            self.now += 1
            self.peak = max(self.peak, self.now)
            self.limits.append((src, max_tokens))
        time.sleep(random.uniform(0.005, 0.03))
        with self.lock:
            self.now -= 1
        return f"[{src}]", "stop"


def _segs(n):
    return [{"start": i * 2.0, "end": i * 2.0 + 1.5, "text": f"문장{i}입니다.", "lang": "ko"} for i in range(n)]


def test_parallel_keeps_order_and_fills_every_line():
    from onmal.translate import translate_segments
    segs, srv, seen = _segs(60), FakeServer(), []
    translate_segments(srv, segs, "en", progress=lambda d, n: seen.append(d), opts={"use_glossary": False})
    assert [s["tr"] for s in segs] == [f"[문장{i}입니다.]" for i in range(60)]   # 자기 줄 자리·순서 그대로
    assert srv.peak == 4                                                      # 실제로 4개를 동시에 보냄
    assert seen == sorted(seen) and seen[-1] == 60                           # 진행률은 늘기만 하고 끝에 전체


def test_stop_returns_whole_lines_only():
    from onmal.translate import translate_segments
    segs, srv, calls = _segs(40), FakeServer(), [0]

    def cancelled():
        calls[0] += 1
        return calls[0] > 6
    translate_segments(srv, segs, "en", cancelled=cancelled, opts={"use_glossary": False})
    done = [s for s in segs if "tr" in s]
    assert 0 < len(done) < 40 and all(s["tr"] for s in done)                 # 보낸 묶음만 끝까지, 반쯤 쓴 줄 없음


def test_max_tokens_scales_with_source():
    from onmal.translate import max_tokens_for
    assert max_tokens_for("あっ") == 160 and max_tokens_for("x" * 40) == 240 and max_tokens_for("x" * 500) == 512


def test_loop_collapse_matches_old_cleanup():
    from onmal.translate import _LOOP, clean_llm
    looped = "좋아, " + "더 세게, " * 12
    assert _LOOP.search(looped) and clean_llm(looped).count("더 세게") == 1
