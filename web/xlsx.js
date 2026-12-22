// 마스크온 엑셀(xlsx) 처리. 압축은 브라우저 내장 기능을 쓰고, 탐지는 모델 판정만 쓴다.
// 여기의 문자열 비교와 형식 확인은 파일 구조를 읽기 위한 것이다.
(function () {
  "use strict";
  const utf8 = new TextDecoder("utf-8");

  // ───────── zip ─────────
  async function pipe(bytes, Stream) {
    const stream = new Blob([bytes]).stream().pipeThrough(new Stream("deflate-raw"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  async function unzip(buffer) {
    const bytes = new Uint8Array(buffer), view = new DataView(buffer);
    let end = bytes.length - 22;
    while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
    if (end < 0) throw new Error("xlsx 파일이 아니거나 암호가 걸려 있습니다.");
    const count = view.getUint16(end + 10, true);
    let at = view.getUint32(end + 16, true);
    const parts = new Map();
    for (let n = 0; n < count; n++) {
      if (view.getUint32(at, true) !== 0x02014b50) throw new Error("압축 구조가 손상되었습니다.");
      const flags = view.getUint16(at + 8, true), method = view.getUint16(at + 10, true);
      const size = view.getUint32(at + 20, true), local = view.getUint32(at + 42, true);
      const nameLength = view.getUint16(at + 28, true);
      const name = utf8.decode(bytes.subarray(at + 46, at + 46 + nameLength));
      if (flags & 1 || (method !== 0 && method !== 8) || size === 0xffffffff) throw new Error("지원하지 않는 압축 방식입니다.");
      const start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
      const data = bytes.subarray(start, start + size);
      if (!name.endsWith("/")) parts.set(name, method === 8 ? await pipe(data, DecompressionStream) : data.slice());
      at += 46 + nameLength + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
    }
    return parts;
  }

  const CRC = Uint32Array.from({ length: 256 }, (_, n) => {
    for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
    return n >>> 0;
  });
  function crc32(data) {
    let c = 0xffffffff;
    for (let i = 0; i < data.length; i++) c = CRC[(c ^ data[i]) & 255] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }

  async function zip(parts) {
    const chunks = [], central = [];
    let offset = 0;
    for (const [name, data] of parts) {
      const id = new TextEncoder().encode(name), packed = await pipe(data, CompressionStream), crc = crc32(data);
      const header = (size, signature, fill) => {
        const v = new DataView(new ArrayBuffer(size));
        v.setUint32(0, signature, true);
        fill(v);
        return new Uint8Array(v.buffer);
      };
      // 버전, UTF-8 표시, deflate, 고정 날짜(1980-01-01), CRC, 크기, 이름 길이
      const common = (v, at) => {
        v.setUint16(at, 20, true); v.setUint16(at + 2, 0x800, true); v.setUint16(at + 4, 8, true);
        v.setUint16(at + 8, 0x21, true); v.setUint32(at + 10, crc, true);
        v.setUint32(at + 14, packed.length, true); v.setUint32(at + 18, data.length, true);
        v.setUint16(at + 22, id.length, true);
      };
      const local = header(30, 0x04034b50, (v) => common(v, 4));
      central.push(header(46, 0x02014b50, (v) => { v.setUint16(4, 20, true); common(v, 6); v.setUint32(42, offset, true); }), id);
      chunks.push(local, id, packed);
      offset += local.length + id.length + packed.length;
    }
    const size = central.reduce((a, c) => a + c.length, 0);
    const end = new DataView(new ArrayBuffer(22));
    end.setUint32(0, 0x06054b50, true);
    end.setUint16(8, parts.size, true); end.setUint16(10, parts.size, true);
    end.setUint32(12, size, true); end.setUint32(16, offset, true);
    return new Blob([...chunks, ...central, end.buffer], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
  }

  // ───────── XML ─────────
  const all = (node, name) => Array.from(node.getElementsByTagNameNS("*", name));
  const kids = (node, name) => Array.from(node.children).filter((c) => c.localName === name);
  const textOf = (node) => all(node, "t").filter((t) => t.parentNode.localName !== "rPh").map((t) => t.textContent).join("");
  const make = (parent, name) => parent.ownerDocument.createElementNS(parent.namespaceURI, name);

  function textElement(parent, value) {
    const t = make(parent, "t");
    t.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:space", "preserve");
    t.textContent = value;
    return t;
  }

  function resolve(base, target) {
    const out = target.startsWith("/") ? [] : base.split("/").slice(0, -1);
    for (const step of target.split("/")) {
      if (step === "..") out.pop();
      else if (step && step !== ".") out.push(step);
    }
    return out.join("/");
  }
  const relsPath = (part) => part.replace(/([^/]*)$/, "_rels/$1.rels");

  // "BC12" → [열 번호, 행 번호]
  function position(ref) {
    let column = 0, i = 0;
    for (; i < ref.length && ref[i] >= "A" && ref[i] <= "Z"; i++) column = column * 26 + ref.charCodeAt(i) - 64;
    return [column, Number(ref.slice(i))];
  }
  function letters(column) {
    let s = "";
    for (; column; column = Math.floor((column - 1) / 26)) s = String.fromCharCode(65 + ((column - 1) % 26)) + s;
    return s;
  }

  async function process(buffer, mode, progress) {
    const parts = await unzip(buffer);
    const docs = new Map(), items = [], warnings = new Set(), book2 = new Map();  // book2: 가명 대응표
    let count = 0, last = performance.now();

    function xml(name) {
      if (!docs.has(name)) {
        if (!parts.has(name)) return null;
        const doc = new DOMParser().parseFromString(utf8.decode(parts.get(name)), "application/xml");
        if (doc.getElementsByTagName("parsererror").length) throw new Error(name + "을 읽지 못했습니다.");
        docs.set(name, doc);
      }
      return docs.get(name);
    }
    function relations(part) {
      const doc = xml(relsPath(part));
      return !doc ? [] : all(doc, "Relationship").map((el) => {
        const external = el.getAttribute("TargetMode") === "External", target = el.getAttribute("Target");
        return { el, external, id: el.getAttribute("Id"), type: el.getAttribute("Type").split("/").pop(),
          target: external ? target : resolve(part, target) };
      });
    }
    // 부품과 그 부품을 가리키는 관계, 형식 선언을 함께 지운다.
    function remove(part) {
      parts.delete(part); docs.delete(part);
      parts.delete(relsPath(part)); docs.delete(relsPath(part));
      for (const name of Array.from(parts.keys())) {
        if (!name.endsWith(".rels")) continue;
        const owner = name.replace(/_rels\/([^/]*)\.rels$/, "$1");
        for (const r of relations(owner)) if (!r.external && r.target === part) r.el.remove();
      }
      for (const el of all(xml("[Content_Types].xml"), "Override")) if (el.getAttribute("PartName") === "/" + part) el.remove();
    }

    // 한 값(여러 줄 가능)을 가린다. header가 있으면 줄마다 "머리글: "을 붙여 판정하고 결과에서는 뺀다.
    function hide(value, header) {
      let changed = 0;
      const text = value.split("\n").map((line) => {
        const cr = line.endsWith("\r") ? "\r" : "";
        const body = line.slice(0, line.length - cr.length);
        if (!body.trim()) return line;
        return window.MaskOn.pieces(body, mode, header ? header + ": " : "", book2).map((p) => { if (p.hidden) changed++; return p.text; }).join("") + cr;
      }).join("\n");
      return { text, changed };
    }
    async function breathe(message) {
      if (performance.now() - last < 100) return;
      progress(message);
      await new Promise((r) => setTimeout(r));
      last = performance.now();
    }

    const office = relations("").find((r) => r.type === "officeDocument");
    if (!office || !xml(office.target)) throw new Error("통합 문서를 찾지 못했습니다.");
    const bookPath = office.target, book = xml(bookPath), bookRels = relations(bookPath);
    const byType = (type) => bookRels.find((r) => r.type === type)?.target;

    // 날짜 서식
    const styles = byType("styles") && xml(byType("styles"));
    const dateStyle = [];
    if (styles) {
      const custom = new Map(all(styles, "numFmt").map((f) => [Number(f.getAttribute("numFmtId")),
        f.getAttribute("formatCode").replace(/"[^"]*"|\[[^\]]*\]|\\./g, "").toLowerCase()]));
      for (const list of all(styles, "cellXfs")) for (const xf of kids(list, "xf")) {
        const id = Number(xf.getAttribute("numFmtId")), code = custom.get(id);
        dateStyle.push(code !== undefined ? code.includes("y") || code.includes("d")
          : (id >= 14 && id <= 17) || id === 22 || (id >= 27 && id <= 36) || (id >= 50 && id <= 58));
      }
    }
    const date1904 = all(book, "workbookPr").some((p) => ["1", "true"].includes(p.getAttribute("date1904")));
    function numberText(raw, style) {
      const n = Number(raw);
      if (!Number.isFinite(n)) return raw;
      if (dateStyle[style]) {
        const day = new Date(Date.UTC(1899, 11, 30) + (Math.floor(n) + (date1904 ? 1462 : 0)) * 86400000);
        if (!Number.isNaN(day.getTime())) return day.toISOString().slice(0, 10);
      }
      return Number.isInteger(n) ? String(n) : raw;
    }

    const sharedPath = byType("sharedStrings");
    const shared = sharedPath && xml(sharedPath) ? kids(xml(sharedPath).documentElement, "si") : [];

    const sheetPaths = [];
    let formulaRemoved = false;
    for (const sheet of all(book, "sheet")) {
      const rid = sheet.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships", "id")
        || Array.from(sheet.attributes).find((a) => a.localName === "id")?.value;
      const rel = bookRels.find((r) => r.id === rid);
      if (!rel || rel.type !== "worksheet") { warnings.add("차트 시트 등 일반 시트가 아닌 시트"); continue; }
      const path = rel.target, doc = xml(path), name = sheet.getAttribute("name");
      const label = name + (sheet.getAttribute("state") && sheet.getAttribute("state") !== "visible" ? " (숨김)" : "");
      sheetPaths.push(path);

      // 셀 읽기
      const cells = [];
      let rowNumber = 0;
      for (const row of all(doc, "row")) {
        rowNumber = Number(row.getAttribute("r")) || rowNumber + 1;
        let column = 0;
        for (const c of kids(row, "c")) {
          column = c.getAttribute("r") ? position(c.getAttribute("r"))[0] : column + 1;
          const type = c.getAttribute("t") || "n", v = kids(c, "v")[0]?.textContent;
          let value = "";
          if (type === "inlineStr") value = kids(c, "is")[0] ? textOf(kids(c, "is")[0]) : "";
          else if (v === undefined || type === "b" || type === "e") value = "";
          else if (type === "s") value = shared[Number(v)] ? textOf(shared[Number(v)]) : "";
          else if (type === "n") value = numberText(v, Number(c.getAttribute("s") || 0));
          else value = v;
          cells.push({ c, value, column, row: rowNumber, ref: letters(column) + rowNumber });
        }
      }

      // 머리글: 내용이 있는 첫 행
      const headerRow = cells.find((x) => x.value.trim())?.row;
      const headers = new Map(cells.filter((x) => x.row === headerRow && x.value.trim())
        .map((x) => [x.column, x.value.split(/\r?\n/).join(" ")]));

      const masked = [], lostShared = new Set();
      for (let i = 0; i < cells.length; i++) {
        const cell = cells[i];
        await breathe(`${label} ${i + 1}/${cells.length}칸`);
        if (!cell.value.trim()) continue;
        const result = hide(cell.value, cell.row === headerRow ? "" : headers.get(cell.column));
        if (!result.changed) continue;
        const f = kids(cell.c, "f")[0];
        if (f) {
          formulaRemoved = true;
          if (f.getAttribute("t") === "shared" && f.hasAttribute("ref")) lostShared.add(f.getAttribute("si"));
        }
        for (const child of Array.from(cell.c.children)) child.remove();
        cell.c.setAttribute("t", "inlineStr");
        const is = make(cell.c, "is");
        is.append(textElement(cell.c, result.text));
        cell.c.append(is);
        masked.push(cell);
        count += result.changed;
        items.push({ where: `${label}!${cell.ref}`, text: result.text });
      }
      // 공유 수식의 원본을 지웠으면, 그 수식을 따라 쓰는 칸은 저장된 값만 남긴다.
      for (const f of all(doc, "f")) {
        if (f.getAttribute("t") === "shared" && lostShared.has(f.getAttribute("si"))) { f.remove(); formulaRemoved = true; }
      }

      const sheetRels = relations(path);

      // 하이퍼링크: 가린 칸에 걸린 것, 주소에 개인정보가 있다고 판정한 것
      const links = all(doc, "hyperlink"), dropped = new Set(), kept = new Set();
      for (const link of links) {
        const [from, to = from] = link.getAttribute("ref").split(":");
        const [c1, r1] = position(from), [c2, r2] = position(to);
        const rid2 = Array.from(link.attributes).find((a) => a.localName === "id")?.value;
        const target = sheetRels.find((r) => r.id === rid2)?.target;
        let remove2 = masked.some((m) => m.column >= c1 && m.column <= c2 && m.row >= r1 && m.row <= r2);
        const scheme = target && ["mailto:", "tel:"].find((s) => target.toLowerCase().startsWith(s));
        if (!remove2 && scheme) {
          let address = target.slice(scheme.length);
          try { address = decodeURIComponent(address); } catch (e) { /* 그대로 판정 */ }
          remove2 = window.MaskOn.predict(address).some((p) => p);
        }
        if (remove2) { link.remove(); if (rid2) dropped.add(rid2); }
        else if (rid2) kept.add(rid2);
      }
      for (const r of sheetRels) if (r.type === "hyperlink" && dropped.has(r.id) && !kept.has(r.id)) r.el.remove();
      for (const list of all(doc, "hyperlinks")) if (!list.children.length) list.remove();

      // 메모: 작성자는 항상 지우고, 내용은 판정해 가린다.
      for (const rel2 of sheetRels.filter((r) => r.type === "comments")) {
        const comments = xml(rel2.target);
        if (!comments) continue;
        const authors = all(comments, "author").map((a) => { const n = a.textContent; a.textContent = ""; return n; });
        for (const comment of all(comments, "comment")) {
          await breathe(`${label} 메모`);
          const body = kids(comment, "text")[0];
          if (!body) continue;
          const original = textOf(body), author = authors[Number(comment.getAttribute("authorId"))];
          let value = original;
          // 엑셀이 메모 첫 줄에 넣는 "작성자:"
          if (author && value.startsWith(author + ":")) value = value.slice(author.length + 1).replace(/^\r?\n/, "");
          const result = hide(value, "");
          if (!result.changed && value === original) continue;
          for (const child of Array.from(body.children)) child.remove();
          const run = make(body, "r");
          run.append(textElement(body, result.text));
          body.append(run);
          if (result.changed) {
            count += result.changed;
            items.push({ where: `${label}!${comment.getAttribute("ref")} 메모`, text: result.text });
          }
        }
      }

      if (all(doc, "headerFooter").some((h) => h.textContent.trim())) warnings.add("머리글·바닥글");
      if (sheetRels.some((r) => r.type === "table")) warnings.add("표(머리글 칸이 가려지면 엑셀이 복구를 물을 수 있습니다)");
    }

    // ───────── 항상 지우는 정보 ─────────
    for (const [part, names] of [["docProps/core.xml", ["creator", "lastModifiedBy", "title", "subject", "description", "keywords", "category", "contentStatus", "identifier"]],
      ["docProps/app.xml", ["Company", "Manager", "HyperlinkBase"]]]) {
      const doc = xml(part);
      if (doc) for (const name of names) for (const el of all(doc, name)) el.textContent = "";
    }
    for (const el of all(book, "absPath")) {  // 저장 경로
      const wrapper = el.parentNode.parentNode;
      (wrapper.localName === "AlternateContent" ? wrapper : el).remove();
    }
    for (const el of all(book, "fileSharing")) el.remove();
    for (const name of Array.from(parts.keys())) {
      if (name.startsWith("xl/printerSettings/")) {
        for (const path of sheetPaths) for (const r of relations(path)) {
          if (r.target !== name) continue;
          for (const setup of all(xml(path), "pageSetup")) {
            for (const a of Array.from(setup.attributes)) if (a.localName === "id" && a.value === r.id) setup.removeAttributeNode(a);
          }
        }
        remove(name);
      } else if (["xl/persons/", "xl/threadedComments/", "xl/revisions/", "docProps/thumbnail"].some((p) => name.startsWith(p))
        || name === "docProps/custom.xml" || (formulaRemoved && name === "xl/calcChain.xml")) {
        remove(name);
      }
    }

    // 공유 문자열 표를 남은 칸만으로 다시 만든다.
    if (sharedPath && xml(sharedPath)) {
      const used = [];
      for (const path of sheetPaths) for (const c of all(xml(path), "c")) {
        if (c.getAttribute("t") === "s" && kids(c, "v")[0]) used.push(kids(c, "v")[0]);
      }
      const order = Array.from(new Set(used.map((v) => Number(v.textContent)))).sort((a, b) => a - b);
      const renumber = new Map(order.map((old, i) => [old, i]));
      for (const v of used) v.textContent = renumber.get(Number(v.textContent));
      const root = xml(sharedPath).documentElement;
      while (root.firstChild) root.firstChild.remove();
      for (const old of order) {
        for (const extra of [...kids(shared[old], "rPh"), ...kids(shared[old], "phoneticPr")]) extra.remove();
        root.append(shared[old]);
      }
      root.setAttribute("count", used.length);
      root.setAttribute("uniqueCount", order.length);
    }

    const names = Array.from(parts.keys());
    for (const [prefix, what] of [["xl/drawings/drawing", "도형·글상자·그림"], ["xl/media/", "그림 속 글자"], ["xl/charts/", "차트"],
      ["xl/pivotCache/", "피벗 테이블(원본 값이 캐시에 남습니다)"], ["xl/externalLinks/", "다른 파일 연결(파일 경로 포함)"], ["xl/embeddings/", "삽입된 파일"]]) {
      if (names.some((n) => n.startsWith(prefix))) warnings.add(what);
    }
    if (all(book, "definedName").some((d) => !d.getAttribute("name").startsWith("_xlnm."))) warnings.add("이름 정의");

    const encoder = new TextEncoder(), serializer = new XMLSerializer();
    for (const [name, doc] of docs) {
      if (!parts.has(name)) continue;
      let text = serializer.serializeToString(doc);
      if (!text.startsWith("<?xml")) text = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + text;
      parts.set(name, encoder.encode(text));
    }
    return { blob: await zip(parts), items, count, warnings: Array.from(warnings) };
  }

  window.MaskOnXlsx = { process };
})();
