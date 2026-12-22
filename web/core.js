// 마스크온 추론. 순수 자바스크립트이며 탐지는 모델 판정만 쓴다. (train/model.py와 같은 계산)
(function () {
  "use strict";
  const MAX_LEN = 160, OVERLAP = 40, UNK = 1, OFFSET = 2;
  let net = null;

  function load() {
    if (net) return net;
    const m = window.MASKON_MODEL;
    if (!m) throw new Error("모델 파일을 읽지 못했습니다.");
    const bin = atob(m.weights);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const all = new Float32Array(bytes.buffer);
    const t = {};
    let at = 0;
    for (const [name, shape] of m.tensors) {
      const size = shape.reduce((a, b) => a * b, 1);
      t[name] = { data: all.subarray(at, at + size), shape };
      at += size;
    }
    if (at !== all.length) throw new Error("모델 파일이 손상되었습니다.");
    const index = new Map(Array.from(m.chars, (c, i) => [c, i + OFFSET]));
    net = { t, index, labels: m.labels };
    return net;
  }

  // 1차원 합성곱. x: [입력채널 × 길이], 결과: [출력채널 × 길이]
  function conv(x, L, w, b, dilation) {
    const [outC, inC, k] = w.shape;
    const pad = dilation * (k - 1) / 2;
    const out = new Float32Array(outC * L);
    for (let o = 0; o < outC; o++) {
      const row = out.subarray(o * L, (o + 1) * L);
      row.fill(b.data[o]);
      for (let i = 0; i < inC; i++) {
        const base = i * L;
        for (let j = 0; j < k; j++) {
          const v = w.data[(o * inC + i) * k + j];
          const shift = j * dilation - pad;
          const end = Math.min(L, L - shift);
          for (let p = Math.max(0, -shift); p < end; p++) row[p] += v * x[base + p + shift];
        }
      }
    }
    return out;
  }

  function relu(a) {
    for (let i = 0; i < a.length; i++) if (a[i] < 0) a[i] = 0;
    return a;
  }

  // 160자 이하 조각 하나의 글자별 분류 번호
  function run(chars) {
    const { t, index } = load();
    const L = chars.length, emb = t["emb.weight"], E = emb.shape[1];
    let x = new Float32Array(E * L);
    for (let p = 0; p < L; p++) {
      const id = index.get(chars[p]) || UNK;
      for (let e = 0; e < E; e++) x[e * L + p] = emb.data[id * E + e];
    }
    x = relu(conv(x, L, t["first.weight"], t["first.bias"], 1));
    [1, 2, 4, 8].forEach((d, n) => {
      const y = relu(conv(x, L, t[`dilated.${n}.weight`], t[`dilated.${n}.bias`], d));
      for (let i = 0; i < x.length; i++) x[i] += y[i];
    });
    const out = conv(x, L, t["out.weight"], t["out.bias"], 1);
    const C = t["out.weight"].shape[0];
    const pred = new Array(L);
    for (let p = 0; p < L; p++) {
      let best = 0;
      for (let c = 1; c < C; c++) if (out[c * L + p] > out[best * L + p]) best = c;
      pred[p] = best;
    }
    return pred;
  }

  // 한 줄의 판정. 160자를 넘으면 40자씩 겹치게 자르고, 겹친 곳은 가장자리에서 먼 쪽을 쓴다.
  function predict(text) {
    const chars = Array.from(text), n = chars.length;
    const pred = new Array(n).fill(0), depth = new Array(n).fill(-1);
    for (let a = 0; a < n; a += MAX_LEN - OVERLAP) {
      const b = Math.min(a + MAX_LEN, n);
      run(chars.slice(a, b)).forEach((c, k) => {
        const i = a + k;
        const d = Math.min(a ? i - a : MAX_LEN, b < n ? b - 1 - i : MAX_LEN);
        if (d > depth[i]) { pred[i] = c; depth[i] = d; }
      });
      if (b === n) break;
    }
    return pred;
  }

  // 가명: 가짜임을 알 수 있는 값으로 바꾼다. 같은 원래 값(공백·하이픈·점 차이 무시)에는 같은 가명을 준다.
  // book은 문서 하나를 처리하는 동안 쓰는 Map이다. 여기의 문자 처리는 탐지가 아니다.
  // 이름은 색+동물. 사람 이름으로 착각하지 않게 한다. 원래 값과 상관없이 나온 순서대로 붙인다.
  const COLORS = ["파랑", "노랑", "초록", "빨강", "보라", "주황", "하늘", "분홍", "연두", "남색"];
  const ANIMALS = ["고래", "여우", "부엉이", "수달", "펭귄", "너구리", "사슴", "돌고래", "다람쥐", "거북이", "코끼리", "판다",
    "기린", "토끼", "호랑이", "두루미", "해달", "물개", "고슴도치", "알파카"];
  // 같은 값인지 비교할 열쇠. 번호는 숫자만 남기고(한글 숫자 포함, +82는 0으로), 그 밖은 공백을 무시한다.
  function sameKey(label, original) {
    if (label === "전화번호" || label === "주민등록번호" || label === "계좌번호") {
      const korean = { "공": "0", "영": "0", "일": "1", "이": "2", "삼": "3", "사": "4", "오": "5", "육": "6", "칠": "7", "팔": "8", "구": "9" };
      let text = original.split("다시").join("");
      let digits = Array.from(text, (c) => (c >= "0" && c <= "9" ? c : korean[c] || "")).join("");
      if (label === "전화번호" && text.includes("+82")) digits = "0" + digits.slice(2);
      if (digits) return digits;
    }
    return original.split(" ").join("").toLowerCase();
  }
  function fake(label, original, book) {
    const key = label + ":" + sameKey(label, original);
    if (!book.has(key)) {
      const n = Array.from(book.keys()).filter((k) => k.startsWith(label + ":")).length + 1;
      const num = (width) => String(n).padStart(width, "0");
      const i = n - 1, round = Math.floor(i / (COLORS.length * ANIMALS.length));
      const value = {
        "이름": () => COLORS[i % COLORS.length] + ANIMALS[(i + Math.floor(i / COLORS.length)) % ANIMALS.length] + (round || ""),
        "전화번호": () => "010-0000-" + num(4),
        "이메일": () => "user" + n + "@example.com",
        "주민등록번호": () => "000000-" + num(7),  // 0월 0일은 없는 날짜다
        "계좌번호": () => "000-000-" + num(6),
      }[label]();
      book.set(key, value);
    }
    return book.get(key);
  }

  // 한 줄을 [{text, label, hidden}] 조각으로 만든다. mode: "tag"(이름표), "symbol"(●●●), "fake"(가명)
  // context는 판정에만 앞에 붙이고(엑셀 머리글) 결과에는 넣지 않는다.
  function pieces(text, mode, context = "", book = new Map()) {
    const chars = Array.from(text), pred = predict(context + text).slice(Array.from(context).length), labels = load().labels, out = [];
    // 이름표는 분류가 바뀌는 곳에서 나누고, 기호는 이어진 가림 덩어리를 하나로 표시한다.
    const key = (p) => (mode === "symbol" ? Math.min(p, 1) : p);
    for (let i = 0, j = 0; i < chars.length; i = j) {
      while (j < chars.length && key(pred[j]) === key(pred[i])) j++;
      if (!pred[i]) out.push({ text: chars.slice(i, j).join(""), hidden: false });
      else {
        const label = labels[pred[i]];
        const shown = mode === "symbol" ? "●●●" : mode === "fake" ? fake(label, chars.slice(i, j).join(""), book) : `[${label}]`;
        out.push({ text: shown, label, hidden: true });
      }
    }
    return out;
  }

  window.MaskOn = { load, predict, pieces };
})();
