import React, { useMemo, useRef, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Edit3,
  ExternalLink,
  Eye,
  FileText,
  FolderOpen,
  Image as ImageIcon,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react"
import type { SubjectDetail } from "@/types"
import {
  type StudyMaterial,
  type StudyMaterialPassage,
  type StudyMaterialSearchHit,
  studyMaterialsApi,
} from "@/api/studyMaterials"
import { ConfirmDialog } from "@/components/ConfirmDialog"

interface SubjectStudyMaterialsWorkspaceProps {
  subject: SubjectDetail
}

const RESOURCE_TYPE_LABELS: Record<string, string> = {
  lecture_slides: "Lecture Slides",
  lecture_notes: "Lecture Notes",
  textbook_chapter: "Textbook Chapter",
  handout: "Handout",
  lab_manual: "Lab Manual",
  reference_material: "Reference Material",
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export const SubjectStudyMaterialsWorkspace: React.FC<SubjectStudyMaterialsWorkspaceProps> = ({ subject }) => {
  const queryClient = useQueryClient()
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  // Upload state
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const [uploadTitle, setUploadTitle] = useState("")
  const [uploadType, setUploadType] = useState("lecture_slides")
  const [uploadUnitId, setUploadUnitId] = useState<string>("")
  const [uploadTopicId, setUploadTopicId] = useState<string>("")
  const [uploadNotice, setUploadNotice] = useState<string | null>(null)
  const [uploadErrors, setUploadErrors] = useState<{ filename: string; detail: string }[]>([])

  // Source selection & search state
  const [selectedMaterialIds, setSelectedMaterialIds] = useState<number[]>([])
  const [searchQuery, setSearchQuery] = useState("")
  const [searchUnitId, setSearchUnitId] = useState<string>("")
  const [strictUnitFilter, setStrictUnitFilter] = useState(false)
  const [searchResults, setSearchResults] = useState<Awaited<ReturnType<typeof studyMaterialsApi.search>> | null>(null)

  // Preview & edit & delete state
  const [previewMaterial, setPreviewMaterial] = useState<StudyMaterial | null>(null)
  const [highlightPassageIdx, setHighlightPassageIdx] = useState<number | null>(null)
  const [editingMaterial, setEditingMaterial] = useState<StudyMaterial | null>(null)
  const [editTitle, setEditTitle] = useState("")
  const [editType, setEditType] = useState("lecture_slides")
  const [editUnitId, setEditUnitId] = useState<string>("")
  const [editTopicId, setEditTopicId] = useState<string>("")
  const [deleteTarget, setDeleteTarget] = useState<StudyMaterial | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const units = useMemo(() => subject.units || [], [subject.units])
  const unitNameById = useMemo(() => {
    const map = new Map<number, string>()
    units.forEach((u) => map.set(u.id, u.title))
    return map
  }, [units])

  const uploadUnitTopics = useMemo(() => {
    const uid = Number(uploadUnitId)
    return units.find((u) => u.id === uid)?.topics || []
  }, [units, uploadUnitId])

  const editUnitTopics = useMemo(() => {
    const uid = Number(editUnitId)
    return units.find((u) => u.id === uid)?.topics || []
  }, [units, editUnitId])

  const { data: materials = [], isLoading } = useQuery({
    queryKey: ["study-materials", subject.id],
    queryFn: () => studyMaterialsApi.list(subject.id),
  })

  const { data: previewPassages = [], isLoading: isLoadingPassages } = useQuery({
    queryKey: ["study-material-passages", previewMaterial?.id],
    queryFn: () => studyMaterialsApi.getPassages(previewMaterial!.id),
    enabled: Boolean(previewMaterial),
  })

  const uploadMutation = useMutation({
    mutationFn: () =>
      studyMaterialsApi.upload(subject.id, selectedFiles, {
        title: selectedFiles.length === 1 ? uploadTitle : undefined,
        resourceType: uploadType,
        unitId: uploadUnitId ? Number(uploadUnitId) : null,
        topicId: uploadTopicId ? Number(uploadTopicId) : null,
      }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["study-materials", subject.id] })
      setSelectedFiles([])
      setUploadTitle("")
      if (fileInputRef.current) fileInputRef.current.value = ""
      setUploadErrors(res.errors || [])
      if (res.uploaded.length > 0) {
        setUploadNotice(
          `Processed and indexed ${res.uploaded.length} document${res.uploaded.length > 1 ? "s" : ""} locally.`
        )
      } else {
        setUploadNotice(null)
      }
      setActionError(null)
    },
    onError: (err: Error) => {
      setActionError(err.message)
      setUploadNotice(null)
    },
  })

  const searchMutation = useMutation({
    mutationFn: () =>
      studyMaterialsApi.search(subject.id, {
        query: searchQuery.trim(),
        material_ids: selectedMaterialIds.length > 0 ? selectedMaterialIds : null,
        unit_id: searchUnitId ? Number(searchUnitId) : null,
        strict_unit_filter: strictUnitFilter,
        limit: 8,
      }),
    onSuccess: (res) => {
      setSearchResults(res)
      setActionError(null)
    },
    onError: (err: Error) => setActionError(err.message),
  })

  const updateMutation = useMutation({
    mutationFn: () =>
      studyMaterialsApi.update(editingMaterial!.id, {
        title: editTitle.trim(),
        resource_type: editType,
        unit_id: editUnitId ? Number(editUnitId) : null,
        topic_id: editTopicId ? Number(editTopicId) : null,
        clear_unit: !editUnitId,
        clear_topic: !editTopicId,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["study-materials", subject.id] })
      setEditingMaterial(null)
      setActionError(null)
    },
    onError: (err: Error) => setActionError(err.message),
  })

  const reindexMutation = useMutation({
    mutationFn: (materialId: number) => studyMaterialsApi.reindex(materialId),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["study-materials", subject.id] })
      queryClient.invalidateQueries({ queryKey: ["study-material-passages", updated.id] })
      setActionError(null)
    },
    onError: (err: Error) => setActionError(err.message),
  })

  const deleteMutation = useMutation({
    mutationFn: (materialId: number) => studyMaterialsApi.delete(materialId),
    onSuccess: (_res, materialId) => {
      queryClient.invalidateQueries({ queryKey: ["study-materials", subject.id] })
      setSelectedMaterialIds((prev) => prev.filter((id) => id !== materialId))
      if (previewMaterial?.id === materialId) setPreviewMaterial(null)
      setDeleteTarget(null)
      setActionError(null)
    },
    onError: (err: Error) => {
      setDeleteTarget(null)
      setActionError(err.message)
    },
  })

  const toggleMaterialSelection = (id: number) => {
    setSelectedMaterialIds((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]))
  }

  const openEditModal = (mat: StudyMaterial) => {
    setEditingMaterial(mat)
    setEditTitle(mat.title)
    setEditType(mat.resource_type)
    setEditUnitId(mat.unit_id ? String(mat.unit_id) : "")
    setEditTopicId(mat.topic_id ? String(mat.topic_id) : "")
  }

  const inspectHitInPreview = (hit: StudyMaterialSearchHit) => {
    const mat = materials.find((m) => m.id === hit.material_id)
    if (!mat) return
    setPreviewMaterial(mat)
    setHighlightPassageIdx(hit.passage_index)
  }

  const renderStatusBadge = (mat: StudyMaterial) => {
    if (mat.processing_status === "ready") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-500/12 text-emerald-700 dark:text-emerald-300">
          <CheckCircle2 className="h-3 w-3" />
          Ready
        </span>
      )
    }
    if (mat.processing_status === "ready_with_warnings") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300">
          <AlertTriangle className="h-3 w-3" />
          Ready with warnings
        </span>
      )
    }
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-rose-500/12 text-rose-700 dark:text-rose-300">
        {mat.processing_status}
      </span>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="ep-display text-xl text-[var(--text-primary)]">Study Materials &amp; Sources</h2>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Upload lecture PDFs, PowerPoint slides, and Word handouts locally. Search passages with exact page, slide, or section locators.
          </p>
        </div>
        <div className="text-[11px] text-[var(--text-muted)]">
          Local FTS5 retrieval • Zero cloud AI calls
        </div>
      </div>

      {actionError && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50/80 dark:bg-rose-950/30 px-4 py-2.5 text-xs text-rose-700 dark:text-rose-300 flex items-center justify-between gap-3">
          <span>{actionError}</span>
          <button type="button" onClick={() => setActionError(null)} className="hover:opacity-75">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {uploadNotice && (
        <div className="rounded-lg border border-emerald-300 dark:border-emerald-800 bg-emerald-50/70 dark:bg-emerald-950/30 px-4 py-2.5 text-xs text-emerald-700 dark:text-emerald-300 flex items-center justify-between gap-3">
          <span>{uploadNotice}</span>
          <button type="button" onClick={() => setUploadNotice(null)} className="hover:opacity-75">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {uploadErrors.length > 0 && (
        <div className="rounded-lg border border-amber-300 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-300 space-y-1">
          <div className="font-semibold">Some files could not be ingested:</div>
          {uploadErrors.map((e, i) => (
            <div key={i}>
              <span className="font-medium">{e.filename}:</span> {e.detail}
            </div>
          ))}
        </div>
      )}

      {/* Upload & Search Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Upload Card */}
        <section className="lg:col-span-5 ep-card p-4 space-y-3">
          <div className="flex items-center gap-2">
            <Upload className="h-4 w-4 text-[var(--accent-primary)]" />
            <h3 className="text-sm font-semibold text-[var(--text-primary)]">Add Course Sources</h3>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
              Files (.pdf, .pptx, .docx — up to 25 MB each)
            </label>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.pptx,.docx"
              onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
              className="block w-full text-xs text-[var(--text-secondary)] file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border file:border-[var(--border-hairline)] file:text-xs file:font-medium file:bg-[var(--bg-subtle)] file:text-[var(--text-primary)] hover:file:bg-[var(--bg-surface)]"
            />
            {selectedFiles.length > 0 && (
              <p className="text-[11px] text-[var(--text-muted)] mt-1">
                Selected {selectedFiles.length} file{selectedFiles.length > 1 ? "s" : ""}:{" "}
                {selectedFiles.map((f) => f.name).join(", ")}
              </p>
            )}
          </div>

          {selectedFiles.length <= 1 && (
            <div>
              <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                Source Title (optional)
              </label>
              <input
                type="text"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
                placeholder="Defaults to filename"
                className="w-full px-3 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
              />
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                Resource Type
              </label>
              <select
                value={uploadType}
                onChange={(e) => setUploadType(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
              >
                {Object.entries(RESOURCE_TYPE_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                Unit Association (optional)
              </label>
              <select
                value={uploadUnitId}
                onChange={(e) => {
                  setUploadUnitId(e.target.value)
                  setUploadTopicId("")
                }}
                className="w-full px-2.5 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] truncate"
              >
                <option value="">Course-wide (unassigned)</option>
                {units.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.title}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {uploadUnitId && uploadUnitTopics.length > 0 && (
            <div>
              <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">
                Topic Association (optional)
              </label>
              <select
                value={uploadTopicId}
                onChange={(e) => setUploadTopicId(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] truncate"
              >
                <option value="">Entire unit</option>
                {uploadUnitTopics.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title}
                  </option>
                ))}
              </select>
            </div>
          )}

          <button
            type="button"
            disabled={selectedFiles.length === 0 || uploadMutation.isPending}
            onClick={() => uploadMutation.mutate()}
            className="w-full inline-flex items-center justify-center gap-2 px-3 py-2 rounded-md text-xs font-medium bg-[var(--accent-primary)] text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] hover:opacity-90 disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5" />
            {uploadMutation.isPending ? "Extracting & Indexing..." : "Upload & Index Locally"}
          </button>
        </section>

        {/* Local Retrieval / Search Card */}
        <section className="lg:col-span-7 ep-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Search className="h-4 w-4 text-[var(--accent-primary)]" />
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                Search Course Sources
              </h3>
            </div>
            <span className="text-[11px] text-[var(--text-muted)]">
              {selectedMaterialIds.length > 0
                ? `Searching ${selectedMaterialIds.length} selected source${selectedMaterialIds.length > 1 ? "s" : ""}`
                : `Searching all ${materials.length} course source${materials.length === 1 ? "" : "s"}`}
            </span>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (searchQuery.trim()) searchMutation.mutate()
            }}
            className="flex flex-col sm:flex-row gap-2"
          >
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search concepts, formulas, algorithms, or keywords (e.g. Fractional Knapsack, NVIC)..."
              className="flex-1 px-3 py-2 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
            />
            <button
              type="submit"
              disabled={!searchQuery.trim() || searchMutation.isPending || materials.length === 0}
              className="px-4 py-2 rounded-md text-xs font-medium bg-[var(--accent-primary)] text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] hover:opacity-90 disabled:opacity-50"
            >
              {searchMutation.isPending ? "Searching..." : "Search Passages"}
            </button>
          </form>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <select
              value={searchUnitId}
              onChange={(e) => setSearchUnitId(e.target.value)}
              className="px-2.5 py-1 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] max-w-[240px] truncate"
            >
              <option value="">All units (no unit boost)</option>
              {units.map((u) => (
                <option key={u.id} value={u.id}>
                  Boost: {u.title}
                </option>
              ))}
            </select>
            {searchUnitId && (
              <label className="inline-flex items-center gap-1.5 text-[11px] text-[var(--text-secondary)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={strictUnitFilter}
                  onChange={(e) => setStrictUnitFilter(e.target.checked)}
                />
                Restrict strictly to this unit
              </label>
            )}
          </div>

          {/* Search Results */}
          {searchResults && (
            <div className="space-y-2.5 pt-2 border-t border-[var(--border-hairline)]">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                <span>
                  {searchResults.results.length} matching passage{searchResults.results.length === 1 ? "" : "s"} • ~
                  {searchResults.total_estimated_tokens} tokens
                </span>
                <span>Engine: {searchResults.retrieval_engine}</span>
              </div>

              {searchResults.results.length === 0 ? (
                <p className="text-xs text-[var(--text-secondary)] py-3">
                  {searchResults.insufficiency_reason || "No matching passages found."}
                </p>
              ) : (
                <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
                  {searchResults.results.map((hit) => (
                    <div
                      key={hit.citation_id}
                      className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-3 space-y-1.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                          <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[var(--bg-surface)] border border-[var(--border-hairline)] text-[var(--text-secondary)]">
                            {hit.citation_id}
                          </span>
                          <span className="font-semibold text-[var(--text-primary)]">{hit.material_title}</span>
                          <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-[var(--accent-primary)]/10 text-[var(--accent-primary)]">
                            {hit.locator_label}
                          </span>
                        </div>
                        <span className="text-[11px] text-[var(--text-muted)]">
                          Score {hit.score.toFixed(2)} • ~{hit.estimated_tokens} tok
                        </span>
                      </div>

                      <p className="text-xs text-[var(--text-primary)] whitespace-pre-wrap leading-relaxed line-clamp-5">
                        {hit.content}
                      </p>

                      {hit.speaker_notes && (
                        <p className="text-[11px] text-[var(--text-secondary)] bg-[var(--bg-surface)] px-2.5 py-1.5 rounded border border-[var(--border-hairline)]">
                          <span className="font-medium">Speaker notes:</span> {hit.speaker_notes}
                        </p>
                      )}

                      {hit.has_non_text_content && hit.non_text_note && (
                        <p className="text-[11px] text-amber-700 dark:text-amber-300 flex items-center gap-1">
                          <ImageIcon className="h-3 w-3 shrink-0" />
                          {hit.non_text_note}
                        </p>
                      )}

                      <div className="flex items-center gap-3 pt-1">
                        <button
                          type="button"
                          onClick={() => inspectHitInPreview(hit)}
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--accent-primary)] hover:underline"
                        >
                          <Eye className="h-3 w-3" />
                          Inspect in Preview
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            const mat = materials.find((m) => m.id === hit.material_id)
                            if (mat) studyMaterialsApi.openOrDownloadFile(mat, false).catch((e) => setActionError(e.message))
                          }}
                          className="inline-flex items-center gap-1 text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        >
                          <ExternalLink className="h-3 w-3" />
                          Open Original ({hit.locator_label})
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {/* Source Library */}
      <section className="ep-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">
            Course Source Library ({materials.length})
          </h3>
          {selectedMaterialIds.length > 0 && (
            <button
              type="button"
              onClick={() => setSelectedMaterialIds([])}
              className="text-[11px] text-[var(--accent-primary)] hover:underline"
            >
              Clear source selection ({selectedMaterialIds.length})
            </button>
          )}
        </div>

        {isLoading ? (
          <div className="py-8 text-center text-xs text-[var(--text-muted)]">Loading study materials...</div>
        ) : materials.length === 0 ? (
          <div className="py-10 text-center space-y-2">
            <FolderOpen className="h-8 w-8 mx-auto text-[var(--text-muted)]" />
            <p className="text-sm font-medium text-[var(--text-primary)]">No study materials uploaded yet</p>
            <p className="text-xs text-[var(--text-secondary)] max-w-md mx-auto">
              Upload professor lecture slides (.pptx), handouts (.docx), or textbook/note PDFs (.pdf) above to browse extracted pages and search passages locally.
            </p>
          </div>
        ) : (
          <div className="space-y-2.5">
            {materials.map((mat) => {
              const isSelected = selectedMaterialIds.includes(mat.id)
              return (
                <div
                  key={mat.id}
                  className={`rounded-lg border p-3.5 transition-colors ${
                    isSelected
                      ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/5"
                      : "border-[var(--border-hairline)] bg-[var(--bg-surface)]"
                  }`}
                >
                  <div className="flex flex-col md:flex-row md:items-start justify-between gap-3">
                    <div className="flex items-start gap-3 min-w-0">
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => toggleMaterialSelection(mat.id)}
                        title="Select source for retrieval"
                        className="mt-1 shrink-0"
                      />
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <FileText className="h-4 w-4 text-[var(--text-muted)] shrink-0" />
                          <span className="text-sm font-semibold text-[var(--text-primary)] truncate">
                            {mat.title}
                          </span>
                          {renderStatusBadge(mat)}
                          <span className="text-[11px] px-2 py-0.5 rounded bg-[var(--bg-subtle)] text-[var(--text-secondary)]">
                            {RESOURCE_TYPE_LABELS[mat.resource_type] || mat.resource_type}
                          </span>
                          {mat.unit_id && unitNameById.has(mat.unit_id) && (
                            <span className="text-[11px] px-2 py-0.5 rounded bg-[var(--bg-subtle)] text-[var(--text-secondary)] truncate max-w-[220px]">
                              {unitNameById.get(mat.unit_id)}
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[var(--text-muted)]">
                          <span>{mat.original_filename}</span>
                          <span>{formatBytes(mat.file_size_bytes)}</span>
                          {mat.page_or_slide_count > 0 && (
                            <span>
                              {mat.page_or_slide_count} {mat.file_ext === ".pptx" ? "slides" : "pages"}
                            </span>
                          )}
                          <span>{mat.passage_count} passages</span>
                          {mat.non_text_count > 0 && (
                            <span className="text-amber-700 dark:text-amber-300">
                              {mat.non_text_count} visual/low-text locator{mat.non_text_count > 1 ? "s" : ""}
                            </span>
                          )}
                        </div>

                        {mat.warnings.length > 0 && (
                          <div className="text-[11px] text-amber-700 dark:text-amber-300 space-y-0.5 pt-0.5">
                            {mat.warnings.map((w, idx) => (
                              <div key={idx}>• {w}</div>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() => {
                          setPreviewMaterial(mat)
                          setHighlightPassageIdx(null)
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-[var(--border-hairline)] text-xs text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Preview
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          studyMaterialsApi.openOrDownloadFile(mat, false).catch((e) => setActionError(e.message))
                        }
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-[var(--border-hairline)] text-xs text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                        title="Open original file"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        Open
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          studyMaterialsApi.openOrDownloadFile(mat, true).catch((e) => setActionError(e.message))
                        }
                        className="inline-flex items-center gap-1 px-2 py-1.5 rounded-md border border-[var(--border-hairline)] text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                        title="Download original file"
                      >
                        <Download className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => openEditModal(mat)}
                        className="inline-flex items-center gap-1 px-2 py-1.5 rounded-md border border-[var(--border-hairline)] text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                        title="Edit metadata"
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={reindexMutation.isPending}
                        onClick={() => reindexMutation.mutate(mat.id)}
                        className="inline-flex items-center gap-1 px-2 py-1.5 rounded-md border border-[var(--border-hairline)] text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                        title="Re-extract & re-index"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(mat)}
                        className="inline-flex items-center gap-1 px-2 py-1.5 rounded-md border border-[var(--border-hairline)] text-xs text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/30"
                        title="Delete source"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>

      {/* Extracted Passages Preview Modal/Panel */}
      {previewMaterial && (
        <section className="ep-card p-4 space-y-3 border-[var(--accent-primary)]/40">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-2.5">
            <div>
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                Extracted Content Preview: {previewMaterial.title}
              </h3>
              <p className="text-[11px] text-[var(--text-muted)]">
                {previewMaterial.original_filename} • {previewPassages.length} extracted passage
                {previewPassages.length === 1 ? "" : "s"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  studyMaterialsApi.openOrDownloadFile(previewMaterial, false).catch((e) => setActionError(e.message))
                }
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-[var(--border-hairline)] text-xs text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Open Original
              </button>
              <button
                type="button"
                onClick={() => setPreviewMaterial(null)}
                className="p-1 rounded hover:bg-[var(--bg-subtle)] text-[var(--text-muted)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {isLoadingPassages ? (
            <div className="py-6 text-center text-xs text-[var(--text-muted)]">Loading extracted passages...</div>
          ) : (
            <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
              {previewPassages.map((p: StudyMaterialPassage) => {
                const isHit = highlightPassageIdx === p.passage_index
                return (
                  <div
                    key={p.id}
                    className={`rounded-lg border p-3 space-y-1.5 ${
                      isHit
                        ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/8"
                        : "border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="font-semibold text-[var(--accent-primary)]">{p.locator_label}</span>
                      <span className="text-[var(--text-muted)]">
                        Passage #{p.passage_index} • ~{p.estimated_tokens} tokens
                      </span>
                    </div>
                    <p className="text-xs text-[var(--text-primary)] whitespace-pre-wrap leading-relaxed">
                      {p.content}
                    </p>
                    {p.speaker_notes && (
                      <p className="text-[11px] text-[var(--text-secondary)] bg-[var(--bg-surface)] px-2.5 py-1.5 rounded border border-[var(--border-hairline)]">
                        <span className="font-medium">Speaker notes:</span> {p.speaker_notes}
                      </p>
                    )}
                    {p.has_non_text_content && p.non_text_note && (
                      <p className="text-[11px] text-amber-700 dark:text-amber-300 flex items-center gap-1">
                        <ImageIcon className="h-3 w-3 shrink-0" />
                        {p.non_text_note}
                      </p>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>
      )}

      {/* Edit Metadata Dialog */}
      {editingMaterial && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="ep-card w-full max-w-md p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">Edit Source Metadata</h3>
              <button type="button" onClick={() => setEditingMaterial(null)} className="text-[var(--text-muted)]">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">Title</label>
                <input
                  type="text"
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  className="w-full px-3 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">Resource Type</label>
                <select
                  value={editType}
                  onChange={(e) => setEditType(e.target.value)}
                  className="w-full px-2.5 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
                >
                  {Object.entries(RESOURCE_TYPE_LABELS).map(([k, label]) => (
                    <option key={k} value={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">Unit</label>
                <select
                  value={editUnitId}
                  onChange={(e) => {
                    setEditUnitId(e.target.value)
                    setEditTopicId("")
                  }}
                  className="w-full px-2.5 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
                >
                  <option value="">Course-wide (unassigned)</option>
                  {units.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.title}
                    </option>
                  ))}
                </select>
              </div>
              {editUnitId && editUnitTopics.length > 0 && (
                <div>
                  <label className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">Topic</label>
                  <select
                    value={editTopicId}
                    onChange={(e) => setEditTopicId(e.target.value)}
                    className="w-full px-2.5 py-1.5 text-xs rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
                  >
                    <option value="">Entire unit</option>
                    {editUnitTopics.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.title}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingMaterial(null)}
                className="px-3 py-1.5 rounded-md border border-[var(--border-hairline)] text-xs text-[var(--text-secondary)]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!editTitle.trim() || updateMutation.isPending}
                onClick={() => updateMutation.mutate()}
                className="px-3 py-1.5 rounded-md bg-[var(--accent-primary)] text-[var(--accent-ink)] hover:bg-[var(--accent-hover)] text-xs font-medium disabled:opacity-50"
              >
                {updateMutation.isPending ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Confirmation */}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Study Material"
        resourceName={deleteTarget ? `${deleteTarget.title} (${deleteTarget.original_filename})` : ""}
        description="This permanently deletes the uploaded file, its extracted passages, and its local search index."
        confirmLabel="Delete Source"
        isPending={deleteMutation.isPending}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id)
        }}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  )
}
