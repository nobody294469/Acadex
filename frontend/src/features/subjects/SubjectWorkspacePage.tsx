import React, { useState, useEffect, Suspense, lazy } from "react"
import { useParams, useNavigate, Link, useSearchParams } from "react-router-dom"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  fetchSubjectDetail,
  deleteSubject,
  addUnit,
  updateUnit,
  reorderUnits,
  deleteUnit,
  addTopic,
  updateTopic,
  reorderTopics,
  moveTopic,
  deleteTopic,
} from "@/api/subjects"
import { fetchSubjectProgress, toggleTopicStudied } from "@/api/dashboard"
import { studyGuidesApi } from "@/api/studyGuides"
import { ConfirmDialog } from "@/components/ConfirmDialog"
import { CourseIcon } from "@/components/CourseIcon"
import { useUnitContextStore } from "@/stores/unitContextStore"
import { ImportSyllabusModal } from "./ImportSyllabusModal"
import {
  ArrowLeft,
  ArrowUp,
  ArrowDown,
  BookOpen,
  Brain,
  ClipboardCheck,
  Layers,
  LayoutGrid,
  LibraryBig,
  MessageSquare,
  NotebookPen,
  Plus,
  Trash2,
  CheckCircle2,
  Circle,
  ChevronRight,
  ChevronDown,
  MoreHorizontal,
  Edit3,
  GripVertical,
  Upload,
  Check,
  X,
} from "lucide-react"

const TopicLearnWorkspace = lazy(() =>
  import("../learn/TopicLearnWorkspace").then((m) => ({ default: m.TopicLearnWorkspace }))
)
const TopicNotesWorkspace = lazy(() =>
  import("../notes/TopicNotesWorkspace").then((m) => ({ default: m.TopicNotesWorkspace }))
)
const SubjectTestsWorkspace = lazy(() =>
  import("../tests/SubjectTestsWorkspace").then((m) => ({ default: m.SubjectTestsWorkspace }))
)
const SubjectMistakesWorkspace = lazy(() =>
  import("../mistakes/SubjectMistakesWorkspace").then((m) => ({ default: m.SubjectMistakesWorkspace }))
)
const SubjectRevisionWorkspace = lazy(() =>
  import("../revision/SubjectRevisionWorkspace").then((m) => ({ default: m.SubjectRevisionWorkspace }))
)
const SubjectHistoryWorkspace = lazy(() =>
  import("../history/SubjectHistoryWorkspace").then((m) => ({ default: m.SubjectHistoryWorkspace }))
)
const SubjectVisualRevisionWorkspace = lazy(() =>
  import("../visual-revision/SubjectVisualRevisionWorkspace").then((m) => ({
    default: m.SubjectVisualRevisionWorkspace,
  }))
)
const SubjectPYQWorkspace = lazy(() =>
  import("../pyq/SubjectPYQWorkspace").then((m) => ({ default: m.SubjectPYQWorkspace }))
)
const SubjectStudyMaterialsWorkspace = lazy(() =>
  import("../study-materials/SubjectStudyMaterialsWorkspace").then((m) => ({
    default: m.SubjectStudyMaterialsWorkspace,
  }))
)
const SubjectAssistantWorkspace = lazy(() =>
  import("../assistant/SubjectAssistantWorkspace").then((m) => ({
    default: m.SubjectAssistantWorkspace,
  }))
)

type WorkspaceTab = "overview" | "learn" | "notes" | "sheets" | "tests" | "pyq" | "materials" | "assistant" | "review" | "history"
const VALID_TABS: WorkspaceTab[] = ["overview", "learn", "notes", "sheets", "tests", "pyq", "materials", "assistant", "review", "history"]

const TabFallback: React.FC = () => (
  <div className="py-12 text-center text-xs text-[var(--text-muted)]">Loading workspace module...</div>
)

const TAB_ALIASES: Record<string, { tab: WorkspaceTab; subtab?: "mistakes" | "weak_areas" | "revision" }> = {
  syllabus: { tab: "overview" },
  visual: { tab: "sheets" },
  visual_revision: { tab: "sheets" },
  exam_resources: { tab: "pyq" },
  study_materials: { tab: "materials" },
  sources: { tab: "materials" },
  chat: { tab: "assistant" },
  tutor: { tab: "assistant" },
  ask: { tab: "assistant" },
  mistakes: { tab: "review", subtab: "mistakes" },
  weak_areas: { tab: "review", subtab: "weak_areas" },
  revision: { tab: "review", subtab: "revision" },
}

