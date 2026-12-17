import axios from "axios";
import { toast } from "react-toastify";

export const getApiBase = () => {
  const p = window.location.pathname.replace(/\/$/, "");
  return p || "";
};

const axiosClient = axios.create({
  timeout: 30000,
  withCredentials: true,
  headers: { "Content-Type": "application/json", Accept: "application/json" },
});

axiosClient.interceptors.request.use((config) => {
  if (!config.baseURL) config.baseURL = getApiBase();
  return config;
});

axiosClient.interceptors.response.use(
  (response) => {
    if (response.data && typeof response.data === "object" && response.data.error) {
      const msg = response.data.error;
      if (!response.config?.skipErrorToast) {
        toast.error(msg, { toastId: `err-${msg}` });
      }
      return Promise.reject({ status: 400, message: msg, data: response.data });
    }
    return response.data;
  },
  (error) => {
    const config = error.config ?? {};
    const status = error.response?.status;
    const message = error.response?.data?.error || error.response?.data?.detail || error.message || "Request failed";
    if (!config.skipErrorToast) {
      toast.error(message, { toastId: `${status}-${message}` });
    }
    return Promise.reject({ status, message, data: error.response?.data });
  },
);

export default axiosClient;
