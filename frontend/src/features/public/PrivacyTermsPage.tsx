import React from "react"
import { Link } from "react-router-dom"
import { BrandMark } from "@/components/BrandMark"
import { ArrowLeft } from "lucide-react"

interface PrivacyTermsPageProps {
  mode: "privacy" | "terms"
}

export const PrivacyTermsPage: React.FC<PrivacyTermsPageProps> = ({ mode }) => {
  return (
    <div
      className="min-h-screen py-10 px-4 sm:px-8"
      style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}
    >
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <BrandMark size={24} />
          <Link to="/welcome" className="inline-flex items-center gap-1.5 text-xs hover:underline" style={{ color: "var(--accent-primary)" }}>
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Acadex
          </Link>
        </div>

        <div className="ep-panel p-6 sm:p-8 space-y-4 text-sm leading-relaxed">
          <div className="text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--status-warning)" }}>
            Provisional Beta Policy (Not Formal Legal Advice)
          </div>
          <h1 className="text-2xl font-bold">
            {mode === "privacy" ? "Acadex Provisional Privacy Notice" : "Acadex Beta Acceptable Use & Terms"}
          </h1>

          {mode === "privacy" ? (
            <div className="space-y-3 text-xs sm:text-sm" style={{ color: "var(--text-secondary)" }}>
              <p>
                <strong>1. Data Stored:</strong> In hosted beta mode, your account email, name, syllabus structure,
                generated study notes, exam attempts, assistant conversations, and uploaded files are stored remotely
                in PostgreSQL and private object storage (not solely on your device).
              </p>
              <p>
                <strong>2. AI Provider Transmission:</strong> When you invoke AI generation or the Assistant, selected
                source passages (and optional course context) are transmitted to the configured free-tier AI provider
                (currently Groq Free Tier when enabled). Groq does not train on API prompts/outputs by default, but may
                temporarily retain logs for up to 30 days for safety, reliability, and abuse prevention. Other free-tier
                providers (such as Google Gemini Free Tier) may retain or review prompts for model improvement. Do not
                upload confidential, medical, financial, or personally sensitive documents.
              </p>
              <p>
                <strong>3. Account &amp; Data Deletion:</strong> You can permanently delete your account, courses,
                conversations, and stored documents at any time from Account Settings.
              </p>
              <p>
                <strong>4. Jurisdictional Notice:</strong> Hosted beta operation serving students in India may invoke
                obligations under the Digital Personal Data Protection Act, 2023 (DPDP Act) regarding consent, purpose
                limitation, and erasure. Free-tier Google Gemini API is not eligible for users in the EEA, UK, or
                Switzerland.
              </p>
            </div>
          ) : (
            <div className="space-y-3 text-xs sm:text-sm" style={{ color: "var(--text-secondary)" }}>
              <p>
                <strong>1. Eligibility:</strong> Hosted beta access is restricted to invited college/university students
                aged 18 years or older, matching upstream AI provider minimum-age terms.
              </p>
              <p>
                <strong>2. Copyright &amp; Materials:</strong> Only upload lecture notes, slides, or study materials that
                you have permission to use for personal academic study.
              </p>
              <p>
                <strong>3. AI Accuracy &amp; Availability:</strong> AI-generated explanations, rubric scores, and answers
                are study aids only and may contain inaccuracies. Free-tier AI capacity is strictly bounded and may be
                paused or disabled at any time without SLA guarantees.
              </p>
              <p>
                <strong>4. Fair Use:</strong> Do not attempt to bypass invite restrictions, rate limits, or quota caps.
                Administrators may suspend accounts for abuse.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
