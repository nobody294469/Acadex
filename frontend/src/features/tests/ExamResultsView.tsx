import React, { useState, useEffect, useRef } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { testsApi } from "@/api/tests"
import { ProvenanceBadge } from "@/components/ProvenanceBadge"
import { RichAcademicContent } from "@/components/RichAcademicContent"
import type { EvaluationResultRead, QuestionEvaluationItem } from "@/api/tests"
import {
 ArrowLeft,
 CheckCircle2,
 ChevronDown,
 ChevronUp,
 XCircle,
 AlertTriangle,
 MinusCircle,
 RefreshCw,
 Loader2,
 Clock,
 Sparkles,
} from "lucide-react"

interface ExamResultsViewProps {
 attemptId: number
 onBack: () => void
}

export const ExamResultsView: React.FC<ExamResultsViewProps> = ({ attemptId, onBack }) => {
 const queryClient = useQueryClient()
 const [filter, setFilter] = useState<"all" | "correct" | "partial" | "incorrect" | "unanswered">("all")
 const [expandedMap, setExpandedMap] = useState<Record<number, boolean>>({})

 // Fetch results
 const {
 data: result,
 isLoading,
 isError,
 error,
 refetch,
 } = useQuery({
 queryKey: ["exam-results", attemptId],
 queryFn: () => testsApi.getAttemptResults(attemptId),
 refetchInterval: (query) => {
 // Poll every 3 seconds if evaluation is currently in progress
 const data = query.state.data
 if (data && data.evaluation_status === "evaluating") {
 return 3000
 }
 return false
 },
 })

 // Trigger evaluation mutation
 const evaluateMutation = useMutation({
 mutationFn: () => testsApi.evaluateAttempt(attemptId),
 onSuccess: (data) => {
 queryClient.setQueryData(["exam-results", attemptId], data)
 },
 })

 const hasTriggeredRef = useRef(false)
 const isEvaluatePending = evaluateMutation.isPending
 const triggerEvaluation = evaluateMutation.mutate

 // Auto-trigger evaluation if attempt was not yet evaluated (idempotent, once)
 useEffect(() => {
 if (result && result.evaluation_status === "not_evaluated" && !isEvaluatePending && !hasTriggeredRef.current) {
 hasTriggeredRef.current = true
 triggerEvaluation()
 }
 }, [result, isEvaluatePending, triggerEvaluation])

 if (isLoading) {
 return (
 <div className="py-20 text-center flex flex-col items-center justify-center gap-3">
 <Loader2 className="h-8 w-8 animate-spin text-[var(--accent-primary)]" />
 <span className="text-sm font-medium text-[var(--text-secondary)]">
 Loading exam evaluation & results...
 </span>
 </div>
 )
 }

 if (isError) {
 return (
 <div className="max-w-xl mx-auto py-12 px-4 text-center space-y-4">
 <div className="p-4 rounded-xl border border-red-200 bg-red-50 dark:border-red-900/50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-xs">
 Failed to load results: {(error as Error).message}
 </div>
 <button
 onClick={onBack}
 className="px-4 py-2 rounded-lg bg-[var(--bg-hover)] text-[var(--text-primary)] dark:text-slate-200 text-xs font-semibold"
 >
 Back to Tests
 </button>
 </div>
 )
 }

 const currentResult = result as EvaluationResultRead
 const isEvaluating = currentResult?.evaluation_status === "evaluating" || evaluateMutation.isPending
 const isFailed = currentResult?.evaluation_status === "failed"

 // Evaluating State View
 if (isEvaluating) {
 return (
 <div className="max-w-xl mx-auto py-16 px-4 text-center space-y-6">
 <div className="bg-[var(--bg-surface)] rounded-2xl border border-[var(--border-hairline)] p-8 shadow-sm space-y-5">
 <div className="h-16 w-16 bg-[var(--accent-soft)] text-[var(--accent-primary)] rounded-2xl flex items-center justify-center mx-auto border border-[var(--accent-primary)]/30">
 <Loader2 className="h-8 w-8 animate-spin" />
 </div>

 <div className="space-y-2">
 <h2 className="text-xl font-bold text-[var(--text-primary)]">
 Evaluating Exam Submission
 </h2>
 <p className="text-xs text-[var(--text-muted)] max-w-sm mx-auto leading-relaxed">
 Evaluating deterministic answers and assessing subjective responses against rubric criteria...
 </p>
 </div>

 <div className="p-3.5 rounded-xl bg-[var(--bg-subtle)] border border-[var(--border-hairline)] text-xs text-[var(--text-secondary)] text-left flex items-center gap-2.5">
 <Sparkles className="h-4 w-4 text-[var(--accent-primary)] shrink-0" />
 <span>Structured academic evaluation running. Results will appear automatically.</span>
 </div>

 <button
 onClick={() => refetch()}
 className="inline-flex items-center gap-1.5 text-xs text-[var(--accent-primary)] hover:underline font-medium"
 >
 <RefreshCw className="h-3.5 w-3.5" />
 <span>Check Status Now</span>
 </button>
 </div>
 </div>
 )
 }

 // Failed State View
 if (isFailed) {
 return (
 <div className="max-w-xl mx-auto py-16 px-4 text-center space-y-6">
 <div className="bg-[var(--bg-surface)] rounded-2xl border border-red-200 dark:border-red-900/60 p-8 shadow-sm space-y-5">
 <div className="h-16 w-16 bg-red-50 dark:bg-red-950/60 text-red-600 dark:text-red-400 rounded-2xl flex items-center justify-center mx-auto border border-red-200 dark:border-red-800">
 <XCircle className="h-8 w-8" />
 </div>

 <div className="space-y-2">
 <h2 className="text-xl font-bold text-[var(--text-primary)]">
 Evaluation Incomplete
 </h2>
 <p className="text-xs text-red-600 dark:text-red-400 max-w-sm mx-auto leading-relaxed">
 {currentResult.error_message || "An error occurred during evaluation."}
 </p>
 </div>

 <div className="flex items-center justify-center gap-3 pt-2">
 <button
 onClick={() => evaluateMutation.mutate()}
 disabled={evaluateMutation.isPending}
 className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] text-xs font-semibold transition"
 >
 <RefreshCw className="h-3.5 w-3.5" />
 <span>Retry Evaluation</span>
 </button>
 <button
 onClick={onBack}
 className="px-4 py-2 rounded-lg bg-[var(--bg-subtle)] hover:bg-[var(--bg-hover)] dark:hover:bg-slate-700 text-[var(--text-primary)] text-xs font-semibold transition"
 >
 Back
 </button>
 </div>
 </div>
 </div>
 )
 }

 // Filter questions
 const questions = currentResult.question_evaluations || []
 const filteredQuestions = questions.filter((q) => {
 if (filter === "all") return true
 return q.outcome === filter
 })

 // Summary counts
  const correctCount = questions.filter((q) => q.outcome === "correct").length
  const partialCount = questions.filter((q) => q.outcome === "partial").length
  const incorrectCount = questions.filter((q) => q.outcome === "incorrect").length
  const unansweredCount = questions.filter((q) => q.outcome === "unanswered").length
  const isMockEval = currentResult.provenance === "mock" || !currentResult.provenance || currentResult.provenance === "unknown"

  const isCardExpanded = (q: QuestionEvaluationItem, idx: number) => {
    const key = q.question_id || idx
    if (key in expandedMap) return expandedMap[key]
    return q.outcome !== "unanswered"
  }

  const toggleCard = (q: QuestionEvaluationItem, idx: number) => {
    const key = q.question_id || idx
    setExpandedMap((prev) => ({ ...prev, [key]: !isCardExpanded(q, idx) }))
  }

  const setAllExpanded = (val: boolean) => {
    const next: Record<number, boolean> = {}
    questions.forEach((q, idx) => {
      next[q.question_id || idx] = val
    })
    setExpandedMap(next)
  }

  return (
  <div className="space-y-6 max-w-4xl mx-auto pb-16">
  {/* Top Navigation */}
  <div className="flex items-center justify-between">
  <button
  onClick={onBack}
  className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
  >
  <ArrowLeft className="h-4 w-4" />
  <span>Back to Tests</span>
  </button>

  <span className="text-xs text-[var(--text-muted)] flex items-center gap-1">
  <Clock className="h-3.5 w-3.5" />
  <span>
  {currentResult.evaluated_at
  ? `Evaluated ${new Date(currentResult.evaluated_at).toLocaleString()}`
  : "Completed"}
  </span>
  </span>
  </div>

  {/* Main Score Banner */}
  <div className="rounded-2xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 sm:p-8 shadow-sm">
  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-6">
  <div className="space-y-1.5">
  <div className="flex items-center gap-2 flex-wrap">
  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-[var(--accent-soft)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30 inline-block">
  Assessment Report
  </span>
  <ProvenanceBadge
    provenance={currentResult.provenance || "unknown"}
    provider={currentResult.provider}
    model={currentResult.model}
  />
  </div>
  <h1 className="text-2xl font-bold text-[var(--text-primary)] tracking-tight">
  {currentResult.test_title}
  </h1>
  <p className="text-xs text-[var(--text-muted)]">
  {isMockEval
    ? "Demonstrative / unverified assessment result. Does not affect verified academic mastery."
    : "Exam submission finalized & verified against question-specific rubric criteria."}
  </p>
  </div>

 {/* Primary Score Pill */}
 <div className="flex items-center gap-4 bg-[var(--bg-subtle)] p-4 rounded-2xl border border-[var(--border-hairline)]/80 dark:border-slate-700/80 self-start sm:self-auto shrink-0">
 <div className="h-14 w-14 rounded-xl bg-[var(--accent-primary)] text-[var(--accent-ink)] flex items-center justify-center font-black text-xl shadow-xs">
 {Math.round(currentResult.percentage)}%
 </div>
 <div>
 <div className="text-2xl font-black text-[var(--text-primary)] leading-none">
 {currentResult.obtained_marks}
 <span className="text-sm font-semibold text-[var(--text-muted)] ml-1">
 / {currentResult.total_marks}
 </span>
 </div>
 <span className="text-[11px] font-medium text-[var(--text-muted)] mt-1 block">
 Total Score Awarded
 </span>
 </div>
 </div>
 </div>

 {/* Breakdown Statistics */}
 <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6 pt-6 border-t border-slate-100 dark:border-slate-800">
 <div className="p-3 rounded-xl bg-[var(--bg-subtle)]/70 dark:bg-[var(--bg-subtle)]/40 border border-slate-100 dark:border-slate-800">
 <div className="flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400 text-xs font-semibold mb-0.5">
 <CheckCircle2 className="h-3.5 w-3.5" />
 <span>Correct</span>
 </div>
 <div className="text-lg font-bold text-[var(--text-primary)]">{correctCount}</div>
 </div>

 <div className="p-3 rounded-xl bg-[var(--bg-subtle)]/70 dark:bg-[var(--bg-subtle)]/40 border border-slate-100 dark:border-slate-800">
 <div className="flex items-center gap-1.5 text-amber-600 dark:text-amber-400 text-xs font-semibold mb-0.5">
 <AlertTriangle className="h-3.5 w-3.5" />
 <span>Partial Credit</span>
 </div>
 <div className="text-lg font-bold text-[var(--text-primary)]">{partialCount}</div>
 </div>

 <div className="p-3 rounded-xl bg-[var(--bg-subtle)]/70 dark:bg-[var(--bg-subtle)]/40 border border-slate-100 dark:border-slate-800">
 <div className="flex items-center gap-1.5 text-red-600 dark:text-red-400 text-xs font-semibold mb-0.5">
 <XCircle className="h-3.5 w-3.5" />
 <span>Incorrect</span>
 </div>
 <div className="text-lg font-bold text-[var(--text-primary)]">{incorrectCount}</div>
 </div>

 <div className="p-3 rounded-xl bg-[var(--bg-subtle)]/70 dark:bg-[var(--bg-subtle)]/40 border border-slate-100 dark:border-slate-800">
 <div className="flex items-center gap-1.5 text-[var(--text-muted)] text-xs font-semibold mb-0.5">
 <MinusCircle className="h-3.5 w-3.5" />
 <span>Unanswered</span>
 </div>
 <div className="text-lg font-bold text-[var(--text-primary)]">{unansweredCount}</div>
 </div>
 </div>
 </div>

 {/* Filter Tabs & Navigation */}
 <div className="space-y-3">
 <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-3">
 <div className="flex items-center gap-1.5 overflow-x-auto">
 {[
 { key: "all", label: "All Questions", count: questions.length },
 { key: "correct", label: "Correct", count: correctCount },
 { key: "partial", label: "Partial", count: partialCount },
 { key: "incorrect", label: "Incorrect", count: incorrectCount },
 { key: "unanswered", label: "Unanswered", count: unansweredCount },
 ].map((tab) => (
 <button
 key={tab.key}
 onClick={() => setFilter(tab.key as any)}
 className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition whitespace-nowrap ${
 filter === tab.key
 ? "bg-[var(--accent-primary)] text-[var(--accent-ink)] shadow-xs"
 : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
 }`}
 >
 {tab.label} ({tab.count})
 </button>
 ))}
 </div>

 <div className="flex items-center gap-2">
 <button
 type="button"
 onClick={() => setAllExpanded(true)}
 className="text-xs font-medium text-[var(--accent-primary)] hover:underline"
 >
 Expand all
 </button>
 <span className="text-[var(--text-muted)]">·</span>
 <button
 type="button"
 onClick={() => setAllExpanded(false)}
 className="text-xs font-medium text-[var(--text-secondary)] hover:underline"
 >
 Collapse all
 </button>
 </div>
 </div>

 {/* Quick Question Jump Pills */}
 {questions.length > 0 && (
 <div className="flex flex-wrap items-center gap-1.5">
 <span className="text-[11px] font-semibold text-[var(--text-muted)] mr-1">Jump:</span>
 {questions.map((q, idx) => {
 const colorCls =
 q.outcome === "correct"
 ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30"
 : q.outcome === "partial"
 ? "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30"
 : q.outcome === "incorrect"
 ? "bg-red-500/15 text-red-700 dark:text-red-300 border-red-500/30"
 : "bg-[var(--bg-subtle)] text-[var(--text-muted)] border-[var(--border-hairline)]"
 return (
 <button
 key={q.question_id || idx}
 type="button"
 onClick={() => {
 setFilter("all")
 setExpandedMap((prev) => ({ ...prev, [q.question_id || idx]: true }))
 document.getElementById(`eval-q-${q.question_id || idx}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" })
 }}
 className={`px-2 py-0.5 rounded text-[11px] font-semibold border transition hover:opacity-80 ${colorCls}`}
 >
 Q{idx + 1}
 </button>
 )
 })}
 </div>
 )}
 </div>

 {/* Questions Breakdown List */}
 <div className="space-y-3">
 {filteredQuestions.map((q, idx) => (
 <QuestionEvaluationCard
 key={q.question_id || idx}
 index={questions.indexOf(q) + 1 || idx + 1}
 item={q}
 expanded={isCardExpanded(q, idx)}
 onToggle={() => toggleCard(q, idx)}
 />
 ))}

 {filteredQuestions.length === 0 && (
 <div className="py-12 text-center text-xs text-[var(--text-muted)]">
 No questions match the selected filter.
 </div>
 )}
 </div>
 </div>
 )
}

