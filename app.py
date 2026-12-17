import json
import os
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import psycopg
from psycopg import sql

PG_HOST = os.environ.get("PG_HOST", "lets-db")
PG_PORT = int(os.environ.get("PG_PORT", "5432"))
PG_USER = os.environ.get("PG_USER", "postgres")
PG_PASSWORD = os.environ.get("PG_PASSWORD", "")
PG_DBS = [d.strip() for d in os.environ.get("DATABASES", "acm,auth,oms").split(",") if d.strip()]
EXTRA_PG_DBS = json.loads(os.environ.get("EXTRA_PG_DBS_JSON", "{}") or "{}")
SQLITE_DBS = json.loads(os.environ.get("SQLITE_DBS_JSON", "{}") or "{}")
DATABASES = PG_DBS + [k for k in EXTRA_PG_DBS if k not in PG_DBS] + [k for k in SQLITE_DBS if k not in PG_DBS and k not in EXTRA_PG_DBS]
PORT = int(os.environ.get("PORT", "8000"))
TITLE = os.environ.get("TITLE", "lets database")


def get_conn(dbname: str):
    if dbname in EXTRA_PG_DBS:
        cfg = EXTRA_PG_DBS[dbname]
        return psycopg.connect(
            host=cfg["host"],
            port=int(cfg.get("port", 5432)),
            user=cfg.get("user", "postgres"),
            password=cfg.get("password", ""),
            dbname=cfg["dbname"],
            connect_timeout=5,
        )
    if dbname not in PG_DBS:
        raise ValueError("Invalid database")
    return psycopg.connect(
        host=PG_HOST,
        port=PG_PORT,
        user=PG_USER,
        password=PG_PASSWORD,
        dbname=dbname,
        connect_timeout=5,
    )


def get_sqlite_conn(dbname: str):
    path = SQLITE_DBS.get(dbname)
    if not path:
        raise ValueError("Invalid sqlite database")
    return sqlite3.connect(path, timeout=10)


def _sq_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _ensure_sqlite_table(conn, table: str) -> None:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name=?",
        (table,),
    ).fetchone()
    if row is None:
        raise ValueError("Table not found")


def list_tables(dbname: str) -> list[dict]:
    if dbname in SQLITE_DBS:
        with get_sqlite_conn(dbname) as conn:
            names = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            result = []
            for name in names:
                cnt = conn.execute(f"SELECT COUNT(*) FROM {_sq_ident(name)}").fetchone()[0]
                result.append({"name": name, "rows": int(cnt)})
            return result
    with get_conn(dbname) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'public'
            ORDER BY tablename
            """
        )
        names = [r[0] for r in cur.fetchall()]
        result = []
        for name in names:
            cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(name)))
            result.append({"name": name, "rows": int(cur.fetchone()[0])})
        return result


def _ensure_public_table(cur, table: str) -> None:
    cur.execute(
        "SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = %s",
        (table,),
    )
    if cur.fetchone() is None:
        raise ValueError("Table not found")


def get_table_rows(
    dbname: str,
    table: str,
    limit: int = 50,
    offset: int = 0,
    sort_col: str = "",
    sort_dir: str = "asc",
) -> dict:
    if dbname in SQLITE_DBS:
        with get_sqlite_conn(dbname) as conn:
            _ensure_sqlite_table(conn, table)
            valid_cols = [r[1] for r in conn.execute(f"PRAGMA table_info({_sq_ident(table)})").fetchall()]
            total = conn.execute(f"SELECT COUNT(*) FROM {_sq_ident(table)}").fetchone()[0]
            order_sql = ""
            if sort_col and sort_col in valid_cols:
                direction = "DESC" if sort_dir.lower() == "desc" else "ASC"
                order_sql = f" ORDER BY {_sq_ident(sort_col)} {direction}"
            cur = conn.execute(f"SELECT rowid, * FROM {_sq_ident(table)}{order_sql} LIMIT ? OFFSET ?", (limit, offset))
            cols = [d[0] for d in cur.description[1:]] if cur.description else []
            fetched = cur.fetchall()
            return {
                "columns": cols,
                "rows": [[serialize(v) for v in row[1:]] for row in fetched],
                "row_ids": [str(row[0]) for row in fetched],
                "total": total,
                "limit": limit,
                "offset": offset,
            }
    with get_conn(dbname) as conn, conn.cursor() as cur:
        _ensure_public_table(cur, table)

        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            """,
            (table,),
        )
        valid_cols = {r[0] for r in cur.fetchall()}

        cur.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
        total = cur.fetchone()[0]

        order_clause = sql.SQL("")
        if sort_col and sort_col in valid_cols:
            direction = sql.SQL("DESC") if sort_dir.lower() == "desc" else sql.SQL("ASC")
            order_clause = sql.SQL(" ORDER BY {} {}").format(sql.Identifier(sort_col), direction)

        query = sql.SQL("SELECT ctid::text, * FROM {}{} LIMIT %s OFFSET %s").format(
            sql.Identifier(table), order_clause
        )
        cur.execute(query, (limit, offset))
        cols = [d.name for d in cur.description[1:]] if cur.description else []
        fetched = cur.fetchall()
        row_ids = [row[0] for row in fetched]
        data = [[serialize(v) for v in row[1:]] for row in fetched]
        return {
            "columns": cols,
            "rows": data,
            "row_ids": row_ids,
            "total": total,
            "limit": limit,
            "offset": offset,
        }


