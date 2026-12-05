import type {
  AuditListItem,
  AuthUser,
  CallDetail,
  OverviewMetrics,
  PolicyItem,
  PolicyVersionItem,
  ReviewStatus,
  SafeSettings,
  SystemHealth,
  ViolationItem,
} from "../types";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      message = errBody.detail || errBody.error || message;
    } catch {
      // ignore non-json error
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: async (username: string, password: string): Promise<AuthUser> => {
    const res = await request<{
      access_token: string;
      username: string;
      role: "admin" | "reviewer" | "viewer";
    }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    return { username: res.username, role: res.role, token: res.access_token };
  },

  getOverview: () => request<OverviewMetrics>("/api/v1/metrics/overview"),

  getHealth: () => request<SystemHealth>("/api/v1/metrics/health"),

  getSettings: () => request<SafeSettings>("/api/v1/settings"),

  listAudits: (params: Record<string, string>) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== "" && v !== undefined)
    ).toString();
    return request<{ total: number; items: AuditListItem[] }>(
      `/api/v1/audits${qs ? `?${qs}` : ""}`
    );
  },

  getExportUrl: (format: "csv" | "json", params: Record<string, string>) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== "" && v !== undefined)
    ).toString();
    return `${API_BASE}/api/v1/audits/export/${format}${qs ? `?${qs}` : ""}`;
  },

  getCallDetail: (callId: string) =>
    request<CallDetail>(`/api/v1/calls/${encodeURIComponent(callId)}`),

  ingestCall: (payload: {
    call_id?: string;
    agent_id: string;
    customer_id: string;
    transcript: { speaker: string; text: string; timestamp?: string }[];
  }) =>
    request<{ call_id: string; audit_id: string; status: string; duplicate: boolean }>(
      "/api/v1/calls",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  listViolations: (params: Record<string, string>) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== "" && v !== undefined)
    ).toString();
    return request<{ total: number; items: ViolationItem[] }>(
      `/api/v1/violations${qs ? `?${qs}` : ""}`
    );
  },

  reviewViolation: (
    violationId: string,
    review_status: ReviewStatus,
    review_notes: string,
    token: string
  ) =>
    request<ViolationItem>(
      `/api/v1/violations/${encodeURIComponent(violationId)}/review`,
      {
        method: "PATCH",
        body: JSON.stringify({ review_status, review_notes }),
      },
      token
    ),

  listPolicies: () =>
    request<{ active_policy_version: string; items: PolicyItem[] }>("/api/v1/policies"),

  listPolicyVersions: () =>
    request<{ items: PolicyVersionItem[] }>("/api/v1/policies/versions"),

  createPolicy: (
    payload: Omit<PolicyItem, "version" | "updated_at">,
    token: string
  ) =>
    request<{ policy: PolicyItem; new_policy_version: string }>(
      "/api/v1/policies",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token
    ),

  updatePolicy: (
    policyId: string,
    payload: Partial<PolicyItem>,
    token: string
  ) =>
    request<{ policy: PolicyItem; new_policy_version: string }>(
      `/api/v1/policies/${encodeURIComponent(policyId)}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
      token
    ),
};
