import axiosClient from "./axiosClient";

export const getConfig = () => axiosClient.get("/api/config");

export const getTables = (db) => axiosClient.get("/api/tables", { params: { db } });

export const getTableRows = ({ db, table, limit, offset, sortCol, sortDir }) =>
  axiosClient.get("/api/rows", {
    params: { db, table, limit, offset, sort_col: sortCol || "", sort_dir: sortDir || "asc" },
  });

export const runSqlQuery = ({ db, query }) =>
  axiosClient.post("/api/sql", { query }, { params: { db }, skipErrorToast: true });

export const deleteRows = ({ db, table, rowIds }) =>
  axiosClient.post("/api/delete", { table, row_ids: rowIds }, { params: { db } });
