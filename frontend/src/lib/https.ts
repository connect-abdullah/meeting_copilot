import axios, { type AxiosRequestConfig } from "axios";

export const API_PREFIX = "/api";

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

const client = axios.create({
  baseURL: "",
  withCredentials: true,
});

client.interceptors.request.use((config) => {
  const method = (config.method || "get").toLowerCase();
  if (["post", "put", "patch", "delete"].includes(method)) {
    const csrf = readCookie("csrf_token");
    if (csrf) {
      config.headers = config.headers || {};
      config.headers["X-CSRF-Token"] = csrf;
    }
  }
  return config;
});

export type ApiResponse<T> = {
  success: boolean;
  message: string;
  data: T;
  errors?: unknown;
};

async function request<T>(path: string, config?: AxiosRequestConfig): Promise<ApiResponse<T>> {
  const url = path.startsWith("/api") ? path : `${API_PREFIX}${path}`;
  const res = await client.request<ApiResponse<T>>({ url, ...config });
  return res.data;
}

export const http = {
  get: <T>(path: string) => request<T>(path, { method: "GET" }),
  post: <T>(path: string, data?: unknown) => request<T>(path, { method: "POST", data }),
};

export type MeUser = {
  id: string;
  email: string;
  name?: string | null;
  google_connected: boolean;
  subscription_status?: string | null;
};

export type MeetingListItem = {
  id: string;
  title?: string | null;
  start_time?: string | null;
  end_time?: string | null;
  status: string;
  provider: string;
  processing_error?: string | null;
};

export type MeetingDetail = MeetingListItem & {
  conference_record_name?: string | null;
  participants: { id: string; display_name?: string | null }[];
};

export type TranscriptPayload = {
  meeting_id: string;
  provider: string;
  state: string;
  segments: { speaker?: string | null; text: string; start?: number | null; end?: number | null; index: number }[];
};

export type InsightsPayload = {
  meeting_id: string;
  status: string;
  summary?: string | null;
  key_points: string[];
  decisions: string[];
  action_items: { task: string; owner?: string | null; deadline?: string | null }[];
  open_questions: string[];
  processing_error?: string | null;
};

export function connectGoogleUrl() {
  // Same-origin path so oauth_state + session cookies are set on the app origin via BFF proxy.
  return "/api/auth/google";
}
