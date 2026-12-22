"""학습한 모델을 web/model.js로, 일치 확인용 Python 판정을 web/expected.js로 내보낸다."""
import base64
import json
import sys
from pathlib import Path

import numpy as np

from evaluate import load_model, predict
from model import LABELS

ROOT = Path(__file__).resolve().parent.parent


def write_js(path, name, value):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"window.{name} = " + json.dumps(value, ensure_ascii=False, separators=(",", ":")) + ";\n")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    model, index = load_model()
    order = ["emb.weight", "first.weight", "first.bias"]
    for i in range(len(model.dilated)):
        order += [f"dilated.{i}.weight", f"dilated.{i}.bias"]
    order += ["out.weight", "out.bias"]
    state = model.state_dict()
    assert sorted(order) == sorted(state), "내보내지 않는 가중치가 있다"
    blob = b"".join(state[k].numpy().astype("<f4").tobytes() for k in order)  # 32비트 그대로

    web = ROOT / "web"
    web.mkdir(exist_ok=True)
    write_js(web / "model.js", "MASKON_MODEL", {
        "chars": "".join(sorted(index, key=index.get)),
        "labels": LABELS,
        "tensors": [[k, list(state[k].shape)] for k in order],
        "weights": base64.b64encode(blob).decode("ascii"),
    })

    with open(ROOT / "검증자료" / "시험문장.jsonl", encoding="utf-8-sig") as f:
        items = [("시험문장 " + str(r["id"]), r["text"]) for r in map(json.loads, filter(str.strip, f))]
    with open(ROOT / "검증자료" / "예제_상담기록.txt", encoding="utf-8-sig") as f:
        items += [(f"예제 txt {n}줄", line) for n, line in enumerate(f.read().split("\n"), 1) if line.strip()]
    expected = [[name, text, "".join(map(str, predict(model, index, text)))]
                for name, text in ((n, t.rstrip("\r")) for n, t in items)]
    write_js(web / "expected.js", "MASKON_EXPECTED", expected)
    print(f"model.js {(web / 'model.js').stat().st_size / 1024:.0f}KB, expected.js 문장 {len(expected):,}개, "
          f"글자 {sum(len(e[1]) for e in expected):,}자, 160자 넘는 문장 {sum(len(e[1]) > 160 for e in expected)}개")


if __name__ == "__main__":
    main()
