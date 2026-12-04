import React, { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { adminApi } from "@/api/hosted"
import { useAuthStore } from "@/stores/authStore"
import { Plus, ShieldCheck, Ban, CheckCircle2, Trash2 } from "lucide-react"

export const AdminDashboardPage: React.FC = () => {
  const queryClient = useQueryClient()
  const student = useAuthStore((s) => s.student)
  const [inviteNote, setInviteNote] = useState("")
  const [inviteMaxUses, setInviteMaxUses] = useState(5)

  const { data: overview, isLoading, error } = useQuery({
    queryKey: ["admin-overview"],
    queryFn: () => adminApi.getOverview(),
    enabled: Boolean(student?.is_admin),
  })

  const { data: invites = [] } = useQuery({
    queryKey: ["admin-invites"],
    queryFn: () => adminApi.listInvites(),
    enabled: Boolean(student?.is_admin),
  })

  const refreshAll = () => {
    queryClient.invalidateQueries({ queryKey: ["admin-overview"] })
    queryClient.invalidateQueries({ queryKey: ["admin-invites"] })
  }

  const toggleMutation = useMutation({
    mutationFn: (payload: {
      registration_enabled?: boolean
      shared_ai_enabled?: boolean
      uploads_enabled?: boolean
    }) => adminApi.updateRuntimeConfig(payload),
    onSuccess: refreshAll,
  })

  const createInviteMutation = useMutation({
    mutationFn: () => adminApi.createInvite({ max_uses: inviteMaxUses, note: inviteNote || undefined }),
    onSuccess: () => {
      setInviteNote("")
      refreshAll()
    },
  })

  const revokeInviteMutation = useMutation({
    mutationFn: (id: number) => adminApi.revokeInvite(id),
    onSuccess: refreshAll,
  })

  const suspendMutation = useMutation({
    mutationFn: ({ id, suspend }: { id: number; suspend: boolean }) =>
      suspend ? adminApi.suspendUser(id, "Suspended by administrator.") : adminApi.unsuspendUser(id),
    onSuccess: refreshAll,
  })

  if (!student?.is_admin) {
    return (
      <div className="ep-panel p-6 text-sm text-rose-600">
        Administrator privileges required.
      </div>
    )
  }

  if (isLoading) return <div className="py-10 text-xs">Loading administration overview...</div>
  if (error || !overview) return <div className="ep-panel p-6 text-xs text-rose-600">Failed to load admin overview.</div>

  const rt = overview.runtime_config
  const usedMb = (overview.total_storage_bytes / (1024 * 1024)).toFixed(2)
  const maxMb = (overview.max_global_storage_bytes / (1024 * 1024)).toFixed(0)

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex items-center gap-2">
        <ShieldCheck className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
        <h1 className="text-2xl font-bold">Hosted Beta Administration</h1>
      </div>

      {/* Aggregate Stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="ep-panel p-4">
          <div className="text-[11px] uppercase" style={{ color: "var(--text-muted)" }}>Students</div>
          <div className="text-xl font-bold mt-1">{overview.total_students}</div>
          <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
            {overview.suspended_students} suspended
          </div>
        </div>
        <div className="ep-panel p-4">
          <div className="text-[11px] uppercase" style={{ color: "var(--text-muted)" }}>Storage</div>
          <div className="text-xl font-bold mt-1">{usedMb} MB</div>
          <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>of {maxMb} MB cap</div>
        </div>
        <div className="ep-panel p-4">
          <div className="text-[11px] uppercase" style={{ color: "var(--text-muted)" }}>AI Ops (24h)</div>
          <div className="text-xl font-bold mt-1">{overview.ai_ops_last_24h}</div>
        </div>
        <div className="ep-panel p-4">
          <div className="text-[11px] uppercase" style={{ color: "var(--text-muted)" }}>AI Tokens (24h)</div>
          <div className="text-xl font-bold mt-1">{overview.ai_tokens_last_24h.toLocaleString()}</div>
        </div>
      </div>

      {/* Runtime Controls */}
      <section className="ep-panel p-5 space-y-3">
        <h2 className="text-sm font-semibold">Global Runtime Controls</h2>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => toggleMutation.mutate({ registration_enabled: !rt.registration_enabled })}
            className="ep-btn-secondary text-xs h-8 px-3"
          >
            Registration: <strong>{rt.registration_enabled ? "Enabled" : "Disabled"}</strong>
          </button>
          <button
            type="button"
            onClick={() => toggleMutation.mutate({ shared_ai_enabled: !rt.shared_ai_enabled })}
            className="ep-btn-secondary text-xs h-8 px-3"
          >
            Shared AI: <strong>{rt.shared_ai_enabled ? "Enabled" : "Disabled"}</strong>
          </button>
          <button
            type="button"
            onClick={() => toggleMutation.mutate({ uploads_enabled: !rt.uploads_enabled })}
            className="ep-btn-secondary text-xs h-8 px-3"
          >
            Uploads: <strong>{rt.uploads_enabled ? "Enabled" : "Disabled"}</strong>
          </button>
        </div>
      </section>

      {/* Invites */}
      <section className="ep-panel p-5 space-y-3">
        <h2 className="text-sm font-semibold">Invite Codes</h2>
        <div className="flex flex-wrap gap-2">
          <input
            type="text"
            value={inviteNote}
            onChange={(e) => setInviteNote(e.target.value)}
            placeholder="Note (e.g. CS Batch 2026)"
            className="ep-input text-xs flex-1 min-w-[180px]"
          />
          <input
            type="number"
            min={1}
            max={500}
            value={inviteMaxUses}
            onChange={(e) => setInviteMaxUses(Number(e.target.value) || 1)}
            className="ep-input text-xs w-24"
          />
          <button
            type="button"
            onClick={() => createInviteMutation.mutate()}
            className="ep-btn-primary text-xs h-9 px-3 inline-flex items-center gap-1"
          >
            <Plus className="h-3.5 w-3.5" />
            Create Invite
          </button>
        </div>
        <div className="space-y-1.5">
          {invites.map((inv) => (
            <div
              key={inv.id}
              className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg border text-xs"
              style={{ borderColor: "var(--border-hairline)" }}
            >
              <div>
                <code className="font-bold">{inv.code}</code> · Uses: {inv.uses_count}/{inv.max_uses}
                {inv.note ? ` · ${inv.note}` : ""}
                {inv.is_revoked && <span className="ml-2 text-rose-600">(Revoked)</span>}
              </div>
              {!inv.is_revoked && (
                <button
                  type="button"
                  onClick={() => revokeInviteMutation.mutate(inv.id)}
                  className="text-rose-600 hover:underline inline-flex items-center gap-1"
                >
                  <Trash2 className="h-3 w-3" />
                  Revoke
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Users */}
      <section className="ep-panel p-5 space-y-3">
        <h2 className="text-sm font-semibold">Student Accounts</h2>
        <div className="space-y-1.5">
          {overview.users.map((u) => (
            <div
              key={u.id}
              className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg border text-xs"
              style={{ borderColor: "var(--border-hairline)" }}
            >
              <div>
                <strong>{u.full_name}</strong> ({u.email})
                {u.is_admin && <span className="ml-2 text-emerald-600 font-semibold">[Admin]</span>}
                {u.is_suspended && <span className="ml-2 text-rose-600 font-semibold">[Suspended]</span>}
              </div>
              {!u.is_admin && (
                <button
                  type="button"
                  onClick={() => suspendMutation.mutate({ id: u.id, suspend: !u.is_suspended })}
                  className="inline-flex items-center gap-1 hover:underline"
                >
                  {u.is_suspended ? (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      Unsuspend
                    </>
                  ) : (
                    <>
                      <Ban className="h-3.5 w-3.5 text-rose-600" />
                      Suspend
                    </>
                  )}
                </button>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
