"""글자 단위 1차원 합성곱 신경망."""
import torch
from torch import nn

PAD, UNK = 0, 1
LABELS = ["일반", "전화번호", "이메일", "주민등록번호", "계좌번호", "이름"]
MAX_LEN = 160


class CharCNN(nn.Module):
    def __init__(self, vocab_size, emb=48, channels=96, dilations=(1, 2, 4, 8)):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb, padding_idx=PAD)
        self.first = nn.Conv1d(emb, channels, 5, padding=2)
        self.dilated = nn.ModuleList(nn.Conv1d(channels, channels, 3, padding=d, dilation=d) for d in dilations)
        self.out = nn.Conv1d(channels, len(LABELS), 1)

    def forward(self, ids):
        """ids: (묶음, 길이) → (묶음, 분류, 길이)"""
        # 채움 위치를 층마다 0으로 만들어, 한 문장씩 계산한 것과 같은 결과가 나오게 한다.
        mask = (ids != PAD).unsqueeze(1).float()
        x = self.emb(ids).transpose(1, 2)
        x = torch.relu(self.first(x)) * mask
        for conv in self.dilated:
            x = (x + torch.relu(conv(x))) * mask
        return self.out(x)


def encode(text, index):
    return [index.get(c, UNK) for c in text]
