"use no memo"; // TanStack Table mutates the `table` object in place.
import { useMemo, useState } from "react";
import { flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  ChevronsUpDown,
  Copy,
  Download,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { toast } from "react-toastify";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DataTableBulkActions } from "@/components/data-table/bulk-actions";
import { DataTableViewOptions } from "@/components/data-table/view-options";
import { EmptyState, ErrorState } from "@/components/States";
import { StatusBadge } from "@/components/StatusBadge";
import { buildCsv, copyToClipboard } from "@/utils/clipboard";
import { saveBlob } from "@/utils/download";
import { cn } from "@/utils/cn";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ISO_RE = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/;

function renderCellValue(val) {
  if (val === null || val === undefined) {
    return <span className="italic text-muted-foreground">null</span>;
  }
  if (val === true) {
    return <StatusBadge label="true" tone="success" className="px-1.5 py-0 text-[11px]" />;
  }
  if (val === false) {
    return <StatusBadge label="false" tone="danger" className="px-1.5 py-0 text-[11px]" />;
  }
  if (typeof val === "number") {
    return <span className="font-mono text-warning tabular-nums">{String(val)}</span>;
  }
  const str = String(val);
  if (UUID_RE.test(str) || ISO_RE.test(str)) {
    return <span className="font-mono text-xs text-muted-foreground">{str}</span>;
  }
  if ((str.startsWith("{") && str.endsWith("}")) || (str.startsWith("[") && str.endsWith("]"))) {
    return (
      <span className="inline-flex items-center gap-1.5 font-mono text-xs">
        <Badge variant="outline" className="px-1 py-0 text-[10px]">JSON</Badge>
        <span className="truncate">{str}</span>
      </span>
    );
  }
  return <span className="font-mono text-xs">{str}</span>;
}

