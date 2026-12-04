import { apiRequest } from "./client"

export interface BYOKCredentialHint {
  provider_id: "gemini" | "groq" | "openrouter" | string
  key_hint: string
  is_active: boolean
  updated_at: string
}

export const aiCredentialsApi = {
  list: (): Promise<BYOKCredentialHint[]> => apiRequest("/ai/credentials"),
  upsert: (providerId: string, apiKey: string): Promise<BYOKCredentialHint> =>
    apiRequest(`/ai/credentials/${providerId}`, {
      method: "PUT",
      data: { api_key: apiKey },
    }),
  remove: (providerId: string): Promise<void> =>
    apiRequest(`/ai/credentials/${providerId}`, {
      method: "DELETE",
    }),
}

export interface AdminOverviewResponse {
  total_students: number
  suspended_students: number
  total_storage_bytes: number
  max_global_storage_bytes: number
  ai_ops_last_24h: number
  ai_tokens_last_24h: number
  recent_failed_ops: {
    operation_id: string
    task_category: string
    status: string
    error_message: string
    created_at: string
  }[]
  runtime_config: {
    registration_enabled: boolean
    shared_ai_enabled: boolean
    uploads_enabled: boolean
    emergency_disable_reason: string | null
    updated_at: string
  }
  users: {
    id: number
    email: string
    full_name: string
    is_admin: boolean
    is_suspended: boolean
    age_verified_18_plus: boolean
    created_at: string
  }[]
}

export interface AdminInviteItem {
  id: number
  code: string
  max_uses: number
  uses_count: number
  expires_at: string | null
  is_revoked: boolean
  note: string | null
  created_at: string
}

export const adminApi = {
  getOverview: (): Promise<AdminOverviewResponse> => apiRequest("/admin/overview"),
  listInvites: (): Promise<AdminInviteItem[]> => apiRequest("/admin/invites"),
  createInvite: (payload: {
    code?: string
    max_uses?: number
    expires_in_days?: number
    note?: string
  }): Promise<AdminInviteItem> =>
    apiRequest("/admin/invites", { method: "POST", data: payload }),
  revokeInvite: (inviteId: number): Promise<void> =>
    apiRequest(`/admin/invites/${inviteId}`, { method: "DELETE" }),
  updateRuntimeConfig: (payload: {
    registration_enabled?: boolean
    shared_ai_enabled?: boolean
    uploads_enabled?: boolean
    emergency_disable_reason?: string | null
  }) => apiRequest("/admin/runtime-config", { method: "PATCH", data: payload }),
  suspendUser: (studentId: number, reason: string) =>
    apiRequest(`/admin/users/${studentId}/suspend`, { method: "POST", data: { reason } }),
  unsuspendUser: (studentId: number) =>
    apiRequest(`/admin/users/${studentId}/unsuspend`, { method: "POST" }),
}
