import React, { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "react-router-dom"
import { deleteMyAccount } from "@/api/auth"
import { aiCredentialsApi } from "@/api/hosted"
import { useAuthStore } from "@/stores/authStore"
import { KeyRound, ShieldAlert, Trash2, ShieldCheck } from "lucide-react"

const PROVIDERS = [
  { id: "gemini", label: "Google Gemini (Free Tier)", note: "18+ only; not eligible in EEA/UK/CH on free tier." },
  { id: "groq", label: "Groq (Free Tier)", note: "18+ only; suited for CS, algorithms, and math." },
  { id: "openrouter", label: "OpenRouter (:free models)", note: "50 req/day free tier cap without credits." },
]

export const AccountSettingsPage: React.FC = () => {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { student, clearAuth } = useAuthStore()

  const [providerId, setProviderId] = useState("gemini")
  const [apiKeyInput, setApiKeyInput] = useState("")
  const [statusMsg, setStatusMsg] = useState<string | null>(null)
  const [errMsg, setErrMsg] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)

  const { data: credentials = [] } = useQuery({
    queryKey: ["my-ai-credentials"],
    queryFn: () => aiCredentialsApi.list(),
  })

  const saveKeyMutation = useMutation({
    mutationFn: () => aiCredentialsApi.upsert(providerId, apiKeyInput),
    onSuccess: (saved) => {
      setApiKeyInput("")
      setErrMsg(null)
      setStatusMsg(`Saved encrypted ${saved.provider_id} key (${saved.key_hint}).`)
      queryClient.invalidateQueries({ queryKey: ["my-ai-credentials"] })
    },
    onError: (e: Error) => {
      setStatusMsg(null)
      setErrMsg(e.message || "Failed to save key.")
    },
  })

  const deleteKeyMutation = useMutation({
    mutationFn: (pid: string) => aiCredentialsApi.remove(pid),
    onSuccess: () => {
      setStatusMsg("Removed stored key.")
      queryClient.invalidateQueries({ queryKey: ["my-ai-credentials"] })
    },
  })

  const deleteAccountMutation = useMutation({
    mutationFn: () => deleteMyAccount(),
    onSuccess: () => {
      clearAuth()
      navigate("/welcome")
    },
    onError: (e: Error) => setErrMsg(e.message || "Failed to delete account."),
  })

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Account &amp; AI Settings</h1>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
            Signed in as <strong>{student?.full_name}</strong> ({student?.email})
          </p>
        </div>
        {student?.is_admin && (
          <Link to="/admin" className="ep-btn-secondary text-xs h-8 px-3 inline-flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5" />
            Admin Panel
          </Link>
        )}
      </div>

      {/* BYOK Encrypted Credentials */}
      <section className="ep-panel p-5 space-y-4">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
          <h2 className="text-sm font-semibold">Bring Your Own Free-Tier API Key (BYOK)</h2>
        </div>
        <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
          Keys are encrypted server-side with a deployment secret outside the database and are never returned in API
          responses or browser storage. If your BYOK key reaches its quota, Acadex will not silently fall back to an
          administrator key.
        </p>

        {statusMsg && (
          <div className="text-xs px-3 py-2 rounded-lg bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20">
            {statusMsg}
          </div>
        )}
        {errMsg && (
          <div className="text-xs px-3 py-2 rounded-lg bg-rose-500/10 text-rose-700 dark:text-rose-300 border border-rose-500/20">
            {errMsg}
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (apiKeyInput.trim()) saveKeyMutation.mutate()
          }}
          className="grid grid-cols-1 sm:grid-cols-12 gap-2.5"
        >
          <select
            value={providerId}
            onChange={(e) => setProviderId(e.target.value)}
            aria-label="BYOK provider"
            className="sm:col-span-4 ep-input text-xs"
          >
            {PROVIDERS.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
          <input
            type="password"
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
            placeholder="Paste your free-tier API key..."
            aria-label="API key input"
            className="sm:col-span-6 ep-input text-xs"
          />
          <button
            type="submit"
            disabled={!apiKeyInput.trim() || saveKeyMutation.isPending}
            className="sm:col-span-2 ep-btn-primary text-xs h-9"
          >
            Save Key
          </button>
        </form>

        <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
          {PROVIDERS.find((p) => p.id === providerId)?.note}
        </p>

        {credentials.length > 0 && (
          <div className="space-y-2 pt-2 border-t" style={{ borderColor: "var(--border-hairline)" }}>
            <div className="text-xs font-medium">Saved Credentials</div>
            {credentials.map((c) => (
              <div
                key={c.provider_id}
                className="flex items-center justify-between px-3 py-2 rounded-lg border text-xs"
                style={{ borderColor: "var(--border-hairline)", backgroundColor: "var(--bg-subtle)" }}
              >
                <span>
                  <strong className="uppercase">{c.provider_id}</strong> · Key ending in{" "}
                  <code>{c.key_hint}</code>
                </span>
                <button
                  type="button"
                  onClick={() => deleteKeyMutation.mutate(c.provider_id)}
                  className="text-rose-600 hover:underline inline-flex items-center gap-1"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Danger Zone: Account Deletion */}
      <section className="ep-panel p-5 space-y-3 border-rose-500/30">
        <div className="flex items-center gap-2 text-rose-600 dark:text-rose-400">
          <ShieldAlert className="h-4 w-4" />
          <h2 className="text-sm font-semibold">Delete Account &amp; Data</h2>
        </div>
        <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
          Permanently deletes your student profile, courses, study notes, exams, assistant chats, BYOK keys, and
          uploaded study materials. This action cannot be undone.
        </p>
        {!confirmDelete ? (
          <button
            type="button"
            onClick={() => setConfirmDelete(true)}
            className="px-3 py-1.5 rounded-lg border border-rose-500/40 text-rose-600 dark:text-rose-400 text-xs font-semibold hover:bg-rose-500/10"
          >
            Delete My Account
          </button>
        ) : (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => deleteAccountMutation.mutate()}
              disabled={deleteAccountMutation.isPending}
              className="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700"
            >
              Confirm Permanent Deletion
            </button>
            <button
              type="button"
              onClick={() => setConfirmDelete(false)}
              className="ep-btn-secondary text-xs h-8 px-3"
            >
              Cancel
            </button>
          </div>
        )}
      </section>
    </div>
  )
}
