"""마스크온 모델 학습 (CPU). data/train.jsonl → model/model.pt, model/vocab.json"""
import json
import random
import sys
import time
from datetime import datetime
from pathlib import Path

import torch
from torch import nn

from model import LABELS, MAX_LEN, PAD, UNK, CharCNN, encode

ROOT = Path(__file__).resolve().parent.parent
EPOCHS, BATCH, LR = 5, 128, 0.003
NAME = LABELS.index("이름")
UNK_RATE = 0.15
OTHER_UNK_RATE = 0.02  # 처음 보는 글자를 이름으로 몰지 않도록 일반 글자도 조금 바꾼다
SEED = 20261222


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def to_tensors(rows, index):
    out = []
    for r in rows:
        text, label = r["text"][:MAX_LEN], r["label"][:MAX_LEN]
        out.append((torch.tensor(encode(text, index)), torch.tensor([int(c) for c in label])))
    return out


def batches(data, shuffle):
    """길이가 비슷한 문장끼리 묶는다."""
    order = list(range(len(data)))
    if shuffle:
        random.shuffle(order)
    pool = BATCH * 50 if shuffle else len(data)
    out = []
    for start in range(0, len(order), pool):
        part = sorted(order[start:start + pool], key=lambda i: len(data[i][0]))
        out += [part[i:i + BATCH] for i in range(0, len(part), BATCH)]
    if shuffle:
        random.shuffle(out)
    return out


def pad(data, idx):
    xs = nn.utils.rnn.pad_sequence([data[i][0] for i in idx], batch_first=True, padding_value=PAD)
    ys = nn.utils.rnn.pad_sequence([data[i][1] for i in idx], batch_first=True, padding_value=-100)
    return xs, ys


def chunks(seq):
    """0이 아닌 값이 이어진 구간 (시작, 끝)"""
    i = 0
    while i < len(seq):
        if seq[i]:
            j = i
            while j < len(seq) and seq[j]:
                j += 1
            yield i, j
            i = j
        else:
            i += 1


def score(model, data):
    """평가 기준: 항목의 모든 글자가 가려져야 탐지. 과잉 가림은 정답과 겹치지 않는 덩어리 수 / 문장 수."""
    total, found, chars, hit = [0] * 6, [0] * 6, [0] * 6, [0] * 6
    over = 0
    model.eval()
    with torch.no_grad():
        for idx in batches(data, False):
            xs, _ = pad(data, idx)
            preds = model(xs).argmax(1)
            for row, i in enumerate(idx):
                gold = data[i][1].tolist()
                pred = preds[row, :len(gold)].tolist()
                k = 0
                while k < len(gold):
                    j = k
                    while j < len(gold) and gold[j] == gold[k]:
                        j += 1
                    c = gold[k]
                    if c:
                        total[c] += 1
                        found[c] += all(pred[k:j])
                        chars[c] += j - k
                        hit[c] += sum(p != 0 for p in pred[k:j])
                    k = j
                over += sum(not any(gold[a:b]) for a, b in chunks(pred))
    return total, found, chars, hit, over / len(data)


def main():
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    random.seed(SEED)
    torch.manual_seed(SEED)
    began = time.time()

    rows = load(ROOT / "data" / "train.jsonl")
    chars = sorted({c for r in rows for c in r["text"]})
    index = {c: i + 2 for i, c in enumerate(chars)}  # 0 채움, 1 미등록
    vocab_size = len(chars) + 2
    data = to_tensors(rows, index)
    print(f"학습 문장 {len(data):,}개, 글자 사전 {vocab_size:,}개, CPU 스레드 {torch.get_num_threads()}")

    model = CharCNN(vocab_size)
    params = sum(p.numel() for p in model.parameters())
    steps = EPOCHS * ((len(data) + BATCH - 1) // BATCH)
    opt = torch.optim.AdamW(model.parameters(), lr=LR)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=steps)
    loss_fn = nn.CrossEntropyLoss(ignore_index=-100)
    step = 0
    for epoch in range(1, EPOCHS + 1):
        model.train()
        total_loss, count = 0.0, 0
        for idx in batches(data, True):
            xs, ys = pad(data, idx)
            # 이름 글자의 15%를 미등록 글자로 바꾼다
            drop = (ys == NAME) & (torch.rand(xs.shape) < UNK_RATE)
            drop |= (ys == 0) & (torch.rand(xs.shape) < OTHER_UNK_RATE)
            xs = xs.masked_fill(drop, UNK)
            opt.zero_grad()
            loss = loss_fn(model(xs), ys)
            loss.backward()
            opt.step()
            sched.step()
            step += 1
            total_loss += loss.item()
            count += 1
            if step % 100 == 0 or step == steps:
                passed = time.time() - began
                print(f"  {epoch}/{EPOCHS}회 {step:,}/{steps:,}단계 손실 {total_loss / count:.4f} 경과 {passed:.0f}초")
        print(f"{epoch}회 끝: 평균 손실 {total_loss / count:.4f}")
    elapsed = time.time() - began

    out = ROOT / "model"
    out.mkdir(exist_ok=True)
    torch.save({"state": model.state_dict(), "chars": chars, "labels": LABELS}, out / "model.pt")
    with open(out / "vocab.json", "w", encoding="utf-8") as f:
        json.dump({"pad": PAD, "unk": UNK, "offset": 2, "chars": chars}, f, ensure_ascii=False)

    dev = to_tensors(load(ROOT / "data" / "dev.jsonl"), index)
    total, found, n_chars, hit, over = score(model, dev)
    lines = [f"| {LABELS[c]} | {found[c]}/{total[c]} | {found[c] / total[c] * 100:.2f}% | {hit[c] / n_chars[c] * 100:.2f}% |"
             for c in range(1, 6)]
    table = "\n".join(["| 항목 | 탐지 | 탐지율 | 글자 탐지율(참고) |", "|---|---|---|---|"] + lines)
    print("\n확인용 합성 문장 점수 (검증자료 아님)\n" + table + f"\n과잉 가림: 문장당 {over:.4f}건")

    size = (out / "model.pt").stat().st_size
    summary = (f"걸린 시간 {elapsed / 60:.1f}분, 매개변수 {params:,}개, model.pt {size / 1024:.0f}KB, "
               f"글자 사전 {vocab_size:,}개(채움·미등록 포함)")
    print("\n" + summary)
    log = ROOT / "점수기록.md"
    head = "" if log.exists() else "# 점수기록\n"
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"{head}\n## {datetime.now():%Y-%m-%d %H:%M} 학습 직후, 확인용 합성 문장 {len(dev):,}개 (검증자료 아님)\n\n"
                f"{summary}\n\n{table}\n\n과잉 가림: 문장당 {over:.4f}건\n")


if __name__ == "__main__":
    main()
