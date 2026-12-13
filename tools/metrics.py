"""CER/WER (편집 거리). 정규화: 소문자, 유니코드 NFKC, 문장부호 제거. CER 은 공백도 제거(띄어쓰기 차이는 오류로 안 셈).
정규화 규칙을 바꾸면 이전 결과와 비교할 수 없으니 바꾸지 말 것."""
import re
import unicodedata

_PUNCT = re.compile(r"[\W_]+", re.UNICODE)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    return _PUNCT.sub(" ", s).strip()


def edits(a: list, b: list) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def cer_counts(ref: str, hyp: str) -> tuple[int, int]:
    r, h = norm(ref).replace(" ", ""), norm(hyp).replace(" ", "")
    return edits(list(r), list(h)), len(r)


def wer_counts(ref: str, hyp: str) -> tuple[int, int]:
    r, h = norm(ref).split(), norm(hyp).split()
    return edits(r, h), len(r)


if __name__ == "__main__":
    assert cer_counts("안녕 하세요!", "안녕하세요") == (0, 5)
    assert cer_counts("abc", "abd") == (1, 3)
    assert wer_counts("Hello, World", "hello there world") == (1, 2)
    assert edits(list("kitten"), list("sitting")) == 3
    print("metrics 자가 점검 통과")
