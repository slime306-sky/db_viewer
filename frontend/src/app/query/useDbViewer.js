import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "react-toastify";
import { deleteRows, getConfig, getTableRows, getTables, runSqlQuery } from "../apis";

export const dbKeys = {
  config: ["db", "config"],
  tables: (db) => ["db", "tables", db],
  rows: (params) => ["db", "rows", params],
};

export const useDbConfig = () =>
  useQuery({
    queryKey: dbKeys.config,
    queryFn: getConfig,
    staleTime: 60_000,
  });

export const useTables = (db) =>
  useQuery({
    queryKey: dbKeys.tables(db),
    queryFn: () => getTables(db),
    enabled: Boolean(db),
  });

export const useTableRows = (params, enabled = true) =>
  useQuery({
    queryKey: dbKeys.rows(params),
    queryFn: () => getTableRows(params),
    enabled: Boolean(enabled && params?.db && params?.table),
    placeholderData: keepPreviousData,
  });

export const useRunSql = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: runSqlQuery,
    onSuccess: (data, vars) => {
      if (!data?.columns?.length) {
        toast.success(`Query OK (${data?.rowcount ?? 0} rows affected)`);
        qc.invalidateQueries({ queryKey: dbKeys.tables(vars.db) });
      }
    },
  });
};

export const useDeleteRows = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteRows,
    onSuccess: (data, vars) => {
      toast.success(`Deleted ${data?.deleted ?? 0} row(s)`);
      qc.invalidateQueries({ queryKey: dbKeys.tables(vars.db) });
      qc.invalidateQueries({ queryKey: ["db", "rows"] });
    },
  });
};