def delete_table_rows(dbname: str, table: str, row_ids: list[str]) -> dict:
    if not row_ids:
        return {"deleted": 0}
    if dbname in SQLITE_DBS:
        with get_sqlite_conn(dbname) as conn:
            _ensure_sqlite_table(conn, table)
            ids = [int(x) for x in row_ids]
            ph = ",".join("?" for _ in ids)
            cur = conn.execute(f"DELETE FROM {_sq_ident(table)} WHERE rowid IN ({ph})", ids)
            conn.commit()
            return {"deleted": cur.rowcount}
    with get_conn(dbname) as conn:
        with conn.cursor() as cur:
            _ensure_public_table(cur, table)
            cur.execute(
                sql.SQL("DELETE FROM {} WHERE ctid = ANY(%s::tid[])").format(sql.Identifier(table)),
                (row_ids,),
            )
            deleted = cur.rowcount
        conn.commit()
        return {"deleted": deleted}


def run_sql(dbname: str, query: str) -> dict:
    t0 = time.perf_counter()
    if dbname in SQLITE_DBS:
        with get_sqlite_conn(dbname) as conn:
            cur = conn.execute(query)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            if cur.description:
                cols = [d[0] for d in cur.description]
                rows = [[serialize(v) for v in row] for row in cur.fetchmany(500)]
                return {"columns": cols, "rows": rows, "row_ids": [], "rowcount": len(rows), "ms": ms}
            conn.commit()
            return {"columns": [], "rows": [], "row_ids": [], "rowcount": cur.rowcount, "ms": ms}
    with get_conn(dbname) as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            if cur.description:
                cols = [d.name for d in cur.description]
                rows = [[serialize(v) for v in row] for row in cur.fetchmany(500)]
                return {"columns": cols, "rows": rows, "row_ids": [], "rowcount": len(rows), "ms": ms}
            conn.commit()
            return {"columns": [], "rows": [], "row_ids": [], "rowcount": cur.rowcount, "ms": ms}


def serialize(val):
    if val is None or isinstance(val, (bool, int, float, str)):
        return val
    if isinstance(val, (bytes, bytearray, memoryview)):
        return f"<bytes: {len(val)}>"
    if isinstance(val, (dict, list)):
        return json.dumps(val)
    return str(val)


HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
  :root {
    --bg: #090b0f;
    --panel: #10141b;
    --panel-2: #161b24;
    --border: #222936;
    --border-hi: #344054;
    --text: #e2e8f0;
    --muted: #8b95a7;
    --accent: #38bdf8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font: 12.5px/1.5 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; height: 100vh; display: flex; flex-direction: column; }
  header { background: rgba(9, 11, 15, 0.94); border-bottom: 1px solid var(--border); padding: 10px 14px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .brand { font-weight: 700; color: #fff; margin-right: 4px; }
  .tabs { display: flex; flex-wrap: wrap; gap: 5px; }
  button, select, a.nav { background: var(--panel); color: var(--muted); border: 1px solid var(--border); border-radius: 6px; padding: 4px 10px; font: inherit; cursor: pointer; transition: all .12s ease; text-decoration: none; display: inline-flex; align-items: center; gap: 5px; }
  button:hover, select:hover, a.nav:hover { color: #fff; border-color: var(--border-hi); background: var(--panel-2); }
  button:disabled { opacity: 0.4; cursor: not-allowed; }
  button.active { background: #e2e8f0; color: #090b0f; border-color: #e2e8f0; font-weight: 600; }
  button.danger { color: #f87171; border-color: #4a2020; }
  button.danger:hover:not(:disabled) { background: #3b1616; color: #fecaca; border-color: #7f1d1d; }
  .db-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 3px; }
  .spacer { flex: 1; }
  #meta { color: var(--muted); font-size: 12px; }
  .layout { flex: 1; display: flex; min-height: 0; }
  aside { width: 250px; border-right: 1px solid var(--border); overflow-y: auto; padding: 10px; flex-shrink: 0; background: #0c0f15; }
  input[type=text], textarea { background: var(--panel); color: #fff; border: 1px solid var(--border); border-radius: 6px; padding: 5px 9px; font: inherit; width: 100%; }
  input[type=text]:focus, textarea:focus, select:focus { outline: none; border-color: var(--accent); }
  #tableFilter { margin-bottom: 8px; }
  .titem { display: flex; justify-content: space-between; gap: 8px; padding: 5px 8px; border-radius: 5px; cursor: pointer; color: var(--muted); border-left: 2px solid transparent; }
  .titem:hover { background: var(--panel-2); color: #fff; }
  .titem.active { background: #1a2230; color: #fff; border-left-color: var(--accent); }
  .tcount { color: #64748b; font-size: 11.5px; }
  main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .sql-box { border-bottom: 1px solid var(--border); padding: 10px 14px; background: #0c0f15; display: none; }
  .sql-box.open { display: block; }
  .sql-box textarea { min-height: 76px; resize: vertical; margin-bottom: 8px; }
  .sql-actions { display: flex; gap: 10px; align-items: center; }
  #sqlInfo { color: var(--muted); font-size: 12px; }
  .toolbar { padding: 8px 14px; border-bottom: 1px solid var(--border); display: flex; gap: 8px; align-items: center; font-size: 12px; color: var(--muted); flex-wrap: wrap; background: var(--bg); }
  #rowFilter { width: 180px; padding: 4px 8px; font-size: 12px; }
  .grid-wrap { flex: 1; overflow: auto; }
  table { border-collapse: collapse; width: 100%; font-size: 12px; }
  th, td { border-bottom: 1px solid #161b24; border-right: 1px solid #161b24; padding: 6px 10px; text-align: left; max-width: 320px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  th.chk, td.chk { width: 32px; max-width: 32px; text-align: center; padding: 6px 4px; cursor: default; }
  th { position: sticky; top: 0; background: #11151d; color: #cbd5e1; font-weight: 600; border-bottom: 1px solid var(--border-hi); cursor: pointer; user-select: none; z-index: 2; }
  th:hover { color: #fff; background: #19202c; }
  td { cursor: pointer; }
  tr:hover td { background: #141923; }
  tr.selected td { background: #1b283c; }
  .v-null { color: #64748b; font-style: italic; }
  .v-true { color: #4ade80; }
  .v-false { color: #f87171; }
  .v-num { color: #fbbf24; }
  .v-uuid { color: #38bdf8; }
  .v-json { color: #c084fc; }
  .err { color: #f87171; padding: 14px; }
  #toast { position: fixed; bottom: 16px; right: 16px; background: #1e293b; color: #fff; border: 1px solid var(--border-hi); border-radius: 6px; padding: 6px 12px; font-size: 12px; display: none; z-index: 40; }
  #toast.show { display: block; }
  #cellModal { position: fixed; inset: 0; background: #000000aa; display: none; place-items: center; padding: 20px; z-index: 30; }
  #cellModal.open { display: grid; }
  .modal-card { background: var(--panel); border: 1px solid var(--border-hi); border-radius: 8px; max-width: 720px; width: 100%; max-height: 80vh; display: flex; flex-direction: column; overflow: hidden; }
  .modal-head { padding: 8px 12px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .modal-actions { display: flex; gap: 6px; }
  .modal-body { padding: 12px; overflow: auto; white-space: pre-wrap; word-break: break-all; color: #e2e8f0; }
  @media (max-width: 720px) {
    .layout { flex-direction: column; }
    aside { width: 100%; height: 170px; border-right: none; border-bottom: 1px solid var(--border); }
  }
</style>
</head>
<body>
<header>
  <span class="brand">__TITLE__</span>
  <div class="tabs" id="tabs">__TABS__</div>
  <button id="toggleSql">SQL</button>
  <button id="refresh">refresh</button>
  <div class="spacer"></div>
  <span id="meta"></span>
  <a class="nav" href="/portal">portal</a>
  <a class="nav" href="/admin/logs/">logs</a>
  <a class="nav" href="/admin">admin</a>
</header>
<div class="layout">
  <aside>
    <input id="tableFilter" type="text" placeholder="filter tables...">
    <div id="tableList"></div>
  </aside>
  <main>
    <div id="sqlBox" class="sql-box">
      <textarea id="sqlInput" placeholder="SELECT * FROM ... (Ctrl+Enter to run)"></textarea>
      <div class="sql-actions">
        <button id="runSql" class="active">run</button>
        <span id="sqlInfo"></span>
      </div>
    </div>
    <div class="toolbar">
      <span id="tableName" style="color:#fff;font-weight:600">select a table</span>
      <input id="rowFilter" type="text" placeholder="filter loaded rows...">
      <span style="color:#64748b">right-click cell to copy</span>
      <div class="spacer"></div>
      <select id="limitSel" title="Rows per page">
        <option value="50" selected>50 rows</option>
        <option value="100">100 rows</option>
        <option value="200">200 rows</option>
      </select>
      <button id="deleteBtn" class="danger" disabled>delete</button>
      <button id="copyJson" disabled>copy JSON</button>
      <button id="exportCsv" disabled>CSV</button>
      <button id="prevBtn" disabled>prev</button>
      <span id="pageInfo"></span>
      <button id="nextBtn" disabled>next</button>
    </div>
    <div class="grid-wrap" id="grid"></div>
  </main>
</div>
<div id="toast"></div>
<div id="cellModal">
  <div class="modal-card">
    <div class="modal-head">
      <span id="modalTitle">value</span>
      <div class="modal-actions"><button id="copyCell">copy</button><button id="closeModal">close</button></div>
    </div>
    <pre class="modal-body" id="modalBody"></pre>
  </div>
</div>
<script>
  const base = location.pathname.replace(/\/$/, '');
  const dbs = __DBS__;
  const PALETTE = ['#60a5fa', '#c084fc', '#34d399', '#f472b6', '#fbbf24'];
  let db = dbs[0];
  let tables = [];
  let activeTable = '';
  let offset = 0;
  let limit = 50;
  let total = 0;
  let sortCol = '';
  let sortDir = 'asc';
  let lastData = { columns: [], rows: [], row_ids: [] };
  let selectedIdx = new Set();
  let toastTimer = null;

  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  const ISO_RE = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/;

  document.querySelectorAll('#tabs .db-dot').forEach((dot, i) => {
    dot.style.background = PALETTE[i % PALETTE.length];
  });

  function showToast(msg) {
    const t = document.getElementById('toast');
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 1600);
  }

  async function copyText(text, btn) {
    if (text === undefined || text === null) return;
    try {
      await navigator.clipboard.writeText(String(text));
    } catch {
      const ta = document.createElement('textarea');
      ta.value = String(text);
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
    if (btn) {
      const prev = btn.textContent;
      btn.textContent = 'copied';
      setTimeout(() => { btn.textContent = prev; }, 1200);
    }
    showToast('copied to clipboard');
  }

  function cellClass(v) {
    if (v === null) return 'v-null';
    if (v === true) return 'v-true';
    if (v === false) return 'v-false';
    if (typeof v === 'number') return 'v-num';
    const s = String(v);
    if (UUID_RE.test(s) || ISO_RE.test(s)) return 'v-uuid';
    if ((s.startsWith('{') && s.endsWith('}')) || (s.startsWith('[') && s.endsWith(']'))) return 'v-json';
    return '';
  }

  function updateSelectionUi() {
    const n = selectedIdx.size;
    const delBtn = document.getElementById('deleteBtn');
    const copyBtn = document.getElementById('copyJson');
    const csvBtn = document.getElementById('exportCsv');
    const canDelete = !!(activeTable && lastData.row_ids && lastData.row_ids.length && n > 0);
    delBtn.disabled = !canDelete;
    delBtn.textContent = n > 0 ? `delete (${n})` : 'delete';
    copyBtn.disabled = !lastData.rows.length;
    copyBtn.textContent = n > 0 ? `copy (${n})` : 'copy JSON';
    if (csvBtn) csvBtn.disabled = !lastData.rows.length;
    const allChk = document.getElementById('selectAll');
    if (allChk) allChk.checked = lastData.rows.length > 0 && n === lastData.rows.length;
  }

  async function loadTables() {
    const r = await fetch(`${base}/api/tables?db=${db}`);
    const data = await r.json();
    tables = data.tables || [];
    renderTables();
    if (!activeTable && tables.length) {
      openTable(tables[0].name, 0);
    } else if (activeTable && tables.some(t => t.name === activeTable)) {
      openTable(activeTable, offset);
    } else {
      activeTable = '';
      selectedIdx.clear();
      lastData = { columns: [], rows: [], row_ids: [] };
      updateSelectionUi();
      document.getElementById('tableName').textContent = tables.length ? 'select a table' : 'no tables';
      document.getElementById('grid').innerHTML = '';
      document.getElementById('pageInfo').textContent = '';
    }
  }

  function renderTables() {
    const q = document.getElementById('tableFilter').value.trim().toLowerCase();
    const list = q ? tables.filter(t => t.name.toLowerCase().includes(q)) : tables;
    document.getElementById('tableList').innerHTML = list.map(t =>
      `<div class="titem ${t.name === activeTable ? 'active' : ''}" data-t="${esc(t.name)}"><span>${esc(t.name)}</span><span class="tcount">${t.rows}</span></div>`
    ).join('');
  }

  function renderGrid(cols, rows, rowIds = []) {
    selectedIdx.clear();
    lastData = { columns: cols, rows, row_ids: rowIds };
    updateSelectionUi();
    if (!cols.length) {
      document.getElementById('grid').innerHTML = '<div class="err" style="color:#888">No rows returned.</div>';
      return;
    }
    const selectable = rowIds && rowIds.length === rows.length && rows.length > 0;
    const chkTh = selectable ? '<th class="chk"><input type="checkbox" id="selectAll"></th>' : '';
    const ths = chkTh + cols.map(c => {
      const arrow = sortCol === c ? (sortDir === 'asc' ? ' ▲' : ' ▼') : '';
      return `<th data-col="${esc(c)}">${esc(c)}${arrow}</th>`;
    }).join('');
    const trs = rows.map((row, idx) => {
      const rq = (document.getElementById('rowFilter')?.value || '').trim().toLowerCase();
      if (rq && !row.some(v => v !== null && String(v).toLowerCase().includes(rq))) return '';
      const chkTd = selectable ? `<td class="chk"><input type="checkbox" class="row-chk" data-idx="${idx}"></td>` : '';
      const cells = row.map((v, i) => {
        const cls = cellClass(v);
        const disp = v === null ? 'null' : String(v);
        return `<td class="${cls}" data-col="${esc(cols[i])}" data-val="${esc(disp)}">${esc(disp)}</td>`;
      }).join('');
      return `<tr data-idx="${idx}">${chkTd}${cells}</tr>`;
    }).join('');
    document.getElementById('grid').innerHTML = `<table><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
  }

  async function openTable(name, newOffset = 0) {
    activeTable = name;
    offset = Math.max(0, newOffset);
    renderTables();
    document.getElementById('tableName').textContent = `${db}.${name}`;
    const sqlInput = document.getElementById('sqlInput');
    if (!sqlInput.value.trim() || sqlInput.dataset.auto === '1') {
      sqlInput.value = `SELECT * FROM ${name} LIMIT 50;`;
      sqlInput.dataset.auto = '1';
    }
    const qs = new URLSearchParams({ db, table: name, limit, offset, sort_col: sortCol, sort_dir: sortDir });
    const r = await fetch(`${base}/api/rows?${qs}`);
    const data = await r.json();
    if (data.error) {
      document.getElementById('grid').innerHTML = `<div class="err">${esc(data.error)}</div>`;
      return;
    }
    total = data.total || 0;
    renderGrid(data.columns || [], data.rows || [], data.row_ids || []);
    const end = Math.min(offset + limit, total);
    document.getElementById('pageInfo').textContent = total ? `${offset + 1}-${end} of ${total}` : '0 rows';
    document.getElementById('prevBtn').disabled = offset <= 0;
    document.getElementById('nextBtn').disabled = offset + limit >= total;
    document.getElementById('meta').textContent = `${tables.length} tables`;
  }

  async function execSql() {
    const query = document.getElementById('sqlInput').value.trim();
    if (!query) return;
    document.getElementById('sqlInfo').textContent = 'running...';
    const r = await fetch(`${base}/api/sql?db=${db}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query }),
    });
    const data = await r.json();
    if (data.error) {
      document.getElementById('sqlInfo').textContent = 'error';
      document.getElementById('grid').innerHTML = `<div class="err">${esc(data.error)}</div>`;
      return;
    }
    document.getElementById('sqlInfo').textContent = `${data.rowcount} rows · ${data.ms}ms`;
    document.getElementById('tableName').textContent = `${db} (SQL)`;
    document.getElementById('pageInfo').textContent = '';
    document.getElementById('prevBtn').disabled = true;
    document.getElementById('nextBtn').disabled = true;
    if (data.columns && data.columns.length) renderGrid(data.columns, data.rows, []);
    else {
      selectedIdx.clear();
      lastData = { columns: [], rows: [], row_ids: [] };
      updateSelectionUi();
      document.getElementById('grid').innerHTML = `<div class="err" style="color:#4ade80">Query OK (${data.rowcount} rows affected) · ${data.ms}ms</div>`;
      loadTables();
    }
  }

  document.getElementById('deleteBtn').onclick = async () => {
    if (!activeTable || !selectedIdx.size) return;
    const ids = [...selectedIdx].map(i => lastData.row_ids[i]).filter(Boolean);
    if (!ids.length) return;
    if (!confirm(`Delete ${ids.length} row(s) from ${db}.${activeTable}?`)) return;
    const r = await fetch(`${base}/api/delete?db=${db}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ table: activeTable, row_ids: ids }),
    });
    const data = await r.json();
    if (data.error) {
      showToast(data.error);
      return;
    }
    showToast(`deleted ${data.deleted} row(s)`);
    loadTables();
  };

  document.getElementById('tabs').onclick = e => {
    const btn = e.target.closest('button[data-db]');
    if (!btn) return;
    db = btn.dataset.db;
    activeTable = '';
    sortCol = '';
    sortDir = 'asc';
    offset = 0;
    document.getElementById('sqlInput').dataset.auto = '1';
    document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('active', b === btn));
    loadTables();
  };
  document.getElementById('tableList').onclick = e => {
    const item = e.target.closest('.titem[data-t]');
    if (item) { sortCol = ''; sortDir = 'asc'; openTable(item.dataset.t, 0); }
  };
  document.getElementById('tableFilter').oninput = renderTables;
  document.getElementById('rowFilter').oninput = () => renderGrid(lastData.columns, lastData.rows, lastData.row_ids);
  document.getElementById('limitSel').onchange = e => { limit = Number(e.target.value) || 50; if (activeTable) openTable(activeTable, 0); };
  document.getElementById('exportCsv').onclick = () => {
    const targetRows = selectedIdx.size ? [...selectedIdx].sort((a, b) => a - b).map(i => lastData.rows[i]) : lastData.rows;
    if (!targetRows.length) return;
    const csvCell = v => v === null ? '' : `"${String(v).replace(/"/g, '""')}"`;
    const lines = [lastData.columns.map(csvCell).join(','), ...targetRows.map(r => r.map(csvCell).join(','))];
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${db}-${activeTable || 'query'}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  document.getElementById('refresh').onclick = loadTables;
  document.getElementById('prevBtn').onclick = () => openTable(activeTable, offset - limit);
  document.getElementById('nextBtn').onclick = () => openTable(activeTable, offset + limit);
  document.getElementById('toggleSql').onclick = () => document.getElementById('sqlBox').classList.toggle('open');
  document.getElementById('runSql').onclick = execSql;
  document.getElementById('sqlInput').oninput = e => { e.target.dataset.auto = '0'; };
  document.getElementById('sqlInput').onkeydown = e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); execSql(); }
  };
  document.getElementById('copyJson').onclick = () => {
    const targetRows = selectedIdx.size ? [...selectedIdx].sort((a, b) => a - b).map(i => lastData.rows[i]) : lastData.rows;
    const objs = targetRows.map(r => Object.fromEntries(lastData.columns.map((c, i) => [c, r[i]])));
    copyText(JSON.stringify(objs, null, 2), document.getElementById('copyJson'));
  };
  document.getElementById('copyCell').onclick = () => {
    copyText(document.getElementById('modalBody').textContent, document.getElementById('copyCell'));
  };

  document.getElementById('grid').onchange = e => {
    if (e.target.id === 'selectAll') {
      const checked = e.target.checked;
      selectedIdx.clear();
      document.querySelectorAll('#grid .row-chk').forEach(chk => {
        chk.checked = checked;
        const idx = Number(chk.dataset.idx);
        if (checked) selectedIdx.add(idx);
        chk.closest('tr')?.classList.toggle('selected', checked);
      });
      updateSelectionUi();
      return;
    }
    const chk = e.target.closest('.row-chk');
    if (chk) {
      const idx = Number(chk.dataset.idx);
      if (chk.checked) selectedIdx.add(idx);
      else selectedIdx.delete(idx);
      chk.closest('tr')?.classList.toggle('selected', chk.checked);
      updateSelectionUi();
    }
  };

  document.getElementById('grid').oncontextmenu = e => {
    const td = e.target.closest('td:not(.chk)');
    if (!td) return;
    e.preventDefault();
    copyText(td.dataset.val ?? '');
  };

  document.getElementById('grid').onclick = e => {
    if (e.target.closest('.chk')) return;
    const th = e.target.closest('th[data-col]');
    if (th && activeTable) {
      const col = th.dataset.col;
      if (sortCol === col) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
      else { sortCol = col; sortDir = 'asc'; }
      openTable(activeTable, 0);
      return;
    }
    const td = e.target.closest('td');
    if (!td) return;
    document.getElementById('modalTitle').textContent = td.dataset.col || 'value';
    let val = td.dataset.val || '';
    try { val = JSON.stringify(JSON.parse(val), null, 2); } catch {}
    document.getElementById('modalBody').textContent = val;
    document.getElementById('cellModal').classList.add('open');
  };
  document.getElementById('closeModal').onclick = () => document.getElementById('cellModal').classList.remove('open');
  document.getElementById('cellModal').onclick = e => { if (e.target.id === 'cellModal') e.target.classList.remove('open'); };
  document.onkeydown = e => { if (e.key === 'Escape') document.getElementById('cellModal').classList.remove('open'); };

  loadTables();
</script>
</body>
</html>
"""


def _allowed_dbs(headers) -> tuple[list[str], bool]:
    role = (headers.get("X-Auth-Role") or "").strip().lower()
    raw_perms = headers.get("X-Auth-Permissions") or ""
    if not role and not raw_perms:
        return DATABASES, True
    perms = {p.strip() for p in raw_perms.split(",") if p.strip()}
    if role == "admin":
        return DATABASES, True
    if "db" in perms:
        return DATABASES, ("db:write" in perms)
    allowed = [d for d in DATABASES if f"db:{d}" in perms]
    return allowed, ("db:write" in perms)


def render_html(dbs: list[str] | None = None) -> bytes:
    dbs = DATABASES if dbs is None else dbs
    tabs = "\n    ".join(
        f'<button data-db="{d}" class="{"active" if i == 0 else ""}"><span class="db-dot"></span>{d}</button>'
        for i, d in enumerate(dbs)
    )
    return (
        HTML_TEMPLATE.replace("__TITLE__", TITLE)
        .replace("__TABS__", tabs)
        .replace("__DBS__", json.dumps(dbs))
        .encode("utf-8")
    )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def send_json(self, code: int, obj: dict):
        payload = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        allowed_dbs, can_write = _allowed_dbs(self.headers)
        if not can_write:
            self.send_json(403, {"error": "write/sql permission (db:write) required"})
            return
        if not allowed_dbs:
            self.send_json(403, {"error": "no database access"})
            return
        dbname = qs.get("db", [allowed_dbs[0]])[0]
        if dbname not in allowed_dbs:
            self.send_json(403, {"error": f"not permitted for db {dbname}"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            if parsed.path.endswith("/api/sql"):
                self.send_json(200, run_sql(dbname, body.get("query", "")))
                return
            if parsed.path.endswith("/api/delete"):
                self.send_json(200, delete_table_rows(dbname, body.get("table", ""), body.get("row_ids", [])))
                return
        except Exception as e:
            self.send_json(400, {"error": str(e)})
            return
        self.send_response(404)
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        allowed_dbs, _ = _allowed_dbs(self.headers)
        try:
            if parsed.path.endswith("/api/tables"):
                if not allowed_dbs:
                    self.send_json(403, {"error": "no database access"})
                    return
                dbname = qs.get("db", [allowed_dbs[0]])[0]
                if dbname not in allowed_dbs:
                    self.send_json(403, {"error": f"not permitted for db {dbname}"})
                    return
                self.send_json(200, {"tables": list_tables(dbname)})
                return
            if parsed.path.endswith("/api/rows"):
                if not allowed_dbs:
                    self.send_json(403, {"error": "no database access"})
                    return
                dbname = qs.get("db", [allowed_dbs[0]])[0]
                if dbname not in allowed_dbs:
                    self.send_json(403, {"error": f"not permitted for db {dbname}"})
                    return
                table = qs.get("table", [""])[0]
                limit = max(1, min(200, int(qs.get("limit", ["50"])[0])))
                offset = max(0, int(qs.get("offset", ["0"])[0]))
                sort_col = qs.get("sort_col", [""])[0]
                sort_dir = qs.get("sort_dir", ["asc"])[0]
                self.send_json(200, get_table_rows(dbname, table, limit, offset, sort_col, sort_dir))
                return
        except Exception as e:
            self.send_json(400, {"error": str(e)})
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(render_html(allowed_dbs))


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
