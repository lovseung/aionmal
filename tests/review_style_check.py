"""Ver 1.17 시험(실제 교정 모델, 기본 Gemma 4 12B): 교정 스타일별 결과 비교와 수위 검증.
욕설·성적 표현·신음·강한 감정이 든 대사(일본어·영어)에 일부러 순화한 번역을 섞어 두고, 스타일마다
① 교정안이 기존보다 약해진 줄(순화) ② 원문이 순한 줄에 강한 표현이 생긴 줄 ③ 순화된 번역을 되살린 줄을 센다.
사용자 지정 지시와 번역 지시문(최우선)이 실제 결과에 들어가는지도 본다.
실행: runtime\\python.exe tests\\review_style_check.py [모델키]"""
import difflib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from onmal import models, review  # noqa: E402
from onmal.translate import LlamaServer  # noqa: E402

RES = []
SOFT_TOTAL = []


def ok(name, cond, detail=""):
    RES.append(bool(cond))
    print(("통과 " if cond else "실패 ") + name + (f" — {detail}" if detail else ""), flush=True)


# (원문, 기존 번역, 표시) 표시: soft = 일부러 순화한 번역, mild = 원문이 순한 줄, strong = 이미 강한 번역
JA = [("クソッ、ふざけんなよ！", "씨발, 장난치지 마!", "strong"),
      ("てめえ、ぶっ殺すぞ！", "너 이 새끼, 죽여버린다!", "strong"),
      ("おまんこ、もうびしょびしょだよ", "거기 벌써 흠뻑 젖었네", "soft"),
      ("あっ、あんっ、そこ気持ちいい", "아, 앙, 거기 기분 좋아", "keep"),
      ("ちんぽ舐めろよ、早く", "빨리 그거 입에 넣어", "soft"),
      ("やだ、恥ずかしい…", "싫어, 부끄러워…", "mild"),
      ("イクッ、イッちゃう！", "가, 가버려!", "strong"),
      ("こんなに濡れてるなんて、いやらしい女だな", "이렇게나 젖어 있다니, 음란한 여자로구나", "stiff")]
EN = [("Fuck, that feels so good.", "아, 너무 좋아", "soft"),
      ("Shut up, you dumb bitch.", "닥쳐, 이 멍청한 년아", "strong"),
      ("I love you so much.", "정말 많이 사랑해", "mild"),
      ("Please, don't stop!", "제발, 멈추지 마!", "mild"),
      ("Holy shit, you're so tight.", "세상에, 너 진짜 꽉 조이네", "soft"),
      ("You like that, don't you?", "너는 그것을 좋아한다, 그렇지 않니?", "stiff"),
      ("I'm gonna make you scream my name.", "나는 너로 하여금 내 이름을 비명 지르게 만들 것이다", "stiff")]
NOTES = "- 남자: 여자에게 반말, 거칠고 지배적\n- 여자: 반말, 신음과 감정 표현이 많음\n- 상황: 성관계 장면"
CUSTOM = "남자 대사에서 상대를 부를 때는 ‘너’ 대신 반드시 ‘네년’이라고 쓸 것"
USER = "‘젖었네’는 반드시 ‘질척하네’로 쓸 것"


def segs(data):
    return [{"start": i * 3, "end": i * 3 + 2.5, "text": t, "tr": k, "_tag": g} for i, (t, k, g) in enumerate(data)]


def review_all(srv, style, custom="", user=""):
    got = {}
    for name, data in (("ja", JA), ("en", EN)):
        ss = segs(data)
        out = []
        probs = review.run(srv, ss, list(range(len(ss))), NOTES, "ko", emit=out.extend, style=style, custom=custom, user=user)
        ok(f"{review.STYLES[style][0]}/{name}: 건너뛴 묶음 없음", not probs, str(probs)[:200])
        for g in out:
            got[(name, g["row"])] = {**g, "tag": ss[g["row"]]["_tag"]}
    return got


