import { useEffect, useState } from "react";
import { RefreshCw, Terminal } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { SidebarInset, SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";
import { Spinner } from "@/components/ui/spinner";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EmptyState, ErrorState, LoadingState } from "@/components/States";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useDbConfig, useDeleteRows, useRunSql, useTableRows, useTables } from "@/app/query/useDbViewer";
import { TableSidebar } from "./TableSidebar";
import { SqlConsole } from "./SqlConsole";
import { DbDataGrid } from "./DbDataGrid";
import { CellInspectorSheet } from "./CellInspectorSheet";

export function DbViewerPage() {
  const { data: config, isLoading: configLoading, isError: configError, error: configErr, refetch: refetchConfig } = useDbConfig();

  const databases = config?.databases || [];
  const canWrite = Boolean(config?.can_write);
  const title = config?.title || "Database Viewer";

  const [selectedDb, setSelectedDb] = useState("");
  const activeDb = selectedDb && databases.includes(selectedDb) ? selectedDb : databases[0] || "";

  const [selectedTable, setSelectedTable] = useState("");
  const [limit, setLimit] = useState(50);
  const [offset, setOffset] = useState(0);
  const [sortCol, setSortCol] = useState("");
  const [sortDir, setSortDir] = useState("asc");

  const [sqlOpen, setSqlOpen] = useState(false);
  const [sqlQuery, setSqlQuery] = useState("");
  const [sqlEdited, setSqlEdited] = useState(false);
  const [sqlResult, setSqlResult] = useState(null);
  const [sqlError, setSqlError] = useState("");

  const [inspectedCell, setInspectedCell] = useState(null);
  const [deleteDialog, setDeleteDialog] = useState(null);

  useEffect(() => {
    document.title = title;
  }, [title]);

  const tablesQuery = useTables(activeDb);
  const tables = tablesQuery.data?.tables || [];
  const activeTable =
    selectedTable && tables.some((t) => t.name === selectedTable) ? selectedTable : tables[0]?.name || "";

  const rowsQuery = useTableRows(
    { db: activeDb, table: activeTable, limit, offset, sortCol, sortDir },
    Boolean(activeDb && activeTable && !sqlResult),
  );

  const runSql = useRunSql();
  const deleteRows = useDeleteRows();

  const effectiveSql = sqlEdited ? sqlQuery : activeTable ? `SELECT * FROM ${activeTable} LIMIT 50;` : sqlQuery;

  const handleSelectDb = (nextDb) => {
    setSelectedDb(nextDb);
    setSelectedTable("");
    setSortCol("");
    setSortDir("asc");
    setOffset(0);
    setSqlResult(null);
    setSqlError("");
    setSqlEdited(false);
  };

  const handleSelectTable = (tableName) => {
    setSelectedTable(tableName);
    setSortCol("");
    setSortDir("asc");
    setOffset(0);
    setSqlResult(null);
    setSqlError("");
    setSqlEdited(false);
  };

  const handleSortChange = (col) => {
    if (sortCol === col) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortCol(col);
      setSortDir("asc");
    }
    setOffset(0);
  };

  const handleRunSql = async () => {
    const q = effectiveSql.trim();
    if (!q || !activeDb) return;
    setSqlError("");
    try {
      const res = await runSql.mutateAsync({ db: activeDb, query: q });
      setSqlResult(res);
    } catch (err) {
      setSqlError(err?.message || "SQL execution failed.");
    }
  };

  const handleRefresh = () => {
    tablesQuery.refetch();
    if (!sqlResult && activeTable) rowsQuery.refetch();
  };

  if (configLoading) {
    return (
      <div className="flex min-h-svh items-center justify-center bg-background">
        <LoadingState label="Connecting to database workspace..." />
      </div>
    );
  }

  if (configError) {
    return (
      <div className="mx-auto flex min-h-svh max-w-lg items-center p-6">
        <ErrorState title="Unable to load database configuration" message={configErr?.message} onRetry={refetchConfig} />
      </div>
    );
  }

  if (databases.length === 0) {
    return (
      <div className="mx-auto flex min-h-svh max-w-lg items-center p-6">
        <EmptyState
          title="No database access"
          description="Your account does not have permission to view any databases."
          action={
            <Button asChild variant="outline" size="sm">
              <a href="/portal">Back to portal</a>
            </Button>
          }
        />
      </div>
    );
  }

  const gridColumns = sqlResult ? sqlResult.columns || [] : rowsQuery.data?.columns || [];
  const gridRows = sqlResult ? sqlResult.rows || [] : rowsQuery.data?.rows || [];
  const gridRowIds = sqlResult ? [] : rowsQuery.data?.row_ids || [];
  const gridTotal = sqlResult ? gridRows.length : rowsQuery.data?.total || 0;
  const sqlMeta = sqlResult ? `${sqlResult.rowcount ?? 0} rows · ${sqlResult.ms ?? 0} ms` : "";

  return (
    <SidebarProvider defaultOpen={!document.cookie.includes("sidebar_state=false")}>
      <TableSidebar
        title={title}
        databases={databases}
        activeDb={activeDb}
        onSelectDb={handleSelectDb}
        tables={tables}
        activeTable={sqlResult ? "" : activeTable}
        onSelectTable={handleSelectTable}
        isLoading={tablesQuery.isLoading}
        isError={tablesQuery.isError}
        error={tablesQuery.error}
        onRetry={tablesQuery.refetch}
      />
      <SidebarInset>
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 border-b bg-background/80 px-4 backdrop-blur">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-1 h-4" />
          <Breadcrumb>
            <BreadcrumbList>
              <BreadcrumbItem className="font-mono text-xs">{activeDb}</BreadcrumbItem>
              {(activeTable || sqlResult) && (
                <>
                  <BreadcrumbSeparator />
                  <BreadcrumbItem>
                    <BreadcrumbPage className="font-mono text-xs">
                      {sqlResult ? "SQL Result" : activeTable}
                    </BreadcrumbPage>
                  </BreadcrumbItem>
                </>
              )}
            </BreadcrumbList>
          </Breadcrumb>

          {!canWrite && (
            <Badge variant="secondary" className="ml-2 text-[11px]">
              Read-only
            </Badge>
          )}

          <div className="ml-auto flex items-center gap-1.5">
            {canWrite && (
              <Button
                variant={sqlOpen ? "secondary" : "outline"}
                size="sm"
                className="h-8"
                onClick={() => setSqlOpen((o) => !o)}
              >
                <Terminal className="size-3.5" />
                SQL
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              className="h-8"
              onClick={handleRefresh}
              disabled={tablesQuery.isFetching || rowsQuery.isFetching}
            >
              {tablesQuery.isFetching || rowsQuery.isFetching ? <Spinner /> : <RefreshCw className="size-3.5" />}
              Refresh
            </Button>
            <Separator orientation="vertical" className="mx-1 hidden h-4 md:block" />
            <div className="hidden items-center gap-1 md:flex">
              <Button variant="ghost" size="sm" className="h-8" asChild>
                <a href="/portal">Portal</a>
              </Button>
              <Button variant="ghost" size="sm" className="h-8" asChild>
                <a href="/admin/logs/">Logs</a>
              </Button>
              <Button variant="ghost" size="sm" className="h-8" asChild>
                <a href="/admin">Admin</a>
              </Button>
            </div>
            <ThemeToggle />
          </div>
        </header>

        <main className="@container/content flex flex-1 flex-col gap-4 p-4 lg:p-6">
          {canWrite && (
            <SqlConsole
              open={sqlOpen}
              db={activeDb}
              value={effectiveSql}
              onChange={(v) => {
                setSqlQuery(v);
                setSqlEdited(true);
              }}
              onRun={handleRunSql}
              onClear={() => {
                setSqlQuery("");
                setSqlEdited(true);
                setSqlResult(null);
                setSqlError("");
              }}
              isRunning={runSql.isPending}
              sqlMeta={sqlMeta}
              sqlError={sqlError}
            />
          )}

          <DbDataGrid
            key={`${activeDb}:${sqlResult ? "sql" : activeTable}:${offset}:${limit}:${sortCol}:${sortDir}`}
            db={activeDb}
            tableLabel={sqlResult ? "sql" : activeTable}
            isSqlMode={Boolean(sqlResult)}
            columns={gridColumns}
            rows={gridRows}
            rowIds={gridRowIds}
            total={gridTotal}
            limit={limit}
            offset={offset}
            sortCol={sortCol}
            sortDir={sortDir}
            canWrite={canWrite}
            isLoading={!sqlResult && rowsQuery.isLoading}
            isError={!sqlResult && rowsQuery.isError}
            error={rowsQuery.error}
            onRetry={rowsQuery.refetch}
            onSortChange={handleSortChange}
            onLimitChange={(nextLimit) => {
              setLimit(nextLimit);
              setOffset(0);
            }}
            onPageChange={setOffset}
            onInspectCell={setInspectedCell}
            onRequestDelete={(ids, clearSelection) => setDeleteDialog({ ids, clearSelection })}
          />
        </main>
      </SidebarInset>

      {inspectedCell && (
        <CellInspectorSheet cell={inspectedCell} onClose={() => setInspectedCell(null)} />
      )}

      <ConfirmDialog
        open={Boolean(deleteDialog)}
        onOpenChange={(open) => !open && setDeleteDialog(null)}
        title={`Delete ${deleteDialog?.ids?.length ?? 0} row(s) from ${activeDb}.${activeTable}?`}
        description="This permanently deletes the selected rows from the database. This action cannot be undone."
        confirmLabel="Delete rows"
        destructive
        loading={deleteRows.isPending}
        onConfirm={async () => {
          await deleteRows.mutateAsync({
            db: activeDb,
            table: activeTable,
            rowIds: deleteDialog?.ids || [],
          });
          deleteDialog?.clearSelection?.();
        }}
      />
    </SidebarProvider>
  );
}

export default DbViewerPage;
