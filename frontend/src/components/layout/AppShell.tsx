import React, { useEffect, useState } from "react"
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import {
  BookOpen,
  Brain,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  Home,
  LayoutGrid,
  LibraryBig,
  LogOut,
  Monitor,
  Moon,
  NotebookPen,
  Palette,
  PanelLeft,
  Plus,
  Settings,
  Sun,
  X,
} from "lucide-react"
import { BrandMark } from "@/components/BrandMark"
import { CourseIcon } from "@/components/CourseIcon"
import { fetchSubjects } from "@/api/subjects"
import { apiRequest } from "@/api/client"
import { useAuthStore } from "@/stores/authStore"
import { useThemeStore, type AppearancePreset } from "@/stores/themeStore"

interface AIStatus {
  provider: string
  is_mock: boolean
  model: string
  mode?: "mock" | "restricted_dev_live" | "live" | "unavailable"
  message: string
}

interface WorkflowStatusEntry {
  status: string
  can_generate: boolean
  reason: string
}

interface ProviderQuotaTelemetry {
  provider_id: string
  display_name: string
  is_configured: boolean
  is_enabled: boolean
  is_async_only?: boolean
  default_model: string
  health_status: string
  cooldown_until?: string | null
  next_eligible_at?: string | null
  next_eligible_text?: string | null
  reset_schedule: string
  limits_verified: boolean
  limits: {
    requests_per_minute?: number | null
    requests_per_day?: number | null
    tokens_per_minute?: number | null
    tokens_per_day?: number | null
    neurons_per_day?: number | null
    max_concurrency?: number | null
  }
  measured_usage: {
    calls_today: number
    tokens_today: number
    neurons_today?: number | null
    reserved_tokens: number
  }
  model_restrictions: string[]
}

interface AIQuotaResponse {
  mode: string
  operating_profile?: string
  is_mock: boolean
  provider: string
  model: string
  free_first_enabled: boolean
  restricted_learn_notes_only: boolean
  enabled_providers?: string[]
  configured_providers?: string[]
  quota: {
    hourly_limit: number
    hourly_used: number
    hourly_remaining: number
    daily_ops_limit: number
    daily_ops_used: number
    daily_ops_remaining: number
    daily_token_limit: number
    daily_tokens_used: number
    daily_tokens_reserved: number
    daily_tokens_remaining: number
    max_concurrent: number
    active_concurrent: number
    next_available_text: string | null
    window_semantics: string
  }
  providers_quota?: ProviderQuotaTelemetry[]
  active_operations?: Array<{
    operation_id: string
    task_category: string
    subject_id?: number | null
    execution_mode: string
    status: string
    created_at?: string | null
  }>
  workflow_availability: Record<string, WorkflowStatusEntry>
  disclaimer: string
}

const COURSE_SECTIONS = [
  { id: "overview", label: "Overview", icon: LayoutGrid },
  { id: "learn", label: "Learn", icon: BookOpen },
  { id: "notes", label: "Notes", icon: NotebookPen },
  { id: "sheets", label: "Revision", icon: Brain },
  { id: "tests", label: "Practice", icon: ClipboardCheck },
  { id: "pyq", label: "Exam Resources", icon: LibraryBig },
] as const

