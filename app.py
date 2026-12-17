import json
import mimetypes
import os
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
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
STATIC_DIR = Path(__file__).parent / "static"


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

    def send_static_file(self, rel_path: str, immutable: bool = False):
        target = (STATIC_DIR / rel_path).resolve()
        static_root = STATIC_DIR.resolve()
        if not str(target).startswith(str(static_root)) or not target.is_file():
            self.send_response(404)
            self.end_headers()
            return
        mime, _ = mimetypes.guess_type(target.name)
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Cache-Control",
            "public, max-age=31536000, immutable" if immutable else "no-cache",
        )
        self.end_headers()
        self.wfile.write(data)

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
        allowed_dbs, can_write = _allowed_dbs(self.headers)
        try:
            if parsed.path.endswith("/api/config"):
                self.send_json(
                    200,
                    {
                        "title": TITLE,
                        "databases": allowed_dbs,
                        "can_write": can_write,
                        "role": (self.headers.get("X-Auth-Role") or "").strip().lower(),
                    },
                )
                return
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

        if "/assets/" in parsed.path:
            asset_rel = "assets/" + parsed.path.split("/assets/", 1)[1]
            self.send_static_file(asset_rel, immutable=True)
            return

        if parsed.path != "/" and not parsed.path.endswith("/"):
            self.send_response(302)
            self.send_header("Location", parsed.path + "/")
            self.end_headers()
            return

        self.send_static_file("index.html", immutable=False)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
