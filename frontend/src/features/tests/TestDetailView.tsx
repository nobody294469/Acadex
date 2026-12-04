import React from "react"
import type { TestRead } from "@/api/tests"
import { SourceCitationsBar } from "@/features/study-materials/SourceCitationsBar"
import {
 ArrowLeft,
 Clock,
 HelpCircle,
 Award,
 Layers,
 CheckCircle2,
 BarChart3,
 Play,
 Sparkles,
 Loader2,
 RefreshCw,
} from "lucide-react"

interface TestDetailViewProps {
 test: TestRead
 onBack: () => void
 onStartExam?: (testId: number) => void
 onGenerateQuestions?: (testId: number) => void
 isGenerating?: boolean
 generationError?: string | null
}

export const TestDetailView: React.FC<TestDetailViewProps> = ({
 test,
 onBack,
 onStartExam,
 onGenerateQuestions,
 isGenerating = false,
 generationError = null,
}) => {
 const isGenerated = test.generation_status === "completed"

 return (
 <div className="space-y-6">
 {/* Header */}
 <div className="flex flex-wrap items-center justify-between border-b border-[var(--border-hairline)] pb-4 gap-4">
 <div>
 <button
 onClick={onBack}
 className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--accent-primary)] dark:text-[var(--text-muted)] dark:hover:text-[var(--accent-primary)] mb-1 transition"
 >
 <ArrowLeft className="h-3.5 w-3.5" />
 <span>Back to All Tests</span>
 </button>
 <div className="flex items-center gap-3">
 <h2 className="text-xl font-bold text-[var(--text-primary)] tracking-tight">
 {test.title}
 </h2>
 <span
 className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wide border ${isGenerated
 ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-400 border-emerald-200 dark:border-emerald-800"
 : test.generation_status === "failed"
 ? "bg-red-50 text-red-700 dark:bg-red-950/60 dark:text-red-400 border-red-200 dark:border-red-800"
 : "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/30"
 }`}
 >
 {isGenerated ? "Ready to Start" : test.generation_status.replace("_", " ")}
 </span>
 </div>
 <p className="text-xs text-[var(--text-muted)] mt-0.5">
 Test configuration and uniform question distribution plan saved.
 </p>
 {(test.question_emphasis && test.question_emphasis !== "balanced") || test.custom_instruction ? (
 <div className="flex flex-wrap items-center gap-2 mt-2 text-[11px]">
 {test.question_emphasis && test.question_emphasis !== "balanced" && (
 <span className="px-2 py-0.5 rounded bg-[var(--accent-soft)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30 font-medium">
 Emphasis: {test.question_emphasis.replace(/_/g, " ")}
 </span>
 )}
 {test.custom_instruction && (
 <span className="px-2 py-0.5 rounded bg-[var(--bg-subtle)] text-[var(--text-primary)] border border-[var(--border-hairline)]">
 Instructions: {test.custom_instruction}
 </span>
 )}
 </div>
 ) : null}
 </div>

 {/* Action Button */}
 <div className="flex items-center gap-2">
 {isGenerated ? (
 <button
 onClick={() => onStartExam && onStartExam(test.id)}
 className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-xs transition"
 >
 <Play className="h-4 w-4" />
 <span>Start Examination</span>
 </button>
 ) : (
 <button
 disabled={isGenerating || test.generation_status === "generating"}
 onClick={() => onGenerateQuestions && onGenerateQuestions(test.id)}
 className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] text-xs font-bold shadow-xs transition disabled:opacity-50"
 >
 {isGenerating ? (
 <>
 <Loader2 className="h-4 w-4 animate-spin" />
 <span>Generating AI Questions...</span>
 </>
 ) : test.generation_status === "failed" ? (
 <>
 <RefreshCw className="h-4 w-4" />
 <span>Retry Question Generation</span>
 </>
 ) : (
 <>
 <Sparkles className="h-4 w-4" />
 <span>Generate Exam Questions</span>
 </>
 )}
 </button>
 )}
 </div>
 </div>

 {/* Status Banner */}
 {generationError && test.generation_status !== "completed" && (
 <div
 role="alert"
 className="p-3.5 rounded-xl border border-red-200 dark:border-red-900/60 bg-red-50/70 dark:bg-red-950/30 text-xs text-red-800 dark:text-red-300"
 >
 <strong>Question generation error:</strong> {generationError}
 </div>
 )}
 {isGenerated ? (
 <div className="flex items-start gap-3 p-4 rounded-xl border border-emerald-200 bg-emerald-50/60 dark:border-emerald-900/60 dark:bg-emerald-950/30 text-emerald-900 dark:text-emerald-200 text-xs">
 <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
 <div className="flex-1">
 <span className="font-bold block">Exam Engine Ready</span>
 <span className="text-[var(--text-secondary)] mt-0.5 block leading-relaxed">
 All {test.total_questions} syllabus-grounded questions have been generated and validated. Click "Start Examination" to launch the timed exam engine with server-authoritative tracking and autosave.
 </span>
 </div>
 </div>
 ) : (
 <div className="flex items-start gap-3 p-4 rounded-xl border border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--accent-primary)] text-xs">
 <Sparkles className="h-5 w-5 text-[var(--accent-primary)] shrink-0 mt-0.5" />
 <div className="flex-1">
 <span className="font-bold block">Questions Pending Generation</span>
 <span className="text-[var(--text-secondary)] mt-0.5 block leading-relaxed">
 The distribution plan is locked. Generate the question set to enable starting the examination.
 </span>
 </div>
 </div>
 )}

 {/* Summary KPI Cards */}
 <SourceCitationsBar
   subjectId={test.subject_id}
   groundingMode={test.grounding_mode}
   citations={test.citations}
   groundingWarnings={test.grounding_warnings}
 />
 <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
 <div className="bg-[var(--bg-surface)] rounded-xl p-4 border border-[var(--border-hairline)] space-y-1">
 <div className="flex items-center gap-1.5 text-xs text-[var(--text-muted)] font-medium">
 <HelpCircle className="h-3.5 w-3.5" />
 <span>Total Questions</span>
 </div>
 <span className="text-2xl font-bold text-[var(--text-primary)] block">
 {test.total_questions}
 </span>
 </div>

 <div className="bg-[var(--bg-surface)] rounded-xl p-4 border border-[var(--border-hairline)] space-y-1">
 <div className="flex items-center gap-1.5 text-xs text-[var(--text-muted)] font-medium">
 <Award className="h-3.5 w-3.5 text-amber-500" />
 <span>Maximum Marks</span>
 </div>
 <span className="text-2xl font-bold text-[var(--accent-primary)] block">
 {test.total_marks}
 </span>
 </div>

 <div className="bg-[var(--bg-surface)] rounded-xl p-4 border border-[var(--border-hairline)] space-y-1">
 <div className="flex items-center gap-1.5 text-xs text-[var(--text-muted)] font-medium">
 <Clock className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
 <span>Time Limit</span>
 </div>
 <span className="text-2xl font-bold text-[var(--text-primary)] block">
 {test.time_limit_mins} <span className="text-xs font-normal text-[var(--text-muted)]">mins</span>
 </span>
 </div>

 <div className="bg-[var(--bg-surface)] rounded-xl p-4 border border-[var(--border-hairline)] space-y-1">
 <div className="flex items-center gap-1.5 text-xs text-[var(--text-muted)] font-medium">
 <Layers className="h-3.5 w-3.5 text-purple-500" />
 <span>Difficulty</span>
 </div>
 <span className="text-lg font-bold text-[var(--text-primary)] capitalize block mt-1">
 {test.difficulty}
 </span>
 </div>
 </div>

 {/* Scope and Question Types Breakdown */}
 <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
 {/* Scope info */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-3">
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
 Syllabus Scope
 </h3>
 <div className="text-xs text-[var(--text-secondary)] space-y-1.5">
 <div className="flex items-center justify-between">
 <span>Mode:</span>
 <span className="font-semibold text-[var(--text-primary)] capitalize">
 {test.scope.replace("_", " ")}
 </span>
 </div>
 <div className="flex items-center justify-between">
 <span>Eligible Units:</span>
 <span className="font-semibold text-[var(--text-primary)]">
 {test.distribution_plan.eligible_unit_ids.length} Units
 </span>
 </div>
 </div>
 </div>

 {/* Selected question types */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-3">
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
 Per-Type Distribution
 </h3>
 <div className="space-y-1.5">
 {test.configuration.question_types.map((qt) => (
 <div
 key={qt.question_type}
 className="flex items-center justify-between text-xs text-[var(--text-secondary)]"
 >
 <span className="capitalize font-medium text-[var(--text-primary)]">
 {qt.question_type.replace("_", " ")}
 </span>
 <span>
 {qt.question_count} Q × {qt.marks_per_question} marks ={" "}
 <strong className="text-[var(--text-primary)]">
 {qt.question_count * qt.marks_per_question} marks
 </strong>
 </span>
 </div>
 ))}
 </div>
 </div>
 </div>

 {/* Unit Distribution Plan */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-4">
 <div className="flex items-center justify-between">
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)] flex items-center gap-1.5">
 <BarChart3 className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
 <span>Deterministic Unit Allocation Plan</span>
 </h3>
 <span className="text-[11px] text-[var(--text-muted)]">
 Locked syllabus distribution
 </span>
 </div>

 <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
 {test.distribution_plan.by_unit.map((u) => (
 <div
 key={u.unit_id}
 className="p-3.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 dark:bg-[var(--bg-subtle)]/40 space-y-2"
 >
 <div className="flex items-start justify-between gap-2">
 <span className="text-xs font-bold text-[var(--text-primary)] line-clamp-1">
 {u.unit_title}
 </span>
 <span className="text-xs font-bold text-[var(--accent-primary)] shrink-0">
 {u.total_marks} marks
 </span>
 </div>

 <div className="text-[11px] font-medium text-[var(--text-muted)]">
 {u.total_questions} questions allocated
 </div>

 <div className="space-y-1 pt-1.5 border-t border-[var(--border-hairline)]/60 dark:border-slate-700/60">
 {u.type_breakdown.map((t, idx) => (
 <div
 key={idx}
 className="flex items-center justify-between text-[11px] text-[var(--text-secondary)]"
 >
 <span className="capitalize">{t.question_type.replace("_", " ")}</span>
 <span className="font-semibold">
 {t.question_count} Q ({t.marks}M)
 </span>
 </div>
 ))}
 </div>
 </div>
 ))}
 </div>
 </div>
 </div>
 )
}
