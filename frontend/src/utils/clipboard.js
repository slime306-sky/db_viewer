export async function copyToClipboard(text) {
  if (text === undefined || text === null) return false;
  const str = String(text);
  try {
    await navigator.clipboard.writeText(str);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = str;
    ta.className = "fixed opacity-0 pointer-events-none";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}

export function buildCsv(columns, rows) {
  const csvCell = (v) => (v === null || v === undefined ? "" : `"${String(v).replace(/"/g, '""')}"`);
  return [columns.map(csvCell).join(","), ...rows.map((r) => r.map(csvCell).join(","))].join("\n");
}