interface QuestionEvaluationCardProps {
 index: number
 item: QuestionEvaluationItem
 expanded: boolean
 onToggle: () => void
}

const QuestionEvaluationCard: React.FC<QuestionEvaluationCardProps> = ({ index, item, expanded, onToggle }) => {
 const isCorrect = item.outcome === "correct"
 const isPartial = item.outcome === "partial"
 const isIncorrect = item.outcome === "incorrect"

 const outcomeBadge = isCorrect ? (
 <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
 <CheckCircle2 className="h-3 w-3" />
 <span>Correct</span>
 </span>
 ) : isPartial ? (
 <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300 border border-amber-200 dark:border-amber-800">
 <AlertTriangle className="h-3 w-3" />
 <span>Partial Credit</span>
 </span>
 ) : isIncorrect ? (
 <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-red-50 text-red-700 dark:bg-red-950/50 dark:text-red-300 border border-red-200 dark:border-red-800">
 <XCircle className="h-3 w-3" />
 <span>Incorrect</span>
 </span>
 ) : (
 <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-[var(--bg-subtle)] text-[var(--text-secondary)] dark:bg-[var(--bg-subtle)] dark:text-[var(--text-muted)] border border-[var(--border-hairline)]">
 <MinusCircle className="h-3 w-3" />
 <span>Unanswered</span>
 </span>
 )

 return (
 <div
   id={`eval-q-${item.question_id || index}`}
   className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5 space-y-4 shadow-xs transition hover:border-[var(--border-strong)] dark:hover:border-slate-700"
 >
 {/* Header (Clickable to expand/collapse) */}
 <button
   type="button"
   onClick={onToggle}
   className="w-full flex items-center justify-between gap-3 text-left"
 >
 <div className="flex items-center gap-2 min-w-0 flex-1 flex-wrap">
 <span className="font-bold text-xs text-[var(--text-muted)] shrink-0">Q{index}</span>
 <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-[var(--bg-subtle)] text-[var(--text-secondary)] border border-[var(--border-hairline)] shrink-0">
 {item.question_type.replace("_", " ")}
 </span>
 {outcomeBadge}
 {!expanded && (
 <span className="text-xs text-[var(--text-secondary)] truncate ml-1">
 {item.question_text}
 </span>
 )}
 </div>

 {/* Marks Score + Chevron */}
 <div className="flex items-center gap-3 shrink-0">
 <div className="text-right">
 <span className="text-sm font-black text-[var(--text-primary)]">
 {item.awarded_marks}
 </span>
 <span className="text-xs text-[var(--text-muted)] font-semibold ml-0.5">
 / {item.max_marks} marks
 </span>
 </div>
 {expanded ? (
 <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" />
 ) : (
 <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />
 )}
 </div>
 </button>

 {expanded && (
 <div className="space-y-4 pt-2 border-t border-[var(--border-hairline)]/60">
 {/* Question Prompt */}
 <div className="ep-prose font-semibold text-[var(--text-primary)]">
 <RichAcademicContent text={item.question_text} />
 </div>

 {/* Student's Answer */}
 <div className="p-3.5 rounded-xl bg-[var(--bg-subtle)]/40 border border-[var(--border-hairline)]/80 dark:border-slate-800 space-y-1.5">
 <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)] block">
 Your Submitted Response
 </span>
 <div className="ep-prose text-[var(--text-primary)] whitespace-pre-wrap">
 {item.student_answer ? item.student_answer : <span className="italic text-[var(--text-muted)]">No response submitted</span>}
 </div>
 </div>

 {/* Correct / Reference Answer */}
 {(item.correct_answer || item.reference_answer) && (
 <div className="p-3.5 rounded-xl bg-[var(--accent-soft)] border border-[var(--border-hairline)]/40 space-y-1.5">
 <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--accent-primary)] block">
 {item.question_type === "mcq" ? "Correct Option" : "Model Reference Answer"}
 </span>
 <div className="ep-prose text-[var(--text-primary)]">
 <RichAcademicContent text={item.reference_answer || item.correct_answer || ""} />
 </div>
 </div>
 )}

 {/* Feedback */}
 {item.feedback && (
 <div className="p-3.5 rounded-xl bg-[var(--bg-subtle)]/80 dark:bg-[var(--bg-subtle)]/30 border border-[var(--border-hairline)]/60 dark:border-slate-800 text-[var(--text-primary)] space-y-1">
 <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)] block">
 Evaluator Feedback & Analysis
 </span>
 <div className="ep-prose text-[var(--text-primary)]">
 <RichAcademicContent text={item.feedback} />
 </div>
 </div>
 )}

 {/* Missing Points */}
 {item.missing_points && item.missing_points.length > 0 && (
 <div className="p-3.5 rounded-xl bg-amber-50/50 dark:bg-amber-950/20 border border-amber-200/60 dark:border-amber-900/40 space-y-1.5 text-amber-900 dark:text-amber-200">
 <span className="text-[10px] font-bold uppercase tracking-wider text-amber-700 dark:text-amber-400 block">
 Missing Points / Omissions
 </span>
 <ul className="ep-prose list-disc list-inside space-y-0.5">
 {item.missing_points.map((pt, pIdx) => (
 <li key={pIdx}>{pt}</li>
 ))}
 </ul>
 </div>
 )}

 {/* Rubric Breakdown for Long Answers */}
 {item.rubric_breakdown && item.rubric_breakdown.length > 0 && (
 <div className="space-y-2 pt-2 border-t border-slate-100 dark:border-slate-800">
 <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)] block">
 Rubric Criteria Breakdown
 </span>
 <div className="space-y-2">
 {item.rubric_breakdown.map((r, rIdx) => (
 <div
 key={rIdx}
 className="p-3 rounded-lg border border-[var(--border-hairline)] flex items-start justify-between gap-3 bg-[var(--bg-surface)]"
 >
 <div className="space-y-1">
 <div className="ep-prose font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
 {r.satisfied ? (
 <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
 ) : (
 <XCircle className="h-4 w-4 text-red-500 shrink-0" />
 ) }
 <span>{r.criterion}</span>
 </div>
 {r.evidence && (
 <p className="text-sm text-[var(--text-muted)] pl-5 italic">
 "{r.evidence}"
 </p>
 )}
 </div>
 <span className="font-bold text-xs shrink-0 text-[var(--text-primary)]">
 +{r.marks_awarded} marks
 </span>
 </div>
 ))}
 </div>
 </div>
 )}

 {/* Solution Steps for Numerical */}
 {item.solution_steps && item.solution_steps.length > 0 && (
 <div className="p-3.5 rounded-xl bg-[var(--bg-subtle)]/40 border border-[var(--border-hairline)] space-y-1.5">
 <span className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)] block">
 Step-by-Step Calculation
 </span>
 <div className="ep-prose space-y-1 font-mono text-[var(--text-primary)]">
 {item.solution_steps.map((step, sIdx) => (
 <div key={sIdx}>{step}</div>
 ))}
 </div>
 </div>
 )}
 </div>
 )}
 </div>
 )
}
