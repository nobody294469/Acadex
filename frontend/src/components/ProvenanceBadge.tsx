import React from "react"

interface ProvenanceBadgeProps {
  provenance?: string | null
  provider?: string | null
  model?: string | null
  validationStatus?: string | null
  isCached?: boolean
  status?: string | null
  completedSections?: number | null
}

/**
 * Calm badge communicating the exact origin and validation state of a study resource
 * without exposing technical infrastructure complexity.
 */
export const ProvenanceBadge: React.FC<ProvenanceBadgeProps> = ({
  provenance,
  provider,
  model,
  validationStatus,
  isCached,
  status,
  completedSections,
}) => {
  const norm = (provenance || "unknown").toLowerCase()
  const normStatus = (status || "").toLowerCase()

  let label = "Saved"
  let style: React.CSSProperties = {
    backgroundColor: "var(--bg-subtle)",
    color: "var(--text-secondary)",
  }

  if (completedSections === 0 || norm === "pending") {
    if (normStatus === "paused_quota") {
      label = "Paused · 0 content"
      style = {
        backgroundColor: "var(--status-warning-bg)",
        color: "var(--status-warning)",
      }
    } else if (normStatus === "failed") {
      label = "Failed"
      style = {
        backgroundColor: "var(--status-warning-bg)",
        color: "var(--status-warning)",
      }
    } else if (normStatus === "running") {
      label = "Generating..."
      style = {
        backgroundColor: "var(--accent-soft)",
        color: "var(--accent-primary)",
      }
    } else {
      label = "Pending"
    }
  } else if (norm === "mixed") {
    label = "Mixed Sources"
    style = {
      backgroundColor: "var(--accent-soft)",
      color: "var(--accent-primary)",
    }
  } else if (norm === "ai_live" || norm === "live") {
    label = "AI Generated"
    style = {
      backgroundColor: "var(--status-success-bg)",
      color: "var(--status-success)",
    }
  } else if (norm === "mock" || norm === "demo") {
    label = "Demo Mode"
    style = {
      backgroundColor: "var(--status-warning-bg)",
      color: "var(--status-warning)",
    }
  } else if (norm === "curated_baseline" || norm === "curated") {
    label = "Verified Reference"
    style = {
      backgroundColor: "var(--accent-soft)",
      color: "var(--accent-primary)",
    }
  } else if (norm === "deterministic") {
    label = "Auto-Scored"
    style = {
      backgroundColor: "var(--accent-soft)",
      color: "var(--accent-primary)",
    }
  }

  const tooltipParts: string[] = []
  if (provider) tooltipParts.push(`Provider: ${provider}`)
  if (model) tooltipParts.push(`Model: ${model}`)
  if (isCached) tooltipParts.push("Delivered from saved cache")
  if (validationStatus && validationStatus !== "not_applicable") {
    tooltipParts.push(`Validation: ${validationStatus}`)
  }

  return (
    <span
      title={tooltipParts.join(" | ") || label}
      style={style}
      className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11.5px] font-semibold"
    >
      <span>{label}</span>
      {validationStatus === "pending_review" && (
        <span className="text-[10.5px] opacity-80">· Pending Review</span>
      )}
    </span>
  )
}
