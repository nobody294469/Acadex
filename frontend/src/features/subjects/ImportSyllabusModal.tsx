import React, { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  extractSyllabusFromFile,
  extractSyllabusFromText,
  importSyllabusIntoSubject,
} from "@/api/subjects"
import type { DraftUnit, SupplementarySection, SyllabusExtractionResult } from "@/types"
import { DocumentUpload } from "@/components/DocumentUpload"
import { AlertCircle, CheckCircle2, FileText, Loader2, Sparkles, Upload, X } from "lucide-react"

interface ImportSyllabusModalProps {
  open: boolean
  subjectId: number
  subjectName: string
  existingUnitsCount: number
  existingTopicsCount: number
  existingTopicTitles: string[]
  onClose: () => void
  onImported?: (summary: { addedUnits: number; addedTopics: number; skippedDuplicates: number }) => void
}

export const ImportSyllabusModal: React.FC<ImportSyllabusModalProps> = ({
  open,
  subjectId,
  subjectName,
  existingUnitsCount,
  existingTopicsCount,
  existingTopicTitles,
  onClose,
  onImported,
}) => {
  const queryClient = useQueryClient()
  const [step, setStep] = useState<"input" | "review">("input")
  const [inputMode, setInputMode] = useState<"upload" | "paste">("upload")
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [pastedText, setPastedText] = useState("")
  const [importMode, setImportMode] = useState<"merge" | "replace">("merge")
  const [replaceConfirmed, setReplaceConfirmed] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const [draftUnits, setDraftUnits] = useState<DraftUnit[]>([])
  const [supplementary, setSupplementary] = useState<SupplementarySection[]>([])

  const extractMutation = useMutation({
    mutationFn: async () => {
      setErrorMessage(null)
      if (inputMode === "upload") {
        if (!selectedFile) throw new Error("Please select a PDF or DOCX file.")
        return await extractSyllabusFromFile(selectedFile, subjectName)
      }
      if (!pastedText.trim() || pastedText.trim().length < 10) {
        throw new Error("Please enter at least a few lines of syllabus text.")
      }
      return await extractSyllabusFromText(pastedText, subjectName)
    },
    onSuccess: (res: SyllabusExtractionResult) => {
      setDraftUnits(
        (res.units || []).map((u, ui) => ({
          id: `imp-u-${Date.now()}-${ui}`,
          title: u.title,
          topics: (u.topics || []).map((t, ti) => ({
            id: `imp-t-${Date.now()}-${ui}-${ti}`,
            title: t.title,
            description: t.description || "",
          })),
        }))
      )
      setSupplementary(res.supplementary_sections || [])
      setStep("review")
    },
    onError: (err: Error) => setErrorMessage(err.message),
  })

  const importMutation = useMutation({
    mutationFn: async () => {
      setErrorMessage(null)
      if (importMode === "replace" && !replaceConfirmed) {
        throw new Error("Please confirm full replacement before proceeding.")
      }
      return await importSyllabusIntoSubject(subjectId, {
        mode: importMode,
        units: draftUnits.map((u, ui) => ({
          title: u.title.trim() || `Unit ${ui + 1}`,
          order: ui + 1,
          topics: u.topics
            .filter((t) => t.title.trim())
            .map((t, ti) => ({
              title: t.title.trim(),
              description: t.description?.trim() || undefined,
              order: ti + 1,
            })),
        })),
        supplementary_sections: supplementary,
      })
    },
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["subject", subjectId] })
      queryClient.invalidateQueries({ queryKey: ["subjects"] })
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
      onImported?.({
        addedUnits: res.added_units,
        addedTopics: res.added_topics,
        skippedDuplicates: res.skipped_duplicates,
      })
      onClose()
    },
    onError: (err: Error) => setErrorMessage(err.message),
  })

  if (!open) return null

  const normalizedExisting = new Set(existingTopicTitles.map((t) => t.trim().toLowerCase()))
  const incomingTopics = draftUnits.flatMap((u) => u.topics.map((t) => t.title.trim()))
  const duplicateCount = incomingTopics.filter((t) => normalizedExisting.has(t.toLowerCase())).length

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="import-syllabus-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div
        className="ep-panel w-full max-w-2xl max-h-[90vh] flex flex-col overflow-hidden"
        style={{ backgroundColor: "var(--bg-elevated)" }}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--border-hairline)]">
          <div>
            <h3
              id="import-syllabus-modal-title"
              className="text-sm sm:text-base font-semibold text-[var(--text-primary)]"
            >
              Import Syllabus into {subjectName}
            </h3>
            <p className="text-xs text-[var(--text-muted)]">
              Current curriculum: {existingUnitsCount} units · {existingTopicsCount} topics
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="p-1 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4">
          {errorMessage && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-[var(--status-danger)] flex items-start gap-2"
            >
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{errorMessage}</span>
            </div>
          )}

          {step === "input" && (
            <>
              <div className="flex border-b border-[var(--border-hairline)] gap-5">
                <button
                  type="button"
                  onClick={() => setInputMode("upload")}
                  className={`flex items-center gap-1.5 pb-2.5 text-xs font-medium border-b-2 transition ${
                    inputMode === "upload"
                      ? "border-[var(--accent-primary)] text-[var(--accent-primary)]"
                      : "border-transparent text-[var(--text-secondary)]"
                  }`}
                >
                  <Upload className="h-3.5 w-3.5" />
                  <span>Upload PDF / DOCX</span>
                </button>
                <button
                  type="button"
                  onClick={() => setInputMode("paste")}
                  className={`flex items-center gap-1.5 pb-2.5 text-xs font-medium border-b-2 transition ${
                    inputMode === "paste"
                      ? "border-[var(--accent-primary)] text-[var(--accent-primary)]"
                      : "border-transparent text-[var(--text-secondary)]"
                  }`}
                >
                  <FileText className="h-3.5 w-3.5" />
                  <span>Paste Syllabus Text</span>
                </button>
              </div>

              {inputMode === "upload" ? (
                <DocumentUpload
                  selectedFile={selectedFile}
                  onFileSelect={setSelectedFile}
                  isUploading={extractMutation.isPending}
                  progressLabel="Extracting syllabus..."
                  inputId="existing-course-upload-input"
                />
              ) : (
                <textarea
                  rows={7}
                  value={pastedText}
                  onChange={(e) => setPastedText(e.target.value)}
                  placeholder="Paste units and topics to add to this course..."
                  className="ep-input w-full p-3 text-xs font-mono"
                />
              )}
            </>
          )}

          {step === "review" && (
            <div className="space-y-4">
              <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 p-3.5 space-y-2 text-xs">
                <div className="font-semibold text-[var(--text-primary)]">
                  Extracted {draftUnits.length} units ({incomingTopics.length} topics)
                  {duplicateCount > 0 && (
                    <span className="ml-2 text-[var(--status-warning)]">
                      · {duplicateCount} potential duplicate{duplicateCount === 1 ? "" : "s"} detected
                    </span>
                  )}
                </div>

                {existingTopicsCount > 0 && (
                  <div className="flex flex-col sm:flex-row gap-2 pt-1">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="import-mode"
                        checked={importMode === "merge"}
                        onChange={() => {
                          setImportMode("merge")
                          setReplaceConfirmed(false)
                        }}
                      />
                      <span>
                        <strong>Safe Merge</strong> — add new units/topics &amp; skip duplicates
                      </span>
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer text-[var(--status-danger)]">
                      <input
                        type="radio"
                        name="import-mode"
                        checked={importMode === "replace"}
                        onChange={() => setImportMode("replace")}
                      />
                      <span>
                        <strong>Replace All</strong> — overwrite existing curriculum
                      </span>
                    </label>
                  </div>
                )}

                {importMode === "replace" && existingTopicsCount > 0 && (
                  <label className="flex items-start gap-2 rounded border border-red-500/30 bg-red-500/10 p-2.5 text-[11px] text-[var(--status-danger)] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={replaceConfirmed}
                      onChange={(e) => setReplaceConfirmed(e.target.checked)}
                      className="mt-0.5"
                    />
                    <span>
                      I understand that replacing the syllabus will remove all {existingUnitsCount} existing units and {existingTopicsCount} topics along with their topic progress records.
                    </span>
                  </label>
                )}
              </div>

              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {draftUnits.map((u, idx) => (
                  <div key={u.id} className="ep-panel p-3 space-y-1.5">
                    <div className="text-xs font-semibold text-[var(--text-primary)]">
                      {idx + 1}. {u.title}
                    </div>
                    <ul className="space-y-0.5 pl-3 text-[11px] text-[var(--text-secondary)]">
                      {u.topics.map((t) => {
                        const isDup = normalizedExisting.has(t.title.trim().toLowerCase())
                        return (
                          <li key={t.id} className="flex items-center justify-between gap-2">
                            <span>• {t.title}</span>
                            {isDup && importMode === "merge" && (
                              <span className="text-[10px] px-1.5 py-0.2 rounded bg-amber-500/12 text-[var(--status-warning)]">
                                Duplicate (skipped)
                              </span>
                            )}
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between px-5 py-3.5 border-t border-[var(--border-hairline)]">
          {step === "review" ? (
            <>
              <button
                type="button"
                onClick={() => setStep("input")}
                className="ep-btn-secondary text-xs"
              >
                Back
              </button>
              <button
                type="button"
                onClick={() => importMutation.mutate()}
                disabled={
                  importMutation.isPending ||
                  draftUnits.length === 0 ||
                  (importMode === "replace" && existingTopicsCount > 0 && !replaceConfirmed)
                }
                className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
              >
                {importMutation.isPending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                )}
                <span>
                  {importMutation.isPending
                    ? "Importing..."
                    : importMode === "replace"
                    ? "Replace Curriculum"
                    : "Merge into Course"}
                </span>
              </button>
            </>
          ) : (
            <>
              <button type="button" onClick={onClose} className="ep-btn-secondary text-xs">
                Cancel
              </button>
              <button
                type="button"
                onClick={() => extractMutation.mutate()}
                disabled={
                  extractMutation.isPending ||
                  (inputMode === "upload" && !selectedFile) ||
                  (inputMode === "paste" && !pastedText.trim())
                }
                className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
              >
                {extractMutation.isPending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                <span>{extractMutation.isPending ? "Extracting..." : "Extract & Preview"}</span>
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