const APPEARANCE_PRESETS: { id: AppearancePreset; label: string; swatch: string; ring: string }[] = [
  { id: "parchment", label: "Parchment", swatch: "#F5F3EE", ring: "#526E60" },
  { id: "midnight", label: "Midnight", swatch: "#161614", ring: "#82A894" },
  { id: "forest", label: "Forest", swatch: "#EEF3EE", ring: "#2F684E" },
  { id: "sepia", label: "Sepia", swatch: "#F4EDE0", ring: "#8C5830" },
  { id: "lavender", label: "Lavender", swatch: "#F2F0F6", ring: "#63538C" },
]

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const navigate = useNavigate()
  const location = useLocation()
  const { subjectId } = useParams<{ subjectId: string }>()
  const [searchParams] = useSearchParams()
  const { student, clearAuth } = useAuthStore()
  const {
    theme,
    setTheme,
    appearancePreset,
    setAppearancePreset,
    readingFontSize,
    setReadingFontSize,
    sidebarCollapsed,
    setSidebarCollapsed,
  } = useThemeStore()

  const [mobileOpen, setMobileOpen] = useState(false)
  const [coursesExpanded, setCoursesExpanded] = useState(true)
  const [accountOpen, setAccountOpen] = useState(false)
  const [appearanceOpen, setAppearanceOpen] = useState(false)
  const [usageOpen, setUsageOpen] = useState(false)
  const [aiStatus, setAiStatus] = useState<AIStatus | null>(null)

  const activeSubjectId = subjectId ? Number(subjectId) : null
  const activeTab = searchParams.get("tab") || "overview"

  const { data: subjects = [] } = useQuery({
    queryKey: ["subjects"],
    queryFn: fetchSubjects,
    enabled: Boolean(student),
  })

  const { data: aiQuota, refetch: refetchQuota } = useQuery({
    queryKey: ["ai-quota"],
    queryFn: () => apiRequest<AIQuotaResponse>("/system/ai-quota"),
    enabled: Boolean(student),
    staleTime: 15_000,
  })

  useEffect(() => {
    apiRequest<AIStatus>("/system/ai-status").then(setAiStatus).catch(() => {})
  }, [student])

  const activeCourse = activeSubjectId
    ? subjects.find((s) => s.id === activeSubjectId)
    : undefined

  const activeSectionLabel =
    COURSE_SECTIONS.find((s) => s.id === activeTab)?.label ||
    (activeTab === "review" || activeTab === "mistakes" || activeTab === "history"
      ? "Practice"
      : activeTab === "revision" || activeTab === "visual" || activeTab === "visual_revision"
      ? "Revision"
      : "Overview")

  const handleLogout = () => {
    clearAuth()
    navigate("/login")
  }

  const aiDisclosure = (() => {
    if (!aiStatus) return null
    if (aiStatus.mode === "unavailable" || (!aiStatus.is_mock && aiStatus.provider === "none")) {
      return {
        label: "AI Unavailable",
        color: "var(--status-danger)",
      }
    }
    if (aiStatus.is_mock) {
      return {
        label: "Offline Demo Mode",
        color: "var(--text-muted)",
      }
    }
    if (aiStatus.mode === "restricted_dev_live") {
      return {
        label: "Live AI (Restricted)",
        color: "var(--status-success)",
      }
    }
    return {
      label: "AI Ready",
      color: "var(--status-success)",
    }
  })()

  const sidebarContent = (
    <div className="flex flex-col justify-between h-full px-3 py-3.5 w-[256px]">
      <div className="overflow-y-auto pr-0.5">
        {/* Brand */}
        <div
          className="flex items-center justify-between px-2 pr-9 md:pr-2 pb-3.5 mb-2.5 border-b"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <Link to="/" className="no-underline">
            <BrandMark size={22} />
          </Link>
        </div>

        {/* Global Nav */}
        <nav aria-label="Primary navigation" className="space-y-0.5">
          <Link
            to="/"
            className="flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[14px] font-medium transition-colors no-underline"
            style={
              location.pathname === "/"
                ? { backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)", fontWeight: 600 }
                : { color: "var(--text-secondary)" }
            }
          >
            <Home className="h-4 w-4 shrink-0" />
            <span>Home</span>
          </Link>
          <Link
            to="/subjects/new"
            className="flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[14px] font-medium transition-colors no-underline"
            style={
              location.pathname === "/subjects/new"
                ? { backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)", fontWeight: 600 }
                : { color: "var(--text-secondary)" }
            }
          >
            <Plus className="h-4 w-4 shrink-0" />
            <span>Create Course</span>
          </Link>
        </nav>

        {/* Courses List */}
        <div className="mt-5">
          <button
            type="button"
            onClick={() => setCoursesExpanded((v) => !v)}
            className="w-full flex items-center justify-between px-2 py-1 text-[11px] font-semibold uppercase tracking-wider cursor-pointer"
            style={{ color: "var(--text-muted)" }}
          >
            <span>Courses ({subjects.length})</span>
            {coursesExpanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          </button>

          {coursesExpanded && (
            <div className="mt-1 space-y-0.5">
              {subjects.length === 0 ? (
                <div className="px-2.5 py-1.5 text-xs" style={{ color: "var(--text-muted)" }}>
                  No courses yet
                </div>
              ) : (
                subjects.map((s) => {
                  const isCurr = s.id === activeSubjectId
                  return (
                    <Link
                      key={s.id}
                      to={`/subjects/${s.id}`}
                      title={s.name}
                      className="flex items-center gap-2.5 px-2 py-1.5 rounded-lg text-[14px] transition-colors no-underline"
                      style={
                        isCurr
                          ? { backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)", fontWeight: 600 }
                          : { color: "var(--text-secondary)" }
                      }
                    >
                      <CourseIcon subjectId={s.id} courseName={s.name} size="sm" />
                      <span className="leading-snug break-words min-w-0 flex-1">{s.name}</span>
                    </Link>
                  )
                })
              )}
            </div>
          )}
        </div>

        {/* Mobile-only Contextual Course Navigation (desktop uses horizontal course tabs) */}
        {activeSubjectId && (
          <div className="md:hidden mt-4 pt-3 border-t" style={{ borderColor: "var(--border-hairline)" }}>
            <div className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              Course Sections
            </div>
            <nav aria-label="Course sections" className="space-y-0.5">
              {COURSE_SECTIONS.map((sec) => {
                const Icon = sec.icon
                const isSelected = activeTab === sec.id
                const to = sec.id === "overview" ? `/subjects/${activeSubjectId}` : `/subjects/${activeSubjectId}?tab=${sec.id}`
                return (
                  <Link
                    key={sec.id}
                    to={to}
                    className="flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-[13px] font-medium transition-colors no-underline"
                    style={
                      isSelected
                        ? { backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)", fontWeight: 600 }
                        : { color: "var(--text-secondary)" }
                    }
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{sec.label}</span>
                  </Link>
                )
              })}
            </nav>
          </div>
        )}
      </div>

      {/* Sidebar Footer: AI Disclosure, Theme Icons, Appearance Settings, Account & Logout */}
      <div className="pt-3 border-t space-y-2.5 relative" style={{ borderColor: "var(--border-hairline)" }}>
        {appearanceOpen && (
          <div
            role="dialog"
            aria-label="Appearance settings"
            className="absolute bottom-full left-0 right-0 mb-2 p-3.5 rounded-xl border space-y-3.5 z-50"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-strong)",
              boxShadow: "var(--shadow-card)",
            }}
          >
            <div className="flex items-center justify-between">
              <span className="text-[13.5px] font-semibold" style={{ color: "var(--text-primary)" }}>
                Study Atmosphere
              </span>
              <button
                type="button"
                onClick={() => setAppearanceOpen(false)}
                aria-label="Close appearance settings"
                className="p-1 rounded-md hover:opacity-75 cursor-pointer"
                style={{ color: "var(--text-muted)" }}
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="space-y-1.5">
              <div className="text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>
                Theme Preset
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {APPEARANCE_PRESETS.map((preset) => {
                  const active = appearancePreset === preset.id
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => setAppearancePreset(preset.id)}
                      className="flex items-center gap-2 px-2 py-1.5 rounded-lg border text-[13px] font-medium text-left transition-colors cursor-pointer"
                      style={{
                        backgroundColor: active ? "var(--accent-soft)" : "var(--bg-surface)",
                        borderColor: active ? "var(--accent-primary)" : "var(--border-hairline)",
                        color: active ? "var(--accent-primary)" : "var(--text-primary)",
                      }}
                    >
                      <span
                        className="h-3.5 w-3.5 rounded-full shrink-0 border"
                        style={{ backgroundColor: preset.swatch, borderColor: preset.ring }}
                      />
                      <span className="truncate">{preset.label}</span>
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="space-y-1.5 pt-2 border-t" style={{ borderColor: "var(--border-hairline)" }}>
              <div className="flex items-center justify-between">
                <span className="text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>
                  Academic Text Size
                </span>
                <span className="text-[12px] font-semibold tabular-nums" style={{ color: "var(--accent-primary)" }}>
                  {readingFontSize}px
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                {[16, 18, 20, 22].map((sz) => {
                  const active = readingFontSize === sz
                  return (
                    <button
                      key={sz}
                      type="button"
                      onClick={() => setReadingFontSize(sz)}
                      className="flex-1 py-1 rounded-md border text-[12.5px] font-medium transition-colors cursor-pointer"
                      style={{
                        backgroundColor: active ? "var(--accent-soft)" : "var(--bg-surface)",
                        borderColor: active ? "var(--accent-primary)" : "var(--border-hairline)",
                        color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {sz}
                    </button>
                  )
                })}
              </div>
              <div
                className="mt-2 p-2.5 rounded-lg border min-h-[72px] overflow-hidden"
                style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-hairline)" }}
              >
                <div className="text-[10.5px] uppercase tracking-wider mb-1" style={{ color: "var(--text-muted)" }}>
                  Live Preview
                </div>
                <div className="ep-prose" style={{ fontSize: `${readingFontSize}px`, lineHeight: 1.55 }}>
                  Greedy choice yields global optimality.
                </div>
              </div>
            </div>
          </div>
        )}

        {usageOpen && (
          <div
            role="dialog"
            aria-label="AI usage and limits"
            className="absolute bottom-full left-0 right-0 mb-2 p-3.5 rounded-xl border space-y-2.5 z-50 text-[12px]"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-strong)",
              boxShadow: "var(--shadow-card)",
              color: "var(--text-secondary)",
            }}
          >
            <div className="flex items-center justify-between">
              <span className="text-[13px] font-semibold" style={{ color: "var(--text-primary)" }}>
                AI Mode &amp; Local Quota
              </span>
              <button
                type="button"
                onClick={() => setUsageOpen(false)}
                aria-label="Close AI usage panel"
                className="p-1 rounded-md hover:opacity-75 cursor-pointer"
                style={{ color: "var(--text-muted)" }}
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="space-y-1 text-[11.5px]">
              <div className="flex justify-between gap-2">
                <span>Profile / Mode</span>
                <strong className="truncate text-right" style={{ color: "var(--text-primary)" }}>
                  {aiQuota?.operating_profile || aiQuota?.mode || aiStatus?.mode || "mock"}
                </strong>
              </div>
              <div className="flex justify-between gap-2">
                <span>Provider / Model</span>
                <span className="truncate font-medium" style={{ color: "var(--text-primary)" }}>
                  {aiQuota ? `${aiQuota.provider} · ${aiQuota.model}` : `${aiStatus?.provider || "mock"}`}
                </span>
              </div>
              <div className="flex justify-between gap-2">
                <span>Free-only policy</span>
                <span style={{ color: "var(--text-primary)" }}>
                  {(aiQuota?.free_first_enabled ?? true) ? "Enabled (₹0)" : "Disabled"}
                </span>
              </div>
            </div>

            {aiQuota?.quota && (
              <div className="pt-2 border-t space-y-1 text-[11.5px] tabular-nums" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="flex justify-between">
                  <span>Hourly ops</span>
                  <span style={{ color: "var(--text-primary)" }}>
                    {aiQuota.quota.hourly_used}/{aiQuota.quota.hourly_limit} ({aiQuota.quota.hourly_remaining} left)
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Daily ops</span>
                  <span style={{ color: "var(--text-primary)" }}>
                    {aiQuota.quota.daily_ops_used}/{aiQuota.quota.daily_ops_limit} ({aiQuota.quota.daily_ops_remaining} left)
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Daily tokens</span>
                  <span style={{ color: "var(--text-primary)" }}>
                    {aiQuota.quota.daily_tokens_used.toLocaleString()} / {aiQuota.quota.daily_token_limit.toLocaleString()} ({aiQuota.quota.daily_tokens_remaining.toLocaleString()} left)
                  </span>
                </div>
                {aiQuota.quota.daily_tokens_reserved > 0 && (
                  <div className="flex justify-between">
                    <span>Reserved tokens</span>
                    <span style={{ color: "var(--text-primary)" }}>
                      {aiQuota.quota.daily_tokens_reserved.toLocaleString()}
                    </span>
                  </div>
                )}
                <div className="flex justify-between">
                  <span>Concurrent</span>
                  <span style={{ color: "var(--text-primary)" }}>
                    {aiQuota.quota.active_concurrent}/{aiQuota.quota.max_concurrent}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span>Next reset</span>
                  <span className="text-right" style={{ color: "var(--text-primary)" }}>
                    {aiQuota.quota.next_available_text || "Available now"}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span>Windows</span>
                  <span className="text-right" style={{ color: "var(--text-primary)" }}>
                    {aiQuota.quota.window_semantics || "Rolling 1h / 24h"}
                  </span>
                </div>
              </div>
            )}

            {aiQuota?.active_operations && aiQuota.active_operations.length > 0 && (
              <div className="pt-2 border-t space-y-1 text-[11px]" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="font-semibold" style={{ color: "var(--status-warning)" }}>
                  Active operations ({aiQuota.active_operations.length})
                </div>
                {aiQuota.active_operations.map((op) => (
                  <div key={op.operation_id} className="flex items-center justify-between gap-2 px-1.5 py-0.5 rounded bg-[var(--bg-subtle)]">
                    <span className="truncate capitalize">{op.task_category.replace(/_/g, " ")}</span>
                    <span className="shrink-0" style={{ color: "var(--status-warning)" }}>{op.status}</span>
                  </div>
                ))}
              </div>
            )}

            {aiQuota?.providers_quota && aiQuota.providers_quota.length > 0 && (
              <div className="pt-2 border-t space-y-1.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="flex items-center justify-between">
                  <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                    Providers ({aiQuota.enabled_providers?.filter((p) => p !== "mock").length || 0} active)
                  </span>
                  <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                    Per-provider (not summed)
                  </span>
                </div>
                <div className="space-y-1 max-h-36 overflow-y-auto pr-0.5">
                  {aiQuota.providers_quota.map((pq) => {
                    const hasLimit = pq.limits.requests_per_day != null || pq.limits.neurons_per_day != null
                    const limitLabel = pq.limits.neurons_per_day != null
                      ? `${pq.measured_usage.neurons_today ?? 0}/${pq.limits.neurons_per_day} neurons`
                      : pq.limits.requests_per_day != null
                      ? `${pq.measured_usage.calls_today}/${pq.limits.requests_per_day} reqs`
                      : `${pq.measured_usage.calls_today} reqs · limit unknown`
                    return (
                      <div key={pq.provider_id} className="px-1.5 py-1 rounded bg-[var(--bg-subtle)] space-y-0.5">
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-medium truncate" style={{ color: "var(--text-primary)" }}>
                            {pq.display_name}
                            {pq.is_async_only ? " (Async-only)" : ""}
                          </span>
                          <span style={{ color: pq.is_enabled ? "var(--status-success)" : "var(--text-muted)" }}>
                            {pq.is_enabled ? pq.health_status : pq.is_configured ? "Disabled" : "Not configured"}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-1 text-[10.5px] tabular-nums">
                          <span>
                            {limitLabel}
                            {!pq.limits_verified && hasLimit ? " (unverified)" : ""}
                          </span>
                          <span>
                            {pq.measured_usage.reserved_tokens > 0
                              ? `${pq.measured_usage.reserved_tokens} res · `
                              : ""}
                            {pq.reset_schedule.replace(/_/g, " ")}
                          </span>
                        </div>
                        {(pq.next_eligible_text || pq.cooldown_until) && (
                          <div className="text-[10px]" style={{ color: "var(--status-warning)" }}>
                            Next eligible {pq.next_eligible_text || new Date(pq.cooldown_until!).toLocaleTimeString()}
                          </div>
                        )}
                        {pq.model_restrictions.length > 0 && (
                          <div className="text-[10px] truncate" style={{ color: "var(--text-muted)" }} title={pq.model_restrictions.join("; ")}>
                            {pq.model_restrictions[0]}
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

            {aiQuota?.workflow_availability && (
              <div className="pt-2 border-t space-y-1 text-[11px]" style={{ borderColor: "var(--border-hairline)" }}>
                <div className="font-semibold" style={{ color: "var(--text-primary)" }}>Workflows</div>
                <div className="grid grid-cols-2 gap-1">
                  {[
                    ["learn", "Learn"],
                    ["notes", "Notes"],
                    ["revision", "Revision"],
                    ["practice", "Practice"],
                    ["exam_resources", "Resources"],
                  ].map(([k, lbl]) => {
                    const st = aiQuota.workflow_availability[k]
                    return (
                      <div key={k} className="flex items-center justify-between gap-1 px-1.5 py-0.5 rounded bg-[var(--bg-subtle)]">
                        <span>{lbl}</span>
                        <span style={{ color: st?.can_generate ? "var(--status-success)" : "var(--status-warning)" }}>
                          {st?.can_generate ? "On" : st?.status === "restricted_in_profile" ? "Restricted" : "Paused"}
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

            <p className="text-[10.5px] leading-snug pt-1" style={{ color: "var(--text-muted)" }}>
              Local safety ceilings only; does not reflect remaining provider quota.
            </p>
          </div>
        )}

        <div className="flex items-center justify-between gap-2 px-1">
          {aiDisclosure ? (
            <button
              type="button"
              onClick={() => {
                const next = !usageOpen
                setUsageOpen(next)
                setAppearanceOpen(false)
                if (next) refetchQuota()
              }}
              aria-label="AI status and usage"
              title={aiStatus?.message || "View AI mode and local quota"}
              className="text-[12.5px] truncate text-left hover:underline cursor-pointer"
              style={{ color: aiDisclosure.color }}
            >
              {aiDisclosure.label}
            </button>
          ) : (
            <span />
          )}

          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => {
                setAppearanceOpen((v) => !v)
                setUsageOpen(false)
              }}
              aria-label="Appearance settings"
              title="Appearance & reading settings"
              className="p-1.5 rounded-lg border transition-colors cursor-pointer"
              style={{
                backgroundColor: appearanceOpen ? "var(--accent-soft)" : "var(--bg-canvas)",
                borderColor: appearanceOpen ? "var(--accent-primary)" : "var(--border-hairline)",
                color: appearanceOpen ? "var(--accent-primary)" : "var(--text-muted)",
              }}
            >
              <Palette className="h-3.5 w-3.5" />
            </button>

            <div
              role="group"
              aria-label="Theme preference"
              className="inline-flex items-center gap-0.5 p-0.5 rounded-lg border shrink-0"
              style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
            >
              {(
                [
                  { id: "light", label: "Light", icon: Sun },
                  { id: "dark", label: "Dark", icon: Moon },
                  { id: "system", label: "System", icon: Monitor },
                ] as const
              ).map((opt) => {
                const Icon = opt.icon
                const active = theme === opt.id
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setTheme(opt.id)}
                    aria-label={`${opt.label} theme`}
                    title={`${opt.label} theme`}
                    className="p-1.5 rounded-md transition-colors cursor-pointer"
                    style={
                      active
                        ? { backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }
                        : { color: "var(--text-muted)" }
                    }
                  >
                    <Icon className="h-3.5 w-3.5" />
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        {/* Account & Logout */}
        <div className="relative">
          {accountOpen && (
            <div
              className="absolute bottom-full left-0 right-0 mb-1.5 p-3 rounded-lg border text-xs space-y-1.5 z-50"
              style={{
                backgroundColor: "var(--bg-elevated)",
                borderColor: "var(--border-strong)",
                boxShadow: "var(--shadow-card)",
              }}
            >
              <div className="font-semibold" style={{ color: "var(--text-primary)" }}>
                {student?.full_name || "Student"}
              </div>
              <div className="truncate" style={{ color: "var(--text-muted)" }}>
                {student?.email}
              </div>
              {aiStatus && (
                <div className="pt-1.5 border-t" style={{ borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}>
                  Study AI: <strong>{aiStatus.is_mock ? "Offline Demo Mode" : "Live AI"}</strong>
                </div>
              )}
              <div className="pt-1.5 border-t flex flex-col gap-1" style={{ borderColor: "var(--border-hairline)" }}>
                <Link
                  to="/settings"
                  onClick={() => setAccountOpen(false)}
                  className="font-medium hover:underline"
                  style={{ color: "var(--accent-primary)" }}
                >
                  Account &amp; AI Keys (BYOK)
                </Link>
                {student?.is_admin && (
                  <Link
                    to="/admin"
                    onClick={() => setAccountOpen(false)}
                    className="font-medium hover:underline"
                    style={{ color: "var(--accent-primary)" }}
                  >
                    Hosted Beta Admin Panel
                  </Link>
                )}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between gap-1 px-1 py-0.5">
            <button
              type="button"
              onClick={() => setAccountOpen((v) => !v)}
              className="flex items-center gap-2 min-w-0 text-left rounded-md px-1.5 py-1 hover:opacity-80 cursor-pointer"
              title="Account settings"
              aria-label="Account settings"
            >
              <Settings className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--text-muted)" }} />
              <span className="text-[13px] font-medium truncate" style={{ color: "var(--text-primary)" }}>
                {student?.full_name || "Account"}
              </span>
            </button>
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Log out"
              title="Log out"
              className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[12.5px] font-medium cursor-pointer hover:opacity-80"
              style={{ color: "var(--text-secondary)" }}
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Log out</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )

  return (
    <div
      className="min-h-screen w-full max-w-full flex"
      style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}
    >
      {/* Desktop Persistent Sidebar with Smooth Width Transition */}
      <aside
        aria-hidden={sidebarCollapsed}
        className={`hidden md:block shrink-0 sticky top-0 h-screen overflow-hidden transition-[width] duration-200 ease-out ${
          sidebarCollapsed ? "w-0 border-r-0 pointer-events-none" : "w-[256px] border-r"
        }`}
        style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-hairline)" }}
      >
        {sidebarContent}
      </aside>

      {/* Mobile Slide-Over Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside
            className="relative w-[272px] max-w-[82vw] h-full border-r z-10 overflow-y-auto"
            style={{ backgroundColor: "var(--bg-subtle)", borderColor: "var(--border-hairline)" }}
            onClick={(e) => {
              if ((e.target as HTMLElement).closest("a")) {
                setMobileOpen(false)
              }
            }}
          >
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation menu"
              className="absolute top-3 right-3 p-1.5 rounded-md cursor-pointer"
              style={{ color: "var(--text-secondary)" }}
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Compact Top Bar */}
        <header
          className="sticky top-0 z-30 h-[52px] border-b flex items-center justify-between px-4 sm:px-7 gap-3"
          style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              title="Open navigation"
              className="md:hidden inline-flex items-center justify-center h-8 w-8 rounded-lg border transition-colors cursor-pointer"
              style={{ borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}
            >
              <PanelLeft className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
              aria-label="Toggle sidebar"
              title={sidebarCollapsed ? "Show sidebar" : "Hide sidebar"}
              className="hidden md:inline-flex items-center justify-center h-8 w-8 rounded-lg border transition-colors cursor-pointer hover:opacity-80"
              style={{ borderColor: "var(--border-hairline)", color: "var(--text-secondary)" }}
            >
              <PanelLeft className="h-4 w-4" />
            </button>

            {/* Breadcrumbs */}
            <nav aria-label="Breadcrumb" className="text-[13.5px] flex items-center gap-1.5 min-w-0 truncate" style={{ color: "var(--text-secondary)" }}>
              {location.pathname === "/" && <strong style={{ color: "var(--text-primary)" }}>Home</strong>}
              {location.pathname === "/subjects/new" && (
                <>
                  <Link to="/" className="hover:underline">Home</Link>
                  <span>/</span>
                  <strong style={{ color: "var(--text-primary)" }}>Create Course</strong>
                </>
              )}
              {activeSubjectId && (
                <>
                  <Link to="/" className="hidden sm:inline hover:underline">Courses</Link>
                  <span className="hidden sm:inline">/</span>
                  <Link to={`/subjects/${activeSubjectId}`} className="truncate max-w-[140px] sm:max-w-[240px] hover:underline">
                    {activeCourse?.name || "Course"}
                  </Link>
                  <span>/</span>
                  <strong className="truncate" style={{ color: "var(--text-primary)" }}>{activeSectionLabel}</strong>
                </>
              )}
            </nav>
          </div>
        </header>

        <main className="flex-1 min-w-0 mx-auto w-full max-w-[1140px] px-4 sm:px-8 py-6">
          {children}
        </main>
      </div>
    </div>
  )
}
