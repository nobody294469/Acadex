import React, { useEffect, useState } from "react"
import { useNavigate, Link } from "react-router-dom"
import { useAuthStore } from "@/stores/authStore"
import { useThemeStore } from "@/stores/themeStore"
import { GraduationCap, LogOut, User, Sparkles, Cpu, Sun, Moon, Monitor, AlertCircle, Zap } from "lucide-react"
import { apiRequest } from "@/api/client"

interface AIStatus {
  provider: string
  is_mock: boolean
  model: string
  mode?: "mock" | "live" | "unavailable"
  message: string
}

interface AIUsageSummary {
  execution_mode: string
  hourly_operations_used: number
  hourly_operations_limit: number
  hourly_operations_remaining: number
  daily_operations_used: number
  daily_operations_limit: number
  daily_operations_remaining: number
  daily_tokens_used: number
  daily_tokens_limit: number
  daily_tokens_remaining: number
  reset_timestamp: string
}

export const Navbar: React.FC = () => {
  const navigate = useNavigate()
  const { student, clearAuth } = useAuthStore()
  const { theme, setTheme } = useThemeStore()
  const [aiStatus, setAiStatus] = useState<AIStatus | null>(null)
  const [usageSummary, setUsageSummary] = useState<AIUsageSummary | null>(null)

  useEffect(() => {
    apiRequest<AIStatus>("/system/ai-status")
      .then(setAiStatus)
      .catch(() => {
        // Silently fallback if endpoint unavailable
      })

    if (student) {
      apiRequest<AIUsageSummary>("/ai/usage/summary")
        .then(setUsageSummary)
        .catch(() => {
          // Silently fallback if usage summary unavailable
        })
    }
  }, [student])

  const handleLogout = () => {
    clearAuth()
    navigate("/login")
  }

  return (
    <header className="sticky top-0 z-40 w-full border-b border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-slate-900/90 backdrop-blur-md transition-colors">
      <div className="mx-auto flex h-14 sm:h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link to="/" className="flex items-center gap-2.5 group">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm group-hover:bg-blue-700 transition">
            <GraduationCap className="h-5 w-5" />
          </div>
          <div className="flex items-center gap-2">
            <span className="text-base sm:text-lg font-bold tracking-tight text-slate-900 dark:text-white">
              ExamPrep<span className="text-blue-600 dark:text-blue-400">AI</span>
            </span>
            <span className="hidden sm:inline-block text-[11px] font-semibold px-2 py-0.5 rounded-full bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800">
              V1 Foundation
            </span>
          </div>
        </Link>

        <div className="flex items-center gap-2.5 sm:gap-4">
          {aiStatus && (
            <div
              className={`hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${
                aiStatus.mode === "unavailable" || (!aiStatus.is_mock && aiStatus.provider === "none")
                  ? "bg-rose-50 dark:bg-rose-950/40 text-rose-800 dark:text-rose-300 border-rose-300 dark:border-rose-800"
                  : aiStatus.is_mock
                  ? "bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800"
                  : "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300 border-emerald-300 dark:border-emerald-800"
              }`}
              title={aiStatus.message}
            >
              {aiStatus.mode === "unavailable" || (!aiStatus.is_mock && aiStatus.provider === "none") ? (
                <>
                  <AlertCircle className="h-3.5 w-3.5 text-rose-600 dark:text-rose-400" />
                  <span>AI Unavailable</span>
                </>
              ) : aiStatus.is_mock ? (
                <>
                  <Cpu className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
                  <span>Demo Mode (Mock)</span>
                </>
              ) : (
                <>
                  <span className="relative flex h-2 w-2">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                  </span>
                  <Sparkles className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  <span>Live AI ({aiStatus.provider}: {aiStatus.model})</span>
                </>
              )}
            </div>
          )}

          {student && usageSummary && (
            <div
              className={`hidden md:flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium border ${
                usageSummary.daily_operations_remaining <= 0 || usageSummary.hourly_operations_remaining <= 0
                  ? "bg-rose-50 dark:bg-rose-950/40 text-rose-800 dark:text-rose-300 border-rose-300 dark:border-rose-800"
                  : usageSummary.daily_operations_remaining <= 20
                  ? "bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800"
                  : "bg-slate-50 dark:bg-slate-800/80 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700"
              }`}
              title={`Daily quota: ${usageSummary.daily_operations_used}/${usageSummary.daily_operations_limit} operations (${usageSummary.daily_operations_remaining} left). Hourly allowance: ${usageSummary.hourly_operations_remaining} remaining. Daily tokens: ${usageSummary.daily_tokens_used.toLocaleString()} consumed.`}
            >
              <Zap className="h-3 w-3 text-blue-600 dark:text-blue-400" />
              <span>{usageSummary.daily_operations_remaining} ops left today</span>
            </div>
          )}

          {/* Theme Selector: Light / Dark / System */}
          <div className="flex items-center bg-slate-100 dark:bg-slate-800 p-0.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs">
            <button
              onClick={() => setTheme("light")}
              className={`p-1.5 rounded-lg transition ${
                theme === "light"
                  ? "bg-white dark:bg-slate-700 text-blue-600 dark:text-blue-400 shadow-xs"
                  : "text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200"
              }`}
              title="Light theme"
              aria-label="Light theme"
            >
              <Sun className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => setTheme("dark")}
              className={`p-1.5 rounded-lg transition ${
                theme === "dark"
                  ? "bg-white dark:bg-slate-700 text-blue-600 dark:text-blue-400 shadow-xs"
                  : "text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200"
              }`}
              title="Dark theme"
              aria-label="Dark theme"
            >
              <Moon className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => setTheme("system")}
              className={`p-1.5 rounded-lg transition ${
                theme === "system"
                  ? "bg-white dark:bg-slate-700 text-blue-600 dark:text-blue-400 shadow-xs"
                  : "text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200"
              }`}
              title="System theme"
              aria-label="System theme"
            >
              <Monitor className="h-3.5 w-3.5" />
            </button>
          </div>

          {student && (
            <div className="flex items-center gap-3">
              <div className="hidden lg:flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/80 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700">
                <User className="h-3.5 w-3.5 text-blue-600 dark:text-blue-400" />
                <span className="font-semibold text-slate-800 dark:text-slate-200">{student.full_name}</span>
              </div>

              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 hover:text-red-600 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 rounded-lg transition border border-transparent hover:border-red-200 dark:hover:border-red-900"
                title="Log out"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Log out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}

