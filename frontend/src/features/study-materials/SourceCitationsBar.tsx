import React, { useState } from "react"
import { AlertTriangle, BookOpen, ExternalLink, FileText, X } from "lucide-react"
import { Link } from "react-router-dom"
import { type SourceCitation } from "@/api/studyMaterials"

interface SourceCitationsBarProps {
  subjectId: number
  groundingMode?: string
  citations?: SourceCitation[]
  groundingWarnings?: string[]
}

const MODE_LABELS: Record<string, string> = {
  syllabus_only: "Syllabus Only",
  selected_sources: "Selected Sources Only",
  syllabus_plus_selected_sources: "Syllabus + Selected Sources",
}

export const SourceCitationsBar: React.FC<SourceCitationsBarProps> = ({
  subjectId,
  groundingMode = "syllabus_only",
  citations = [],
  groundingWarnings = [],
}) => {
  const [activeCit, setActiveCit] = useState<SourceCitation | null>(null)

  if (groundingMode === "syllabus_only" && citations.length === 0 && groundingWarnings.length === 0) {
    return null
  }

  return (
    <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
          <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span>Grounding: {MODE_LABELS[groundingMode] || groundingMode}</span>
        </div>
        <Link
          to={`/subjects/${subjectId}?tab=materials`}
          className="inline-flex items-center gap-1 text-[11px] text-[var(--accent-primary)] hover:underline"
        >
          <ExternalLink className="h-3 w-3" />
          Open Study Materials
        </Link>
      </div>

      {groundingWarnings.length > 0 && (
        <div className="text-[11px] text-amber-700 dark:text-amber-300 space-y-0.5">
          {groundingWarnings.map((w, i) => (
            <div key={i} className="flex items-start gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      {citations.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {citations.map((c) => {
            const isActive = activeCit?.citation_id === c.citation_id
            return (
              <button
                key={c.citation_id}
                type="button"
                onClick={() => setActiveCit(isActive ? null : c)}
                className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-md border text-[11px] transition-colors ${
                  isActive
                    ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/12 text-[var(--text-primary)]"
                    : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                <FileText className="h-3 w-3 shrink-0" />
                <span className="font-mono text-[10px]">{c.citation_id}</span>
                <span className="truncate max-w-[160px]">{c.material_title}</span>
                <span className="text-[var(--accent-primary)] font-medium">({c.locator_label})</span>
              </button>
            )
          })}
        </div>
      )}

      {activeCit && (
        <div className="rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 space-y-1.5 text-xs">
          <div className="flex items-center justify-between gap-2">
            <div className="font-semibold text-[var(--text-primary)]">
              [{activeCit.citation_id}] {activeCit.material_title} — {activeCit.locator_label}
            </div>
            <button type="button" onClick={() => setActiveCit(null)} className="text-[var(--text-muted)]">
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          {activeCit.source_available === false && (
            <p className="text-[11px] text-amber-700 dark:text-amber-300">
              Note: This source file was deleted or replaced after generation; showing saved citation snapshot.
            </p>
          )}
          {activeCit.snippet && (
            <p className="text-xs text-[var(--text-secondary)] whitespace-pre-wrap leading-relaxed">
              {activeCit.snippet}
            </p>
          )}
          {activeCit.has_non_text_content && activeCit.non_text_note && (
            <p className="text-[11px] text-amber-700 dark:text-amber-300">{activeCit.non_text_note}</p>
          )}
        </div>
      )}
    </div>
  )
}
