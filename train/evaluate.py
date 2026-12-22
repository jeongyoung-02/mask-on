"""검증자료/시험문장.jsonl 평가. 모델과 데이터는 바꾸지 않는다.

사용: python train/evaluate.py [--record 1차]   (--record를 주면 점수기록.md에 덧붙인다)
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import torch

from model import LABELS, MAX_LEN, CharCNN, encode

ROOT = Path(__file__).resolve().parent.parent
OVERLAP = 40
TARGET = {"전화번호": 95, "이메일": 95, "주민등록번호": 90, "계좌번호": 90, "이름": 70}
OVER_TARGET = 0.5


def load_model():
    ck = torch.load(ROOT / "model" / "model.pt", map_location="cpu", weights_only=True)
    model = CharCNN(len(ck["chars"]) + 2)
    model.load_state_dict(ck["state"])
    model.eval()
    return model, {c: i + 2 for i, c in enumerate(ck["chars"])}


def windows(n):
    """160자를 넘으면 40자씩 겹치게 자른다."""
    start = 0
    while True:
        yield start, min(start + MAX_LEN, n)
        if start + MAX_LEN >= n:
            return
        start += MAX_LEN - OVERLAP


def predict(model, index, text):
    """글자별 분류 번호. 겹친 곳은 조각 가장자리에서 먼 쪽의 판정을 쓴다."""
    pred, depth = [0] * len(text), [-1] * len(text)
    with torch.no_grad():
        for a, b in windows(len(text)):
            if a == b:
                break
            out = model(torch.tensor([encode(text[a:b], index)])).argmax(1)[0].tolist()
            for i, c in enumerate(out, a):
                d = min(i - a if a else MAX_LEN, b - 1 - i if b < len(text) else MAX_LEN)
                if d > depth[i]:
                    pred[i], depth[i] = c, d
    return pred


def chunks(pred):
    """가림 덩어리: '일반'이 아닌 글자가 이어진 구간"""
    i = 0
    while i < len(pred):
        if pred[i]:
            j = i
            while j < len(pred) and pred[j]:
                j += 1
            yield i, j
            i = j
        else:
            i += 1


def masked(text, pred):
    """가린 결과. 분류가 바뀌는 곳에서 이름표를 나눈다."""
    out, i = "", 0
    while i < len(text):
        j = i
        while j < len(text) and pred[j] == pred[i]:
            j += 1
        out += f"[{LABELS[pred[i]]}]" if pred[i] else text[i:j]
        i = j
    return out


def spread(cases, n=10):
    """항목별로 돌아가며 앞에서부터 고른다."""
    groups = {}
    for key, line in cases:
        groups.setdefault(key, []).append(line)
    picked = []
    while len(picked) < n and any(groups.values()):
        for lines in groups.values():
            if lines and len(picked) < n:
                line = lines.pop(0)
                if line not in picked:
                    picked.append(line)
    return picked


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", help="점수기록.md에 적을 회차 이름")
    args = ap.parse_args()

    with open(ROOT / "검증자료" / "시험문장.jsonl", encoding="utf-8-sig") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    model, index = load_model()

    seen = set()
    for name in ("train.jsonl", "dev.jsonl"):
        with open(ROOT / "data" / name, encoding="utf-8") as f:
            seen |= {json.loads(line)["text"] for line in f}
    contaminated = sum(r["text"] in seen for r in rows)
    blob = "\n".join(seen)
    inside = sum(r["text"] in blob for r in rows)
    shape = lambda s: re.sub(r"\d", "0", s)
    shapes = {shape(s) for s in seen}
    alike = sum(shape(r["text"]) in shapes for r in rows)

    total = dict.fromkeys(TARGET, 0)
    found, typed, chars, hit = dict(total), dict(total), dict(total), dict(total)
    over, missed, wrong, missed_sent, wrong_sent = 0, [], [], 0, 0
    for r in rows:
        text = r["text"]
        pred = predict(model, index, text)
        lost = []
        for e in r["entities"]:
            label, part = e["label"], pred[e["start"]:e["end"]]
            assert text[e["start"]:e["end"]] == e["text"], f"위치 불일치: id {r['id']}"
            total[label] += 1
            found[label] += all(part)
            typed[label] += all(p == LABELS.index(label) for p in part)
            chars[label] += len(part)
            hit[label] += sum(p != 0 for p in part)
            if not all(part):
                lost.append((label, e["text"]))
        extra = [(a, b) for a, b in chunks(pred)
                 if not any(a < e["end"] and e["start"] < b for e in r["entities"])]
        over += len(extra)
        result = masked(text, pred)
        if lost:
            missed_sent += 1
            what = ", ".join(f"{l} `{t}`" for l, t in lost)
            missed.append((lost[0][0], f"(id {r['id']}) 놓침: {what}\n    원문: {text}\n    결과: {result}"))
        if extra:
            wrong_sent += 1
            what = ", ".join(f"`{text[a:b]}`→{LABELS[pred[a]]}" for a, b in extra)
            wrong.append((LABELS[pred[extra[0][0]]], f"(id {r['id']}) 잘못 가림: {what}\n    원문: {text}\n    결과: {result}"))

    table = ["| 항목 | 탐지 | 탐지율 | 목표 | 판정 | 글자 탐지율(참고) | 분류까지 정확(참고) |",
             "|---|---|---|---|---|---|---|"]
    for label, goal in TARGET.items():
        rate = found[label] / total[label] * 100
        table.append(f"| {label} | {found[label]}/{total[label]} | {rate:.2f}% | {goal}% 이상 | "
                     f"{'통과' if rate >= goal else '미달'} | {hit[label] / chars[label] * 100:.2f}% | "
                     f"{typed[label] / total[label] * 100:.2f}% |")
    per = over / len(rows)
    head = (f"시험 문장 {len(rows):,}개. 학습·확인용 데이터와 똑같은 문장: {contaminated}개, 학습 문장 안에 통째로 든 것: {inside}개, 숫자만 다른 것: {alike}개\n\n" + "\n".join(table) +
            f"\n\n과잉 가림: {over}건 / {len(rows):,}문장 = 문장당 {per:.4f}건 "
            f"(목표 {OVER_TARGET} 이하, {'통과' if per <= OVER_TARGET else '미달'})\n"
            f"놓친 항목이 있는 문장 {missed_sent}개, 잘못 가린 문장 {wrong_sent}개")

    def section(title, cases):
        picked = spread(cases)
        return f"\n\n### {title} {len(picked)}개\n\n```\n" + "\n".join(picked) + "\n```"

    body = head + section("놓친 문장", missed) + section("잘못 가린 문장", wrong)
    print(body)
    if args.record:
        with open(ROOT / "점수기록.md", "a", encoding="utf-8") as f:
            f.write(f"\n## {args.record} — {datetime.now():%Y-%m-%d %H:%M} 검증자료 시험문장\n\n{body}\n")


if __name__ == "__main__":
    main()
