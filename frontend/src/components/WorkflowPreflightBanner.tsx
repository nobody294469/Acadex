import React from "react"
import { AlertCircle } from "lucide-react"
import { useWorkflowPreflight } from "@/hooks/useWorkflowPreflight"

export const WorkflowPreflightBanner: React.FC<{
  workflow: "learn" | "notes" | "revision" | "practice" | "exam_resources"
}> = ({ workflow }) => {
  const { canGenerate, reason } = useWorkflowPreflight(workflow)
  if (canGenerate || !reason) return null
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
