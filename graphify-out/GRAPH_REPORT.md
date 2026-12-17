# Graph Report - db_viewer  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 26 nodes · 56 edges · 3 communities (2 shown, 1 thin omitted)
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2

## God Nodes (most connected - your core abstractions)
1. `get_table_rows()` - 8 edges
2. `delete_table_rows()` - 7 edges
3. `Handler` - 6 edges
4. `get_conn()` - 6 edges
5. `get_sqlite_conn()` - 6 edges
6. `run_sql()` - 6 edges
7. `list_tables()` - 5 edges
8. `_sq_ident()` - 4 edges
9. `serialize()` - 4 edges
10. `_ensure_public_table()` - 3 edges

## Surprising Connections (you probably didn't know these)
- `run_sql()` --calls--> `get_conn()`  [EXTRACTED]
  app.py → app.py  _Bridges community 0 → community 1_

## Import Cycles
- None detected.

## Communities (3 total, 1 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.33
Nodes (8): delete_table_rows(), _ensure_public_table(), _ensure_sqlite_table(), get_conn(), get_sqlite_conn(), get_table_rows(), list_tables(), _sq_ident()

### Community 1 - "Community 1"
Cohesion: 0.33
Nodes (3): render_html(), run_sql(), serialize()

## Knowledge Gaps
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Handler` connect `Community 2` to `Community 1`?**
  _High betweenness centrality (0.199) - this node is a cross-community bridge._
- **Why does `get_table_rows()` connect `Community 0` to `Community 1`, `Community 2`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._
- **Why does `delete_table_rows()` connect `Community 0` to `Community 1`, `Community 2`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._