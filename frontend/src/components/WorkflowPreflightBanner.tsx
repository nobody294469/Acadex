import React from "react"
import { Link } from "react-router-dom"
import { AlertCircle, Info } from "lucide-react"
import { useWorkflowPreflight } from "@/hooks/useWorkflowPreflight"

export const WorkflowPreflightBanner: React.FC<{
  workflow: "learn" | "notes" | "revision" | "practice" | "exam_resources"
}> = ({ workflow }) => {
  const { canGenerate, status, reason } = useWorkflowPreflight(workflow)
  if (canGenerate) {
    return (
      <div className="space-y-2">
        {status === "partial" && reason && (
          <div
            role="status"
            className="rounded-xl border px-3.5 py-2 text-[12px] flex items-start gap-2"
            style={{
              backgroundColor: "var(--status-warning-bg)",
              borderColor: "var(--border-hairline)",
              color: "var(--status-warning)",
            }}
          >
            <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
            <span>{reason}</span>
          </div>
        )}
        <div
          role="note"
          className="rounded-xl border px-3.5 py-2.5 text-[12px] flex items-start gap-2"
          style={{
            backgroundColor: "var(--bg-subtle)",
            borderColor: "var(--border-hairline)",
            color: "var(--text-secondary)",
          }}
        >
          <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <span>
            AI outputs are study aids only and may contain inaccuracies. Selected course context is sent to the configured
            free-tier AI provider (which may retain temporary safety/abuse logs for up to 30 days); do not upload
            confidential or sensitive personal data.{" "}
            <Link to="/privacy" className="underline">
              Privacy Notice
            </Link>
          </span>
        </div>
      </div>
    )
  }
  if (!reason) return null
  return (
    <div
      role="status"
      className="rounded-xl border px-4 py-3 text-[13px] flex items-start gap-2.5"
      style={{
        backgroundColor: "var(--status-warning-bg)",
        borderColor: "var(--border-hairline)",
        color: "var(--status-warning)",
      }}
    >
      <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
      <span>{reason}</span>
    </div>
  )
}
