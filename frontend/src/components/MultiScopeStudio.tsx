import React, { useEffect, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { SubjectDetail } from "@/types"
import {
  studyGuidesApi,
  type DetailLevel,
  type GenerationPreviewResponse,
  type MaterialType,
  type ReuseStrategy,
  type ScopeType,
  type StudyGuideCreateRequest,
  type StudyGuideSectionContent,
  type StudyGuideSectionRead,
  type StudyGuideSummaryRead,
  type StudyPurpose,
} from "@/api/studyGuides"
import { apiRequest } from "@/api/client"
import { ProvenanceBadge } from "@/components/ProvenanceBadge"
import { ConfirmDialog } from "@/components/ConfirmDialog"
import { RichAcademicContent } from "@/components/RichAcademicContent"
import type { GroundingMode } from "@/api/studyMaterials"
import { SourceGroundingSelector } from "@/features/study-materials/SourceGroundingSelector"
import { SourceCitationsBar } from "@/features/study-materials/SourceCitationsBar"
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Edit3,
  Eye,
  Layers,
  Loader2,
  MessageSquare,
  Play,
  Printer,
  RotateCcw,
  Save,
  Search,
  Send,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react"

interface MultiScopeStudioProps {
  subject: SubjectDetail
  materialType: MaterialType
  initialScope?: ScopeType
  initialUnitId?: number | null
  onUnitChange?: (unitId: number) => void
  onNavigateToNotes?: () => void
  onNavigateToRevision?: () => void
  onOpenSingleTopic?: (topicId?: number) => void
}

const LEARN_PRIMARY_PURPOSES: { id: StudyPurpose; label: string; desc: string }[] = [
  { id: "learn_from_scratch", label: "From scratch", desc: "Build intuition step-by-step" },
  { id: "exam_prep", label: "Exam preparation", desc: "Worked examples & key proofs" },
  { id: "quick_revision", label: "Simple explanation", desc: "Clear, concise plain language" },
]

const NOTES_PRIMARY_PURPOSES: { id: StudyPurpose; label: string; desc: string }[] = [
  { id: "exam_prep", label: "Exam-oriented", desc: "Tables, key answers & marks focus" },
  { id: "learn_from_scratch", label: "Detailed", desc: "Complete derivations & definitions" },
  { id: "quick_revision", label: "Short", desc: "Compact last-day summary" },
]

const EXTRA_PURPOSES: { id: StudyPurpose; label: string }[] = [
  { id: "problem_solving", label: "Problem Solving" },
  { id: "custom", label: "Custom" },
]

function formatGuideDisplayTitle(rawTitle: string, subjectName: string): string {
  let t = rawTitle.trim()
  if (subjectName && t.toLowerCase().startsWith(subjectName.toLowerCase())) {
    t = t.slice(subjectName.length).replace(/^\s*[—\-:]\s*/, "").trim()
  }
  t = t.replace(/^(Unit|Entire Course):\s*/i, "").trim()
  return t || rawTitle
}

function formatScopeSummary(scopeType: string, completed: number, total: number): string {
  const scopeLabel =
    scopeType === "unit"
      ? "Entire Unit"
      : scopeType === "subject"
      ? "Entire Course"
      : scopeType === "multi_topic"
      ? "Selected Topics"
      : "Single Topic"
  const secLabel = total === 1 ? "section" : "sections"
  return `${scopeLabel} · ${completed} of ${total} ${secLabel}`
}

const TIME_PRESETS: { value: number | null; label: string }[] = [
  { value: null, label: "No limit" },
  { value: 15, label: "15 min" },
  { value: 30, label: "30 min" },
  { value: 60, label: "1 hour" },
  { value: 120, label: "2 hours" },
]

export const MultiScopeStudio: React.FC<MultiScopeStudioProps> = ({
  subject,
  materialType,
  initialScope = "unit",
  initialUnitId,
  onUnitChange,
  onNavigateToNotes,
  onNavigateToRevision,
  onOpenSingleTopic,
}) => {
  const queryClient = useQueryClient()
  const allTopics = subject.units.flatMap((u) => u.topics.map((t) => ({ ...t, unitTitle: u.title })))
  const resolvedDefaultUnitId =
    (initialUnitId && subject.units.some((u) => u.id === initialUnitId) ? initialUnitId : null) ??
    subject.units[0]?.id ??
    0

  const [viewMode, setViewMode] = useState<"builder" | "library" | "reader">("builder")
  const [userChoseBuilder, setUserChoseBuilder] = useState(false)
  const [tocOpen, setTocOpen] = useState(true)
  const [scopeType, setScopeType] = useState<ScopeType>(initialScope)
  const [selectedUnitId, setSelectedUnitId] = useState<number>(resolvedDefaultUnitId)
  const [selectedTopicIds, setSelectedTopicIds] = useState<number[]>(
    allTopics.slice(0, 2).map((t) => t.id)
  )
  const [studyPurpose, setStudyPurpose] = useState<StudyPurpose>(
    materialType === "notes_guide" ? "exam_prep" : "learn_from_scratch"
  )
  const [detailLevel, setDetailLevel] = useState<DetailLevel>("standard")
  const [studyTimeMinutes, setStudyTimeMinutes] = useState<number | null>(null)
  const [customTimeText, setCustomTimeText] = useState("")
  const [customInstruction, setCustomInstruction] = useState("")
  const [reuseStrategy, setReuseStrategy] = useState<ReuseStrategy>("reuse_compatible")
  const [groundingMode, setGroundingMode] = useState<GroundingMode>("syllabus_only")
  const [selectedMaterialIds, setSelectedMaterialIds] = useState<number[]>([])
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [previewData, setPreviewData] = useState<GenerationPreviewResponse | null>(null)
  const [showDiagnostics, setShowDiagnostics] = useState(false)

  const [activeGuideId, setActiveGuideId] = useState<number | null>(null)
  const [searchQuery, setSearchQuery] = useState("")
  const [editingSectionId, setEditingSectionId] = useState<number | null>(null)
  const [draftSectionContent, setDraftSectionContent] = useState<StudyGuideSectionContent | null>(null)
  const [followUpSectionId, setFollowUpSectionId] = useState<number | null>(null)
  const [followUpText, setFollowUpText] = useState("")
  const [deleteGuideTarget, setDeleteGuideTarget] = useState<{ id: number; title: string } | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const { data: savedGuides = [], isFetched: guidesFetched } = useQuery({
    queryKey: ["studyGuides", subject.id, materialType],
    queryFn: () => studyGuidesApi.listGuides(subject.id, materialType),
  })

  // Sync external initialUnitId (e.g. from Overview unit button or shared unitContextStore)
  useEffect(() => {
    if (initialUnitId && subject.units.some((u) => u.id === initialUnitId) && initialUnitId !== selectedUnitId) {
      setSelectedUnitId(initialUnitId)
      setScopeType("unit")
      setUserChoseBuilder(false)
      setActiveGuideId(null)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialUnitId])

  const { data: aiStatus } = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => apiRequest<{ is_mock: boolean; mode?: string }>("/system/ai-status"),
    staleTime: 30_000,
  })

  const selectedUnitObj = subject.units.find((u) => u.id === selectedUnitId)
  const isLiveSession = aiStatus ? !aiStatus.is_mock : false
  const guideMatchesUnit = (g: StudyGuideSummaryRead, unitId: number, unitTitle: string): boolean => {
    if (g.unit_ids && g.unit_ids.length > 0) {
      return g.unit_ids.includes(unitId)
    }
    return g.title.includes(unitTitle) || subject.units.length === 1
  }
  const matchingUnitGuide =
    scopeType === "unit" && selectedUnitObj
      ? savedGuides.find(
          (g) =>
            (g.scope_type === "unit" || (g.unit_ids?.length === 1 && g.unit_ids[0] === selectedUnitObj.id)) &&
            g.completed_sections > 0 &&
            (!isLiveSession || g.provenance !== "mock") &&
            guideMatchesUnit(g, selectedUnitObj.id, selectedUnitObj.title)
        ) ?? null
      : scopeType === "subject"
      ? savedGuides.find(
          (g) =>
            g.scope_type === "subject" &&
            g.completed_sections > 0 &&
            (!isLiveSession || g.provenance !== "mock")
        ) ?? null
      : null

  // Saved-first auto-open when entering or switching to a unit; never leave an unrelated unit's guide open
  useEffect(() => {
    if (!guidesFetched || userChoseBuilder || viewMode === "library") return
    if (matchingUnitGuide) {
      if (activeGuideId !== matchingUnitGuide.id) {
        setActiveGuideId(matchingUnitGuide.id)
        setViewMode("reader")
      }
    } else if (activeGuideId !== null) {
      const currentSummary = savedGuides.find((g) => g.id === activeGuideId)
      const belongsToSelected =
        currentSummary &&
        selectedUnitObj &&
        guideMatchesUnit(currentSummary, selectedUnitObj.id, selectedUnitObj.title)
      if (!belongsToSelected) {
        setActiveGuideId(null)
        setViewMode("builder")
      }
    } else if (viewMode === "reader") {
      setViewMode("builder")
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [guidesFetched, selectedUnitId, scopeType, matchingUnitGuide?.id])

  const { data: activeGuide, isLoading: isGuideLoading } = useQuery({
    queryKey: ["studyGuide", activeGuideId],
    queryFn: () => studyGuidesApi.getGuide(activeGuideId!),
    enabled: activeGuideId !== null && viewMode === "reader",
  })

  const { data: messages = [] } = useQuery({
    queryKey: ["studyGuideMessages", activeGuideId],
    queryFn: () => studyGuidesApi.listMessages(activeGuideId!),
    enabled: activeGuideId !== null && viewMode === "reader",
  })

  const buildRequest = (): StudyGuideCreateRequest => {
    const resolvedTime =
      customTimeText.trim() && !isNaN(Number(customTimeText))
        ? Math.max(5, Math.min(600, Number(customTimeText)))
        : studyTimeMinutes
    return {
      subject_id: subject.id,
      material_type: materialType,
      scope: {
        scope_type: scopeType,
        unit_id: scopeType === "unit" ? selectedUnitId : null,
        topic_ids:
          scopeType === "multi_topic"
            ? selectedTopicIds
            : scopeType === "single_topic"
            ? selectedTopicIds.slice(0, 1)
            : [],
        exclude_supplementary: true,
      },
      study_purpose: studyPurpose,
      format_or_mode:
        studyPurpose === "quick_revision"
          ? "concise"
          : studyPurpose === "exam_prep"
          ? "exam_oriented"
          : "detailed",
      detail_level: detailLevel,
      study_time_minutes: resolvedTime,
      custom_instruction: customInstruction.trim() || null,
      reuse_strategy: reuseStrategy,
      grounding_mode: groundingMode,
      selected_material_ids: groundingMode === "syllabus_only" ? null : selectedMaterialIds,
    }
  }

  const previewMutation = useMutation({
    mutationFn: () => studyGuidesApi.previewPlan(buildRequest()),
    onSuccess: (res) => {
      setErrorMsg(null)
      setPreviewData(res)
    },
    onError: (err: Error) => setErrorMsg(err.message),
  })

  const generateMutation = useMutation({
    mutationFn: () => studyGuidesApi.generateGuide(buildRequest()),
    onSuccess: (guide) => {
      setErrorMsg(null)
      setPreviewData(null)
      setActiveGuideId(guide.id)
      setViewMode("reader")
      queryClient.invalidateQueries({ queryKey: ["studyGuides", subject.id, materialType] })
      queryClient.setQueryData(["studyGuide", guide.id], guide)
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
    },
    onError: (err: Error) => setErrorMsg(err.message),
  })

  const resumeMutation = useMutation({
    mutationFn: (gid: number) => studyGuidesApi.resumeGuide(gid),
    onSuccess: (guide) => {
      queryClient.setQueryData(["studyGuide", guide.id], guide)
      queryClient.invalidateQueries({ queryKey: ["studyGuides", subject.id, materialType] })
    },
    onError: (err: Error) => setErrorMsg(err.message),
  })

  const cancelMutation = useMutation({
    mutationFn: (gid: number) => studyGuidesApi.cancelGuide(gid),
    onSuccess: (guide) => {
      queryClient.setQueryData(["studyGuide", guide.id], guide)
      queryClient.invalidateQueries({ queryKey: ["studyGuides", subject.id, materialType] })
    },
  })

  const saveSectionMutation = useMutation({
    mutationFn: ({ secId, content }: { secId: number; content: StudyGuideSectionContent }) =>
      studyGuidesApi.updateSection(activeGuideId!, secId, { content }),
    onSuccess: () => {
      setEditingSectionId(null)
      setDraftSectionContent(null)
      queryClient.invalidateQueries({ queryKey: ["studyGuide", activeGuideId] })
      queryClient.invalidateQueries({ queryKey: ["studyGuides", subject.id, materialType] })
    },
  })

  const regenSectionMutation = useMutation({
    mutationFn: (secId: number) => studyGuidesApi.regenerateSection(activeGuideId!, secId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["studyGuide", activeGuideId] })
    },
  })

  const deleteGuideMutation = useMutation({
    mutationFn: (gid: number) => studyGuidesApi.deleteGuide(gid),
    onSuccess: () => {
      setDeleteGuideTarget(null)
      if (activeGuideId === deleteGuideTarget?.id) {
        setActiveGuideId(null)
        setViewMode("library")
      }
      queryClient.invalidateQueries({ queryKey: ["studyGuides", subject.id, materialType] })
    },
  })

  const followUpMutation = useMutation({
    mutationFn: (payload: { question: string; action_type?: string }) =>
      studyGuidesApi.askFollowUp(activeGuideId!, {
        section_id: followUpSectionId,
        question: payload.question,
        action_type: payload.action_type || "follow_up",
      }),
    onSuccess: () => {
      setFollowUpText("")
      queryClient.invalidateQueries({ queryKey: ["studyGuideMessages", activeGuideId] })
    },
  })

  const toggleTopicPick = (tid: number) => {
    setSelectedTopicIds((prev) =>
      prev.includes(tid) ? prev.filter((id) => id !== tid) : [...prev, tid]
    )
  }

  const startEditingSection = (sec: StudyGuideSectionRead) => {
    if (!sec.content) return
    setEditingSectionId(sec.id)
    setDraftSectionContent(JSON.parse(JSON.stringify(sec.content)))
  }

  const visibleSections = (activeGuide?.sections || []).filter((s) => {
    if (!searchQuery.trim()) return true
    const q = searchQuery.toLowerCase()
    return (
      s.title.toLowerCase().includes(q) ||
      s.unit_title.toLowerCase().includes(q) ||
      JSON.stringify(s.content || {}).toLowerCase().includes(q)
    )
  })

  return (
    <div className="space-y-5">
      {/* Studio Sub-Navigation + Persistent Unit/Scope Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-[var(--border-hairline)] pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex bg-[var(--bg-subtle)] p-1 rounded-lg border border-[var(--border-hairline)]">
            {activeGuide && (
              <button
                type="button"
                onClick={() => {
                  setUserChoseBuilder(false)
                  setViewMode("reader")
                }}
                className={`px-3 py-1.5 rounded-md text-xs font-medium transition cursor-pointer ${
                  viewMode === "reader"
                    ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs font-semibold"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                Active {materialType === "notes_guide" ? "Notes" : "Guide"}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setUserChoseBuilder(true)
                setViewMode("builder")
              }}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition cursor-pointer ${
                viewMode === "builder"
                  ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs font-semibold"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              + New {materialType === "notes_guide" ? "Notes" : "Guide"}
            </button>
            <button
              type="button"
              onClick={() => setViewMode("library")}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition cursor-pointer ${
                viewMode === "library"
                  ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs font-semibold"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              Saved ({savedGuides.length})
            </button>
          </div>

          {subject.units.length > 0 && (
            <select
              aria-label="Active unit"
              value={selectedUnitId}
              onChange={(e) => {
                const nextId = Number(e.target.value)
                setSelectedUnitId(nextId)
                setScopeType("unit")
                setUserChoseBuilder(false)
                setActiveGuideId(null)
                onUnitChange?.(nextId)
                setPreviewData(null)
              }}
              className="ep-input text-xs py-1.5 px-2.5 w-auto max-w-[240px]"
            >
              {subject.units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.title}
                </option>
              ))}
            </select>
          )}
        </div>
        {onOpenSingleTopic && (
          <button
            type="button"
            onClick={() => onOpenSingleTopic()}
            className="text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--accent-primary)] underline cursor-pointer"
          >
            Single-Topic {materialType === "notes_guide" ? "Notes" : "Learn"}
          </button>
        )}
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="p-3.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-[var(--status-danger)] flex items-start gap-2"
        >
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* VIEW 1: PROGRESSIVE GENERATION BUILDER */}
      {viewMode === "builder" && (
        <div className="ep-panel p-5 space-y-5">
          {matchingUnitGuide && (
            <div
              className="rounded-lg border p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              style={{ backgroundColor: "var(--accent-soft)", borderColor: "var(--border-hairline)" }}
            >
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
                  Saved {materialType === "notes_guide" ? "Notes" : "Guide"} Available
                </div>
                <div className="text-xs sm:text-sm font-medium text-[var(--text-primary)] truncate">
                  {matchingUnitGuide.title} ({matchingUnitGuide.completed_sections}/{matchingUnitGuide.total_sections} sections)
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setUserChoseBuilder(false)
                  setActiveGuideId(matchingUnitGuide.id)
                  setViewMode("reader")
                }}
                className="ep-btn-primary text-xs shrink-0"
              >
                Open Saved
              </button>
            </div>
          )}

          <div className="space-y-2">
            <label className="text-xs font-semibold text-[var(--text-secondary)] uppercase tracking-wider block">
              1. Scope
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {(
                [
                  { id: "unit", label: "Entire Unit" },
                  { id: "subject", label: "Entire Course" },
                  { id: "multi_topic", label: "Selected Topics" },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    setScopeType(opt.id)
                    setPreviewData(null)
                  }}
                  className={`px-3 py-2 rounded-lg border text-xs font-medium transition cursor-pointer ${
                    scopeType === opt.id
                      ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)] font-semibold"
                      : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:bg-[var(--bg-hover)]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {scopeType === "unit" && (
              <select
                aria-label="Select syllabus unit"
                value={selectedUnitId}
                onChange={(e) => {
                  const nextId = Number(e.target.value)
                  setSelectedUnitId(nextId)
                  onUnitChange?.(nextId)
                  setPreviewData(null)
                }}
                className="ep-input w-full text-xs mt-2"
              >
                {subject.units.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.title} ({u.topics.length} topics)
                  </option>
                ))}
              </select>
            )}

            {scopeType === "multi_topic" && (
              <div className="ep-panel p-3 max-h-48 overflow-y-auto space-y-2 bg-[var(--bg-subtle)]/40 mt-2">
                {subject.units.map((u) => (
                  <div key={u.id} className="space-y-1">
                    <div className="text-[11px] font-semibold text-[var(--text-muted)]">
                      {u.title}
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-1">
                      {u.topics.map((t) => (
                        <label
                          key={t.id}
                          className="flex items-center gap-2 text-xs text-[var(--text-primary)] cursor-pointer py-0.5"
                        >
                          <input
                            type="checkbox"
                            checked={selectedTopicIds.includes(t.id)}
                            onChange={() => {
                              toggleTopicPick(t.id)
                              setPreviewData(null)
                            }}
                          />
                          <span className="truncate">{t.title}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {scopeType === "subject" && (
              <div className="text-xs text-[var(--text-secondary)] bg-[var(--bg-subtle)]/50 rounded-lg p-3 border border-[var(--border-hairline)] mt-2">
                Covers all {subject.units.length} theory unit(s) and {allTopics.length} topic(s) in syllabus order (supplementary sections excluded).
              </div>
            )}
          </div>

          {/* 2. Study / Note Style */}
          <div className="space-y-2">
            <label className="text-xs font-semibold text-[var(--text-secondary)] uppercase tracking-wider block">
              2. {materialType === "notes_guide" ? "Note Style" : "Learning Style"}
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {(materialType === "notes_guide" ? NOTES_PRIMARY_PURPOSES : LEARN_PRIMARY_PURPOSES).map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setStudyPurpose(p.id)
                    setPreviewData(null)
                  }}
                  className={`p-3 rounded-lg border text-left transition cursor-pointer ${
                    studyPurpose === p.id
                      ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]"
                      : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:bg-[var(--bg-hover)]"
                  }`}
                >
                  <div className="text-xs font-semibold text-[var(--text-primary)]">{p.label}</div>
                  <div className="text-[11.5px] text-[var(--text-secondary)] mt-0.5">{p.desc}</div>
                </button>
              ))}
            </div>
            {showAdvanced && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {EXTRA_PURPOSES.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => {
                      setStudyPurpose(p.id)
                      setPreviewData(null)
                    }}
                    className={`px-3 py-1 rounded-lg border text-xs font-medium transition cursor-pointer ${
                      studyPurpose === p.id
                        ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)] font-semibold"
                        : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)]"
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Progressive Disclosure: Optional Time, Custom Instructions & Advanced */}
          <div>
            <button
              type="button"
              onClick={() => setShowAdvanced((s) => !s)}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--accent-primary)] hover:underline"
            >
              {showAdvanced ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
              <span>Study Time, Custom Instructions &amp; Reuse Options</span>
            </button>

            {showAdvanced && (
              <div className="mt-3 pt-3 border-t border-[var(--border-hairline)] space-y-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-[var(--text-secondary)] flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5" />
                    <span>Available Study Time (Optional content-depth preference)</span>
                  </label>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {TIME_PRESETS.map((tp) => (
                      <button
                        key={String(tp.value)}
                        type="button"
                        onClick={() => {
                          setStudyTimeMinutes(tp.value)
                          setCustomTimeText("")
                          setPreviewData(null)
                        }}
                        className={`px-2.5 py-1 rounded-md border text-[11px] font-medium ${
                          studyTimeMinutes === tp.value && !customTimeText
                            ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]"
                            : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)]"
                        }`}
                      >
                        {tp.label}
                      </button>
                    ))}
                    <input
                      type="number"
                      min={5}
                      max={600}
                      placeholder="Custom min"
                      value={customTimeText}
                      onChange={(e) => {
                        setCustomTimeText(e.target.value)
                        setPreviewData(null)
                      }}
                      className="ep-input w-24 text-[11px] py-1"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="multi-custom-instr" className="text-xs font-medium text-[var(--text-secondary)] block">
                    Custom Instructions (Optional)
                  </label>
                  <input
                    id="multi-custom-instr"
                    type="text"
                    value={customInstruction}
                    onChange={(e) => {
                      setCustomInstruction(e.target.value)
                      setPreviewData(null)
                    }}
                    placeholder="e.g. Include step-by-step numerical examples and 5-mark exam answers..."
                    className="ep-input w-full text-xs"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs font-medium text-[var(--text-secondary)] block mb-1">
                      Detail Level
                    </label>
                    <select
                      value={detailLevel}
                      onChange={(e) => setDetailLevel(e.target.value as DetailLevel)}
                      className="ep-input w-full text-xs"
                    >
                      <option value="concise">Concise</option>
                      <option value="standard">Standard</option>
                      <option value="comprehensive">Comprehensive</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-xs font-medium text-[var(--text-secondary)] block mb-1">
                      Saved Material Handling
                    </label>
                    <select
                      value={reuseStrategy}
                      onChange={(e) => setReuseStrategy(e.target.value as ReuseStrategy)}
                      className="ep-input w-full text-xs"
                    >
                      <option value="reuse_compatible">Reuse compatible saved material</option>
                      <option value="generate_missing">Generate missing sections only</option>
                      <option value="regenerate_all">Regenerate all selected sections</option>
                    </select>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Generation Preview */}
          {previewData && (
            <div className="rounded-xl border border-[var(--accent-primary)]/30 bg-[var(--accent-soft)]/50 p-4 space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[var(--text-primary)]">
                  Generation Plan: {previewData.scope_summary}
                </span>
                <button
                  type="button"
                  onClick={() => setShowDiagnostics((d) => !d)}
                  className="text-[11px] text-[var(--accent-primary)] underline"
                >
                  {showDiagnostics ? "Hide details" : "Plan details"}
                </button>
              </div>
              <p className="text-[var(--text-secondary)]">{previewData.time_adaptation_note}</p>
              <div className="flex flex-wrap gap-3 text-[11px] text-[var(--text-secondary)]">
                <span>Sections: {previewData.planned_sections.length}</span>
                <span>Reused: {previewData.reusable_sections_count}</span>
                <span>New generation: {previewData.new_generation_sections_count}</span>
                <span className="font-semibold text-[var(--text-primary)]">
                  Estimated requests: ~{previewData.estimated_calls} · Estimated tokens: ~{previewData.estimated_tokens}
                </span>
                <span className={previewData.may_pause_for_quota ? "text-[var(--status-warning)] font-medium" : "text-[var(--status-success)] font-medium"}>
                  {previewData.may_pause_for_quota ? "May pause for quota (resume supported)" : "Fits remaining allowance"}
                </span>
                <span>Allowance: {previewData.usage_allowance_summary}</span>
              </div>
              {previewData.warnings.map((w, i) => (
                <div key={i} className="text-[11px] text-[var(--status-warning)]">
                  • {w}
                </div>
              ))}
              {showDiagnostics && (
                <div className="pt-2 border-t border-[var(--border-hairline)] space-y-1 text-[11px] text-[var(--text-muted)]">
                  <div>Estimated calls: ~{previewData.estimated_calls} · Conservative token estimate: ~{previewData.estimated_tokens}</div>
                  {previewData.planned_sections.map((ps) => (
                    <div key={ps.section_order}>
                      {ps.section_order}. {ps.title} [{ps.action}]
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Source Grounding Selector */}
          <SourceGroundingSelector
            subjectId={subject.id}
            unitId={scopeType === "unit" ? selectedUnitId : null}
            groundingMode={groundingMode}
            onGroundingModeChange={setGroundingMode}
            selectedMaterialIds={selectedMaterialIds}
            onSelectedMaterialIdsChange={setSelectedMaterialIds}
          />

          {/* Primary Actions */}
          <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2 border-t border-[var(--border-hairline)]">
            <button
              type="button"
              onClick={() => previewMutation.mutate()}
              disabled={previewMutation.isPending || generateMutation.isPending}
              className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs"
            >
              <Eye className="h-3.5 w-3.5" />
              <span>{previewMutation.isPending ? "Planning..." : "Preview Plan"}</span>
            </button>
            <button
              type="button"
              onClick={() => generateMutation.mutate()}
              disabled={
                generateMutation.isPending ||
                (scopeType === "multi_topic" && selectedTopicIds.length === 0)
              }
              className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
            >
              {generateMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              <span>
                {generateMutation.isPending
                  ? "Generating Sections..."
                  : `Generate ${materialType === "notes_guide" ? "Combined Notes" : "Study Guide"}`}
              </span>
            </button>
          </div>
        </div>
      )}

      {/* VIEW 2: SAVED COMBINED GUIDES LIBRARY */}
      {viewMode === "library" && (
        <div className="space-y-3">
          {savedGuides.length === 0 ? (
            <div className="ep-panel p-10 text-center space-y-2">
              <Layers className="h-8 w-8 text-[var(--text-muted)] mx-auto" />
              <div className="text-sm font-semibold text-[var(--text-primary)]">
                No combined guides saved yet
              </div>
              <p className="text-xs text-[var(--text-muted)]">
                Generate a unit, multi-topic, or full-course guide to reopen it anytime without extra AI calls.
              </p>
            </div>
          ) : (
            savedGuides.map((g) => (
              <div
                key={g.id}
                className="ep-panel p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-semibold text-[var(--text-primary)] truncate">
                      {g.title}
                    </span>
                    <span className="text-[10px] uppercase font-semibold px-2 py-0.5 rounded bg-[var(--accent-soft)] text-[var(--accent-primary)]">
                      {g.status.replace(/_/g, " ")}
                    </span>
                    {g.is_edited && (
                      <span className="text-[10px] px-2 py-0.5 rounded bg-amber-500/10 text-[var(--status-warning)]">
                        Edited
                      </span>
                    )}
                    <ProvenanceBadge
                      provenance={g.provenance}
                      provider={g.provider}
                      model={g.model}
                      status={g.status}
                      completedSections={g.completed_sections}
                    />
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">
                    {g.completed_sections}/{g.total_sections} sections · {g.study_purpose.replace(/_/g, " ")}
                    {g.study_time_minutes ? ` · ${g.study_time_minutes} min target` : ""}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => {
                      setActiveGuideId(g.id)
                      setViewMode("reader")
                    }}
                    className="ep-btn-primary text-xs px-3 py-1.5"
                  >
                    Open
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeleteGuideTarget({ id: g.id, title: g.title })}
                    className="p-1.5 rounded text-[var(--text-muted)] hover:text-[var(--status-danger)]"
                    aria-label={`Delete ${g.title}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* VIEW 3: PROGRESSIVE MULTI-SCOPE READER & EDITOR */}
      {viewMode === "reader" && (
        <div className="space-y-6">
          {isGuideLoading || !activeGuide ? (
            <div className="ep-panel p-10 text-center text-xs text-[var(--text-muted)]">
              Loading study guide...
            </div>
          ) : (
            <>
              {/* Guide Header & Controls */}
              <div className="ep-panel p-4 sm:p-5 space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-[var(--accent-soft)] text-[var(--accent-primary)]">
                        {formatScopeSummary(
                          activeGuide.scope_type,
                          activeGuide.completed_sections,
                          activeGuide.total_sections
                        )}
                      </span>
                      {activeGuide.is_edited && (
                        <span className="text-[11px] px-2 py-0.5 rounded-full bg-[var(--bg-subtle)] text-[var(--text-secondary)]">
                          Edited
                        </span>
                      )}
                      <ProvenanceBadge
                        provenance={activeGuide.provenance}
                        provider={activeGuide.provider}
                        model={activeGuide.model}
                        status={activeGuide.status}
                        completedSections={activeGuide.completed_sections}
                      />
                    </div>
                    <h2 className="ep-display text-xl sm:text-2xl text-[var(--text-primary)]">
                      {formatGuideDisplayTitle(activeGuide.title, subject.name)}
                    </h2>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap shrink-0">
                    {onNavigateToNotes && materialType === "learn_guide" && (
                      <button
                        type="button"
                        onClick={onNavigateToNotes}
                        className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs"
                      >
                        <span>Open Notes</span>
                      </button>
                    )}
                    {onNavigateToRevision && (
                      <button
                        type="button"
                        onClick={onNavigateToRevision}
                        className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs"
                      >
                        <span>Revision</span>
                      </button>
                    )}
                    {(activeGuide.status === "paused_quota" ||
                      activeGuide.status === "partially_completed" ||
                      activeGuide.status === "failed") && (
                      <button
                        type="button"
                        onClick={() => resumeMutation.mutate(activeGuide.id)}
                        disabled={resumeMutation.isPending}
                        className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
                      >
                        <Play className="h-3.5 w-3.5" />
                        <span>{resumeMutation.isPending ? "Resuming..." : "Resume Remaining"}</span>
                      </button>
                    )}
                    {activeGuide.status === "running" && (
                      <button
                        type="button"
                        onClick={() => cancelMutation.mutate(activeGuide.id)}
                        className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs text-[var(--status-danger)]"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        <span>Cancel</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => studyGuidesApi.openPrintExport(activeGuide.id)}
                      className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs"
                    >
                      <Printer className="h-3.5 w-3.5" />
                      <span>Print / PDF</span>
                    </button>
                  </div>
                </div>

                {activeGuide.latest_job?.error_message && (
                  <div className="text-xs text-[var(--status-warning)] bg-amber-500/10 border border-amber-500/25 rounded-lg px-3 py-2">
                    {activeGuide.latest_job.error_message}
                  </div>
                )}

                <SourceCitationsBar
                  subjectId={subject.id}
                  groundingMode={activeGuide.grounding_mode}
                  citations={activeGuide.citations}
                  groundingWarnings={activeGuide.grounding_warnings}
                />

                {/* Search & Collapsible Table of Contents */}
                <div className="space-y-2.5 pt-2 border-t border-[var(--border-hairline)]">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="relative flex-1 max-w-xs">
                      <Search className="h-3.5 w-3.5 text-[var(--text-muted)] absolute left-2.5 top-2.5" />
                      <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Filter sections or topics..."
                        style={{ paddingLeft: "30px" }}
                        className="ep-input text-xs py-1.5 w-full"
                      />
                    </div>
                    <button
                      type="button"
                      onClick={() => setTocOpen((o) => !o)}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer self-start sm:self-auto"
                    >
                      {tocOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                      <span>
                        Table of Contents (
                        {activeGuide.sections.reduce(
                          (acc, s) => acc + (s.content?.topic_blocks?.length || s.topic_titles?.length || 1),
                          0
                        )}
                        )
                      </span>
                    </button>
                  </div>
                  {tocOpen && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-1.5">
                      {activeGuide.sections.flatMap((s) => {
                        const blocks = s.content?.topic_blocks
                        if (blocks && blocks.length > 0) {
                          return blocks.map((blk, bi) => (
                            <a
                              key={`${s.id}-${blk.topic_id}-${bi}`}
                              href={`#guide-topic-${blk.topic_id}`}
                              className="flex items-center justify-between gap-2 text-xs px-2.5 py-1.5 rounded-md bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--accent-primary)] no-underline border border-[var(--border-hairline)]"
                            >
                              <span className="truncate">{blk.topic_title}</span>
                              <span className="shrink-0 text-[11px]">✓</span>
                            </a>
                          ))
                        }
                        if (s.topic_titles && s.topic_titles.length > 0) {
                          return s.topic_titles.map((tt, ti) => (
                            <a
                              key={`${s.id}-tt-${ti}`}
                              href={`#guide-sec-${s.id}`}
                              className="flex items-center justify-between gap-2 text-xs px-2.5 py-1.5 rounded-md bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--accent-primary)] no-underline border border-[var(--border-hairline)]"
                            >
                              <span className="truncate">{tt}</span>
                              <span className="shrink-0 text-[11px]">
                                {s.status === "failed" ? "!" : "…"}
                              </span>
                            </a>
                          ))
                        }
                        return [
                          <a
                            key={s.id}
                            href={`#guide-sec-${s.id}`}
                            className="flex items-center justify-between gap-2 text-xs px-2.5 py-1.5 rounded-md bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--accent-primary)] no-underline border border-[var(--border-hairline)]"
                          >
                            <span className="truncate">{s.title}</span>
                            <span className="shrink-0 text-[11px]">
                              {s.status === "completed" || s.status === "reused" ? "✓" : s.status === "failed" ? "!" : "…"}
                            </span>
                          </a>,
                        ]
                      })}
                    </div>
                  )}
                </div>
              </div>

              {/* Open Editorial Sections */}
              <div className="ep-prose space-y-8">
                {visibleSections.map((sec) => {
                  const isEditing = editingSectionId === sec.id && draftSectionContent
                  return (
                    <section
                      key={sec.id}
                      id={`guide-sec-${sec.id}`}
                      className="border-t border-[var(--border-hairline)] pt-6 space-y-4"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <div>
                          {(sec.status !== "completed" && sec.status !== "reused") || sec.is_edited ? (
                            <div className="flex items-center gap-2 text-[11px] text-[var(--text-muted)]">
                              {sec.status !== "completed" && sec.status !== "reused" && (
                                <span className="capitalize">{sec.status}</span>
                              )}
                              {sec.is_edited && (
                                <span className="text-[var(--status-warning)] font-medium">
                                  Edited by you
                                </span>
                              )}
                            </div>
                          ) : null}
                          <h3 className="ep-display text-xl text-[var(--text-primary)]">
                            {sec.title.replace(/\s*[—-]\s*Part\s+\d+\s*(\(\d+\s+topics?\))?/i, "").trim()}
                          </h3>
                        </div>

                        {sec.content && (
                          <div className="flex items-center gap-1.5 shrink-0">
                            {isEditing ? (
                              <>
                                <button
                                  type="button"
                                  onClick={() =>
                                    saveSectionMutation.mutate({
                                      secId: sec.id,
                                      content: draftSectionContent,
                                    })
                                  }
                                  disabled={saveSectionMutation.isPending}
                                  className="ep-btn-primary text-xs px-2.5 py-1 inline-flex items-center gap-1"
                                >
                                  <Save className="h-3 w-3" />
                                  <span>Save</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditingSectionId(null)
                                    setDraftSectionContent(null)
                                  }}
                                  className="ep-btn-secondary text-xs px-2.5 py-1"
                                >
                                  Cancel
                                </button>
                              </>
                            ) : (
                              <>
                                <button
                                  type="button"
                                  onClick={() => startEditingSection(sec)}
                                  className="ep-btn-secondary text-xs px-2.5 py-1 inline-flex items-center gap-1"
                                >
                                  <Edit3 className="h-3 w-3" />
                                  <span>Edit</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => regenSectionMutation.mutate(sec.id)}
                                  disabled={regenSectionMutation.isPending}
                                  className="ep-btn-secondary text-xs px-2.5 py-1 inline-flex items-center gap-1"
                                >
                                  <RotateCcw className="h-3 w-3" />
                                  <span>Regenerate</span>
                                </button>
                              </>
                            )}
                          </div>
                        )}
                      </div>

                      {!sec.content ? (
                        <div className="ep-panel p-4 text-xs text-[var(--text-muted)]">
                          {sec.error_message || `Section status: ${sec.status}.`}
                        </div>
                      ) : isEditing && draftSectionContent ? (
                        <div className="space-y-3 ep-panel p-4">
                          <label className="block text-xs font-medium text-[var(--text-secondary)]">
                            Overview
                          </label>
                          <textarea
                            rows={2}
                            value={draftSectionContent.overview}
                            onChange={(e) =>
                              setDraftSectionContent({
                                ...draftSectionContent,
                                overview: e.target.value,
                              })
                            }
                            className="ep-input w-full text-xs"
                          />
                          {draftSectionContent.topic_blocks.map((blk, bIdx) => (
                            <div key={blk.topic_id} className="space-y-1.5 pt-2 border-t border-[var(--border-hairline)]">
                              <div className="text-xs font-semibold text-[var(--text-primary)]">
                                {blk.topic_title}
                              </div>
                              <textarea
                                rows={3}
                                value={blk.explanation}
                                onChange={(e) => {
                                  const next = [...draftSectionContent.topic_blocks]
                                  next[bIdx] = { ...blk, explanation: e.target.value }
                                  setDraftSectionContent({
                                    ...draftSectionContent,
                                    topic_blocks: next,
                                  })
                                }}
                                className="ep-input w-full text-xs"
                              />
                            </div>
                          ))}
                        </div>
                      ) : materialType === "notes_guide" ? (
                        /* NOTES PRESENTATION: Definitions, Formulas, Key Points, Numericals & Exam Traps */
                        <div className="space-y-5">
                          <div className="ep-prose text-[var(--text-secondary)]">
                            <RichAcademicContent text={sec.content.overview} />
                          </div>
                          {sec.content.topic_blocks.map((blk) => (
                            <div key={blk.topic_id} id={`guide-topic-${blk.topic_id}`} className="space-y-3 pl-3.5 border-l-2 border-[var(--accent-primary)]/50">
                              <h4 className="ep-display text-lg text-[var(--text-primary)]">
                                {blk.topic_title}
                              </h4>
                              {blk.definitions && blk.definitions.length > 0 && (
                                <div className="space-y-1">
                                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                                    Definitions
                                  </div>
                                  <ul className="ep-prose space-y-1 text-[var(--text-primary)]">
                                    {blk.definitions.map((def, di) => (
                                      <li key={di}>• <RichAcademicContent text={def} inline /></li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                              {blk.formulas.length > 0 && (
                                <div className="bg-[var(--bg-subtle)] p-3 rounded-lg border border-[var(--border-hairline)] text-xs text-[var(--text-primary)] space-y-1 overflow-x-auto max-w-full">
                                  <div className="text-[10.5px] font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-1">
                                    Key Formulas &amp; Complexity
                                  </div>
                                  {blk.formulas.map((f, fi) => (
                                    <div key={fi}><RichAcademicContent text={f} inline mathMode="formula" /></div>
                                  ))}
                                </div>
                              )}
                              {blk.key_points.length > 0 && (
                                <div className="space-y-1">
                                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                                    Exam-Ready Key Points
                                  </div>
                                  <ul className="ep-prose space-y-1 text-[var(--text-primary)]">
                                    {blk.key_points.map((kp, ki) => (
                                      <li key={ki} className="flex items-start gap-2">
                                        <CheckCircle2 className="h-3.5 w-3.5 text-[var(--accent-primary)] shrink-0 mt-1.5" />
                                        <span><RichAcademicContent text={kp} inline /></span>
                                      </li>
                                    ))}
                                  </ul>
                                </div>
                              )}
                              {blk.examples.length > 0 && (
                                <div className="ep-prose text-[var(--text-secondary)] bg-[var(--accent-soft)]/40 p-3 rounded-lg space-y-1">
                                  <strong className="text-[var(--accent-primary)]">Solved Steps: </strong>
                                  <RichAcademicContent text={blk.examples.join("\n\n")} inline />
                                </div>
                              )}
                              {blk.common_mistakes && blk.common_mistakes.length > 0 && (
                                <div className="text-xs text-[var(--status-warning)] bg-[var(--status-warning-bg)] px-3 py-2 rounded-lg">
                                  <strong>Watch out: </strong>
                                  {blk.common_mistakes.join(" · ")}
                                </div>
                              )}
                            </div>
                          ))}
                          {sec.content.exam_guidance && (
                            <div className="text-xs text-[var(--text-secondary)] bg-[var(--bg-subtle)] px-3.5 py-2.5 rounded-lg border border-[var(--border-hairline)]">
                              <strong className="text-[var(--text-primary)]">Exam Guidance: </strong>
                              <RichAcademicContent text={sec.content.exam_guidance} inline />
                            </div>
                          )}
                          {sec.content.comparison_table && sec.content.comparison_table.headers?.length > 0 && (
                            <div className="overflow-x-auto max-w-full rounded-lg border border-[var(--border-hairline)]">
                              <table className="w-full text-left border-collapse text-xs sm:text-sm">
                                <thead className="bg-[var(--bg-subtle)] border-b border-[var(--border-hairline)]">
                                  <tr>
                                    {sec.content.comparison_table.headers.map((h, hi) => (
                                      <th key={hi} className="px-3 py-2 font-semibold text-[var(--text-primary)]">
                                        <RichAcademicContent text={h} inline />
                                      </th>
                                    ))}
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-[var(--border-hairline)]">
                                  {sec.content.comparison_table.rows.map((row, ri) => (
                                    <tr key={ri} className="bg-[var(--bg-surface)]">
                                      {row.map((cell, ci) => (
                                        <td key={ci} className="px-3 py-2 text-[var(--text-secondary)]">
                                          <RichAcademicContent text={cell} inline />
                                        </td>
                                      ))}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>
                      ) : (
                        /* LEARN PRESENTATION: Intuition, Explanatory Prose, Concept Hierarchy & Worked Examples */
                        <div className="space-y-6">
                          <div className="ep-prose text-[var(--text-primary)]">
                            <RichAcademicContent text={sec.content.overview} />
                          </div>
                          {sec.content.topic_blocks.map((blk) => (
                            <div key={blk.topic_id} id={`guide-topic-${blk.topic_id}`} className="space-y-3">
                              <h4 className="ep-display text-lg text-[var(--text-primary)] border-b border-[var(--border-hairline)] pb-1">
                                {blk.topic_title}
                              </h4>
                              <div className="ep-prose text-[var(--text-primary)]">
                                <RichAcademicContent text={blk.explanation} />
                              </div>
                              {blk.examples.length > 0 && (
                                <div className="ep-prose text-[var(--text-secondary)] bg-[var(--accent-soft)]/35 p-3.5 rounded-lg border border-[var(--border-hairline)] space-y-1">
                                  <div className="text-xs font-semibold text-[var(--accent-primary)]">
                                    Worked Example
                                  </div>
                                  <RichAcademicContent text={blk.examples.join("\n\n")} inline />
                                </div>
                              )}
                              {blk.formulas.length > 0 && (
                                <div className="bg-[var(--bg-subtle)] p-3 rounded-lg border border-[var(--border-hairline)] text-xs text-[var(--text-primary)] space-y-1 overflow-x-auto max-w-full">
                                  {blk.formulas.map((f, fi) => (
                                    <div key={fi}><RichAcademicContent text={f} inline mathMode="formula" /></div>
                                  ))}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </section>
                  )
                })}
              </div>

              {/* Scoped Follow-up Q&A */}
              <section className="border-t border-[var(--border-hairline)] pt-6 space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <MessageSquare className="h-4 w-4 text-[var(--accent-primary)]" />
                    <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                      Scoped Follow-Up Questions
                    </h3>
                  </div>
                  <select
                    aria-label="Target section for follow-up"
                    value={followUpSectionId ?? ""}
                    onChange={(e) =>
                      setFollowUpSectionId(e.target.value ? Number(e.target.value) : null)
                    }
                    className="ep-input text-xs py-1 max-w-xs"
                  >
                    <option value="">Entire Guide Context</option>
                    {activeGuide.sections.map((s) => (
                      <option key={s.id} value={s.id}>
                        Section {s.section_order}: {s.title}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {[
                    { type: "explain_differently", label: "Explain differently" },
                    { type: "another_example", label: "Give another example" },
                    { type: "calculation_step", label: "Explain calculation step" },
                    { type: "formula_breakdown", label: "Explain formula" },
                  ].map((act) => (
                    <button
                      key={act.type}
                      type="button"
                      disabled={followUpMutation.isPending}
                      onClick={() =>
                        followUpMutation.mutate({ question: act.label, action_type: act.type })
                      }
                      className="ep-btn-secondary text-[11px] px-2.5 py-1"
                    >
                      {act.label}
                    </button>
                  ))}
                </div>

                {messages.length > 0 && (
                  <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                    {messages.map((m) => (
                      <div
                        key={m.id}
                        className={`p-3 rounded-lg text-xs max-w-2xl ${
                          m.role === "user"
                            ? "ml-auto bg-[var(--accent-primary)] text-white"
                            : "bg-[var(--bg-subtle)] text-[var(--text-primary)] border border-[var(--border-hairline)]"
                        }`}
                      >
                        {m.content}
                      </div>
                    ))}
                  </div>
                )}

                <form
                  onSubmit={(e) => {
                    e.preventDefault()
                    if (followUpText.trim()) {
                      followUpMutation.mutate({ question: followUpText.trim() })
                    }
                  }}
                  className="flex gap-2"
                >
                  <input
                    type="text"
                    value={followUpText}
                    onChange={(e) => setFollowUpText(e.target.value)}
                    placeholder="Ask a follow-up scoped to the selected section..."
                    className="ep-input flex-1 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={followUpMutation.isPending || !followUpText.trim()}
                    className="ep-btn-primary text-xs inline-flex items-center gap-1"
                  >
                    <Send className="h-3.5 w-3.5" />
                    <span>Ask</span>
                  </button>
                </form>
              </section>
            </>
          )}
        </div>
      )}

      <ConfirmDialog
        open={deleteGuideTarget !== null}
        title="Delete Study Guide"
        resourceName={deleteGuideTarget?.title || ""}
        description="This permanently removes this saved combined guide and its follow-up messages. Your single-topic notes and learning sessions remain untouched."
        onCancel={() => setDeleteGuideTarget(null)}
        onConfirm={() => deleteGuideTarget && deleteGuideMutation.mutate(deleteGuideTarget.id)}
        isPending={deleteGuideMutation.isPending}
      />
    </div>
  )
}
