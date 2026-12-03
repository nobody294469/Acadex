import React, { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  ArrowRight,
  BookOpen,
  Brain,
  ClipboardCheck,
  Clock,
  LibraryBig,
  MoreVertical,
  NotebookPen,
  Plus,
  RefreshCw,
} from "lucide-react"
import { fetchDashboardOverview, type ActivityTimelineItem } from "@/api/dashboard"
import { deleteSubject, fetchSubjects, updateSubject } from "@/api/subjects"
import { CourseIcon } from "@/components/CourseIcon"
import {
  getCourseVisualIdentity,
  getCustomCourseEmoji,
  setCustomCourseEmoji,
} from "@/utils/courseVisuals"

function mapWorkspaceTab(raw?: string | null): string {
  const t = (raw || "").trim().toLowerCase()
  if (t === "visual" || t === "visual_revision" || t === "revision") return "sheets"
  if (t === "exam_resources") return "pyq"
  if (["overview", "learn", "notes", "sheets", "tests", "pyq", "review", "history"].includes(t)) return t
  return "overview"
}

function activityTargetUrl(item: ActivityTimelineItem): string {
  const a = (item.activity_type || "").toLowerCase()
  const e = (item.entity_type || "").toLowerCase()
  let tab = "overview"
  if (a.includes("note") || e.includes("note")) tab = "notes"
  else if (a.includes("visual") || a.includes("sheet") || e.includes("visual")) tab = "sheets"
  else if (a.includes("pyq") || a.includes("paper") || e.includes("pyq")) tab = "pyq"
  else if (a.includes("test") || a.includes("attempt") || a.includes("exam") || e.includes("test")) tab = "tests"
  else if (a.includes("learn") || a.includes("guide") || e.includes("guide")) tab = "learn"

  const params = new URLSearchParams()
  if (tab !== "overview") params.set("tab", tab)
  if (item.unit_id) params.set("unitId", String(item.unit_id))
  if (item.topic_id) params.set("topicId", String(item.topic_id))
  const qs = params.toString()
  return `/subjects/${item.subject_id}${qs ? `?${qs}` : ""}`
}

