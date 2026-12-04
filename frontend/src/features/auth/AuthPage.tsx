import React, { useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router-dom"
import { loginStudent, registerStudent } from "@/api/auth"
import { useAuthStore } from "@/stores/authStore"
import { BrandMark } from "@/components/BrandMark"
import { ArrowRight, Loader2, ShieldCheck } from "lucide-react"

export const AuthPage: React.FC = () => {
  const [searchParams] = useSearchParams()
  const [isRegister, setIsRegister] = useState(() => searchParams.get("mode") === "register")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [fullName, setFullName] = useState("")
  const [inviteCode, setInviteCode] = useState("")
  const [ageConfirmed, setAgeConfirmed] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const navigate = useNavigate()
  const setAuth = useAuthStore((state) => state.setAuth)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)

    try {
      if (isRegister) {
        if (!fullName.trim()) {
          setError("Please enter your full name.")
          setLoading(false)
          return
        }
        const res = await registerStudent(email, fullName, password, inviteCode, ageConfirmed)
        setAuth(res.access_token, res.student)
      } else {
        const res = await loginStudent(email, password)
        setAuth(res.access_token, res.student)
      }
      navigate("/")
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message)
      } else {
        setError("Authentication failed. Please verify your credentials.")
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      className="min-h-screen flex flex-col justify-center py-12 px-4 sm:px-6"
      style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}
    >
      <div className="sm:mx-auto sm:w-full sm:max-w-[420px] text-center">
        <div className="inline-flex justify-center">
          <BrandMark size={28} />
        </div>
        <p className="mt-2.5 text-[14px]" style={{ color: "var(--text-secondary)" }}>
          A persistent study workspace anchored to your college syllabus.
        </p>
      </div>

      <div className="mt-7 sm:mx-auto sm:w-full sm:max-w-[420px]">
        <div className="ep-panel py-7 px-6 sm:px-8">
          <div
            role="tablist"
            className="flex border-b mb-6"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <button
              type="button"
              role="tab"
              aria-selected={!isRegister}
              onClick={() => {
                setIsRegister(false)
                setError(null)
              }}
              className="flex-1 pb-2.5 text-[13.5px] font-semibold border-b-2 transition-colors cursor-pointer"
              style={
                !isRegister
                  ? { borderColor: "var(--accent-primary)", color: "var(--accent-primary)" }
                  : { borderColor: "transparent", color: "var(--text-muted)" }
              }
            >
              Sign In
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={isRegister}
              onClick={() => {
                setIsRegister(true)
                setError(null)
              }}
              className="flex-1 pb-2.5 text-[13.5px] font-semibold border-b-2 transition-colors cursor-pointer"
              style={
                isRegister
                  ? { borderColor: "var(--accent-primary)", color: "var(--accent-primary)" }
                  : { borderColor: "transparent", color: "var(--text-muted)" }
              }
            >
              Create Account
            </button>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 px-3 py-2.5 rounded-md text-[13px] font-medium"
              style={{
                backgroundColor: "var(--status-danger-bg)",
                color: "var(--status-danger)",
              }}
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {isRegister && (
              <div>
                <label htmlFor="auth-fullname" className="block text-[13px] font-medium mb-1" style={{ color: "var(--text-secondary)" }}>
                  Full Name
                </label>
                <input
                  id="auth-fullname"
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Alex Johnson"
                  className="ep-input"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="block text-[13px] font-medium mb-1" style={{ color: "var(--text-secondary)" }}>
                College Email
              </label>
              <input
                id="auth-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student@college.edu"
                className="ep-input"
              />
            </div>

            <div>
              <label htmlFor="auth-password" className="block text-[13px] font-medium mb-1" style={{ color: "var(--text-secondary)" }}>
                Password
              </label>
              <input
                id="auth-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="ep-input"
              />
            </div>

            {isRegister && (
              <>
                <div>
                  <label htmlFor="auth-invite" className="block text-[13px] font-medium mb-1" style={{ color: "var(--text-secondary)" }}>
                    Invite Code <span className="text-[11px] opacity-75">(required in hosted beta)</span>
                  </label>
                  <input
                    id="auth-invite"
                    type="text"
                    value={inviteCode}
                    onChange={(e) => setInviteCode(e.target.value)}
                    placeholder="e.g. ACX-..."
                    className="ep-input"
                  />
                </div>
                <label className="flex items-start gap-2 text-xs cursor-pointer" style={{ color: "var(--text-secondary)" }}>
                  <input
                    type="checkbox"
                    checked={ageConfirmed}
                    onChange={(e) => setAgeConfirmed(e.target.checked)}
                    className="mt-0.5 rounded"
                  />
                  <span>I confirm that I am 18 years of age or older and agree to the <Link to="/privacy" className="underline">Privacy Notice</Link> and <Link to="/terms" className="underline">Acceptable Use Terms</Link>.</span>
                </label>
              </>
            )}

            <button type="submit" disabled={loading} className="ep-btn-primary w-full h-9 mt-1">
              {loading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <>
                  <span>{isRegister ? "Create Account" : "Sign In"}</span>
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          <div
            className="mt-4 text-[11.5px] leading-relaxed"
            style={{ color: "var(--text-muted)" }}
          >
            Self-service email password reset is unavailable in this invite-only beta. Contact your administrator for verified password recovery.
          </div>

          <div
            className="mt-4 pt-4 border-t flex flex-wrap items-center justify-between gap-2 text-[12px]"
            style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
          >
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5" style={{ color: "var(--status-success)" }} />
              <span>Private student workspace</span>
            </span>
            <Link to="/welcome" className="hover:underline">
              About Acadex
            </Link>
          </div>
        </div>
      </div>
    </div>
  )
}