export function DbDataGrid({
  db,
  tableLabel,
  isSqlMode,
  columns: colNames,
  rows,
  rowIds,
  total,
  limit,
  offset,
  sortCol,
  sortDir,
  canWrite,
  isLoading,
  isError,
  error,
  onRetry,
  onSortChange,
  onLimitChange,
  onPageChange,
  onInspectCell,
  onRequestDelete,
}) {
  const [rowFilter, setRowFilter] = useState("");
  const [rowSelection, setRowSelection] = useState({});
  const [columnVisibility, setColumnVisibility] = useState({});

  const selectable = !isSqlMode && rowIds.length === rows.length && rows.length > 0;

  const records = useMemo(() => {
    const needle = rowFilter.trim().toLowerCase();
    const mapped = rows.map((values, index) => ({
      __rowId: selectable ? rowIds[index] : `r-${index}`,
      __raw: values,
      ...Object.fromEntries(colNames.map((c, i) => [c, values[i]])),
    }));
    if (!needle) return mapped;
    return mapped.filter((rec) =>
      rec.__raw.some((v) => v !== null && v !== undefined && String(v).toLowerCase().includes(needle)),
    );
  }, [rows, rowIds, colNames, rowFilter, selectable]);

  const tableColumns = useMemo(() => {
    const cols = [];
    if (selectable) {
      cols.push({
        id: "__select",
        enableHiding: false,
        enableSorting: false,
        header: ({ table }) => (
          <Checkbox
            checked={table.getIsAllRowsSelected() || (table.getIsSomeRowsSelected() && "indeterminate")}
            onCheckedChange={(v) => table.toggleAllRowsSelected(Boolean(v))}
            aria-label="Select all rows"
          />
        ),
        cell: ({ row }) => (
          <div onClick={(e) => e.stopPropagation()}>
            <Checkbox
              checked={row.getIsSelected()}
              onCheckedChange={(v) => row.toggleSelected(Boolean(v))}
              aria-label="Select row"
            />
          </div>
        ),
      });
    }
    for (const colName of colNames) {
      const sorted = sortCol === colName ? sortDir : null;
      cols.push({
        id: colName,
        accessorFn: (row) => row[colName],
        header: () =>
          !isSqlMode ? (
            <button
              type="button"
              onClick={() => onSortChange(colName)}
              className="inline-flex items-center gap-1.5 font-mono text-xs font-semibold hover:text-foreground"
            >
              <span>{colName}</span>
              {sorted === "asc" ? (
                <ArrowUp className="size-3.5" />
              ) : sorted === "desc" ? (
                <ArrowDown className="size-3.5" />
              ) : (
                <ChevronsUpDown className="size-3.5 opacity-40" />
              )}
            </button>
          ) : (
            <span className="font-mono text-xs font-semibold">{colName}</span>
          ),
        cell: ({ getValue }) => renderCellValue(getValue()),
      });
    }
    return cols;
  }, [colNames, selectable, isSqlMode, sortCol, sortDir, onSortChange]);

  const table = useReactTable({
    data: records,
    columns: tableColumns,
    getRowId: (row) => row.__rowId,
    state: { rowSelection, columnVisibility },
    enableRowSelection: selectable,
    onRowSelectionChange: setRowSelection,
    onColumnVisibilityChange: setColumnVisibility,
    getCoreRowModel: getCoreRowModel(),
  });

  const selectedRecords = table.getSelectedRowModel().rows.map((r) => r.original);

  const exportRows = (target) => {
    const rawList = target.map((r) => r.__raw);
    const csv = buildCsv(colNames, rawList);
    saveBlob(new Blob([csv], { type: "text/csv;charset=utf-8" }), `${db}-${tableLabel || "query"}.csv`);
    toast.success(`Exported ${rawList.length} row(s) to CSV`);
  };

  const copyJson = async (target) => {
    const objs = target.map((r) => Object.fromEntries(colNames.map((c, i) => [c, r.__raw[i]])));
    const ok = await copyToClipboard(JSON.stringify(objs, null, 2));
    if (ok) toast.success(`Copied ${objs.length} row(s) as JSON`);
  };

  if (isError) return <ErrorState title="Could not load rows" message={error?.message} onRetry={onRetry} />;

  const pageEnd = Math.min(offset + limit, total);
  const canPrev = !isSqlMode && offset > 0;
  const canNext = !isSqlMode && offset + limit < total;

  return (
    <div className="flex flex-1 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-56">
          <InputGroup>
            <InputGroupAddon align="inline-start">
              <Search className="size-3.5 text-muted-foreground" />
            </InputGroupAddon>
            <InputGroupInput
              value={rowFilter}
              onChange={(e) => setRowFilter(e.target.value)}
              placeholder="Filter loaded rows..."
              className="h-8 text-xs"
              aria-label="Filter loaded rows"
            />
            {rowFilter && (
              <InputGroupAddon align="inline-end">
                <InputGroupButton size="icon-xs" onClick={() => setRowFilter("")} aria-label="Clear row filter">
                  <X className="size-3" />
                </InputGroupButton>
              </InputGroupAddon>
            )}
          </InputGroup>
        </div>

        <span className="hidden text-xs text-muted-foreground xl:inline">
          Click cell to inspect · Right-click to copy
        </span>

        <div className="ml-auto flex flex-wrap items-center gap-2">
          {!isSqlMode && (
            <Select value={String(limit)} onValueChange={(v) => onLimitChange(Number(v))}>
              <SelectTrigger className="h-8 w-28 text-xs" aria-label="Rows per page">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {[50, 100, 200].map((n) => (
                  <SelectItem key={n} value={String(n)}>
                    {n} rows
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          <Button
            variant="outline"
            size="sm"
            className="h-8"
            disabled={records.length === 0}
            onClick={() => copyJson(selectedRecords.length ? selectedRecords : records)}
          >
            <Copy className="size-3.5" />
            {selectedRecords.length ? `Copy JSON (${selectedRecords.length})` : "Copy JSON"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="h-8"
            disabled={records.length === 0}
            onClick={() => exportRows(selectedRecords.length ? selectedRecords : records)}
          >
            <Download className="size-3.5" />
            CSV
          </Button>
          <DataTableViewOptions table={table} />
        </div>
      </div>

      <div className="overflow-auto rounded-md border bg-card">
        <Table>
          <TableHeader>
            {table.getHeaderGroups().map((group) => (
              <TableRow key={group.id}>
                {group.headers.map((header) => (
                  <TableHead
                    key={header.id}
                    className={cn(
                      "sticky top-0 z-10 bg-card",
                      header.id === "__select" && "w-10",
                    )}
                  >
                    {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
                  </TableHead>
                ))}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {isLoading ? (
              Array.from({ length: 8 }, (_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: Math.max(colNames.length, 4) }, (_, j) => (
                    <TableCell key={j}>
                      <Skeleton className="h-4 w-full max-w-32" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : table.getRowModel().rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={Math.max(tableColumns.length, 1)} className="p-6">
                  <EmptyState
                    className="border-0"
                    title={rowFilter ? "No rows match this filter" : "No rows returned"}
                    description={
                      rowFilter
                        ? `No loaded row contained "${rowFilter}".`
                        : "Select a table from the sidebar or run a query."
                    }
                    action={
                      rowFilter ? (
                        <Button variant="outline" size="sm" onClick={() => setRowFilter("")}>
                          Clear filter
                        </Button>
                      ) : null
                    }
                  />
                </TableCell>
              </TableRow>
            ) : (
              table.getRowModel().rows.map((row) => (
                <TableRow key={row.id} data-state={row.getIsSelected() && "selected"}>
                  {row.getVisibleCells().map((cell) => {
                    const isSelect = cell.column.id === "__select";
                    return (
                      <TableCell
                        key={cell.id}
                        className={cn(
                          !isSelect && "max-w-[300px] cursor-pointer truncate",
                          isSelect && "w-10",
                        )}
                        onClick={() => {
                          if (!isSelect) {
                            onInspectCell({ column: cell.column.id, value: cell.getValue() });
                          }
                        }}
                        onContextMenu={async (e) => {
                          if (isSelect) return;
                          e.preventDefault();
                          const raw = cell.getValue();
                          const ok = await copyToClipboard(raw === null || raw === undefined ? "null" : String(raw));
                          if (ok) toast.success(`Copied ${cell.column.id}`);
                        }}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </TableCell>
                    );
                  })}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {!isSqlMode && (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span className="tabular-nums">
            {total > 0 ? `Showing ${offset + 1}–${pageEnd} of ${total.toLocaleString()} rows` : "0 rows"}
          </span>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" className="h-8" disabled={!canPrev} onClick={() => onPageChange(Math.max(0, offset - limit))}>
              <ChevronLeft className="size-4" />
              Previous
            </Button>
            <Button variant="outline" size="sm" className="h-8" disabled={!canNext} onClick={() => onPageChange(offset + limit)}>
              Next
              <ChevronRight className="size-4" />
            </Button>
          </div>
        </div>
      )}

      {selectable && (
        <DataTableBulkActions table={table} entityName="row">
          <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => copyJson(selectedRecords)}>
            <Copy className="size-3.5" />
            Copy JSON
          </Button>
          <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => exportRows(selectedRecords)}>
            <Download className="size-3.5" />
            CSV
          </Button>
          {canWrite && (
            <Button
              variant="destructive"
              size="sm"
              className="h-7 text-xs"
              onClick={() =>
                onRequestDelete(
                  selectedRecords.map((r) => r.__rowId),
                  () => table.resetRowSelection(),
                )
              }
            >
              <Trash2 className="size-3.5" />
              Delete
            </Button>
          )}
        </DataTableBulkActions>
      )}
    </div>
  );
}

export default DbDataGrid;