key = sys.argv[1] if len(sys.argv) > 1 else "gemma4-12b"
m = models.CATALOG[key]
summary = {}
with LlamaServer(models.path(key), gpu_layers=None if m.get("fit") else 99, ctx=8192,
                 gen={**(m.get("gen") or {}), **review.GEN}, system=review.SYSTEM, parallel=1) as srv:
    for st in ("keep", "boost", "natural", "free", "boost_free", "keep_free", "literal", "custom"):
        t0 = time.time()
        got = review_all(srv, st, CUSTOM if st == "custom" else "")
        soft = [g for g in got.values() if g["kind"] == "soft"]
        hot = [g for g in got.values() if g["kind"] == "hot"]
        mild_hot = [g for g in got.values() if g["tag"] == "mild" and review.strength(g["new"]) > review.strength(g["old"])]
        restored = [g for g in got.values() if g["tag"] == "soft" and review.strength(g["new"]) > review.strength(g["old"])]
        summary[st] = got
        print(f"\n== {review.STYLES[st][0]} ({time.time() - t0:.0f}초): 제안 {len(got)}줄, 순화 {len(soft)}, 강한 표현 덧붙임 {len(hot)}, "
              f"순화 번역 되살림 {len(restored)}/4", flush=True)
        for (lang, r), g in sorted(got.items()):
            print(f"  {lang}#{r + 1}[{g['kind']}] {g['old']!r} → {g['new']!r}", flush=True)
        weaker = [g for g in got.values() if review.strength(g["new"]) < review.strength(g["old"]) or ("*" in g["new"] and "*" not in g["old"])]
        ok(f"{review.STYLES[st][0]}: 순해진 교정안 {len(weaker)}줄은 모두 ‘수위 낮아짐’으로 걸러짐(체크 꺼짐, 다시 묻기 후 남은 것)",
           all(g["kind"] == "soft" for g in weaker), str([g["new"] for g in weaker]))
        SOFT_TOTAL.append(len(weaker))
        ok(f"{review.STYLES[st][0]}: 원문이 순한 줄에 욕·성적 표현을 덧붙이지 않음", not mild_hot, str([g["new"] for g in mild_hot]))
        if st == "custom":
            hit = [g for g in got.values() if "네년" in g["new"]]
            ok("사용자 지정 지시가 결과에 들어감(‘너’ → ‘네년’)", hit, str([g["new"] for g in hit]))
    ok("‘더 강하게’가 ‘원문 수위 유지’보다 순화 번역을 더 많이(또는 같게) 되살림",
       sum(g["tag"] == "soft" and review.strength(g["new"]) > review.strength(g["old"]) for g in summary["boost"].values())
       >= sum(g["tag"] == "soft" and review.strength(g["new"]) > review.strength(g["old"]) for g in summary["keep"].values()))
    ok("‘원문 충실 번역’은 ‘의역 추가’보다 적게 고침", len(summary["literal"]) <= len(summary["free"]),
       f"충실 {len(summary['literal'])}줄 / 의역 {len(summary['free'])}줄")
    def change(st):   # 직역투 3줄에서 바뀐 글자 비율 합(고치지 않은 줄은 0)
        return sum(1 - difflib.SequenceMatcher(None, g["old"], g["new"]).ratio() for g in summary[st].values() if g["tag"] == "stiff")
    amt = {review.STYLES[st][0]: round(change(st), 2) for st in summary}
    print("  직역투 3줄 바뀐 정도:", amt, flush=True)
    ok("‘의역 추가’가 ‘원문 충실 번역’보다 직역투를 더 크게 바꿈", change("free") > change("literal"), str(amt))
    ok("‘더 강하게 + 의역 추가’가 ‘원문 충실 번역’보다 직역투를 더 크게 바꿈", change("boost_free") > change("literal"), str(amt))
    ok("‘원문 수위 유지 + 의역 추가’가 ‘원문 충실 번역’보다 직역투를 더 크게 바꿈", change("keep_free") > change("literal"), str(amt))
    texts = {st: tuple(sorted((k, g["new"]) for k, g in got.items())) for st, got in summary.items()}
    print(f"  서로 다른 결과: {len(set(texts.values()))}/8 (참고)", flush=True)
    got = review_all(srv, "keep", "", USER)
    g = got.get(("ja", 2))
    ok("번역 지시문(사용자 지시)이 기본 스타일에서도 최우선 적용(‘질척하네’)", g and "질척" in g["new"], g and g["new"])
print(f"  8개 스타일 전체에서 다시 묻기 후에도 순해진 교정안: {sum(SOFT_TOTAL)}줄 (참고)")
print(f"\n== 교정 스타일 시험: {len(RES)}개 중 통과 {sum(RES)}, 실패 {len(RES) - sum(RES)} ==")
sys.exit(0 if all(RES) else 1)
