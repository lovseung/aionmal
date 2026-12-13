"""FLEURS test 에서 언어별 앞 N개 음성과 정답(raw transcription)을 뽑는다.
입력: cache/fleurs/<lang>/test.tsv, test.tar.gz (google/fleurs, CC-BY 4.0)
출력: cache/fleurs/<lang>/wav/*.wav, cache/fleurs/<lang>/ref.jsonl  사용: python tools/prepare_fleurs.py [N]"""
import csv
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "cache" / "fleurs"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 40

for lang_dir in sorted(p for p in ROOT.iterdir() if p.is_dir()):
    rows = list(csv.reader(open(lang_dir / "test.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
    # 같은 문장을 여러 화자가 읽은 경우가 있어 문장 id 로 한 번씩만
    seen, pick = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            pick.append(r)
        if len(pick) == N:
            break
    want = {r[1]: r for r in pick}
    out = lang_dir / "wav"
    out.mkdir(exist_ok=True)
    with tarfile.open(lang_dir / "test.tar.gz") as tf:
        for m in tf:
            name = Path(m.name).name
            if name in want and not (out / name).exists():
                (out / name).write_bytes(tf.extractfile(m).read())
    with open(lang_dir / "ref.jsonl", "w", encoding="utf-8") as f:
        for r in pick:
            if (out / r[1]).exists():
                f.write(json.dumps({"file": r[1], "ref": r[2].strip('"').replace('""', '"')}, ensure_ascii=False) + "\n")
    print(lang_dir.name, sum(1 for _ in open(lang_dir / "ref.jsonl", encoding="utf-8")), "개")
