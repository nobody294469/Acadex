import React, { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { SubjectDetail } from "@/types"
import {
 addPYQQuestion,
 confirmPYQPaper,
 createPYQPaperFromText,
 createPYQPracticeTest,
 deletePYQPaper,
 executeBulkPYQAnswers,
 fetchPYQAnalytics,
 fetchPYQQuestionBank,
 fetchPYQRecommendations,
 generatePYQSuggestedAnswer,
 getPYQPaperDetail,
 listSubjectPYQPapers,
 updatePYQQuestion,
 updatePYQQuestionMappings,
 uploadPYQPaperFile,
 type ResourceType,
} from "@/api/pyq"
import { DocumentUpload } from "@/components/DocumentUpload"
import { ConfirmDialog } from "@/components/ConfirmDialog"
import { ProvenanceBadge } from "@/components/ProvenanceBadge"
import { WorkflowPreflightBanner } from "@/components/WorkflowPreflightBanner"
import { RichAcademicContent } from "@/components/RichAcademicContent"
import {
 Upload,
 FileText,
 CheckCircle2,
 Trash2,
 BarChart3,
 Search,
 Sparkles,
 Play,
 BookOpen,
 Layers,
 AlertTriangle,
} from "lucide-react"

interface Props {
 subject: SubjectDetail
 onNavigateToLearn?: (topicId: number) => void
 onNavigateToNotes?: (topicId: number) => void
 onNavigateToVisual?: (topicId: number) => void
 onNavigateToTests?: () => void
}

const RESOURCE_TYPE_LABELS: Record<ResourceType, string> = {
 previous_year_paper: "Previous-Year Paper",
 teacher_question_bank: "Teacher Question Bank",
 important_questions: "Important Questions",
 model_paper: "Model / Sample Paper",
 assignment: "Assignment",
 other_practice: "Other Practice Material",
}

export const SubjectPYQWorkspace: React.FC<Props> = ({
 subject,
 onNavigateToLearn,
 onNavigateToNotes,
 onNavigateToVisual,
 onNavigateToTests,
}) => {
 const queryClient = useQueryClient()
 const allTopics = subject.units.flatMap((u) => u.topics.map((t) => ({ ...t, unitId: u.id, unitTitle: u.title })))

 const [subTab, setSubTab] = useState<"library" | "analytics" | "bank" | "priorities">("library")
 const [selectedPaperId, setSelectedPaperId] = useState<number | null>(null)
 const [resourceType, setResourceType] = useState<ResourceType>("previous_year_paper")
 const [uploadTitle, setUploadTitle] = useState("")
 const [examYear, setExamYear] = useState("")
 const [teacherOrSource, setTeacherOrSource] = useState("")
 const [sourceDescription, setSourceDescription] = useState("")
 const [pastedText, setPastedText] = useState("")
 const [uploadMode, setUploadMode] = useState<"file" | "text">("file")
 const [uploadFile, setUploadFile] = useState<File | null>(null)
 const [uploadError, setUploadError] = useState<string | null>(null)
 const [deleteTarget, setDeleteTarget] = useState<{ id: number; title: string } | null>(null)
 const [manualQText, setManualQText] = useState("")
 const [manualQNum, setManualQNum] = useState("Q1")
 const [showManualAdd, setShowManualAdd] = useState(false)
 const [showAddResource, setShowAddResource] = useState(false)
 const [bulkStatusMsg, setBulkStatusMsg] = useState<string | null>(null)
 const [expandedAnswerIds, setExpandedAnswerIds] = useState<number[]>([])

 const [bankSearch, setBankSearch] = useState("")
 const [bankResourceType, setBankResourceType] = useState<string>("")
 const [bankTopicId, setBankTopicId] = useState<number | undefined>(undefined)
 const [bankRepeatedOnly, setBankRepeatedOnly] = useState(false)
 const [selectedForPractice, setSelectedForPractice] = useState<number[]>([])

 const { data: papers = [] } = useQuery({
 queryKey: ["pyq-papers", subject.id],
 queryFn: () => listSubjectPYQPapers(subject.id),
 })

 const { data: paperDetail } = useQuery({
 queryKey: ["pyq-paper", selectedPaperId],
 queryFn: () => getPYQPaperDetail(selectedPaperId!),
 enabled: selectedPaperId !== null,
 })

 const { data: analytics } = useQuery({
 queryKey: ["pyq-analytics", subject.id],
 queryFn: () => fetchPYQAnalytics(subject.id),
 })

 const { data: bankData } = useQuery({
 queryKey: ["pyq-bank", subject.id, bankResourceType, bankTopicId, bankRepeatedOnly, bankSearch],
 queryFn: () =>
 fetchPYQQuestionBank(subject.id, {
 resourceType: bankResourceType || undefined,
 topicId: bankTopicId,
 repeatedOnly: bankRepeatedOnly,
 search: bankSearch || undefined,
 }),
 })

 const { data: recommendations = [] } = useQuery({
 queryKey: ["pyq-recommendations", subject.id],
 queryFn: () => fetchPYQRecommendations(subject.id),
 })

 const invalidatePYQ = () => {
 queryClient.invalidateQueries({ queryKey: ["pyq-papers", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["pyq-analytics", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["pyq-bank", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["pyq-recommendations", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
 }

 const uploadMutation = useMutation({
 mutationFn: async () => {
 setUploadError(null)
 if (uploadMode === "file") {
 if (!uploadFile) throw new Error("Please select a PDF or DOCX file.")
 const fd = new FormData()
 fd.append("subject_id", String(subject.id))
 fd.append("title", uploadTitle.trim() || uploadFile.name)
 fd.append("resource_type", resourceType)
 if (teacherOrSource.trim()) fd.append("teacher_or_source", teacherOrSource.trim())
 if (sourceDescription.trim()) fd.append("source_description", sourceDescription.trim())
 if (examYear.trim() && (resourceType === "previous_year_paper" || resourceType === "model_paper")) {
 fd.append("exam_year", examYear.trim())
 }
 fd.append("file", uploadFile)
 return uploadPYQPaperFile(fd)
 }
 if (!pastedText.trim()) throw new Error("Please paste question text.")
 return createPYQPaperFromText({
 subject_id: subject.id,
 title: uploadTitle.trim() || `Pasted ${RESOURCE_TYPE_LABELS[resourceType]}`,
 raw_text: pastedText.trim(),
 resource_type: resourceType,
 teacher_or_source: teacherOrSource.trim() || undefined,
 source_description: sourceDescription.trim() || undefined,
 exam_year:
 examYear.trim() && (resourceType === "previous_year_paper" || resourceType === "model_paper")
 ? Number(examYear.trim())
 : undefined,
 })
 },
 onSuccess: (created) => {
 invalidatePYQ()
 setSelectedPaperId(created.id)
 setUploadTitle("")
 setPastedText("")
 setTeacherOrSource("")
 setSourceDescription("")
 setUploadFile(null)
 },
 onError: (err: Error) => setUploadError(err.message),
 })

 const addQuestionMutation = useMutation({
 mutationFn: () =>
 addPYQQuestion(selectedPaperId!, {
 question_number: manualQNum.trim() || "Q1",
 original_text: manualQText.trim(),
 }),
 onSuccess: () => {
 setManualQText("")
 setShowManualAdd(false)
 if (selectedPaperId) queryClient.invalidateQueries({ queryKey: ["pyq-paper", selectedPaperId] })
 invalidatePYQ()
 },
 })

 const flagMissingMutation = useMutation({
 mutationFn: ({ qId, hasDiag }: { qId: number; hasDiag: boolean }) =>
 updatePYQQuestion(qId, {
 has_diagram_dependency: hasDiag,
 missing_context_reason: hasDiag ? "Flagged by student: missing diagram, table, or numerical data." : "",
 }),
 onSuccess: () => {
 if (selectedPaperId) queryClient.invalidateQueries({ queryKey: ["pyq-paper", selectedPaperId] })
 invalidatePYQ()
 },
 })

 const bulkAnswerMutation = useMutation({
 mutationFn: () =>
 executeBulkPYQAnswers({
 subject_id: subject.id,
 question_ids: selectedForPractice,
 }),
 onSuccess: (res) => {
 setBulkStatusMsg(
 `Bulk answers (${res.status}): ${res.completed_count} generated, ${res.reused_count} reused, ${res.skipped_count} skipped.`
 )
 queryClient.invalidateQueries({ queryKey: ["pyq-bank", subject.id] })
 if (selectedPaperId) queryClient.invalidateQueries({ queryKey: ["pyq-paper", selectedPaperId] })
 },
 })

 const confirmMutation = useMutation({
 mutationFn: (paperId: number) => confirmPYQPaper(paperId),
 onSuccess: (confirmed) => {
 queryClient.setQueryData(["pyq-paper", confirmed.id], confirmed)
 invalidatePYQ()
 },
 })

 const deleteMutation = useMutation({
 mutationFn: (paperId: number) => deletePYQPaper(paperId),
 onSuccess: (_, id) => {
 if (selectedPaperId === id) setSelectedPaperId(null)
 invalidatePYQ()
 },
 })

 const mapMutation = useMutation({
 mutationFn: ({ qId, topicId, outOfSyllabus }: { qId: number; topicId?: number; outOfSyllabus?: boolean }) =>
 updatePYQQuestionMappings(qId, {
 is_out_of_syllabus: Boolean(outOfSyllabus),
 mappings: topicId
 ? [{
 unit_id: allTopics.find((t) => t.id === topicId)?.unitId ?? null,
 topic_id: topicId,
 is_primary: true,
 mapping_status: "exact_match",
 }]
 : [],
 }),
 onSuccess: () => {
 if (selectedPaperId) queryClient.invalidateQueries({ queryKey: ["pyq-paper", selectedPaperId] })
 invalidatePYQ()
 },
 })

 const answerMutation = useMutation({
 mutationFn: (qId: number) => generatePYQSuggestedAnswer(qId, "five_mark", false),
 onSuccess: () => {
 queryClient.invalidateQueries({ queryKey: ["pyq-bank", subject.id] })
 if (selectedPaperId) queryClient.invalidateQueries({ queryKey: ["pyq-paper", selectedPaperId] })
 },
 })

 const practiceMutation = useMutation({
 mutationFn: () => createPYQPracticeTest(subject.id, selectedForPractice),
 onSuccess: () => {
 setSelectedForPractice([])
 queryClient.invalidateQueries({ queryKey: ["tests", subject.id] })
 onNavigateToTests?.()
 },
 })

 return (
 <div className="space-y-4">
 {/* Summary Header & Sub-Tabs */}
      <WorkflowPreflightBanner workflow="exam_resources" />
 <div className="ep-panel p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
 <div className="inline-flex flex-wrap items-center gap-1 p-1 rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-hairline)]">
 {[
 { id: "library", label: `Resources (${papers.length})` },
 { id: "analytics", label: "Exam Analysis" },
 { id: "bank", label: `Question Bank (${bankData?.total ?? 0})` },
 { id: "priorities", label: `Preparation Priorities (${recommendations.length})` },
 ].map((tab) => (
 <button
 key={tab.id}
 type="button"
 onClick={() => setSubTab(tab.id as typeof subTab)}
 className={`px-3 py-1.5 rounded-md text-xs font-semibold transition cursor-pointer ${
 subTab === tab.id
 ? "bg-[var(--bg-surface)] text-[var(--accent-primary)] shadow-xs"
 : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
 }`}
 >
 {tab.label}
 </button>
 ))}
 </div>

 <div className="flex items-center gap-3 text-xs text-[var(--text-secondary)]">
 <span>Confirmed Papers: <strong className="text-[var(--text-primary)]">{analytics?.confirmed_papers_count ?? 0}</strong></span>
 <span>Questions: <strong className="text-[var(--text-primary)]">{analytics?.confirmed_questions_count ?? 0}</strong></span>
 <button
 type="button"
 onClick={() => {
 setSubTab("library")
 setShowAddResource((v) => !v)
 }}
 className="ep-btn-primary text-xs h-8"
 >
 {showAddResource ? "Close Upload" : "+ Add Resource"}
 </button>
 </div>
 </div>

 {/* Sub-Tab 1: Paper Library & Review */}
 {subTab === "library" && (
 <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
 <div className="lg:col-span-4 space-y-4">
 {showAddResource && (
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-3">
 <div className="flex items-center justify-between">
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)]">Add Resource</h3>
 <div className="flex gap-1 text-[11px]">
 <button
 type="button"
 onClick={() => setUploadMode("file")}
 className={`px-2 py-0.5 rounded ${uploadMode === "file" ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold" : "text-[var(--text-muted)]"}`}
 >
 PDF / DOCX
 </button>
 <button
 type="button"
 onClick={() => setUploadMode("text")}
 className={`px-2 py-0.5 rounded ${uploadMode === "text" ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold" : "text-[var(--text-muted)]"}`}
 >
 Paste Text
 </button>
 </div>
 </div>

 <div>
 <label className="block text-[11px] font-semibold text-[var(--text-secondary)] mb-1">
 Resource Type
 </label>
 <select
 aria-label="Resource Type"
 value={resourceType}
 onChange={(e) => setResourceType(e.target.value as ResourceType)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
 >
 {(Object.keys(RESOURCE_TYPE_LABELS) as ResourceType[]).map((rt) => (
 <option key={rt} value={rt}>
 {RESOURCE_TYPE_LABELS[rt]}
 </option>
 ))}
 </select>
 </div>

 <input
 type="text"
 placeholder={`Title (e.g., ${resourceType === "teacher_question_bank" ? "Unit 1-4 Teacher Bank" : "End-Sem May 2024"})`}
 value={uploadTitle}
 onChange={(e) => setUploadTitle(e.target.value)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
 />

 {(resourceType === "previous_year_paper" || resourceType === "model_paper") && (
 <input
 type="number"
 placeholder="Exam year (optional, e.g., 2024)"
 value={examYear}
 onChange={(e) => setExamYear(e.target.value)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
 />
 )}

 <input
 type="text"
 placeholder="Teacher / Source attribution (optional)"
 value={teacherOrSource}
 onChange={(e) => setTeacherOrSource(e.target.value)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
 />

 {uploadMode === "file" ? (
 <DocumentUpload
 selectedFile={uploadFile}
 onFileSelect={setUploadFile}
 isUploading={uploadMutation.isPending}
 progressLabel={uploadMutation.isPending ? "Extracting questions..." : undefined}
 inputId="pyq-document-upload"
 />
 ) : (
 <textarea
 rows={5}
 placeholder="Paste questions (Q1, Q1(a), bulleted list, [5 marks], unit headings...)"
 value={pastedText}
 onChange={(e) => setPastedText(e.target.value)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] p-2 text-xs"
 />
 )}

 {uploadError && (
 <div className="p-2 rounded bg-red-50 text-red-700 text-[11px] border border-red-200">
 {uploadError}
 </div>
 )}

 <button
 type="button"
 onClick={() => uploadMutation.mutate()}
 disabled={uploadMutation.isPending}
 className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-white px-3 py-2 text-xs font-semibold disabled:opacity-50"
 >
 <Upload className="h-3.5 w-3.5" />
 <span>{uploadMutation.isPending ? "Extracting..." : "Upload & Extract"}</span>
 </button>
 </div>
 )}

 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-2">
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)]">Saved Resources</h3>
 {papers.length === 0 ? (
 <p className="text-xs text-[var(--text-muted)]">No examination resources uploaded yet.</p>
 ) : (
 <div className="space-y-2">
 {papers.map((p) => (
 <div
 key={p.id}
 onClick={() => setSelectedPaperId(p.id)}
 className={`p-2.5 rounded-lg border cursor-pointer transition ${
 selectedPaperId === p.id
 ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] "
 : "border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
 }`}
 >
 <div className="flex items-start justify-between gap-2">
 <div className="min-w-0">
 <p className="text-xs font-semibold text-[var(--text-primary)] truncate">{p.title}</p>
 <p className="text-[10px] text-[var(--text-muted)]">
 {RESOURCE_TYPE_LABELS[p.resource_type as ResourceType] ?? p.resource_type}
 {p.teacher_or_source ? ` · ${p.teacher_or_source}` : ""}
 </p>
 </div>
 <button
 type="button"
 onClick={(e) => { e.stopPropagation(); setDeleteTarget({ id: p.id, title: p.title }) }}
 className="text-[var(--text-muted)] hover:text-red-500"
 aria-label={`Delete ${p.title}`}
 title="Delete resource"
 >
 <Trash2 className="h-3.5 w-3.5" />
 </button>
 </div>
 <div className="flex items-center gap-2 mt-1 text-[10px]">
 <span className={`px-1.5 py-0.5 rounded font-semibold ${
 p.review_status === "confirmed"
 ? "bg-emerald-100 text-emerald-700"
 : "bg-amber-100 text-amber-700"
 }`}>
 {p.review_status === "confirmed" ? "Confirmed" : "Needs Review"}
 </span>
 <span className="text-[var(--text-muted)]">{p.question_count} Qs</span>
 {p.max_attainable_marks !== null && p.max_attainable_marks !== undefined && (
 <span className="text-[var(--text-muted)]">{p.max_attainable_marks} marks</span>
 )}
 </div>
 </div>
 ))}
 </div>
 )}
 </div>
 </div>

 <div className="lg:col-span-8">
 {!paperDetail ? (
 <div className="rounded-xl border-2 border-dashed border-[var(--border-hairline)] bg-[var(--bg-surface)] p-10 text-center space-y-2">
 <FileText className="h-9 w-9 text-[var(--text-muted)] mx-auto" />
 <p className="text-sm font-bold text-[var(--text-primary)]">{papers.length === 0 ? "No examination resources yet" : "Select a paper to review & confirm"}</p>
 <p className="text-xs text-[var(--text-muted)]">{papers.length === 0 ? "Use + Add Resource to upload or paste a past paper, question bank, or sample paper." : "Historical analytics only count student-confirmed papers."}</p>
 </div>
 ) : (
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-4">
 <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-3">
 <div>
 <h3 className="text-base font-bold text-[var(--text-primary)]">{paperDetail.title}</h3>
 <p className="text-xs text-[var(--text-muted)]">
 {RESOURCE_TYPE_LABELS[paperDetail.resource_type as ResourceType] ?? paperDetail.resource_type} • Status: {paperDetail.extraction_status}
 {(paperDetail.resource_type === "previous_year_paper" || paperDetail.resource_type === "model_paper") && (
 <> • Offered: {paperDetail.total_offered_marks ?? "—"} • Attainable: {paperDetail.max_attainable_marks ?? "—"}</>
 )}
 </p>
 <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
 <span className="px-2 py-0.5 rounded bg-[var(--bg-subtle)] text-[var(--text-primary)] font-medium">
 {paperDetail.provenance === "ai_live_recovered_reviewer_consolidated"
 ? "Local Transcription + AI Extracted + Reviewer-Consolidated"
 : paperDetail.provenance === "ai_live"
 ? "AI Extracted"
 : "Deterministic"}
 </span>
 {paperDetail.course_branch && (
 <span className="px-2 py-0.5 rounded bg-[var(--accent-soft)] text-[var(--accent-primary)] font-medium">
 {paperDetail.course_branch}{paperDetail.subject_code ? ` · ${paperDetail.subject_code}` : ""}
 </span>
 )}
 {(paperDetail.extraction_gaps?.length ?? 0) > 0 && (
 <span className="px-2 py-0.5 rounded bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 font-medium">
 Partial / Excerpt Source
 </span>
 )}
 {paperDetail.source_description && (
 <span className="text-[var(--text-muted)]">
 {paperDetail.source_description}
 </span>
 )}
 </div>
 </div>
 <div className="flex items-center gap-2">
 <button
 type="button"
 onClick={() => setShowManualAdd((v) => !v)}
 className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-strong)] px-2.5 py-1.5 text-xs font-medium"
 >
 <span>+ Add Question</span>
 </button>
 {paperDetail.review_status !== "confirmed" && (
 <button
 type="button"
 onClick={() => confirmMutation.mutate(paperDetail.id)}
 disabled={confirmMutation.isPending}
 className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1.5 text-xs font-semibold"
 >
 <CheckCircle2 className="h-3.5 w-3.5" />
 <span>Confirm Resource</span>
 </button>
 )}
 </div>
 </div>

 {showManualAdd && (
 <div className="p-3 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 space-y-2 text-xs">
 <div className="flex gap-2">
 <input
 type="text"
 value={manualQNum}
 onChange={(e) => setManualQNum(e.target.value)}
 placeholder="Q#"
 className="w-20 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1"
 />
 <input
 type="text"
 value={manualQText}
 onChange={(e) => setManualQText(e.target.value)}
 placeholder="Enter question text..."
 className="flex-1 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1"
 />
 <button
 type="button"
 onClick={() => addQuestionMutation.mutate()}
 disabled={addQuestionMutation.isPending || manualQText.trim().length < 5}
 className="rounded bg-[var(--accent-primary)] text-[var(--accent-ink)] px-3 py-1 font-semibold disabled:opacity-50"
 >
 Add
 </button>
 </div>
 </div>
 )}

 {paperDetail.extraction_status === "requires_transcription" && (
 <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
 This scanned/image PDF contains insufficient extractable text. Please paste the question text manually.
 </div>
 )}

 <div className="space-y-3">
 {paperDetail.questions.map((q) => (
 <div key={q.id} className="p-3 rounded-lg border border-[var(--border-hairline)] space-y-2 overflow-hidden">
 <div className="flex flex-wrap items-center justify-between gap-2">
 <div className="flex flex-wrap items-center gap-2 text-xs min-w-0">
 <span className="font-bold text-[var(--accent-primary)]">{q.question_number}</span>
 {q.marks !== null && q.marks !== undefined && (
 <span className="px-1.5 py-0.5 rounded bg-[var(--bg-subtle)] font-semibold">{q.marks}m</span>
 )}
 <span className="text-[11px] text-[var(--text-muted)]">Page {q.source_page ?? 1}</span>
 {(paperDetail.resource_type === "previous_year_paper" || paperDetail.resource_type === "model_paper") && (
 <span className={`text-[10px] px-1.5 py-0.5 rounded ${q.is_compulsory ? "bg-[var(--accent-soft)] text-[var(--accent-primary)]" : "bg-purple-50 text-purple-700"}`}>
 {q.is_compulsory ? "Compulsory" : "Optional"}
 </span>
 )}
 {q.has_diagram_dependency && (
 <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold">
 Missing Context
 </span>
 )}
 </div>
 <div className="flex items-center gap-1.5 min-w-0 max-w-full">
 <button
 type="button"
 onClick={() => flagMissingMutation.mutate({ qId: q.id, hasDiag: !q.has_diagram_dependency })}
 className="text-[10px] px-2 py-0.5 rounded border border-[var(--border-hairline)] hover:bg-[var(--bg-subtle)] shrink-0"
 >
 {q.has_diagram_dependency ? "Clear Missing Flag" : "Flag Missing Data"}
 </button>
 <select
 aria-label={`Topic mapping for ${q.question_number}`}
 value={q.is_out_of_syllabus ? "oos" : (q.mappings[0]?.topic_id ?? "")}
 onChange={(e) => {
 const val = e.target.value
 if (val === "oos") mapMutation.mutate({ qId: q.id, outOfSyllabus: true })
 else if (val) mapMutation.mutate({ qId: q.id, topicId: Number(val), outOfSyllabus: false })
 }}
 className="rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] max-w-[220px] min-w-0 truncate"
 >
 <option value="">Unmapped</option>
 {allTopics.map((t) => (
 <option key={t.id} value={t.id}>{t.title}</option>
 ))}
 <option value="oos">Out of Syllabus</option>
 </select>
 </div>
 </div>
 <p className="text-xs text-[var(--text-primary)]">{q.original_text}</p>
 </div>
 ))}
 </div>
 </div>
 )}
 </div>
 </div>
 )}

 {/* Sub-Tab 2: Historical Analytics */}
 {subTab === "analytics" && analytics && (
 <div className="space-y-4">
 <div className="p-3 rounded-lg bg-[var(--accent-soft)] border border-[var(--accent-primary)]/30 text-xs text-[var(--accent-primary)] ">
 {analytics.methodology_note}
 </div>
 {analytics.confirmed_papers_count === 0 ? (
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-8 text-center text-xs text-[var(--text-muted)]">
 No confirmed papers yet. Upload and confirm at least one paper in the Paper Library to view historical analytics.
 </div>
 ) : (
 <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-3">
 <div className="flex items-center gap-2">
 <BarChart3 className="h-4 w-4 text-[var(--accent-primary)]" />
 <h3 className="text-sm font-bold">Topic Historical Paper Frequency</h3>
 </div>
 <div className="space-y-2">
 {analytics.topic_frequencies.map((tf) => (
 <div key={tf.topic_id} className="space-y-1">
 <div className="flex justify-between text-xs">
 <span className="font-medium">{tf.topic_title}</span>
 <span className="text-[var(--text-muted)]">
 {tf.distinct_paper_count}/{tf.total_confirmed_papers} papers ({tf.historical_paper_frequency_pct}%) • {tf.attributed_marks}m
 </span>
 </div>
 <div className="h-1.5 rounded-full bg-[var(--bg-subtle)] overflow-hidden">
 <div className="h-full bg-[var(--accent-primary)]" style={{ width: `${Math.min(100, tf.historical_paper_frequency_pct)}%` }} />
 </div>
 </div>
 ))}
 </div>
 </div>

 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-3">
 <h3 className="text-sm font-bold">Repeated Questions & Marks Summary</h3>
 <div className="grid grid-cols-2 gap-2 text-xs">
 <div className="p-2.5 rounded bg-[var(--bg-subtle)]">Offered Marks: <strong>{analytics.total_offered_marks_known}</strong></div>
 <div className="p-2.5 rounded bg-[var(--bg-subtle)]">Attainable Marks: <strong>{analytics.total_attainable_marks_known}</strong></div>
 <div className="p-2.5 rounded bg-[var(--bg-subtle)]">Compulsory Qs: <strong>{analytics.compulsory_questions_count}</strong></div>
 <div className="p-2.5 rounded bg-[var(--bg-subtle)]">Out of Syllabus: <strong>{analytics.out_of_syllabus_count}</strong></div>
 </div>
 {analytics.repeated_questions.length > 0 && (
 <div className="space-y-1.5 pt-2">
 <p className="text-xs font-semibold text-[var(--text-secondary)]">Exact Repeated Questions:</p>
 {analytics.repeated_questions.map((rq) => (
 <div key={rq.fingerprint} className="p-2 rounded border border-amber-200 bg-amber-50/50 text-xs">
 <span className="font-bold text-amber-800">Seen {rq.occurrence_count}x:</span> {rq.representative_text}
 </div>
 ))}
 </div>
 )}
 {(analytics.non_pyq_resources_count ?? 0) > 0 && (
 <div className="p-3 rounded-lg border border-[var(--accent-primary)]/30 bg-[var(--accent-soft)] text-xs space-y-1">
 <p className="font-semibold text-[var(--accent-primary)] ">
 Non-PYQ Practice Coverage (Excluded from Historical PYQ Frequencies)
 </p>
 <p className="text-[var(--text-secondary)]">
 Confirmed Resources: <strong>{analytics.non_pyq_resources_count}</strong> · Questions: <strong>{analytics.non_pyq_questions_count}</strong> · Numerical Practice: <strong>{analytics.non_pyq_numerical_count}</strong>
 </p>
 </div>
 )}
 </div>
 </div>
 )}
 </div>
 )}

 {/* Sub-Tab 3: Historical Question Bank */}
 {subTab === "bank" && (
 <div className="space-y-3">
 {(bankData?.total ?? 0) === 0 && papers.some((p) => p.review_status !== "confirmed") && (
 <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-[var(--text-primary)]">
 Question Bank only lists questions from <strong>confirmed</strong> resources. Open your uploaded resource under <strong>Papers &amp; Resources</strong> and click <strong>Confirm Paper</strong> to publish its extracted questions here.
 </div>
 )}
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 flex flex-wrap items-center gap-2">
 <div className="relative flex-1 min-w-[180px]">
 <Search className="h-3.5 w-3.5 text-[var(--text-muted)] absolute left-2.5 top-2" />
 <input
 type="text"
 placeholder="Search historical questions..."
 value={bankSearch}
 onChange={(e) => setBankSearch(e.target.value)}
 className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] text-xs"
 />
 </div>
 <select
 aria-label="Filter by resource type"
 value={bankResourceType}
 onChange={(e) => setBankResourceType(e.target.value)}
 className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
 >
 <option value="">All Resource Types</option>
 {(Object.keys(RESOURCE_TYPE_LABELS) as ResourceType[]).map((rt) => (
 <option key={rt} value={rt}>{RESOURCE_TYPE_LABELS[rt]}</option>
 ))}
 </select>
 <select
 aria-label="Filter by topic"
 value={bankTopicId ?? ""}
 onChange={(e) => setBankTopicId(e.target.value ? Number(e.target.value) : undefined)}
 className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
 >
 <option value="">All Topics</option>
 {allTopics.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
 </select>
 <label className="inline-flex items-center gap-1.5 text-xs">
 <input type="checkbox" checked={bankRepeatedOnly} onChange={(e) => setBankRepeatedOnly(e.target.checked)} />
 <span>Repeated only</span>
 </label>
 {selectedForPractice.length > 0 && (
 <>
 <button
 type="button"
 onClick={() => bulkAnswerMutation.mutate()}
 disabled={bulkAnswerMutation.isPending}
 className="inline-flex items-center gap-1 rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] px-3 py-1.5 text-xs font-semibold"
 >
 <Sparkles className="h-3.5 w-3.5" />
 <span>{bulkAnswerMutation.isPending ? "Generating..." : `Generate Answers (${selectedForPractice.length})`}</span>
 </button>
 <button
 type="button"
 onClick={() => practiceMutation.mutate()}
 disabled={practiceMutation.isPending}
 className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-3 py-1.5 text-xs font-semibold"
 >
 <Play className="h-3.5 w-3.5" />
 <span>Practice Selected ({selectedForPractice.length})</span>
 </button>
 </>
 )}
 </div>
 {bulkStatusMsg && (
 <div className="p-2.5 rounded-lg bg-[var(--accent-soft)] border border-[var(--accent-primary)]/30 text-xs text-[var(--accent-primary)] ">
 {bulkStatusMsg}
 </div>
 )}

 <div className="space-y-3">
 {(bankData?.items ?? []).map((q) => {
 const primaryTopic = q.mappings.find((m) => m.is_primary)?.topic_id
 return (
 <div key={q.id} className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-2">
 <div className="flex flex-wrap items-center justify-between gap-2">
 <div className="flex items-center gap-2 text-xs">
 <input
 type="checkbox"
 checked={selectedForPractice.includes(q.id)}
 onChange={(e) =>
 setSelectedForPractice((prev) =>
 e.target.checked ? [...prev, q.id] : prev.filter((id) => id !== q.id)
 )
 }
 />
 <span className="font-bold text-[var(--accent-primary)]">{q.paper_title} • {q.question_number}</span>
 {q.exam_year && <span className="text-[var(--text-muted)]">({q.exam_year})</span>}
 {q.marks && <span className="px-1.5 py-0.5 rounded bg-[var(--bg-subtle)] font-semibold">{q.marks}m</span>}
 {q.duplicate_count > 1 && (
 <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">
 Repeated {q.duplicate_count}x
 </span>
 )}
 </div>
 <div className="flex flex-wrap items-center gap-1.5">
 <button
 type="button"
 onClick={() => {
 if (q.has_saved_answer && q.suggested_answer) {
 setExpandedAnswerIds((prev) =>
 prev.includes(q.id) ? prev.filter((id) => id !== q.id) : [...prev, q.id]
 )
 } else {
 setExpandedAnswerIds((prev) => (prev.includes(q.id) ? prev : [...prev, q.id]))
 answerMutation.mutate(q.id)
 }
 }}
 disabled={answerMutation.isPending}
 className="inline-flex items-center gap-1 rounded border border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--accent-primary)] px-2 py-1 text-[11px] font-semibold"
 >
 <Sparkles className="h-3 w-3" />
 <span>{q.has_saved_answer ? (expandedAnswerIds.includes(q.id) ? "Hide Answer" : "View Answer") : "Suggested Answer"}</span>
 </button>
 {primaryTopic && (
 <>
 <button
 type="button"
 onClick={() => onNavigateToLearn?.(primaryTopic)}
 className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] px-2 py-1 text-[11px]"
 >
 <BookOpen className="h-3 w-3" />
 <span>Learn</span>
 </button>
 <button
 type="button"
 onClick={() => onNavigateToNotes?.(primaryTopic)}
 className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] px-2 py-1 text-[11px]"
 >
 <FileText className="h-3 w-3" />
 <span>Notes</span>
 </button>
 <button
 type="button"
 onClick={() => onNavigateToVisual?.(primaryTopic)}
 className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] px-2 py-1 text-[11px]"
 >
 <Layers className="h-3 w-3" />
 <span>Visual Sheet</span>
 </button>
 </>
 )}
 </div>
 </div>
 <div className="text-xs text-[var(--text-primary)] font-medium">
 <RichAcademicContent text={q.original_text} inline />
 </div>
 {q.suggested_answer && (expandedAnswerIds.includes(q.id) || !q.has_saved_answer) && (
 <div className="mt-2 p-3 rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-hairline)] space-y-1.5 text-xs">
 <div className="flex items-center justify-between">
 <span className="font-bold text-[var(--text-primary)] dark:text-slate-200">
 AI-Generated Suggested Answer (Not an Official Marking Scheme)
 </span>
 <ProvenanceBadge provenance={q.answer_provenance || "mock"} provider={q.answer_provider} model={q.answer_model} />
 </div>
 <div className="text-[var(--text-primary)]">
 <div className="ep-prose"><RichAcademicContent text={q.suggested_answer.full_answer} /></div>
 </div>
 </div>
 )}
 </div>
 )
 })}
 </div>
 </div>
 )}

 {/* Sub-Tab 4: Personalized Preparation Priorities */}
 {subTab === "priorities" && (
 <div className="space-y-3">
 {recommendations.length === 0 ? (
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-8 text-center text-xs text-[var(--text-muted)]">
 Confirm PYQ papers and complete practice exams to generate personalized preparation priorities.
 </div>
 ) : (
 recommendations.map((rec) => (
 <div key={rec.topic_id} className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 flex items-start justify-between gap-3">
 <div className="space-y-1">
 <div className="flex items-center gap-2">
 <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
 <span className="text-xs font-bold text-[var(--text-primary)]">{rec.topic_title}</span>
 <span className="text-[10px] px-1.5 py-0.5 rounded bg-[var(--bg-subtle)] text-[var(--text-secondary)]">{rec.unit_title}</span>
 </div>
 <p className="text-xs text-[var(--text-secondary)]">{rec.reason}</p>
 <p className="text-[11px] font-semibold text-[var(--accent-primary)]">{rec.recommended_action}</p>
 </div>
 <button
 type="button"
 onClick={() => onNavigateToLearn?.(rec.topic_id)}
 className="rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] px-3 py-1.5 text-xs font-semibold shrink-0"
 >
 Study Topic
 </button>
 </div>
 ))
 )}
 </div>
 )}
 <ConfirmDialog
 open={Boolean(deleteTarget)}
 title="Delete Examination Resource?"
 resourceName={deleteTarget?.title ?? ""}
 description="This removes the resource and its extracted questions from your library. Existing completed practice test records remain preserved."
 confirmLabel="Delete Resource"
 onConfirm={() => {
 if (deleteTarget) {
 deleteMutation.mutate(deleteTarget.id)
 setDeleteTarget(null)
 }
 }}
 onCancel={() => setDeleteTarget(null)}
 />
 </div>
 )
}
