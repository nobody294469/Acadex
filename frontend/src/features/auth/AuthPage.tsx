import React, { useState } from "react"
import { useNavigate } from "react-router-dom"
import { loginStudent, registerStudent } from "@/api/auth"
import { useAuthStore } from "@/stores/authStore"
import { BrandMark } from "@/components/BrandMark"
import { ArrowRight, Loader2, ShieldCheck } from "lucide-react"

export const AuthPage: React.FC = () => {
  const [isRegister, setIsRegister] = useState(false)
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [fullName, setFullName] = useState("")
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
        const res = await registerStudent(email, fullName, password)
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
            className="mt-6 pt-4 border-t flex items-center justify-center gap-1.5 text-[12px]"
            style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
          >
            <ShieldCheck className="h-3.5 w-3.5" style={{ color: "var(--status-success)" }} />
            <span>Private student workspace &amp; local persistence</span>
          </div>
        </div>
      </div>
    </div>
  )
}