export const SubjectWorkspacePage: React.FC = () => {
  const { subjectId } = useParams<{ subjectId: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const id = Number(subjectId)

  const resolveTabFromParams = (): WorkspaceTab => {
    const raw = (searchParams.get("tab") || "").trim().toLowerCase()
    if (raw && VALID_TABS.includes(raw as WorkspaceTab)) {
      return raw as WorkspaceTab
    }
    if (raw && TAB_ALIASES[raw]) {
      return TAB_ALIASES[raw].tab
    }
    return "overview"
  }

  const [activeTab, setActiveTab] = useState<WorkspaceTab>(resolveTabFromParams)

const COURSE_TABS: {
  id: WorkspaceTab
  label: string
  icon: React.FC<{ className?: string }>
  accentClass: string
  activeClass: string
}[] = [
  {
    id: "overview",
    label: "Overview",
    icon: LayoutGrid,
    accentClass: "text-[#526E60] dark:text-[#8FB5A1]",
    activeClass: "bg-[#526E60]/12 text-[#3F574B] dark:bg-[#8FB5A1]/15 dark:text-[#A3C7B4]",
  },
  {
    id: "learn",
    label: "Learn",
    icon: BookOpen,
    accentClass: "text-[#386B50] dark:text-[#7FBC9B]",
    activeClass: "bg-[#386B50]/12 text-[#2B543E] dark:bg-[#7FBC9B]/15 dark:text-[#93CCA8]",
  },
  {
    id: "notes",
    label: "Notes",
    icon: NotebookPen,
    accentClass: "text-[#946126] dark:text-[#D8A460]",
    activeClass: "bg-[#946126]/12 text-[#784D1B] dark:bg-[#D8A460]/15 dark:text-[#E2B578]",
  },
  {
    id: "sheets",
    label: "Revision",
    icon: Brain,
    accentClass: "text-[#69578E] dark:text-[#B09FD6]",
    activeClass: "bg-[#69578E]/12 text-[#524372] dark:bg-[#B09FD6]/15 dark:text-[#C1B3E3]",
  },
  {
    id: "tests",
    label: "Practice",
    icon: ClipboardCheck,
    accentClass: "text-[#326B70] dark:text-[#7BB8BD]",
    activeClass: "bg-[#326B70]/12 text-[#255357] dark:bg-[#7BB8BD]/15 dark:text-[#91C8CD]",
  },
  {
    id: "pyq",
    label: "Exam Resources",
    icon: LibraryBig,
    accentClass: "text-[#995340] dark:text-[#D69280]",
    activeClass: "bg-[#995340]/12 text-[#7A3F2F] dark:bg-[#D69280]/15 dark:text-[#E2A594]",
  },
  {
    id: "materials",
    label: "Study Materials",
    icon: BookOpen,
    accentClass: "text-[#4D6B53] dark:text-[#8FB896]",
    activeClass: "bg-[#4D6B53]/12 text-[#37503C] dark:bg-[#8FB896]/15 dark:text-[#A5CAA9]",
  },
  {
    id: "assistant",
    label: "Assistant",
    icon: MessageSquare,
    accentClass: "text-[#3B6E8C] dark:text-[#7BB4D6]",
    activeClass: "bg-[#3B6E8C]/12 text-[#295066] dark:bg-[#7BB4D6]/15 dark:text-[#96C7E4]",
  },
]

  const selectTab = (tab: WorkspaceTab, unitIdOverride?: number | null, topicIdOverride?: number | null) => {
    setActiveTab(tab)
    const next = new URLSearchParams(searchParams)
    if (tab === "overview") {
      next.delete("tab")
    } else {
      next.set("tab", tab)
    }
    if (unitIdOverride !== undefined) {
      if (unitIdOverride) {
        next.set("unitId", String(unitIdOverride))
        setSelectedUnit(id, unitIdOverride)
      } else {
        next.delete("unitId")
      }
    }
    if (topicIdOverride !== undefined) {
      if (topicIdOverride) {
        next.set("topicId", String(topicIdOverride))
        setSelectedTopicId(topicIdOverride)
      } else {
        next.delete("topicId")
        setSelectedTopicId(null)
      }
    }
    setSearchParams(next)
  }

  const [selectedTopicId, setSelectedTopicId] = useState<number | null>(() => {
    const t = searchParams.get("topicId")
    return t && !isNaN(Number(t)) ? Number(t) : null
  })
  const [reviewSubTab, setReviewSubTab] = useState<"mistakes" | "weak_areas" | "revision">(() => {
    const r = searchParams.get("subtab")
    if (r === "weak_areas" || r === "revision") return r
    const rawTab = (searchParams.get("tab") || "").trim().toLowerCase()
    if (rawTab && TAB_ALIASES[rawTab]?.subtab) return TAB_ALIASES[rawTab].subtab!
    return "mistakes"
  })

  useEffect(() => {
    setActiveTab(resolveTabFromParams())
    const t = searchParams.get("topicId")
    if (t && !isNaN(Number(t))) {
      setSelectedTopicId(Number(t))
    }
    const r = searchParams.get("subtab")
    const rawTab = (searchParams.get("tab") || "").trim().toLowerCase()
    if (r === "mistakes" || r === "weak_areas" || r === "revision") {
      setReviewSubTab(r)
    } else if (rawTab && TAB_ALIASES[rawTab]?.subtab) {
      setReviewSubTab(TAB_ALIASES[rawTab].subtab!)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams])
  const [revisionTarget, setRevisionTarget] = useState<{
    topicId?: number
    sourceType?: "topic" | "weak_area" | "mistake"
    mistakeId?: number
  } | null>(null)

  // Curriculum management state
  const [isEditingSyllabus, setIsEditingSyllabus] = useState(false)
  const [isAddUnitOpen, setIsAddUnitOpen] = useState(false)
  const { getSelectedUnit, setSelectedUnit } = useUnitContextStore()
  const [newUnitTitle, setNewUnitTitle] = useState("")
  const [activeUnitForTopic, setActiveUnitForTopic] = useState<number | null>(null)
  const [newTopicTitle, setNewTopicTitle] = useState("")
  const [collapsedUnits, setCollapsedUnits] = useState<Record<number, boolean>>({})
  const [courseMenuOpen, setCourseMenuOpen] = useState(false)
  const [isImportModalOpen, setIsImportModalOpen] = useState(false)
  const [statusBanner, setStatusBanner] = useState<string | null>(null)
  const [errorBanner, setErrorBanner] = useState<string | null>(null)

  // Inline edit state
  const [editingUnitId, setEditingUnitId] = useState<number | null>(null)
  const [editingUnitTitle, setEditingUnitTitle] = useState("")
  const [editingTopicId, setEditingTopicId] = useState<number | null>(null)
  const [editingTopicTitle, setEditingTopicTitle] = useState("")
  const [editingTopicDesc, setEditingTopicDesc] = useState("")

  // Contextual menus
  const [openUnitMenuId, setOpenUnitMenuId] = useState<number | null>(null)
  const [openTopicMenuId, setOpenTopicMenuId] = useState<number | null>(null)

  // Drag-and-drop state
  const [dragUnitId, setDragUnitId] = useState<number | null>(null)
  const [dragTopic, setDragTopic] = useState<{ topicId: number; unitId: number } | null>(null)

  // Custom delete confirmation state
  const [deleteTarget, setDeleteTarget] = useState<
    | { kind: "subject"; id: number; name: string }
    | { kind: "unit"; id: number; name: string; topicCount: number }
    | { kind: "topic"; id: number; name: string }
    | null
  >(null)

  // Supplementary sections collapsible
  const [suppOpen, setSuppOpen] = useState(false)

  const handleReviseTopic = (
    topicId: number,
    sourceType: "topic" | "weak_area" | "mistake" = "topic",
    mistakeId?: number
  ) => {
    setRevisionTarget({ topicId, sourceType, mistakeId })
    selectTab("review")
    setReviewSubTab("revision")
  }

  const toggleUnitCollapsed = (unitId: number) => {
    setCollapsedUnits((prev) => ({ ...prev, [unitId]: !prev[unitId] }))
  }

  const { data: subject, isLoading, error } = useQuery({
    queryKey: ["subject", id],
    queryFn: () => fetchSubjectDetail(id),
    enabled: !isNaN(id),
  })

  const { data: subjectProgress } = useQuery({
    queryKey: ["subject-progress", id],
    queryFn: () => fetchSubjectProgress(id),
    enabled: !isNaN(id),
  })

  const { data: courseGuides = [] } = useQuery({
    queryKey: ["studyGuides", id, "all"],
    queryFn: () => studyGuidesApi.listGuides(id),
    enabled: !isNaN(id),
  })

  const invalidateSubject = () => {
    queryClient.invalidateQueries({ queryKey: ["subject", id] })
    queryClient.invalidateQueries({ queryKey: ["subjects"] })
    queryClient.invalidateQueries({ queryKey: ["subject-progress", id] })
    queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
  }

  const toggleStudiedMutation = useMutation({
    mutationFn: ({ topicId, studied }: { topicId: number; studied: boolean }) =>
      toggleTopicStudied(topicId, studied),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["subject-progress", id] })
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
    },
  })

  const deleteSubjectMutation = useMutation({
    mutationFn: () => deleteSubject(id),
    onSuccess: () => {
      setDeleteTarget(null)
      queryClient.invalidateQueries({ queryKey: ["subjects"] })
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
      navigate("/")
    },
    onError: (err: Error) => {
      setErrorBanner(err.message)
      setDeleteTarget(null)
    },
  })

  const addUnitMutation = useMutation({
    mutationFn: (title: string) => addUnit(id, { title }),
    onSuccess: () => {
      setErrorBanner(null)
      invalidateSubject()
      setIsAddUnitOpen(false)
      setNewUnitTitle("")
    },
    onError: (err: Error) => setErrorBanner(err.message),
  })

  const updateUnitMutation = useMutation({
    mutationFn: ({ unitId, title }: { unitId: number; title: string }) =>
      updateUnit(unitId, { title }),
    onSuccess: () => {
      setErrorBanner(null)
      setEditingUnitId(null)
      setStatusBanner("Unit updated.")
      invalidateSubject()
    },
    onError: (err: Error) => setErrorBanner(err.message),
  })

  const reorderUnitsMutation = useMutation({
    mutationFn: (unitIds: number[]) => reorderUnits(id, unitIds),
    onSuccess: () => {
      setErrorBanner(null)
      invalidateSubject()
    },
    onError: (err: Error) => setErrorBanner(err.message),
  })

  const deleteUnitMutation = useMutation({
    mutationFn: (unitId: number) => deleteUnit(unitId),
    onSuccess: () => {
      setDeleteTarget(null)
      invalidateSubject()
    },
    onError: (err: Error) => {
      setErrorBanner(err.message)
      setDeleteTarget(null)
    },
  })

  const addTopicMutation = useMutation({
    mutationFn: ({ unitId, title }: { unitId: number; title: string }) =>
      addTopic(unitId, { title }),
    onSuccess: () => {
      setErrorBanner(null)
      invalidateSubject()
      setActiveUnitForTopic(null)
      setNewTopicTitle("")
    },
    onError: (err: Error) => setErrorBanner(err.message),
  })

  const updateTopicMutation = useMutation({
    mutationFn: ({
      topicId,
      title,
      description,
    }: {
      topicId: number
      title: string
      description?: string | null
    }) => updateTopic(topicId, { title, description }),
    onSuccess: () => {
      setErrorBanner(null)
      setEditingTopicId(null)
      setStatusBanner("Topic updated. Existing notes and assessments remain linked.")
      invalidateSubject()
    },
    onError: (err: Error) => setErrorBanner(err.message),
  })

  const reorderTopicsMutation = useMutation({
    mutationFn: ({ unitId, topicIds }: { unitId: number; topicIds: number[] }) =>
      reorderTopics(unitId, topicIds),
    onSuccess: () => {
      setErrorBanner(null)
      invalidateSubject()
    },
    onError: (err: Error) => setErrorBanner(err.message),
  })

  const moveTopicMutation = useMutation({
    mutationFn: ({ topicId, targetUnitId }: { topicId: number; targetUnitId: number }) =>
      moveTopic(topicId, targetUnitId),
    onSuccess: () => {
      setErrorBanner(null)
      setOpenTopicMenuId(null)
      setStatusBanner("Topic moved to target unit.")
      invalidateSubject()
    },
    onError: (err: Error) => setErrorBanner(err.message),
  })

  const deleteTopicMutation = useMutation({
    mutationFn: (topicId: number) => deleteTopic(topicId),
    onSuccess: () => {
      setDeleteTarget(null)
      invalidateSubject()
    },
    onError: (err: Error) => {
      setErrorBanner(err.message)
      setDeleteTarget(null)
    },
  })

  const unitProgressMap = new Map((subjectProgress?.units ?? []).map((u) => [u.unit_id, u]))
  const topicProgressMap = new Map(
    (subjectProgress?.units ?? []).flatMap((u) => u.topics.map((t) => [t.topic_id, t] as const))
  )

  if (isLoading) {
    return (
      <div className="py-12 text-center animate-pulse">
        <div className="h-7 w-48 bg-[var(--bg-subtle)] rounded mx-auto mb-4" />
        <div className="h-64 max-w-4xl bg-[var(--bg-subtle)] rounded-xl mx-auto" />
      </div>
    )
  }

  if (error || !subject) {
    return (
      <div className="py-12 text-center">
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Course Not Found</h2>
        <p className="mt-1.5 text-sm text-[var(--text-muted)]">
          This course may have been deleted or does not exist.
        </p>
        <Link to="/" className="ep-btn-primary mt-4 inline-flex items-center gap-2 text-xs">
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Home</span>
        </Link>
      </div>
    )
  }

  const totalTopics = subject.units.reduce((acc, u) => acc + u.topics.length, 0)
  const allTopicTitles = subject.units.flatMap((u) => u.topics.map((t) => t.title))
  const studiedCount = subjectProgress
    ? subjectProgress.units.reduce(
        (acc, u) =>
          acc +
          u.topics.filter(
            (t) => t.learning_status !== "not_started" && t.learning_status !== "in_progress"
          ).length,
        0
      )
    : 0
  const coveragePct = totalTopics > 0 ? Math.round((studiedCount / totalTopics) * 100) : 0

  const handleReorderUnitStep = (unitIndex: number, dir: -1 | 1) => {
    const targetIdx = unitIndex + dir
    if (targetIdx < 0 || targetIdx >= subject.units.length) return
    const ids = subject.units.map((u) => u.id)
    ;[ids[unitIndex], ids[targetIdx]] = [ids[targetIdx], ids[unitIndex]]
    reorderUnitsMutation.mutate(ids)
  }

  const handleReorderTopicStep = (unitId: number, topicIndex: number, dir: -1 | 1) => {
    const unit = subject.units.find((u) => u.id === unitId)
    if (!unit) return
    const targetIdx = topicIndex + dir
    if (targetIdx < 0 || targetIdx >= unit.topics.length) return
    const ids = unit.topics.map((t) => t.id)
    ;[ids[topicIndex], ids[targetIdx]] = [ids[targetIdx], ids[topicIndex]]
    reorderTopicsMutation.mutate({ unitId, topicIds: ids })
  }

  const setAllCollapsed = (collapsed: boolean) => {
    const next: Record<number, boolean> = {}
    for (const u of subject.units) next[u.id] = collapsed
    setCollapsedUnits(next)
  }

  const urlUnitParam = searchParams.get("unitId")
  const urlUnitId = urlUnitParam && !isNaN(Number(urlUnitParam)) ? Number(urlUnitParam) : null
  const topicOwnerUnitId =
    selectedTopicId !== null
      ? subject.units.find((u) => u.topics.some((t) => t.id === selectedTopicId))?.id ?? null
      : null
  const storedUnitId = getSelectedUnit(id)
  const validUnitIds = new Set(subject.units.map((u) => u.id))
  const effectiveUnitId =
    (urlUnitId && validUnitIds.has(urlUnitId) ? urlUnitId : null) ??
    (topicOwnerUnitId && validUnitIds.has(topicOwnerUnitId) ? topicOwnerUnitId : null) ??
    (storedUnitId && validUnitIds.has(storedUnitId) ? storedUnitId : null) ??
    (subject.units[0]?.id ?? null)

  const pausedOrRecentGuide =
    courseGuides.find((g) => g.status !== "completed" && g.completed_sections > 0) ?? null

  return (
    <div className="space-y-6">
      {/* Editorial Course Header */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
          <div className="flex items-start gap-3.5 min-w-0">
            <CourseIcon subjectId={subject.id} courseName={subject.name} size="lg" />
            <div className="min-w-0">
              <h1 className="ep-display text-[26px] sm:text-[28px] font-semibold leading-tight text-[var(--text-primary)] break-words">
                {subject.name}
              </h1>
              <p className="mt-1 text-[13.5px] text-[var(--text-secondary)] tabular-nums">
                {subject.units.length} {subject.units.length === 1 ? "unit" : "units"} · {totalTopics}{" "}
                {totalTopics === 1 ? "topic" : "topics"} · {studiedCount} studied ({coveragePct}%)
              </p>
              {subject.description && (
                <p className="mt-1 text-xs sm:text-sm text-[var(--text-secondary)] max-w-2xl leading-relaxed">
                  {subject.description}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0 relative flex-wrap">
            {activeTab === "overview" && (
              <button
                type="button"
                onClick={() => setIsEditingSyllabus((v) => !v)}
                className={isEditingSyllabus ? "ep-btn-primary text-xs" : "ep-btn-secondary text-xs"}
              >
                <Edit3 className="h-3.5 w-3.5" />
                <span>{isEditingSyllabus ? "Done Editing" : "Edit Syllabus"}</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setCourseMenuOpen((o) => !o)}
              aria-label="Course options"
              className="ep-btn-secondary px-2 py-1.5"
            >
              <MoreHorizontal className="h-4 w-4" />
            </button>

            {courseMenuOpen && (
              <>
                <div className="fixed inset-0 z-10" onClick={() => setCourseMenuOpen(false)} />
                <div className="absolute right-0 top-10 z-20 w-48 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] shadow-lg py-1">
                  <button
                    type="button"
                    onClick={() => {
                      setCourseMenuOpen(false)
                      setIsImportModalOpen(true)
                    }}
                    className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] text-left"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    <span>Import Syllabus</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setCourseMenuOpen(false)
                      setDeleteTarget({ kind: "subject", id: subject.id, name: subject.name })
                    }}
                    className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-[var(--status-danger)] hover:bg-[var(--bg-hover)] text-left"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Delete Course</span>
                  </button>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Six-Section Icon-Based Course Navigation */}
        <nav
          aria-label="Course workspace sections"
          className="flex flex-wrap items-center gap-1.5 border-b border-[var(--border-hairline)] pb-3"
        >
          {COURSE_TABS.map((tab) => {
            const Icon = tab.icon
            const isActive =
              activeTab === tab.id ||
              (tab.id === "tests" && (activeTab === "review" || activeTab === "history"))
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => selectTab(tab.id)}
                className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-[15px] font-medium transition-colors cursor-pointer ${
                  isActive
                    ? `${tab.activeClass} shadow-[inset_0_0_0_1px_rgba(48,47,43,0.08)] dark:shadow-[inset_0_0_0_1px_rgba(255,255,255,0.08)]`
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Icon className={`h-4 w-4 shrink-0 ${isActive ? "" : `${tab.accentClass} opacity-80`}`} />
                <span>{tab.label}</span>
              </button>
            )
          })}
        </nav>
      </div>

      {/* Feedback Banners */}
      {statusBanner && (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-xs text-[var(--status-success)]">
          <span>{statusBanner}</span>
          <button type="button" onClick={() => setStatusBanner(null)} className="p-0.5">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
      {errorBanner && (
        <div
          role="alert"
          className="flex items-center justify-between gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3.5 py-2 text-xs text-[var(--status-danger)]"
        >
          <span>{errorBanner}</span>
          <button type="button" onClick={() => setErrorBanner(null)} className="p-0.5">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Syllabus Overview Tab */}
      {activeTab === "overview" && (
        <div className="space-y-4">
          {/* Conditional Continue Studying Banner (only when meaningful saved/incomplete activity exists) */}
          {pausedOrRecentGuide && !isEditingSyllabus && (
            <div
              className="ep-panel px-4 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              style={{ backgroundColor: "var(--accent-soft)", borderColor: "var(--border-hairline)" }}
            >
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
                  Continue Studying
                </div>
                <div className="text-[14.5px] font-semibold text-[var(--text-primary)] truncate">
                  {pausedOrRecentGuide.title}
                </div>
                <div className="text-xs text-[var(--text-secondary)]">
                  {pausedOrRecentGuide.completed_sections} of {pausedOrRecentGuide.total_sections} sections completed
                </div>
              </div>
              <button
                type="button"
                onClick={() =>
                  selectTab(
                    pausedOrRecentGuide.material_type === "notes_guide" ? "notes" : "learn"
                  )
                }
                className="ep-btn-primary text-xs shrink-0"
              >
                Resume
              </button>
            </div>
          )}

          {/* Personalized Course Insights (Phase 14) */}
          {subjectProgress && subjectProgress.total_topics > 0 && (
            <div className="ep-panel p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Personalized Course Profile
                  </h3>
                  <p className="text-xs text-[var(--text-muted)] mt-0.5">
                    {subjectProgress.has_assessments && subjectProgress.assessment_proficiency_percentage !== null
                      ? `Assessment proficiency: ${subjectProgress.assessment_proficiency_percentage}% (${subjectProgress.completed_tests_count} completed ${subjectProgress.completed_tests_count === 1 ? "test" : "tests"})`
                      : "Unassessed — take a Practice test to establish verified topic mastery."}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="px-2 py-0.5 rounded-full bg-[var(--bg-subtle)] border border-[var(--border-hairline)] text-[var(--text-primary)]">
                    Assessed: <strong>{subjectProgress.assessed_topics_count ?? 0}</strong>
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-[var(--bg-subtle)] border border-[var(--border-hairline)] text-[var(--text-secondary)]">
                    Unassessed: <strong>{subjectProgress.unassessed_topics_count ?? subjectProgress.total_topics}</strong>
                  </span>
                  {(subjectProgress.topics_due_for_revision_count ?? 0) > 0 && (
                    <span className="px-2 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-700 dark:text-amber-300">
                      Due for Revision: <strong>{subjectProgress.topics_due_for_revision_count}</strong>
                    </span>
                  )}
                  {subjectProgress.weak_topics_count > 0 && (
                    <span className="px-2 py-0.5 rounded-full bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300">
                      Weak Areas: <strong>{subjectProgress.weak_topics_count}</strong>
                    </span>
                  )}
                  {(subjectProgress.incomplete_resources_count ?? 0) > 0 && (
                    <span className="px-2 py-0.5 rounded-full bg-[var(--bg-subtle)] border border-[var(--border-hairline)] text-[var(--text-muted)]">
                      Incomplete Resources: <strong>{subjectProgress.incomplete_resources_count}</strong>
                    </span>
                  )}
                </div>
              </div>

              {subjectProgress.recommendations && subjectProgress.recommendations.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 pt-1">
                  {subjectProgress.recommendations.slice(0, 3).map((rec) => (
                    <div
                      key={rec.recommendation_id}
                      className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-3 flex flex-col justify-between gap-2"
                    >
                      <div>
                        <div className="text-xs font-semibold text-[var(--text-primary)]">
                          {rec.title}
                        </div>
                        <p className="text-[11px] text-[var(--text-secondary)] mt-0.5 line-clamp-2">
                          {rec.reason}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          const t = (rec.target_tab || "overview") as WorkspaceTab
                          selectTab(
                            VALID_TABS.includes(t) ? t : "overview",
                            rec.unit_id ?? undefined,
                            rec.topic_id ?? undefined
                          )
                        }}
                        className="self-start text-[11px] font-semibold text-[var(--accent-primary)] hover:underline"
                      >
                        {rec.cta_label} →
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Syllabus Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-muted)]">
            <span>
              {isEditingSyllabus
                ? "Editing syllabus: drag units or topics to reorder, rename, or add items."
                : "Expand any unit to view its topics, or start studying an entire unit directly."}
            </span>
            <div className="flex items-center gap-2 shrink-0 flex-wrap">
              {isEditingSyllabus && (
                <>
                  <button
                    type="button"
                    onClick={() => setIsImportModalOpen(true)}
                    className="ep-btn-secondary text-xs inline-flex items-center gap-1.5 h-8"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    <span>Import Syllabus</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setIsAddUnitOpen(true)}
                    className="ep-btn-primary text-xs inline-flex items-center gap-1.5 h-8"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span>Add Unit</span>
                  </button>
                </>
              )}
              {subject.units.length > 1 && (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setAllCollapsed(false)}
                    className="hover:text-[var(--text-primary)] underline cursor-pointer"
                  >
                    Expand All
                  </button>
                  <span>·</span>
                  <button
                    type="button"
                    onClick={() => setAllCollapsed(true)}
                    className="hover:text-[var(--text-primary)] underline cursor-pointer"
                  >
                    Collapse All
                  </button>
                </div>
              )}
            </div>
          </div>

          {isAddUnitOpen && (
            <div className="ep-panel p-4 border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] space-y-3">
              <h4 className="text-sm font-semibold text-[var(--text-primary)]">Add New Unit</h4>
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  placeholder="e.g. Unit 1: Process Management & Synchronization"
                  value={newUnitTitle}
                  onChange={(e) => setNewUnitTitle(e.target.value)}
                  className="ep-input flex-1 text-sm"
                  autoFocus
                />
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      if (newUnitTitle.trim()) {
                        addUnitMutation.mutate(newUnitTitle.trim())
                      }
                    }}
                    disabled={addUnitMutation.isPending || !newUnitTitle.trim()}
                    className="ep-btn-primary text-xs"
                  >
                    Save Unit
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setIsAddUnitOpen(false)
                      setNewUnitTitle("")
                    }}
                    className="ep-btn-secondary text-xs"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            </div>
          )}

          {subject.units.length === 0 ? (
            <div className="ep-panel border-dashed p-12 text-center space-y-3">
              <Layers className="h-9 w-9 text-[var(--text-muted)] mx-auto" />
              <div>
                <h3 className="text-sm font-semibold text-[var(--text-primary)]">No units added yet</h3>
                <p className="text-xs text-[var(--text-muted)] mt-1 max-w-sm mx-auto">
                  Import a university syllabus document/text or add units manually to start studying.
                </p>
              </div>
              <div className="flex items-center justify-center gap-2.5 pt-1">
                <button
                  type="button"
                  onClick={() => setIsImportModalOpen(true)}
                  className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
                >
                  <Upload className="h-3.5 w-3.5" />
                  <span>Import Syllabus</span>
                </button>
                <button
                  type="button"
                  onClick={() => setIsAddUnitOpen(true)}
                  className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Add First Unit</span>
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {subject.units.map((unit, index) => {
                const isCollapsed = !!collapsedUnits[unit.id]
                const uProg = unitProgressMap.get(unit.id)
                const isEditingUnit = editingUnitId === unit.id

                return (
                  <div
                    key={unit.id}
                    draggable={isEditingSyllabus && !isEditingUnit}
                    onDragStart={(e) => {
                      if (dragTopic) return
                      setDragUnitId(unit.id)
                      e.dataTransfer.effectAllowed = "move"
                    }}
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault()
                      if (dragTopic && dragTopic.unitId !== unit.id) {
                        moveTopicMutation.mutate({
                          topicId: dragTopic.topicId,
                          targetUnitId: unit.id,
                        })
                        setDragTopic(null)
                        return
                      }
                      if (dragUnitId && dragUnitId !== unit.id) {
                        const ids = subject.units.map((u) => u.id)
                        const from = ids.indexOf(dragUnitId)
                        const to = ids.indexOf(unit.id)
                        if (from !== -1 && to !== -1) {
                          ids.splice(from, 1)
                          ids.splice(to, 0, dragUnitId)
                          reorderUnitsMutation.mutate(ids)
                        }
                      }
                      setDragUnitId(null)
                    }}
                    onDragEnd={() => {
                      setDragUnitId(null)
                      setDragTopic(null)
                    }}
                    className="ep-panel overflow-visible"
                  >
                    {/* Unit Header */}
                    <div className="flex items-center justify-between px-3.5 py-3 bg-[var(--bg-subtle)]/70 border-b border-[var(--border-hairline)] gap-2">
                      <div className="flex items-center gap-2 min-w-0 flex-1">
                        {isEditingSyllabus && (
                          <span
                            className="hidden sm:inline-flex text-[var(--text-muted)] cursor-grab"
                            title="Drag to reorder unit"
                          >
                            <GripVertical className="h-3.5 w-3.5" />
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => toggleUnitCollapsed(unit.id)}
                          aria-label={isCollapsed ? "Expand unit" : "Collapse unit"}
                          className="p-0.5 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                        >
                          {isCollapsed ? (
                            <ChevronRight className="h-4 w-4 shrink-0" />
                          ) : (
                            <ChevronDown className="h-4 w-4 shrink-0" />
                          )}
                        </button>
                        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold text-xs tabular-nums">
                          {index + 1}
                        </span>

                        {isEditingUnit ? (
                          <div className="flex items-center gap-1.5 flex-1 min-w-0">
                            <input
                              type="text"
                              value={editingUnitTitle}
                              onChange={(e) => setEditingUnitTitle(e.target.value)}
                              aria-label="Edit unit title"
                              className="ep-input flex-1 text-xs py-1"
                              autoFocus
                            />
                            <button
                              type="button"
                              onClick={() => {
                                if (!editingUnitTitle.trim()) {
                                  setErrorBanner("Unit title cannot be empty.")
                                  return
                                }
                                updateUnitMutation.mutate({
                                  unitId: unit.id,
                                  title: editingUnitTitle.trim(),
                                })
                              }}
                              disabled={updateUnitMutation.isPending}
                              className="ep-btn-primary px-2.5 py-1 text-[11px]"
                            >
                              <Check className="h-3 w-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingUnitId(null)}
                              className="ep-btn-secondary px-2 py-1 text-[11px]"
                            >
                              <X className="h-3 w-3" />
                            </button>
                          </div>
                        ) : (
                          <>
                            <h3 className="font-semibold text-[var(--text-primary)] text-[17px] sm:text-[18px] truncate">
                              {unit.title}
                            </h3>
                            <span className="text-[13.5px] text-[var(--text-muted)] shrink-0 tabular-nums">
                              ({unit.topics.length})
                            </span>
                            {uProg && (
                              <span className="hidden sm:inline-flex text-[11px] font-medium px-2 py-0.5 rounded-full bg-[var(--bg-surface)] text-[var(--accent-primary)] border border-[var(--border-hairline)] tabular-nums">
                                {uProg.coverage_percentage}% covered
                              </span>
                            )}
                          </>
                        )}
                      </div>

                      {!isEditingUnit && !isEditingSyllabus && (
                        <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
                          <button
                            type="button"
                            onClick={() => selectTab("learn", unit.id, null)}
                            className="ep-btn-secondary h-7 px-2.5 text-xs"
                          >
                            Learn
                          </button>
                          <button
                            type="button"
                            onClick={() => selectTab("notes", unit.id, null)}
                            className="ep-btn-secondary h-7 px-2.5 text-xs"
                          >
                            Notes
                          </button>
                          <button
                            type="button"
                            onClick={() => selectTab("sheets", unit.id, null)}
                            className="ep-btn-secondary h-7 px-2.5 text-xs"
                          >
                            Revision
                          </button>
                        </div>
                      )}

                      {!isEditingUnit && isEditingSyllabus && (
                        <div className="flex items-center gap-1 shrink-0 relative">
                          <button
                            type="button"
                            onClick={() => {
                              setCollapsedUnits((prev) => ({ ...prev, [unit.id]: false }))
                              setActiveUnitForTopic(activeUnitForTopic === unit.id ? null : unit.id)
                            }}
                            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent-primary)] hover:bg-[var(--accent-soft)] px-2 py-1 rounded transition"
                          >
                            <Plus className="h-3 w-3" />
                            <span className="hidden sm:inline">Add Topic</span>
                          </button>

                          <button
                            type="button"
                            aria-label={`Unit actions for ${unit.title}`}
                            onClick={() =>
                              setOpenUnitMenuId(openUnitMenuId === unit.id ? null : unit.id)
                            }
                            className="p-1.5 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
                          >
                            <MoreHorizontal className="h-4 w-4" />
                          </button>

                          {openUnitMenuId === unit.id && (
                            <>
                              <div
                                className="fixed inset-0 z-10"
                                onClick={() => setOpenUnitMenuId(null)}
                              />
                              <div className="absolute right-0 top-8 z-20 w-44 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] shadow-lg py-1 text-xs">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenUnitMenuId(null)
                                    setEditingUnitId(unit.id)
                                    setEditingUnitTitle(unit.title)
                                  }}
                                  className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--text-primary)]"
                                >
                                  <Edit3 className="h-3.5 w-3.5" />
                                  <span>Rename Unit</span>
                                </button>
                                <button
                                  type="button"
                                  disabled={index === 0}
                                  onClick={() => {
                                    setOpenUnitMenuId(null)
                                    handleReorderUnitStep(index, -1)
                                  }}
                                  className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--text-primary)] disabled:opacity-40"
                                >
                                  <ArrowUp className="h-3.5 w-3.5" />
                                  <span>Move Up</span>
                                </button>
                                <button
                                  type="button"
                                  disabled={index === subject.units.length - 1}
                                  onClick={() => {
                                    setOpenUnitMenuId(null)
                                    handleReorderUnitStep(index, 1)
                                  }}
                                  className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--text-primary)] disabled:opacity-40"
                                >
                                  <ArrowDown className="h-3.5 w-3.5" />
                                  <span>Move Down</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenUnitMenuId(null)
                                    setDeleteTarget({
                                      kind: "unit",
                                      id: unit.id,
                                      name: unit.title,
                                      topicCount: unit.topics.length,
                                    })
                                  }}
                                  className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--status-danger)]"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                  <span>Delete Unit</span>
                                </button>
                              </div>
                            </>
                          )}
                        </div>
                      )}
                    </div>

                    {!isCollapsed && (
                      <>
                        {activeUnitForTopic === unit.id && (
                          <div className="p-3 bg-[var(--accent-soft)]/60 border-b border-[var(--border-hairline)] flex gap-2">
                            <input
                              type="text"
                              placeholder="Enter topic name (appends to unit)..."
                              value={newTopicTitle}
                              onChange={(e) => setNewTopicTitle(e.target.value)}
                              className="ep-input flex-1 text-xs"
                              autoFocus
                            />
                            <button
                              type="button"
                              onClick={() => {
                                if (newTopicTitle.trim()) {
                                  addTopicMutation.mutate({
                                    unitId: unit.id,
                                    title: newTopicTitle.trim(),
                                  })
                                }
                              }}
                              disabled={addTopicMutation.isPending || !newTopicTitle.trim()}
                              className="ep-btn-primary text-xs px-3 py-1"
                            >
                              Add
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setActiveUnitForTopic(null)
                                setNewTopicTitle("")
                              }}
                              className="ep-btn-secondary text-xs px-2.5 py-1"
                            >
                              Cancel
                            </button>
                          </div>
                        )}

                        {unit.topics.length === 0 ? (
                          <div className="p-4 text-center text-xs text-[var(--text-muted)] italic">
                            No topics in this unit yet. Click &ldquo;Add Topic&rdquo; to add one.
                          </div>
                        ) : (
                          <ul className="divide-y divide-[var(--border-hairline)]">
                            {unit.topics.map((topic, topicIdx) => {
                              const tp = topicProgressMap.get(topic.id)
                              const isStudied = tp
                                ? tp.learning_status !== "not_started" &&
                                  tp.learning_status !== "in_progress"
                                : false
                              const statusLabel = tp
                                ? tp.learning_status.replace(/_/g, " ")
                                : "not started"
                              const isEditingTopic = editingTopicId === topic.id

                              return (
                                <li
                                  key={topic.id}
                                  draggable={isEditingSyllabus && !isEditingTopic}
                                  onDragStart={(e) => {
                                    e.stopPropagation()
                                    setDragTopic({ topicId: topic.id, unitId: unit.id })
                                    e.dataTransfer.effectAllowed = "move"
                                  }}
                                  onDragOver={(e) => e.preventDefault()}
                                  onDrop={(e) => {
                                    e.preventDefault()
                                    e.stopPropagation()
                                    if (!dragTopic) return
                                    if (dragTopic.unitId === unit.id && dragTopic.topicId !== topic.id) {
                                      const ids = unit.topics.map((t) => t.id)
                                      const from = ids.indexOf(dragTopic.topicId)
                                      const to = ids.indexOf(topic.id)
                                      if (from !== -1 && to !== -1) {
                                        ids.splice(from, 1)
                                        ids.splice(to, 0, dragTopic.topicId)
                                        reorderTopicsMutation.mutate({ unitId: unit.id, topicIds: ids })
                                      }
                                    } else if (dragTopic.unitId !== unit.id) {
                                      moveTopicMutation.mutate({
                                        topicId: dragTopic.topicId,
                                        targetUnitId: unit.id,
                                      })
                                    }
                                    setDragTopic(null)
                                  }}
                                  className="px-4 py-2.5 hover:bg-[var(--bg-hover)]/60 transition text-xs sm:text-sm text-[var(--text-primary)]"
                                >
                                  {isEditingTopic ? (
                                    <div className="space-y-2">
                                      <div className="flex flex-col sm:flex-row gap-2">
                                        <input
                                          type="text"
                                          value={editingTopicTitle}
                                          onChange={(e) => setEditingTopicTitle(e.target.value)}
                                          aria-label="Edit topic title"
                                          className="ep-input flex-1 text-xs py-1.5"
                                          autoFocus
                                        />
                                        <div className="flex items-center gap-1.5">
                                          <button
                                            type="button"
                                            onClick={() => {
                                              if (!editingTopicTitle.trim()) {
                                                setErrorBanner("Topic title cannot be empty.")
                                                return
                                              }
                                              updateTopicMutation.mutate({
                                                topicId: topic.id,
                                                title: editingTopicTitle.trim(),
                                                description: editingTopicDesc,
                                              })
                                            }}
                                            disabled={updateTopicMutation.isPending}
                                            className="ep-btn-primary text-xs px-3 py-1"
                                          >
                                            Save
                                          </button>
                                          <button
                                            type="button"
                                            onClick={() => setEditingTopicId(null)}
                                            className="ep-btn-secondary text-xs px-2.5 py-1"
                                          >
                                            Cancel
                                          </button>
                                        </div>
                                      </div>
                                      <input
                                        type="text"
                                        value={editingTopicDesc}
                                        onChange={(e) => setEditingTopicDesc(e.target.value)}
                                        placeholder="Optional topic description or syllabus scope..."
                                        className="ep-input w-full text-[11px] py-1"
                                      />
                                      <p className="text-[11px] text-[var(--text-muted)]">
                                        Note: Renaming preserves existing notes, learning sessions, and test history. Substantially changing the concept may cause older saved notes to no longer match.
                                      </p>
                                    </div>
                                  ) : (
                                    <div className="flex items-center justify-between gap-2">
                                      <div className="flex items-center gap-2 min-w-0">
                                        {isEditingSyllabus && (
                                          <span
                                            className="hidden sm:inline-flex text-[var(--text-muted)] cursor-grab shrink-0"
                                            title="Drag to reorder or move topic"
                                          >
                                            <GripVertical className="h-3 w-3" />
                                          </span>
                                        )}
                                        <button
                                          type="button"
                                          onClick={() =>
                                            toggleStudiedMutation.mutate({
                                              topicId: topic.id,
                                              studied: !tp?.is_marked_studied,
                                            })
                                          }
                                          className={`p-0.5 rounded transition shrink-0 ${
                                            isStudied
                                              ? "text-[var(--status-success)]"
                                              : "text-[var(--text-muted)] hover:text-[var(--accent-primary)]"
                                          }`}
                                          title={
                                            tp?.is_marked_studied
                                              ? "Unmark studied"
                                              : "Mark as studied"
                                          }
                                        >
                                          {isStudied ? (
                                            <CheckCircle2 className="h-4 w-4" />
                                          ) : (
                                            <Circle className="h-4 w-4" />
                                          )}
                                        </button>
                                        <span className="text-xs text-[var(--text-muted)] tabular-nums shrink-0">
                                          {topicIdx + 1}.
                                        </span>
                                        <div className="min-w-0">
                                          <button
                                            type="button"
                                            onClick={() => {
                                              setSelectedTopicId(topic.id)
                                              selectTab("learn")
                                            }}
                                            className="text-left text-[15px] sm:text-[15.5px] font-medium hover:text-[var(--accent-primary)] truncate transition block max-w-full"
                                          >
                                            {topic.title}
                                          </button>
                                          {topic.description && (
                                            <p className="text-[11px] text-[var(--text-muted)] truncate">
                                              {topic.description}
                                            </p>
                                          )}
                                        </div>
                                        {tp && (
                                          <span
                                            className={`hidden md:inline-flex text-[10px] font-medium px-1.5 py-0.5 rounded capitalize shrink-0 ${
                                              tp.is_weak
                                                ? "bg-amber-500/10 text-[var(--status-warning)]"
                                                : isStudied
                                                ? "bg-emerald-500/10 text-[var(--status-success)]"
                                                : "bg-[var(--bg-subtle)] text-[var(--text-muted)]"
                                            }`}
                                          >
                                            {statusLabel}
                                          </span>
                                        )}
                                      </div>

                                      <div className="flex items-center gap-1 shrink-0 relative">
                                        {isEditingSyllabus && (
                                          <>
                                            <button
                                              type="button"
                                              onClick={() => {
                                                setSelectedTopicId(topic.id)
                                                selectTab("learn")
                                              }}
                                              className="text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--accent-primary)] px-2 py-0.5 rounded hover:bg-[var(--bg-subtle)] transition"
                                            >
                                              Learn
                                            </button>
                                            <button
                                              type="button"
                                              onClick={() => {
                                                setSelectedTopicId(topic.id)
                                                selectTab("notes")
                                              }}
                                              className="hidden sm:inline-flex text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--accent-primary)] px-2 py-0.5 rounded hover:bg-[var(--bg-subtle)] transition"
                                            >
                                              Notes
                                            </button>
                                            <button
                                              type="button"
                                              aria-label={`Topic actions for ${topic.title}`}
                                              onClick={() =>
                                                setOpenTopicMenuId(
                                                  openTopicMenuId === topic.id ? null : topic.id
                                                )
                                              }
                                              className="p-1 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
                                            >
                                              <MoreHorizontal className="h-3.5 w-3.5" />
                                            </button>
                                          </>
                                        )}

                                        {openTopicMenuId === topic.id && (
                                          <>
                                            <div
                                              className="fixed inset-0 z-10"
                                              onClick={() => setOpenTopicMenuId(null)}
                                            />
                                            <div className="absolute right-0 top-7 z-20 w-48 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] shadow-lg py-1 text-xs">
                                              <button
                                                type="button"
                                                onClick={() => {
                                                  setOpenTopicMenuId(null)
                                                  setEditingTopicId(topic.id)
                                                  setEditingTopicTitle(topic.title)
                                                  setEditingTopicDesc(topic.description || "")
                                                }}
                                                className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--text-primary)]"
                                              >
                                                <Edit3 className="h-3.5 w-3.5" />
                                                <span>Edit Topic</span>
                                              </button>
                                              <button
                                                type="button"
                                                onClick={() => {
                                                  setOpenTopicMenuId(null)
                                                  handleReviseTopic(topic.id, "topic")
                                                }}
                                                className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--text-primary)]"
                                              >
                                                <BookOpen className="h-3.5 w-3.5" />
                                                <span>Targeted Revision</span>
                                              </button>
                                              <button
                                                type="button"
                                                disabled={topicIdx === 0}
                                                onClick={() => {
                                                  setOpenTopicMenuId(null)
                                                  handleReorderTopicStep(unit.id, topicIdx, -1)
                                                }}
                                                className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--text-primary)] disabled:opacity-40"
                                              >
                                                <ArrowUp className="h-3.5 w-3.5" />
                                                <span>Move Up</span>
                                              </button>
                                              <button
                                                type="button"
                                                disabled={topicIdx === unit.topics.length - 1}
                                                onClick={() => {
                                                  setOpenTopicMenuId(null)
                                                  handleReorderTopicStep(unit.id, topicIdx, 1)
                                                }}
                                                className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--text-primary)] disabled:opacity-40"
                                              >
                                                <ArrowDown className="h-3.5 w-3.5" />
                                                <span>Move Down</span>
                                              </button>

                                              {subject.units.length > 1 && (
                                                <div className="px-3 py-1.5 border-t border-[var(--border-hairline)]">
                                                  <label className="block text-[10px] text-[var(--text-muted)] mb-1">
                                                    Move to another unit:
                                                  </label>
                                                  <select
                                                    aria-label="Move topic to unit"
                                                    value={unit.id}
                                                    onChange={(e) => {
                                                      const targetId = Number(e.target.value)
                                                      if (targetId && targetId !== unit.id) {
                                                        moveTopicMutation.mutate({
                                                          topicId: topic.id,
                                                          targetUnitId: targetId,
                                                        })
                                                      }
                                                    }}
                                                    className="ep-input w-full text-[11px] py-1"
                                                  >
                                                    {subject.units.map((uOpt) => (
                                                      <option key={uOpt.id} value={uOpt.id}>
                                                        {uOpt.title}
                                                      </option>
                                                    ))}
                                                  </select>
                                                </div>
                                              )}

                                              <button
                                                type="button"
                                                onClick={() => {
                                                  setOpenTopicMenuId(null)
                                                  setDeleteTarget({
                                                    kind: "topic",
                                                    id: topic.id,
                                                    name: topic.title,
                                                  })
                                                }}
                                                className="w-full flex items-center gap-2 px-3 py-1.5 hover:bg-[var(--bg-hover)] text-[var(--status-danger)] border-t border-[var(--border-hairline)]"
                                              >
                                                <Trash2 className="h-3.5 w-3.5" />
                                                <span>Delete Topic</span>
                                              </button>
                                            </div>
                                          </>
                                        )}
                                      </div>
                                    </div>
                                  )}
                                </li>
                              )
                            })}
                          </ul>
                        )}
                      </>
                    )}
                  </div>
                )
              })}
            </div>
          )}

          {/* Separated Supplementary Material Viewer */}
          {subject.supplementary_sections && subject.supplementary_sections.length > 0 && (
            <div className="ep-panel overflow-hidden mt-4">
              <button
                type="button"
                onClick={() => setSuppOpen((o) => !o)}
                className="w-full flex items-center justify-between px-4 py-3 bg-[var(--bg-subtle)]/50 text-left"
              >
                <div className="flex items-center gap-2">
                  {suppOpen ? (
                    <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />
                  ) : (
                    <ChevronRight className="h-4 w-4 text-[var(--text-muted)]" />
                  )}
                  <span className="text-xs font-semibold text-[var(--text-primary)]">
                    Supplementary Syllabus Material ({subject.supplementary_sections.length})
                  </span>
                </div>
                <span className="text-[11px] text-[var(--text-muted)]">
                  Practicals, Outcomes &amp; References (excluded from theory totals)
                </span>
              </button>

              {suppOpen && (
                <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-3 border-t border-[var(--border-hairline)]">
                  {subject.supplementary_sections.map((sec, sIdx) => (
                    <div key={sIdx} className="ep-panel p-3 bg-[var(--bg-subtle)]/40 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[var(--text-primary)]">
                          {sec.title}
                        </span>
                        <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-[var(--bg-surface)] text-[var(--text-muted)] border border-[var(--border-hairline)]">
                          {sec.section_type}
                        </span>
                      </div>
                      <ul className="space-y-1 text-[11px] text-[var(--text-secondary)]">
                        {sec.items.map((item, iIdx) => (
                          <li key={iIdx}>• {item}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Learn Tab Content */}
      {activeTab === "learn" && (
        <Suspense fallback={<TabFallback />}>
          <TopicLearnWorkspace
            subject={subject}
            initialUnitId={effectiveUnitId}
            initialTopicId={selectedTopicId}
            onUnitChange={(uId) => setSelectedUnit(id, uId)}
            onNavigateToNotes={(topicId) => {
              setSelectedTopicId(topicId)
              selectTab("notes", undefined, topicId)
            }}
            onNavigateToRevision={() => selectTab("sheets")}
          />
        </Suspense>
      )}

      {/* Notes Tab Content */}
      {activeTab === "notes" && (
        <Suspense fallback={<TabFallback />}>
          <TopicNotesWorkspace
            subject={subject}
            initialUnitId={effectiveUnitId}
            initialTopicId={selectedTopicId}
            onUnitChange={(uId) => setSelectedUnit(id, uId)}
            onNavigateToLearn={(topicId) => {
              setSelectedTopicId(topicId)
              selectTab("learn", undefined, topicId)
            }}
            onNavigateToRevision={() => selectTab("sheets")}
          />
        </Suspense>
      )}

      {/* Visual Revision Tab Content */}
      {activeTab === "sheets" && (
        <Suspense fallback={<TabFallback />}>
          <SubjectVisualRevisionWorkspace
            subject={subject}
            initialUnitId={effectiveUnitId ?? undefined}
            initialTopicId={selectedTopicId ?? undefined}
            onUnitChange={(uId) => setSelectedUnit(id, uId)}
          />
        </Suspense>
      )}

      {/* Tests / Practice Tab Content */}
      {activeTab === "tests" && (
        <Suspense fallback={<TabFallback />}>
          <SubjectTestsWorkspace
            subject={subject}
            initialUnitId={effectiveUnitId ?? undefined}
            onUnitChange={(uId) => setSelectedUnit(id, uId)}
            onOpenMistakes={() => {
              setReviewSubTab("mistakes")
              selectTab("review")
            }}
            onOpenWeakAreas={() => {
              setReviewSubTab("weak_areas")
              selectTab("review")
            }}
          />
        </Suspense>
      )}

      {/* PYQ Tab Content */}
      {activeTab === "pyq" && (
        <Suspense fallback={<TabFallback />}>
          <SubjectPYQWorkspace
            subject={subject}
            onNavigateToLearn={(topicId) => {
              setSelectedTopicId(topicId)
              selectTab("learn")
            }}
            onNavigateToNotes={(topicId) => {
              setSelectedTopicId(topicId)
              selectTab("notes")
            }}
            onNavigateToVisual={(topicId) => {
              setSelectedTopicId(topicId)
              selectTab("sheets")
            }}
            onNavigateToTests={() => selectTab("tests")}
          />
        </Suspense>
      )}

      {/* Study Materials Tab Content */}
      {activeTab === "materials" && (
        <Suspense fallback={<TabFallback />}>
          <SubjectStudyMaterialsWorkspace subject={subject} />
        </Suspense>
      )}

      {/* Academic Assistant Tab Content */}
      {activeTab === "assistant" && (
        <Suspense fallback={<TabFallback />}>
          <SubjectAssistantWorkspace
            subject={subject}
            initialUnitId={effectiveUnitId}
            initialTopicId={selectedTopicId}
            initialPrompt={searchParams.get("prompt")}
          />
        </Suspense>
      )}

      {/* Review Tab Content */}
      {activeTab === "review" && (
        <div className="space-y-6">
          <div className="flex items-center gap-1.5 border-b border-[var(--border-hairline)] pb-2.5 overflow-x-auto">
            <button
              onClick={() => setReviewSubTab("mistakes")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition ${
                reviewSubTab === "mistakes"
                  ? "bg-amber-500/12 text-[var(--status-warning)] border border-amber-500/30"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              Mistake Bank
            </button>
            <button
              onClick={() => setReviewSubTab("weak_areas")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition ${
                reviewSubTab === "weak_areas"
                  ? "bg-red-500/12 text-[var(--status-danger)] border border-red-500/30"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              Weak Areas
            </button>
            <button
              onClick={() => setReviewSubTab("revision")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition ${
                reviewSubTab === "revision"
                  ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              Targeted Revision
            </button>
          </div>

          {reviewSubTab === "mistakes" && (
            <Suspense fallback={<TabFallback />}>
              <SubjectMistakesWorkspace
                subject={subject}
                initialSubTab="bank"
                onReviseTopic={handleReviseTopic}
                onReviewTopicInLearn={(topicId) => {
                  setSelectedTopicId(topicId)
                  selectTab("learn")
                }}
                onAskAssistant={(topicId, prompt) => {
                  setSelectedTopicId(topicId)
                  const next = new URLSearchParams(searchParams)
                  next.set("tab", "assistant")
                  next.set("topicId", String(topicId))
                  next.set("prompt", prompt)
                  setActiveTab("assistant")
                  setSearchParams(next)
                }}
                onPracticeMistakeTopic={() => {
                  const next = new URLSearchParams(searchParams)
                  next.set("tab", "tests")
                  next.set("focus", "mistakes")
                  setActiveTab("tests")
                  setSearchParams(next)
                }}
              />
            </Suspense>
          )}

          {reviewSubTab === "weak_areas" && (
            <Suspense fallback={<TabFallback />}>
              <SubjectMistakesWorkspace
                subject={subject}
                initialSubTab="weak_areas"
                onReviseTopic={handleReviseTopic}
                onReviewTopicInLearn={(topicId) => {
                  setSelectedTopicId(topicId)
                  selectTab("learn")
                }}
              />
            </Suspense>
          )}

          {reviewSubTab === "revision" && (
            <Suspense fallback={<TabFallback />}>
              <SubjectRevisionWorkspace
                subject={subject}
                initialTopicId={revisionTarget?.topicId}
                initialSourceType={revisionTarget?.sourceType}
                initialMistakeId={revisionTarget?.mistakeId}
                onNavigateToLearn={(topicId) => {
                  setSelectedTopicId(topicId)
                  selectTab("learn")
                }}
                onNavigateToMistakes={() => {
                  setReviewSubTab("mistakes")
                }}
              />
            </Suspense>
          )}
        </div>
      )}

      {/* History Tab Content */}
      {activeTab === "history" && (
        <Suspense fallback={<TabFallback />}>
          <SubjectHistoryWorkspace
            subject={subject}
            onNavigateToLearn={(topicId) => {
              setSelectedTopicId(topicId)
              selectTab("learn")
            }}
            onNavigateToNotes={(topicId) => {
              setSelectedTopicId(topicId)
              selectTab("notes")
            }}
            onNavigateToRevision={(topicId) => {
              handleReviseTopic(topicId)
            }}
          />
        </Suspense>
      )}

      {/* Import Syllabus Modal into Existing Course */}
      <ImportSyllabusModal
        open={isImportModalOpen}
        subjectId={subject.id}
        subjectName={subject.name}
        existingUnitsCount={subject.units.length}
        existingTopicsCount={totalTopics}
        existingTopicTitles={allTopicTitles}
        onClose={() => setIsImportModalOpen(false)}
        onImported={(s) =>
          setStatusBanner(
            `Imported ${s.addedUnits} new unit(s) and ${s.addedTopics} topic(s)` +
              (s.skippedDuplicates > 0 ? ` (${s.skippedDuplicates} duplicate(s) skipped).` : ".")
          )
        }
      />

      {/* Custom Destructive Confirmation Dialog */}
      <ConfirmDialog
        open={deleteTarget !== null}
        title={
          deleteTarget?.kind === "subject"
            ? "Delete Course"
            : deleteTarget?.kind === "unit"
            ? "Delete Unit"
            : "Delete Topic"
        }
        resourceName={deleteTarget?.name || ""}
        description={
          deleteTarget?.kind === "subject"
            ? "This permanently deletes the course and all associated units, topics, notes, learning sessions, visual sheets, practice tests, and PYQs."
            : deleteTarget?.kind === "unit"
            ? `This permanently deletes the unit and its ${deleteTarget.topicCount} topic(s), along with associated topic progress and activity logs.`
            : "This permanently deletes the topic and its associated progress records."
        }
        impactNote="This action is permanent and cannot be undone."
        confirmLabel={
          deleteTarget?.kind === "subject"
            ? "Delete Course"
            : deleteTarget?.kind === "unit"
            ? "Delete Unit"
            : "Delete Topic"
        }
        isPending={
          deleteSubjectMutation.isPending ||
          deleteUnitMutation.isPending ||
          deleteTopicMutation.isPending
        }
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (!deleteTarget) return
          if (deleteTarget.kind === "subject") deleteSubjectMutation.mutate()
          if (deleteTarget.kind === "unit") deleteUnitMutation.mutate(deleteTarget.id)
          if (deleteTarget.kind === "topic") deleteTopicMutation.mutate(deleteTarget.id)
        }}
      />
    </div>
  )
}
