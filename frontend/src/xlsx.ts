// Reads the first worksheet of an .xlsx file into rows of text, using only browser features.
export async function readXlsx(file: File): Promise<string[][]> {
  if (file.size > 2_000_000) throw new Error("Use a spreadsheet smaller than 2 MB");
  const data = new Uint8Array(await file.arrayBuffer());
  const view = new DataView(data.buffer);
  let end = data.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("This is not an .xlsx file");
  const entries: Record<string, () => Promise<Document>> = {};
  let at = view.getUint32(end + 16, true);
  for (let i = view.getUint16(end + 10, true); i > 0; i--) {
    const method = view.getUint16(at + 10, true), size = view.getUint32(at + 20, true), nameLength = view.getUint16(at + 28, true);
    const local = view.getUint32(at + 42, true);
    const name = new TextDecoder().decode(data.subarray(at + 46, at + 46 + nameLength));
    entries[name] = async () => {
      const begin = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
      const bytes = data.slice(begin, begin + size);
      const text = method === 0 ? new TextDecoder().decode(bytes)
        : await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
      return new DOMParser().parseFromString(text, "application/xml");
    };
    at += 46 + nameLength + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  const sheet = Object.keys(entries).filter((n) => /^xl\/worksheets\/sheet\d+\.xml$/.test(n)).sort()[0];
  if (!sheet) throw new Error("No worksheet found");
  const shared = entries["xl/sharedStrings.xml"]
    ? [...(await entries["xl/sharedStrings.xml"]()).getElementsByTagName("si")].map((s) => [...s.getElementsByTagName("t")].map((t) => t.textContent).join(""))
    : [];
  return [...(await entries[sheet]()).getElementsByTagName("row")].map((row) => {
    const cells: string[] = [];
    for (const c of row.getElementsByTagName("c")) {
      const letters = (c.getAttribute("r") ?? "").replace(/\d/g, "");
      const column = letters ? [...letters].reduce((n, l) => n * 26 + l.charCodeAt(0) - 64, 0) - 1 : cells.length;
      const raw = c.getElementsByTagName(c.getAttribute("t") === "inlineStr" ? "t" : "v")[0]?.textContent ?? "";
      cells[column] = (c.getAttribute("t") === "s" ? shared[Number(raw)] : raw).trim();
    }
    return Array.from(cells, (v) => v ?? "");
  }).filter((r) => r.some((v) => v !== ""));
}
