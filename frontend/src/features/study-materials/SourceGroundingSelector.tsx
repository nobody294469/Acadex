import React, { useEffect, useRef } from "react"
import { useQuery } from "@tanstack/react-query"
import { BookOpen, AlertTriangle, FileText } from "lucide-react"
import { type GroundingMode, type StudyMaterial, studyMaterialsApi } from "@/api/studyMaterials"

interface SourceGroundingSelectorProps {
  subjectId: number
  unitId?: number | null
  groundingMode: GroundingMode
  onGroundingModeChange: (mode: GroundingMode) => void
  selectedMaterialIds: number[]
  onSelectedMaterialIdsChange: (ids: number[]) => void
}

const MODE_OPTIONS: { value: GroundingMode; label: string; hint: string }[] = [
  {
    value: "syllabus_plus_selected_sources",
    label: "Syllabus + Selected Sources (Recommended)",
    hint: "Uses professor materials with citations while preserving complete syllabus coverage.",
  },
  {
    value: "selected_sources",
    label: "Selected Sources Only",
    hint: "Strictly grounded in selected files; states insufficient evidence rather than inventing facts.",
  },
  {
    value: "syllabus_only",
    label: "Syllabus Only",
    hint: "Generates from syllabus structure without uploaded source excerpts.",
  },
]

export const SourceGroundingSelector: React.FC<SourceGroundingSelectorProps> = ({
  subjectId,
  unitId,
  groundingMode,
  onGroundingModeChange,
  selectedMaterialIds,
  onSelectedMaterialIdsChange,
}) => {
  const hasAutoSuggestedRef = useRef(false)

  const { data: materials = [] } = useQuery({
    queryKey: ["study-materials", subjectId],
    queryFn: () => studyMaterialsApi.list(subjectId),
  })

  const readyMaterials = materials.filter(
    (m: StudyMaterial) => m.processing_status === "ready" || m.processing_status === "ready_with_warnings"
  )

  // Suggest combined mode and unit-relevant sources once when ready materials exist
  useEffect(() => {
    if (hasAutoSuggestedRef.current || readyMaterials.length === 0) return
    const unitMatched = unitId ? readyMaterials.filter((m) => m.unit_id === unitId) : []
    const suggested = unitMatched.length > 0 ? unitMatched : readyMaterials
    if (suggested.length > 0) {
      hasAutoSuggestedRef.current = true
      if (groundingMode === "syllabus_only") {
        onGroundingModeChange("syllabus_plus_selected_sources")
      }
      if (selectedMaterialIds.length === 0) {
        onSelectedMaterialIdsChange(suggested.map((m) => m.id))
      }
    }
  }, [readyMaterials, unitId, groundingMode, selectedMaterialIds.length, onGroundingModeChange, onSelectedMaterialIdsChange])

  if (readyMaterials.length === 0) {
    return (
      <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 px-3 py-2 text-[11px] text-[var(--text-muted)] flex items-center gap-2">
        <BookOpen className="h-3.5 w-3.5 shrink-0" />
        <span>No Study Materials uploaded yet — generating in Syllabus Only mode.</span>
      </div>
    )
  }

  const toggleSource = (id: number) => {
    if (selectedMaterialIds.includes(id)) {
      onSelectedMaterialIdsChange(selectedMaterialIds.filter((x) => x !== id))
    } else {
      onSelectedMaterialIdsChange([...selectedMaterialIds, id])
    }
  }

  const selectedWithWarnings = readyMaterials.filter(
    (m) => selectedMaterialIds.includes(m.id) && m.warnings.length > 0
  )

  return (
    <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 p-3 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
          <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span>Source Grounding</span>
        </div>
        <select
          aria-label="Source grounding mode"
          value={groundingMode}
          onChange={(e) => onGroundingModeChange(e.target.value as GroundingMode)}
          className="px-2.5 py-1 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] max-w-full"
        >
          {MODE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <p className="text-[11px] text-[var(--text-secondary)]">
        {MODE_OPTIONS.find((o) => o.value === groundingMode)?.hint}
      </p>

      {groundingMode !== "syllabus_only" && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap gap-1.5">
            {readyMaterials.map((m) => {
              const checked = selectedMaterialIds.includes(m.id)
              const isUnitMatch = unitId != null && m.unit_id === unitId
              return (
                <label
                  key={m.id}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[11px] cursor-pointer transition-colors ${
                    checked
                      ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/10 text-[var(--text-primary)]"
                      : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleSource(m.id)}
                  />
                  <FileText className="h-3 w-3 shrink-0" />
                  <span className="truncate max-w-[180px]">{m.title}</span>
                  {isUnitMatch && (
                    <span className="text-[10px] px-1 rounded bg-[var(--accent-primary)]/15 text-[var(--accent-primary)]">
                      Unit match
                    </span>
                  )}
                </label>
              )
            })}
          </div>

          {selectedMaterialIds.length === 0 && (
            <p className="text-[11px] text-amber-700 dark:text-amber-300">
              Select at least one source above, or switch to Syllabus Only.
            </p>
          )}

          {selectedWithWarnings.length > 0 && (
            <div className="text-[11px] text-amber-700 dark:text-amber-300 flex items-start gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span>
                {selectedWithWarnings.map((m) => `${m.title}: ${m.warnings[0]}`).join(" • ")}
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