function ActivityIcon({ activityType, entityType }: { activityType: string; entityType: string | null }) {
  const key = `${activityType} ${entityType || ""}`.toLowerCase()
  if (key.includes("note")) return <NotebookPen className="h-4 w-4 text-[#946126] dark:text-[#D8A460]" />
  if (key.includes("visual") || key.includes("sheet")) return <Brain className="h-4 w-4 text-[#69578E] dark:text-[#B09FD6]" />
  if (key.includes("pyq") || key.includes("paper")) return <LibraryBig className="h-4 w-4 text-[#995340] dark:text-[#D69280]" />
  if (key.includes("test") || key.includes("attempt") || key.includes("exam")) return <ClipboardCheck className="h-4 w-4 text-[#326B70] dark:text-[#7BB8BD]" />
  return <BookOpen className="h-4 w-4 text-[#386B50] dark:text-[#7FBC9B]" />
}

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: overview, isLoading, error, refetch } = useQuery({
    queryKey: ["dashboard-overview"],
    queryFn: fetchDashboardOverview,
  })

  const { data: subjectSummaries = [] } = useQuery({
    queryKey: ["subjects"],
    queryFn: fetchSubjects,
  })

  const [openMenuId, setOpenMenuId] = useState<number | null>(null)
  const [editingSubjectId, setEditingSubjectId] = useState<number | null>(null)
  const [editName, setEditName] = useState("")
  const [editCode, setEditCode] = useState("")
  const [editEmoji, setEditEmoji] = useState("")
  const [savingEdit, setSavingEdit] = useState(false)

  const subjects = overview?.subjects ?? []
  const cont = overview?.continue_learning ?? null
  const hasMeaningfulContinue = Boolean(
    cont &&
      cont.subject_id &&
      (cont.timestamp ||
        cont.attempt_id ||
        cont.test_id ||
        cont.action_type?.toLowerCase().includes("resume") ||
        cont.action_type?.toLowerCase().includes("review") ||
        (overview?.recent_activity?.length ?? 0) > 0 ||
        (overview?.studied_topics ?? 0) > 0 ||
        (overview?.total_completed_tests ?? 0) > 0)
  )

  const recentItems = React.useMemo(() => {
    const raw = overview?.recent_activity ?? []
    const seen = new Set<string>()
    const out: ActivityTimelineItem[] = []
    for (const item of raw) {
      if (!item.subject_id || !item.title) continue
      const key = `${item.subject_id}:${item.title.toLowerCase()}`
      if (seen.has(key)) continue
      seen.add(key)
      out.push(item)
      if (out.length >= 4) break
    }
    return out
  }, [overview?.recent_activity])

  const openCourseDetails = (subjectId: number, currentName: string) => {
    const summary = subjectSummaries.find((s) => s.id === subjectId)
    setOpenMenuId(null)
    setEditingSubjectId(subjectId)
    setEditName(summary?.name || currentName)
    setEditCode(summary?.course_code || "")
    setEditEmoji(getCustomCourseEmoji(subjectId) || "")
  }

  const handleSaveDetails = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingSubjectId || !editName.trim()) return
    setSavingEdit(true)
    try {
      await updateSubject(editingSubjectId, {
        name: editName.trim(),
        course_code: editCode.trim() || undefined,
      })
      setCustomCourseEmoji(editingSubjectId, editEmoji)
      await queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
      await queryClient.invalidateQueries({ queryKey: ["subjects"] })
      setEditingSubjectId(null)
    } finally {
      setSavingEdit(false)
    }
  }

  const handleDeleteCourse = async (subjectId: number, courseName: string) => {
    setOpenMenuId(null)
    if (!window.confirm(`Delete "${courseName}" and all its syllabus units, notes, and practice history?`)) {
      return
    }
    await deleteSubject(subjectId)
    await queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
    await queryClient.invalidateQueries({ queryKey: ["subjects"] })
  }

  return (
    <div className="space-y-7">
      {/* Course-First Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="ep-display text-[28px] sm:text-[30px] font-semibold leading-tight" style={{ color: "var(--text-primary)" }}>
            Your Courses
          </h1>
          <p className="mt-1.5 text-[14.5px]" style={{ color: "var(--text-secondary)" }}>
            Pick up a course to study, review notes, or practice past papers.
          </p>
        </div>

        <div className="shrink-0">
          <Link to="/subjects/new" className="ep-btn-primary no-underline">
            <Plus className="h-4 w-4" />
            <span>Create Course</span>
          </Link>
        </div>
      </div>

      {/* Loading State */}
      {isLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 animate-pulse">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-36 ep-panel" />
          ))}
        </div>
      )}

      {/* Error State */}
      {error && (
        <div
          className="p-4 rounded-xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3"
          style={{
            backgroundColor: "var(--status-danger-bg)",
            borderColor: "var(--border-hairline)",
            color: "var(--status-danger)",
          }}
        >
          <div className="text-sm">
            <p className="font-semibold">Unable to load your courses</p>
            <p className="text-xs opacity-90">{(error as Error).message}</p>
          </div>
          <button type="button" onClick={() => refetch()} className="ep-btn-secondary shrink-0">
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !error && overview && subjects.length === 0 && (
        <div
          className="ep-panel text-center py-14 px-6 border-dashed"
          style={{ borderStyle: "dashed", borderColor: "var(--border-strong)" }}
        >
          <div
            className="mx-auto mb-3 h-11 w-11 rounded-xl inline-flex items-center justify-center"
            style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
          >
            <BookOpen className="h-5 w-5" />
          </div>
          <h2 className="ep-display text-[22px]" style={{ color: "var(--text-primary)" }}>
            No courses yet
          </h2>
          <p className="mt-1.5 text-[14px] max-w-md mx-auto" style={{ color: "var(--text-secondary)" }}>
            Create your first course by uploading a syllabus, pasting units, or adding topics manually.
          </p>
          <div className="mt-5 flex items-center justify-center">
            <Link to="/subjects/new" className="ep-btn-primary no-underline">
              <Plus className="h-4 w-4" />
              <span>Create Course</span>
            </Link>
          </div>
        </div>
      )}

      {/* 1. Continue Studying (only when meaningful persisted activity exists) */}
      {!isLoading && !error && hasMeaningfulContinue && cont && (
        <section aria-label="Continue Studying" className="space-y-2.5">
          <h2 className="text-[13.5px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
            Continue Studying
          </h2>
          <div
            className="ep-panel p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-shadow"
            style={{ boxShadow: "var(--shadow-card)" }}
          >
            <div className="flex items-start gap-3.5 min-w-0">
              <CourseIcon subjectId={cont.subject_id} courseName={cont.subject_name} size="lg" />
              <div className="min-w-0">
                <div className="text-[13.5px] font-medium" style={{ color: "var(--accent-primary)" }}>
                  {cont.subject_name}
                  {cont.unit_title ? ` · ${cont.unit_title}` : ""}
                </div>
                <div className="text-[17px] font-semibold truncate mt-0.5" style={{ color: "var(--text-primary)" }}>
                  {cont.topic_title || cont.label}
                </div>
                {cont.reason && (
                  <p className="text-[13.5px] mt-0.5 line-clamp-1" style={{ color: "var(--text-secondary)" }}>
                    {cont.reason}
                  </p>
                )}
              </div>
            </div>
            <Link
              to={`/subjects/${cont.subject_id}?tab=${mapWorkspaceTab(cont.target_tab)}${
                cont.unit_id ? `&unitId=${cont.unit_id}` : ""
              }${cont.topic_id ? `&topicId=${cont.topic_id}` : ""}`}
              className="ep-btn-primary no-underline shrink-0"
            >
              <span>{cont.label || "Resume"}</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </section>
      )}

      {/* 2. Your Courses Grid */}
      {!isLoading && !error && overview && subjects.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {subjects.map((subject) => {
            const { color } = getCourseVisualIdentity(subject.subject_id, subject.name)
            const coveragePct = Math.min(100, Math.max(0, subject.coverage_percentage ?? 0))
            const isMenuOpen = openMenuId === subject.subject_id

            return (
              <div
                key={subject.subject_id}
                role="button"
                tabIndex={0}
                onClick={() => navigate(`/subjects/${subject.subject_id}`)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault()
                    navigate(`/subjects/${subject.subject_id}`)
                  }
                }}
                className="ep-panel relative p-5 text-left cursor-pointer transition-all hover:-translate-y-0.5 hover:shadow-md flex flex-col justify-between gap-4"
                style={{
                  borderTopWidth: "3px",
                  borderTopColor: color,
                  boxShadow: "var(--shadow-sm)",
                }}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0 flex-1">
                    <CourseIcon subjectId={subject.subject_id} courseName={subject.name} size="lg" />
                    <div className="min-w-0 flex-1">
                      <h2
                        className="ep-display text-[20px] leading-snug break-words"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {subject.name}
                      </h2>
                      <p className="mt-1.5 text-[13.5px]" style={{ color: "var(--text-secondary)" }}>
                        {subject.total_units} {subject.total_units === 1 ? "unit" : "units"} ·{" "}
                        {subject.total_topics} {subject.total_topics === 1 ? "topic" : "topics"} ·{" "}
                        {subject.studied_topics} studied
                      </p>
                    </div>
                  </div>

                  {/* Course Management Menu */}
                  <div
                    className="relative shrink-0"
                    onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      onClick={() => setOpenMenuId(isMenuOpen ? null : subject.subject_id)}
                      aria-label={`Manage ${subject.name}`}
                      title="Course options"
                      className="p-1.5 rounded-lg transition-colors cursor-pointer hover:opacity-80"
                      style={{ color: "var(--text-muted)" }}
                    >
                      <MoreVertical className="h-4 w-4" />
                    </button>

                    {isMenuOpen && (
                      <div
                        className="absolute right-0 mt-1 w-44 rounded-lg border py-1 z-20 text-[13px]"
                        style={{
                          backgroundColor: "var(--bg-elevated)",
                          borderColor: "var(--border-strong)",
                          boxShadow: "var(--shadow-card)",
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => {
                            setOpenMenuId(null)
                            navigate(`/subjects/${subject.subject_id}`)
                          }}
                          className="w-full px-3 py-1.5 text-left cursor-pointer hover:opacity-80"
                          style={{ color: "var(--text-primary)" }}
                        >
                          Open Course
                        </button>
                        <button
                          type="button"
                          onClick={() => openCourseDetails(subject.subject_id, subject.name)}
                          className="w-full px-3 py-1.5 text-left cursor-pointer hover:opacity-80"
                          style={{ color: "var(--text-primary)" }}
                        >
                          Course Details &amp; Icon
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteCourse(subject.subject_id, subject.name)}
                          className="w-full px-3 py-1.5 text-left cursor-pointer hover:opacity-80"
                          style={{ color: "var(--status-danger)" }}
                        >
                          Delete Course
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-[12.5px] tabular-nums" style={{ color: "var(--text-muted)" }}>
                    <span>Progress</span>
                    <span className="font-medium" style={{ color: "var(--text-secondary)" }}>{coveragePct}%</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full overflow-hidden" style={{ backgroundColor: "var(--bg-subtle)" }}>
                    <div
                      className="h-full rounded-full transition-all"
                      style={{ width: `${coveragePct}%`, backgroundColor: color }}
                    />
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* 3. Recently Opened (only when meaningful persisted activity exists) */}
      {!isLoading && !error && recentItems.length > 0 && (
        <section aria-label="Recently Opened" className="space-y-2.5 pt-1">
          <h2 className="text-[13.5px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
            Recently Opened
          </h2>
          <div className="ep-panel divide-y" style={{ borderColor: "var(--border-hairline)" }}>
            {recentItems.map((item) => (
              <Link
                key={item.id}
                to={activityTargetUrl(item)}
                className="flex items-center justify-between gap-3 px-4 py-3 no-underline transition-colors hover:bg-[var(--bg-hover)]/60"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <span
                    className="h-8 w-8 rounded-lg inline-flex items-center justify-center shrink-0"
                    style={{ backgroundColor: "var(--bg-subtle)" }}
                  >
                    <ActivityIcon activityType={item.activity_type} entityType={item.entity_type} />
                  </span>
                  <div className="min-w-0">
                    <div className="text-[14.5px] font-medium truncate" style={{ color: "var(--text-primary)" }}>
                      {item.title}
                    </div>
                    <div className="text-[13px] truncate" style={{ color: "var(--text-secondary)" }}>
                      {item.subject_name || "Course"}
                      {item.description ? ` · ${item.description}` : ""}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 text-[12.5px] shrink-0 tabular-nums" style={{ color: "var(--text-muted)" }}>
                  <Clock className="h-3.5 w-3.5" />
                  <span>{new Date(item.timestamp).toLocaleDateString()}</span>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

      {/* Course Details & Icon Modal */}
      {editingSubjectId !== null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/45">
          <form
            onSubmit={handleSaveDetails}
            className="ep-panel w-full max-w-md p-5 space-y-4"
            style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
          >
            <h2 className="ep-display text-[22px]" style={{ color: "var(--text-primary)" }}>
              Course Details
            </h2>

            <div className="space-y-3">
              <div>
                <label className="block text-[12.5px] font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>
                  Course Name
                </label>
                <input
                  type="text"
                  required
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="ep-input"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[12.5px] font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>
                    Course Code (Optional)
                  </label>
                  <input
                    type="text"
                    value={editCode}
                    onChange={(e) => setEditCode(e.target.value)}
                    placeholder="e.g. MM1001A"
                    className="ep-input"
                  />
                </div>
                <div>
                  <label className="block text-[12.5px] font-semibold mb-1" style={{ color: "var(--text-secondary)" }}>
                    Custom Emoji (Optional)
                  </label>
                  <input
                    type="text"
                    maxLength={2}
                    value={editEmoji}
                    onChange={(e) => setEditEmoji(e.target.value)}
                    placeholder="Default icon"
                    className="ep-input"
                  />
                </div>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditingSubjectId(null)}
                className="ep-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={savingEdit} className="ep-btn-primary">
                {savingEdit ? "Saving..." : "Save"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
