import React, { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import type { SubjectDetail } from "@/types"
import { testsApi } from "@/api/tests"
import { curatedKnowledgeApi } from "@/api/curatedKnowledge"
import type { CuratedQuestionEvalResult } from "@/api/curatedKnowledge"
import type { TestRead, TestListItem, TestHistoryItem, ExamAttemptDetail } from "@/api/tests"
import { ConfigureTestForm } from "./ConfigureTestForm"
import { WorkflowPreflightBanner } from "@/components/WorkflowPreflightBanner"
import { TestDetailView } from "./TestDetailView"
import { ExamWorkspace } from "./ExamWorkspace"
import { ExamResultsView } from "./ExamResultsView"
import {
 Plus,
 Trash2,
 Eye,
 FileCheck2,
 Calendar,
 AlertCircle,
 Loader2,
 Play,
 Sparkles,
 RefreshCw,
 Award,
 History,
 Clock,
 Layers,
} from "lucide-react"

interface SubjectTestsWorkspaceProps {
 subject: SubjectDetail
 initialUnitId?: number
 onUnitChange?: (unitId: number) => void
 onOpenMistakes?: () => void
 onOpenWeakAreas?: () => void
}

type WorkspaceView = "list" | "create" | "detail" | "exam" | "results"
type TestSubTab = "library" | "history" | "curated"

export const SubjectTestsWorkspace: React.FC<SubjectTestsWorkspaceProps> = ({
 subject,
 initialUnitId,
 onOpenMistakes,
 onOpenWeakAreas,
}) => {
 const queryClient = useQueryClient()
 const [view, setView] = useState<WorkspaceView>("list")
 const [subTab, setSubTab] = useState<TestSubTab>("library")
 const [createScope, setCreateScope] = useState<"select_units" | "entire_syllabus">("select_units")
 const [selectedTestId, setSelectedTestId] = useState<number | null>(null)
 const [activeTestDetail, setActiveTestDetail] = useState<TestRead | null>(null)
 const [activeExamAttempt, setActiveExamAttempt] = useState<ExamAttemptDetail | null>(null)
 const [resultsAttemptId, setResultsAttemptId] = useState<number | null>(null)
 const [curatedAnswers, setCuratedAnswers] = useState<Record<string, string>>({})
 const [curatedEvals, setCuratedEvals] = useState<Record<string, CuratedQuestionEvalResult>>({})
 const [curatedConceptFilter, setCuratedConceptFilter] = useState<string>("")
 const [evaluatingQId, setEvaluatingQId] = useState<string | null>(null)

 const { data: curatedBankData, isLoading: isLoadingCurated } = useQuery({
  queryKey: ["curated-practice-questions", curatedConceptFilter],
  queryFn: () => curatedKnowledgeApi.listQuestions(curatedConceptFilter || undefined),
 })
 const curatedQuestions = curatedBankData?.questions ?? []

 // 1. Fetch active library tests for subject
 const {
 data: tests = [],
 isLoading: isLoadingTests,
 error: testsError,
 } = useQuery({
 queryKey: ["subject-tests", subject.id],
 queryFn: () => testsApi.listTests(subject.id),
 })

 // 2. Fetch test history for subject
 const {
 data: historyAttempts = [],
 isLoading: isLoadingHistory,
 error: historyError,
 } = useQuery({
 queryKey: ["subject-test-history", subject.id],
 queryFn: () => testsApi.listTestHistory(subject.id),
 })

 // 3. Fetch specific test details when viewing plan
 const {
 data: fetchedTestDetail,
 isLoading: isLoadingDetail,
 } = useQuery({
 queryKey: ["test-detail", selectedTestId],
 queryFn: () => testsApi.getTest(selectedTestId!),
 enabled: selectedTestId !== null,
 })

 // 4. Delete / Archive test mutation
 const deleteTestMutation = useMutation({
 mutationFn: (testId: number) => testsApi.deleteTest(testId),
 onSuccess: () => {
 queryClient.invalidateQueries({ queryKey: ["subject-tests", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["subject-test-history", subject.id] })
 if (selectedTestId) {
 setSelectedTestId(null)
 setActiveTestDetail(null)
 setView("list")
 }
 },
 })

 // 5. Generate questions mutation
 const generateQuestionsMutation = useMutation({
 mutationFn: (testId: number) => testsApi.generateQuestions(testId),
 onSuccess: (genRes) => {
 const tId = genRes.test_id
 setSelectedTestId(tId)
 setActiveTestDetail(null)
 queryClient.invalidateQueries({ queryKey: ["subject-tests", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["test-detail", tId] })
 },
 onError: (_err, testId) => {
 queryClient.invalidateQueries({ queryKey: ["subject-tests", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["test-detail", testId] })
 },
 })

 // 6. Start/Resume exam attempt mutation
 const startExamMutation = useMutation({
 mutationFn: (testId: number) => testsApi.startOrResumeAttempt(testId),
 onSuccess: (attempt) => {
 if (attempt.status === "submitted" || attempt.status === "auto_submitted") {
 setResultsAttemptId(attempt.id)
 setView("results")
 } else {
 setActiveExamAttempt(attempt)
 setView("exam")
 }
 },
 })

 const handleDeleteTest = (t: TestListItem) => {
 const hasAttempts = Boolean(t.attempt_id)
 const promptMessage = hasAttempts
 ? `Test "${t.title}" has previous attempts. Archiving it will remove it from Available Tests while preserving all historical results, questions, and grades. Archive this test?`
 : `Are you sure you want to permanently delete test "${t.title}"?`

 if (window.confirm(promptMessage)) {
 deleteTestMutation.mutate(t.id)
 }
 }

 const handleTestCreated = (createdTest: TestRead) => {
 queryClient.invalidateQueries({ queryKey: ["subject-tests", subject.id] })
 setSelectedTestId(createdTest.id)
 setActiveTestDetail(createdTest)
 setView("detail")
 }

 // Lifecycle state derivation
 const getLifecycleState = (t: TestListItem) => {
 if (t.generation_status === "failed") {
 return {
 label: "Generation Failed",
 badgeClass: "bg-red-50 text-red-700 dark:bg-red-950/50 dark:text-red-400 border-red-200 dark:border-red-800",
 type: "failed",
 }
 }
 if (t.generation_status === "not_started" || t.generation_status === "generating") {
 return {
 label: t.generation_status === "generating" ? "Generating..." : "Not Started",
 badgeClass: "bg-[var(--bg-subtle)] text-[var(--text-secondary)] dark:bg-[var(--bg-subtle)] dark:text-[var(--text-muted)] border-[var(--border-hairline)]",
 type: "not_started",
 }
 }
 if (t.attempt_status === "submitted") {
 return {
 label: "Completed",
 badgeClass: "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/30",
 type: "completed",
 }
 }
 if (t.attempt_status === "auto_submitted") {
 return {
 label: "Auto Submitted",
 badgeClass: "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400 border-amber-200 dark:border-amber-800",
 type: "auto_submitted",
 }
 }
 if (t.attempt_status === "in_progress" || t.attempt_status === "paused") {
 return {
 label: t.attempt_status === "paused" ? "Paused" : "In Progress",
 badgeClass: "bg-purple-50 text-purple-700 dark:bg-purple-950/50 dark:text-purple-300 border-purple-200 dark:border-purple-800",
 type: "in_progress",
 }
 }
 return {
 label: "Ready",
 badgeClass: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800",
 type: "ready",
 }
 }

 if (view === "exam" && activeExamAttempt) {
 return (
 <ExamWorkspace
 initialAttempt={activeExamAttempt}
 onExit={() => {
 setActiveExamAttempt(null)
 setView("list")
 queryClient.invalidateQueries({ queryKey: ["subject-tests", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["subject-test-history", subject.id] })
 }}
 onViewResults={(attemptId) => {
 setActiveExamAttempt(null)
 setResultsAttemptId(attemptId)
 setView("results")
 }}
 />
 )
 }

 if (view === "results" && resultsAttemptId) {
 return (
 <ExamResultsView
 attemptId={resultsAttemptId}
 onBack={() => {
 setResultsAttemptId(null)
 setView("list")
 queryClient.invalidateQueries({ queryKey: ["subject-tests", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["subject-test-history", subject.id] })
 }}
 />
 )
 }

 if (view === "create") {
 return (
 <ConfigureTestForm
 subject={subject}
 initialUnitId={initialUnitId}
 initialScope={createScope}
 onSuccess={handleTestCreated}
 onCancel={() => setView("list")}
 />
 )
 }

 if (view === "detail") {
 const currentDetail = fetchedTestDetail || activeTestDetail
 if (isLoadingDetail || !currentDetail) {
 return (
 <div className="py-12 text-center flex flex-col items-center justify-center gap-3">
 <Loader2 className="h-6 w-6 animate-spin text-[var(--accent-primary)]" />
 <span className="text-xs text-[var(--text-muted)]">Loading test configuration...</span>
 </div>
 )
 }

 return (
 <TestDetailView
 test={currentDetail}
 onBack={() => {
 setSelectedTestId(null)
 setActiveTestDetail(null)
 setView("list")
 }}
 onStartExam={(tId) => startExamMutation.mutate(tId)}
 onGenerateQuestions={(tId) => generateQuestionsMutation.mutate(tId)}
 isGenerating={generateQuestionsMutation.isPending}
 generationError={
 generateQuestionsMutation.error
 ? (generateQuestionsMutation.error as Error).message
 : null
 }
 />
 )
 }

 return (
 <div className="space-y-6">
 {/* Workspace Header & Sub-Tab Navigation */}
      <WorkflowPreflightBanner workflow="practice" />
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[var(--border-hairline)] pb-4">
 <div>
 <h2 className="ep-display text-xl sm:text-2xl text-[var(--text-primary)]">
 Practice &amp; Examinations
 </h2>
 <p className="text-xs text-[var(--text-secondary)] mt-0.5">
 Start a unit practice check, timed full exam, or review past attempts and mistakes.
 </p>
 </div>

 <div className="flex flex-wrap items-center gap-2">
 {/* Sub-tab switcher: Available Tests vs Test History vs Mistake Bank */}
 <div className="inline-flex bg-[var(--bg-subtle)] p-1 rounded-lg border border-[var(--border-hairline)]">
 <button
 onClick={() => setSubTab("library")}
 className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md transition cursor-pointer ${subTab === "library"
 ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
 : "text-[var(--text-secondary)]"
 }`}
 >
 <Layers className="h-3.5 w-3.5" />
 <span>Tests ({tests.length})</span>
 </button>
 <button
 onClick={() => setSubTab("history")}
 className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md transition cursor-pointer ${subTab === "history"
 ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
 : "text-[var(--text-secondary)]"
 }`}
 >
 <History className="h-3.5 w-3.5" />
 <span>Attempts ({historyAttempts.length})</span>
 </button>
 <button
 onClick={() => setSubTab("curated")}
 className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md transition cursor-pointer ${subTab === "curated"
 ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
 : "text-[var(--text-secondary)]"
 }`}
 >
 <FileCheck2 className="h-3.5 w-3.5" />
 <span>Curated Bank ({curatedQuestions.length})</span>
 </button>
 {onOpenMistakes && (
 <button
 type="button"
 onClick={onOpenMistakes}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-md text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition cursor-pointer"
 >
 <span>Mistake Bank</span>
 </button>
 )}
 </div>
 </div>
 </div>

 {/* Four Primary Practice Choices */}
 <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
 <button
 type="button"
 onClick={() => {
 setCreateScope("select_units")
 setView("create")
 }}
 className="ep-panel p-3.5 text-left hover:border-[var(--accent-primary)] transition cursor-pointer"
 >
 <div className="text-xs font-semibold text-[var(--text-primary)]">Unit practice</div>
 <div className="text-[11.5px] text-[var(--text-secondary)] mt-0.5">
 {initialUnitId
 ? `Test ${subject.units.find((u) => u.id === initialUnitId)?.title ?? "selected unit"}`
 : "Focused check on any unit"}
 </div>
 </button>
 <button
 type="button"
 onClick={() => {
 setCreateScope("entire_syllabus")
 setView("create")
 }}
 className="ep-panel p-3.5 text-left hover:border-[var(--accent-primary)] transition cursor-pointer"
 >
 <div className="text-xs font-semibold text-[var(--text-primary)]">Full examination</div>
 <div className="text-[11.5px] text-[var(--text-secondary)] mt-0.5">
 Timed multi-unit mock paper
 </div>
 </button>
 <button
 type="button"
 onClick={() => {
 const url = new URL(window.location.href)
 url.searchParams.set("tab", "pyq")
 window.history.pushState({}, "", url.toString())
 window.dispatchEvent(new PopStateEvent("popstate"))
 }}
 className="ep-panel p-3.5 text-left hover:border-[var(--accent-primary)] transition cursor-pointer"
 >
 <div className="text-xs font-semibold text-[var(--text-primary)]">Past paper practice</div>
 <div className="text-[11.5px] text-[var(--text-secondary)] mt-0.5">
 Practice from uploaded exam papers
 </div>
 </button>
 <button
 type="button"
 onClick={() => onOpenWeakAreas?.()}
 className="ep-panel p-3.5 text-left hover:border-[var(--accent-primary)] transition cursor-pointer"
 >
 <div className="text-xs font-semibold text-[var(--text-primary)]">Practise weak areas</div>
 <div className="text-[11.5px] text-[var(--text-secondary)] mt-0.5">
 Targeted retest from Mistake Bank
 </div>
 </button>
 </div>

 {/* ======================================================== */}
 {/* SUB-TAB A: AVAILABLE TESTS (LIBRARY) */}
 {/* ======================================================== */}
 {subTab === "library" && (
 <div className="space-y-4">
 {testsError && (
 <div className="flex items-center gap-2.5 p-3.5 rounded-xl border border-red-200 bg-red-50 dark:border-red-900/50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-xs">
 <AlertCircle className="h-4 w-4 shrink-0" />
 <span>Failed to load tests: {(testsError as Error).message}</span>
 </div>
 )}

 {isLoadingTests && (
 <div className="py-12 text-center animate-pulse space-y-3">
 <div className="h-5 w-48 bg-[var(--bg-hover)] rounded mx-auto" />
 <div className="h-28 max-w-4xl bg-[var(--bg-subtle)] dark:bg-[var(--bg-surface)] rounded-xl mx-auto" />
 </div>
 )}

 {!isLoadingTests && tests.length === 0 && (
 <div className="p-12 text-center rounded-2xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
 <div className="h-12 w-12 rounded-xl bg-[var(--accent-soft)] text-[var(--accent-primary)] flex items-center justify-center mx-auto mb-3 border border-[var(--border-hairline)]">
 <FileCheck2 className="h-6 w-6" />
 </div>
 <h3 className="text-base font-bold text-[var(--text-primary)]">
 No Tests in Available Library
 </h3>
 <p className="text-xs text-[var(--text-muted)] max-w-sm mx-auto mt-1 mb-4 leading-relaxed">
 Create a syllabus-anchored mock test by configuring scope, question types, and deterministic distribution.
 </p>
 <button
 onClick={() => setView("create")}
 className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] text-xs font-semibold transition"
 >
 <Plus className="h-4 w-4" />
 <span>Configure First Test</span>
 </button>
 </div>
 )}

 {!isLoadingTests && tests.length > 0 && (
 <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
 {tests.map((t) => {
 const lifecycle = getLifecycleState(t)
 const isCompleted = lifecycle.type === "completed" || lifecycle.type === "auto_submitted"
 const hasScore = t.obtained_marks !== null && t.obtained_marks !== undefined

 return (
 <div
 key={t.id}
 className="p-5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] dark:hover:border-slate-700 transition space-y-3.5 shadow-xs"
 >
 <div className="flex items-start justify-between gap-3">
 <div>
 <div className="flex items-center gap-2 mb-1">
 <span
 className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${t.difficulty === "easy"
 ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800"
 : t.difficulty === "medium"
 ? "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400 border border-amber-200 dark:border-amber-800"
 : "bg-purple-50 text-purple-700 dark:bg-purple-950/50 dark:text-purple-400 border border-purple-200 dark:border-purple-800"
 }`}
 >
 {t.difficulty}
 </span>
 <span className="text-[11px] font-medium text-[var(--text-muted)] capitalize">
 {t.scope === "pyq_practice" ? "Practice All Selected Questions" : t.scope.replace("_", " ")}
 </span>
 </div>

 <h3 className="text-sm font-bold text-[var(--text-primary)] line-clamp-1">
 {t.title}
 </h3>
 </div>

 {/* Explicit Lifecycle State Badge */}
 <span
 className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wide shrink-0 border ${lifecycle.badgeClass}`}
 >
 {lifecycle.label}
 </span>
 </div>

 {/* Metrics Pill Grid */}
 <div className="grid grid-cols-3 gap-2 py-2 border-y border-slate-100 dark:border-slate-800/80 text-center">
 <div>
 <span className="block text-xs font-bold text-[var(--text-primary)]">
 {t.total_questions}
 </span>
 <span className="text-[10px] text-[var(--text-muted)]">Questions</span>
 </div>
 <div>
 <span className="block text-xs font-bold text-[var(--accent-primary)]">
 {t.total_marks}
 </span>
 <span className="text-[10px] text-[var(--text-muted)]">Max Marks</span>
 </div>
 <div>
 <span className="block text-xs font-bold text-[var(--text-primary)]">
 {t.time_limit_mins}m
 </span>
 <span className="text-[10px] text-[var(--text-muted)]">Time Limit</span>
 </div>
 </div>

 {/* Practice-All vs Original Exam Pattern Notice */}
 {t.scope === "pyq_practice" && (
 <div className="text-[11px] px-2.5 py-1.5 rounded-md bg-[var(--bg-subtle)] border border-[var(--border-hairline)] text-[var(--text-secondary)]">
 Practice-all mode: {t.total_marks} marks across {t.total_questions} selected source questions (original exam optional/attainable mark rules are not simulated).
 </div>
 )}

 {/* If Completed: Prominent Score Display */}
 {isCompleted && hasScore && (
 <div className="flex items-center justify-between p-2.5 rounded-lg bg-[var(--accent-soft)] border border-[var(--border-hairline)]/40 text-xs">
 <span className="text-[var(--text-secondary)] font-medium">Attempt Result:</span>
 <div className="flex items-center gap-1.5">
 <span className="font-bold text-[var(--text-primary)]">
 {t.obtained_marks} / {t.total_marks} marks
 </span>
 <span className="text-[11px] font-black text-[var(--accent-primary)] bg-[var(--accent-soft)] px-2 py-0.5 rounded">
 {Math.round(t.percentage || 0)}%
 </span>
 </div>
 </div>
 )}

 {/* Actions Toolbar */}
 <div className="flex items-center justify-between pt-1">
 <span className="text-[11px] text-[var(--text-muted)] flex items-center gap-1">
 <Calendar className="h-3 w-3" />
 <span>{new Date(t.created_at).toLocaleDateString()}</span>
 </span>

 <div className="flex items-center gap-1.5">
 {/* Completed or Auto Submitted: View Results & Review Questions */}
 {isCompleted && t.attempt_id ? (
 <>
 <button
 onClick={() => {
 setResultsAttemptId(t.attempt_id!)
 setView("results")
 }}
 className="inline-flex items-center gap-1 px-3 py-1 rounded-md text-xs font-bold bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] transition shadow-xs"
 >
 <Award className="h-3 w-3" />
 <span>View Results</span>
 </button>
 <button
 onClick={() => {
 setResultsAttemptId(t.attempt_id!)
 setView("results")
 }}
 className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-hover)] border border-[var(--border-hairline)] transition"
 >
 <span>Review Questions</span>
 </button>
 </>
 ) : lifecycle.type === "ready" ? (
 <button
 onClick={() => startExamMutation.mutate(t.id)}
 disabled={startExamMutation.isPending}
 className="inline-flex items-center gap-1 px-3 py-1 rounded-md text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white transition shadow-xs"
 >
 <Play className="h-3 w-3" />
 <span>Start Test</span>
 </button>
 ) : lifecycle.type === "in_progress" ? (
 <button
 onClick={() => startExamMutation.mutate(t.id)}
 disabled={startExamMutation.isPending}
 className="inline-flex items-center gap-1 px-3 py-1 rounded-md text-xs font-bold bg-purple-600 hover:bg-purple-700 text-white transition shadow-xs"
 >
 <Play className="h-3 w-3" />
 <span>Continue Test</span>
 </button>
 ) : lifecycle.type === "not_started" ? (
 <button
 onClick={() => generateQuestionsMutation.mutate(t.id)}
 disabled={generateQuestionsMutation.isPending}
 className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold text-[var(--accent-primary)] hover:bg-[var(--accent-hover)] dark:hover:bg-[var(--accent-hover)]/40 border border-[var(--accent-primary)]/30/60 transition"
 >
 {generateQuestionsMutation.isPending ? (
 <Loader2 className="h-3 w-3 animate-spin" />
 ) : (
 <Sparkles className="h-3 w-3" />
 )}
 <span>Generate Questions</span>
 </button>
 ) : lifecycle.type === "failed" ? (
 <button
 onClick={() => generateQuestionsMutation.mutate(t.id)}
 disabled={generateQuestionsMutation.isPending}
 className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/40 border border-red-200 dark:border-red-900/60 transition"
 >
 <RefreshCw className="h-3 w-3" />
 <span>Retry Generation</span>
 </button>
 ) : null}

 {/* View Plan Button */}
 <button
 onClick={() => {
 setSelectedTestId(t.id)
 setActiveTestDetail(null)
 setView("detail")
 }}
 className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] border border-[var(--border-hairline)] transition"
 title="View Test Distribution Plan"
 >
 <Eye className="h-3 w-3" />
 <span>Plan</span>
 </button>

 {/* Delete or Archive Button */}
 <button
 onClick={() => handleDeleteTest(t)}
 disabled={deleteTestMutation.isPending}
 className="p-1 text-[var(--text-muted)] hover:text-red-500 transition rounded"
 title={t.attempt_id ? "Archive Test" : "Delete Test"}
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
 </div>
 )}

 {/* ======================================================== */}
 {/* SUB-TAB B: TEST HISTORY (PREVIOUS EXAM ATTEMPTS) */}
 {/* ======================================================== */}
 {subTab === "history" && (
 <div className="space-y-4">
 {historyError && (
 <div className="flex items-center gap-2.5 p-3.5 rounded-xl border border-red-200 bg-red-50 dark:border-red-900/50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-xs">
 <AlertCircle className="h-4 w-4 shrink-0" />
 <span>Failed to load test history: {(historyError as Error).message}</span>
 </div>
 )}

 {isLoadingHistory && (
 <div className="py-12 text-center animate-pulse space-y-3">
 <div className="h-5 w-48 bg-[var(--bg-hover)] rounded mx-auto" />
 <div className="h-28 max-w-4xl bg-[var(--bg-subtle)] dark:bg-[var(--bg-surface)] rounded-xl mx-auto" />
 </div>
 )}

 {!isLoadingHistory && historyAttempts.length === 0 && (
 <div className="p-12 text-center rounded-2xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
 <div className="h-12 w-12 rounded-xl bg-purple-50 dark:bg-purple-950/60 text-purple-600 dark:text-purple-400 flex items-center justify-center mx-auto mb-3 border border-purple-100 dark:border-purple-900">
 <History className="h-6 w-6" />
 </div>
 <h3 className="text-base font-bold text-[var(--text-primary)]">
 No Completed Test Attempts Yet
 </h3>
 <p className="text-xs text-[var(--text-muted)] max-w-sm mx-auto mt-1 mb-4 leading-relaxed">
 Take and submit a mock test from the Available Tests library to view comprehensive performance reports and question-by-question reviews here.
 </p>
 <button
 onClick={() => setSubTab("library")}
 className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] text-xs font-semibold transition"
 >
 <span>Go to Available Tests</span>
 </button>
 </div>
 )}

 {!isLoadingHistory && historyAttempts.length > 0 && (
 <div className="space-y-3">
 {historyAttempts.map((h: TestHistoryItem) => {
 const isAuto = h.submission_mode === "auto_submitted"
 const hasScore = h.obtained_marks !== null && h.obtained_marks !== undefined

 return (
 <div
 key={h.attempt_id}
 className="p-5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] dark:hover:border-slate-700 transition space-y-3 shadow-xs"
 >
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
 <div>
 <div className="flex items-center gap-2 mb-1">
 <span
 className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${h.difficulty === "easy"
 ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800"
 : h.difficulty === "medium"
 ? "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400 border border-amber-200 dark:border-amber-800"
 : "bg-purple-50 text-purple-700 dark:bg-purple-950/50 dark:text-purple-400 border border-purple-200 dark:border-purple-800"
 }`}
 >
 {h.difficulty}
 </span>

 <span
 className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider ${isAuto
 ? "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400 border border-amber-200 dark:border-amber-800"
 : "bg-[var(--accent-soft)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30"
 }`}
 >
 {isAuto ? "Auto Submitted" : "Manual Submission"}
 </span>

 <span className="text-[11px] text-[var(--text-muted)] flex items-center gap-1">
 <Clock className="h-3 w-3" />
 <span>{new Date(h.started_at).toLocaleString()}</span>
 </span>
 </div>

 <h3 className="text-base font-bold text-[var(--text-primary)]">
 {h.test_title}
 </h3>
 </div>

 {/* Score Badge */}
 {hasScore && (
 <div className="flex items-center gap-3 bg-[var(--bg-subtle)]/80 px-3.5 py-2 rounded-lg border border-[var(--border-hairline)] shrink-0">
 <div>
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] block leading-tight">
 Score
 </span>
 <span className="text-sm font-black text-[var(--text-primary)]">
 {h.obtained_marks} / {h.total_marks}
 </span>
 </div>
 <span className="text-lg font-black text-[var(--accent-primary)]">
 {Math.round(h.percentage || 0)}%
 </span>
 </div>
 )}
 </div>

 {/* Meta info & Question breakdown */}
 <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100 dark:border-slate-800/80 text-xs">
 <div className="flex items-center gap-4 text-[var(--text-muted)]">
 <span>{h.total_questions} Questions</span>
 <span>•</span>
 <span>Time Limit: {h.time_limit_mins}m</span>
 {h.time_taken_seconds !== null && h.time_taken_seconds !== undefined && (
 <>
 <span>•</span>
 <span>
 Time Taken: {Math.floor(h.time_taken_seconds / 60)}m {h.time_taken_seconds % 60}s
 </span>
 </>
 )}
 </div>

 {/* Actions */}
 <div className="flex items-center gap-2">
 <button
 onClick={() => {
 setResultsAttemptId(h.attempt_id)
 setView("results")
 }}
 className="inline-flex items-center gap-1 px-3 py-1 rounded-md text-xs font-bold bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] transition shadow-xs"
 >
 <Award className="h-3 w-3" />
 <span>View Results</span>
 </button>

 <button
 onClick={() => {
 setResultsAttemptId(h.attempt_id)
 setView("results")
 }}
 className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-hover)] border border-[var(--border-hairline)] transition"
 >
 <Eye className="h-3 w-3" />
 <span>Review Questions</span>
 </button>
 </div>
 </div>
 </div>
 )
 })}
 </div>
 )}
 </div>
 )}

 {subTab === "curated" && (
  <div className="space-y-4">
   <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-3">
    <div className="text-xs text-[var(--text-secondary)]">
     <strong className="text-[var(--text-primary)]">Prepared Practice Bank (Zero-AI):</strong>{" "}
     Original practice questions with marking rubrics. Not actual previous-year exam questions (PYQs).
    </div>
    <input
     type="text"
     value={curatedConceptFilter}
     onChange={(e) => setCuratedConceptFilter(e.target.value)}
     placeholder="Filter by concept ID (e.g. ES.FND.001)"
     className="rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs text-[var(--text-primary)]"
    />
   </div>

   {isLoadingCurated ? (
    <div className="flex items-center gap-2 py-8 text-xs text-[var(--text-secondary)]">
     <Loader2 className="h-4 w-4 animate-spin" />
     <span>Loading curated practice questions...</span>
    </div>
   ) : curatedQuestions.length === 0 ? (
    <div className="rounded-lg border border-[var(--border-hairline)] p-6 text-center text-xs text-[var(--text-secondary)]">
     No curated practice questions matched this filter.
    </div>
   ) : (
    <div className="space-y-3">
     {curatedQuestions.map((q) => {
      const evalRes = curatedEvals[q.question_id]
      return (
       <div
        key={q.question_id}
        className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-3"
       >
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
         <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-mono font-semibold text-[var(--accent-primary)]">{q.question_id}</span>
          <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 font-medium text-[var(--text-secondary)]">{q.concept_id}</span>
          <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 capitalize text-[var(--text-secondary)]">{q.type} · {q.marks}m</span>
          <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--text-muted)]">Not a PYQ</span>
         </div>
         <span className="text-[var(--text-muted)]">{q.verification_status}</span>
        </div>

        <p className="text-sm font-medium text-[var(--text-primary)]">{q.question}</p>

        <div className="flex flex-col sm:flex-row gap-2">
         <input
          type="text"
          value={curatedAnswers[q.question_id] || ""}
          onChange={(e) => setCuratedAnswers((prev) => ({ ...prev, [q.question_id]: e.target.value }))}
          placeholder={q.type === "numerical" ? "Enter numerical value(s)..." : "Enter your answer for rubric self-check..."}
          className="flex-1 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 px-3 py-1.5 text-xs text-[var(--text-primary)]"
         />
         <button
          type="button"
          disabled={!(curatedAnswers[q.question_id] || "").trim() || evaluatingQId === q.question_id}
          onClick={async () => {
           setEvaluatingQId(q.question_id)
           try {
            const res = await curatedKnowledgeApi.evaluateQuestion(q.question_id, curatedAnswers[q.question_id])
            setCuratedEvals((prev) => ({ ...prev, [q.question_id]: res }))
           } finally {
            setEvaluatingQId(null)
           }
          }}
          className="inline-flex items-center justify-center gap-1.5 rounded-md bg-[var(--accent-primary)] px-3 py-1.5 text-xs font-semibold text-[var(--accent-ink)] disabled:opacity-50 cursor-pointer"
         >
          {evaluatingQId === q.question_id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
          <span>Check Answer</span>
         </button>
        </div>

        {evalRes && (
         <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 p-3 text-xs space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
           <span className="font-semibold text-[var(--text-primary)]">
            {evalRes.is_authoritative && evalRes.awarded_marks !== null
             ? `Numerical Score: ${evalRes.awarded_marks} / ${evalRes.max_marks}`
             : `Rubric Self-Check (${evalRes.max_marks}m max · Non-authoritative)`}
           </span>
           <span className="text-[11px] text-[var(--text-muted)]">{evalRes.evaluation_mode}</span>
          </div>
          <p className="text-[var(--text-secondary)]">{evalRes.advisory_note}</p>
          {evalRes.reference_answer && (
           <p className="text-[var(--text-primary)]">
            <strong>Reference Answer:</strong> {evalRes.reference_answer}
           </p>
          )}
         </div>
        )}
       </div>
      )
     })}
    </div>
   )}
  </div>
 )}
 </div>
 )
}
