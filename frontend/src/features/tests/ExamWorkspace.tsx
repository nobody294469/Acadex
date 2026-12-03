import React, { useState, useEffect, useRef, useCallback } from "react"
import type { ExamAttemptDetail, ExamQuestion, ExamSubmissionResponse } from "@/api/tests"
import { testsApi } from "@/api/tests"
import { RichAcademicContent } from "@/components/RichAcademicContent"
import {
 Clock,
 Pause,
 Play,
 CheckCircle2,
 AlertTriangle,
 Send,
 ArrowLeft,
 ArrowRight,
 Loader2,
 HelpCircle,
 Award,
} from "lucide-react"

interface ExamWorkspaceProps {
 initialAttempt: ExamAttemptDetail
 onExit: () => void
 onViewResults?: (attemptId: number) => void
}

export const ExamWorkspace: React.FC<ExamWorkspaceProps> = ({
 initialAttempt,
 onExit,
 onViewResults,
}) => {
 const [attempt, setAttempt] = useState<ExamAttemptDetail>(initialAttempt)
 const [activeQuestionIdx, setActiveQuestionIdx] = useState<number>(0)
 const [answers, setAnswers] = useState<Record<number, string>>(() => {
 const map: Record<number, string> = {}
 if (initialAttempt.answers) {
 Object.entries(initialAttempt.answers).forEach(([qid, val]) => {
 if (val !== null && val !== undefined) {
 map[Number(qid)] = val
 }
 })
 }
 return map
 })

 const [remainingSeconds, setRemainingSeconds] = useState<number>(
 initialAttempt.timing.remaining_seconds
 )
 const [isPaused, setIsPaused] = useState<boolean>(initialAttempt.status === "paused")
 const [saveStatus, setSaveStatus] = useState<"idle" | "saving" | "saved" | "error">("idle")
 const [showSubmitModal, setShowSubmitModal] = useState<boolean>(false)
 const [submissionResult, setSubmissionResult] = useState<ExamSubmissionResponse | null>(() => {
 if (initialAttempt.status === "submitted" || initialAttempt.status === "auto_submitted") {
 return {
 attempt_id: initialAttempt.id,
 test_id: initialAttempt.test_id,
 status: initialAttempt.status,
 submitted_at: initialAttempt.timing?.submitted_at || new Date().toISOString(),
 total_questions: initialAttempt.total_questions,
 answered_questions: initialAttempt.answered_count,
 message: "Exam submission recorded.",
 }
 }
 return null
 })
 const [isSubmitting, setIsSubmitting] = useState<boolean>(false)
 const [timeWarning, setTimeWarning] = useState<string | null>(null)

 const activeQuestion: ExamQuestion | undefined = attempt.questions[activeQuestionIdx]
 const saveTimeoutRef = useRef<NodeJS.Timeout | null>(null)
 const syncIntervalRef = useRef<NodeJS.Timeout | null>(null)

 const handleAutoSubmit = useCallback(async () => {
 try {
 setIsSubmitting(true)
 const res = await testsApi.submitAttempt(attempt.id)
 setSubmissionResult(res)
 } catch (err) {
 console.error("Auto submit failed:", err)
 } finally {
 setIsSubmitting(false)
 }
 }, [attempt.id])

 // ---------------------------------------------------------------------------
 // 1. Timer Countdown & Auto-Submit
 // ---------------------------------------------------------------------------
 useEffect(() => {
 if (isPaused || submissionResult || attempt.status === "submitted" || attempt.status === "auto_submitted") {
 return
 }

 const timer = setInterval(() => {
 setRemainingSeconds((prev) => {
 if (prev <= 1) {
 clearInterval(timer)
 handleAutoSubmit()
 return 0
 }

 // Warnings
 if (prev === 600) {
 setTimeWarning("10 minutes remaining!")
 } else if (prev === 300) {
 setTimeWarning("5 minutes remaining! Review your answers.")
 } else if (prev === 60) {
 setTimeWarning("1 minute remaining! Final auto-submission imminent.")
 }

 return prev - 1
 })
 }, 1000)

 return () => clearInterval(timer)
 }, [isPaused, submissionResult, attempt.status, handleAutoSubmit])

 // Periodic server timer reconciliation (every 30 seconds)
 useEffect(() => {
 if (submissionResult || isPaused) return

 syncIntervalRef.current = setInterval(async () => {
 try {
 const synced = await testsApi.getAttempt(attempt.id)
 setAttempt(synced)
 setRemainingSeconds(synced.timing.remaining_seconds)
 if (synced.status === "auto_submitted" || synced.status === "submitted") {
 handleAutoSubmit()
 }
 } catch (err) {
 console.error("Timer sync error:", err)
 }
 }, 30000)

 return () => {
 if (syncIntervalRef.current) clearInterval(syncIntervalRef.current)
 }
 }, [attempt.id, submissionResult, isPaused, handleAutoSubmit])

 // ---------------------------------------------------------------------------
 // 2. Answer Saving & Autosave
 // ---------------------------------------------------------------------------
 const persistAnswer = useCallback(
 async (questionId: number, answerValue: string) => {
 try {
 setSaveStatus("saving")
 await testsApi.saveAnswer(attempt.id, questionId, answerValue)
 setSaveStatus("saved")
 } catch (err) {
 console.error("Failed to save answer:", err)
 setSaveStatus("error")
 }
 },
 [attempt.id]
 )

 const handleAnswerChange = (questionId: number, val: string, immediate: boolean = false) => {
 setAnswers((prev) => ({ ...prev, [questionId]: val }))

 if (saveTimeoutRef.current) {
 clearTimeout(saveTimeoutRef.current)
 }

 if (immediate) {
 persistAnswer(questionId, val)
 } else {
 setSaveStatus("saving")
 saveTimeoutRef.current = setTimeout(() => {
 persistAnswer(questionId, val)
 }, 800)
 }
 }

 // ---------------------------------------------------------------------------
 // 3. Pause & Resume
 // ---------------------------------------------------------------------------
 const handlePause = async () => {
 try {
 const res = await testsApi.pauseAttempt(attempt.id)
 setAttempt(res)
 setIsPaused(true)
 } catch (err) {
 console.error("Failed to pause:", err)
 }
 }

 const handleResume = async () => {
 try {
 const res = await testsApi.resumeAttempt(attempt.id)
 setAttempt(res)
 setRemainingSeconds(res.timing.remaining_seconds)
 setIsPaused(false)
 } catch (err) {
 console.error("Failed to resume:", err)
 }
 }

 // ---------------------------------------------------------------------------
 // 4. Manual Submit
 // ---------------------------------------------------------------------------
 const handleManualSubmit = async () => {
 try {
 setIsSubmitting(true)
 const res = await testsApi.submitAttempt(attempt.id)
 setSubmissionResult(res)
 setShowSubmitModal(false)
 } catch (err) {
 console.error("Submit failed:", err)
 } finally {
 setIsSubmitting(false)
 }
 }

 // Format time MM:SS or HH:MM:SS
 const formatTime = (secs: number) => {
 const h = Math.floor(secs / 3600)
 const m = Math.floor((secs % 3600) / 60)
 const s = secs % 60
 if (h > 0) {
 return `${h}:${m < 10 ? "0" : ""}${m}:${s < 10 ? "0" : ""}${s}`
 }
 return `${m}:${s < 10 ? "0" : ""}${s}`
 }

 const answeredCount = Object.values(answers).filter(
 (v) => v !== null && v !== undefined && v.trim() !== ""
 ).length

 // ---------------------------------------------------------------------------
 // 5. Submitted State Screen
 // ---------------------------------------------------------------------------
 if (submissionResult) {
 return (
 <div className="max-w-2xl mx-auto py-12 px-4">
 <div className="bg-[var(--bg-surface)] rounded-2xl border border-[var(--border-hairline)] p-8 text-center space-y-6 shadow-sm">
 <div className="h-16 w-16 bg-emerald-50 dark:bg-emerald-950/60 text-emerald-600 dark:text-emerald-400 rounded-2xl flex items-center justify-center mx-auto border border-emerald-200 dark:border-emerald-800">
 <CheckCircle2 className="h-8 w-8" />
 </div>

 <div className="space-y-2">
 <h2 className="text-2xl font-bold text-[var(--text-primary)]">
 {submissionResult.status === "auto_submitted"
 ? "Exam Time Expired — Auto-Submitted"
 : "Test Submitted Successfully"}
 </h2>
 <p className="text-xs text-[var(--text-muted)] max-w-md mx-auto leading-relaxed">
 Your exam responses have been securely preserved and locked on the server.
 </p>
 </div>

 {/* Metrics summary */}
 <div className="grid grid-cols-2 gap-4 py-4 border-y border-slate-100 dark:border-slate-800 text-left max-w-sm mx-auto">
 <div>
 <span className="text-[11px] text-[var(--text-muted)] block font-medium">Total Questions</span>
 <span className="text-lg font-bold text-[var(--text-primary)]">
 {submissionResult.total_questions}
 </span>
 </div>
 <div>
 <span className="text-[11px] text-[var(--text-muted)] block font-medium">Questions Answered</span>
 <span className="text-lg font-bold text-emerald-600 dark:text-emerald-400">
 {submissionResult.answered_questions} / {submissionResult.total_questions}
 </span>
 </div>
 </div>

 <div className="flex items-center justify-center gap-3 pt-2">
 {onViewResults && (
 <button
 onClick={() => onViewResults(submissionResult.attempt_id)}
 className="px-6 py-2.5 rounded-xl bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] text-xs font-semibold transition flex items-center gap-1.5 shadow-xs"
 >
 <Award className="h-4 w-4" />
 <span>View Evaluation & Results</span>
 </button>
 )}
 <button
 onClick={onExit}
 className="px-5 py-2.5 rounded-xl bg-[var(--bg-subtle)] hover:bg-[var(--bg-hover)] dark:hover:bg-slate-700 text-[var(--text-primary)] text-xs font-semibold transition"
 >
 Return to Tests
 </button>
 </div>
 </div>
 </div>
 )
 }

 // ---------------------------------------------------------------------------
 // 6. Active Exam View
 // ---------------------------------------------------------------------------
 return (
 <div className="relative space-y-5 pb-12">
 {/* Paused Overlay */}
 {isPaused && (
 <div className="absolute inset-0 z-50 bg-[var(--bg-surface)]/80 backdrop-blur-xs flex items-center justify-center p-4 rounded-2xl">
 <div className="bg-[var(--bg-surface)] p-8 rounded-2xl border border-[var(--border-hairline)] max-w-md w-full text-center space-y-5 shadow-2xl">
 <div className="h-14 w-14 bg-amber-50 dark:bg-amber-950/60 text-amber-600 dark:text-amber-400 rounded-2xl flex items-center justify-center mx-auto border border-amber-200 dark:border-amber-800">
 <Pause className="h-7 w-7" />
 </div>

 <div className="space-y-1.5">
 <h3 className="text-xl font-bold text-[var(--text-primary)]">Exam Paused</h3>
 <p className="text-xs text-[var(--text-muted)] leading-relaxed">
 The server timer is frozen. Your questions and answers are safely preserved.
 </p>
 </div>

 <div className="p-3 bg-[var(--bg-subtle)] rounded-xl text-xs text-[var(--text-secondary)]">
 Remaining Time:{" "}
 <strong className="text-[var(--accent-primary)] font-mono text-sm">
 {formatTime(remainingSeconds)}
 </strong>
 </div>

 <button
 onClick={handleResume}
 className="w-full flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] text-xs font-semibold transition"
 >
 <Play className="h-4 w-4" />
 <span>Resume Exam</span>
 </button>
 </div>
 </div>
 )}

 {/* Top Banner with Test Info & Authoritative Timer */}
 <div className="bg-[var(--bg-surface)] rounded-2xl border border-[var(--border-hairline)] p-4 sm:p-5 shadow-xs flex flex-wrap items-center justify-between gap-4">
 <div>
 <span className="text-[10px] font-bold text-[var(--accent-primary)] uppercase tracking-widest block mb-0.5">
 Active Examination
 </span>
 <h1 className="text-lg font-bold text-[var(--text-primary)] tracking-tight">
 {attempt.test_title}
 </h1>
 <div className="flex items-center gap-3 text-xs text-[var(--text-muted)] mt-1">
 <span>
 Question {activeQuestionIdx + 1} of {attempt.total_questions}
 </span>
 <span>•</span>
 <span>
 {answeredCount} of {attempt.total_questions} Answered
 </span>
 </div>
 </div>

 {/* Timer & Controls */}
 <div className="flex items-center gap-3">
 {/* Subtle Autosave Indicator */}
 <div className="text-[11px] font-medium text-[var(--text-muted)] flex items-center gap-1.5 mr-2">
 {saveStatus === "saving" && (
 <>
 <Loader2 className="h-3 w-3 animate-spin text-[var(--accent-primary)]" />
 <span>Saving...</span>
 </>
 )}
 {saveStatus === "saved" && (
 <>
 <CheckCircle2 className="h-3 w-3 text-emerald-500" />
 <span className="text-[var(--text-muted)]">Saved</span>
 </>
 )}
 {saveStatus === "error" && (
 <span className="text-red-500 font-semibold">Save failed</span>
 )}
 </div>

 {/* Countdown Clock Display */}
 <div
 className={`flex items-center gap-2 px-3.5 py-1.5 rounded-xl border font-mono text-sm font-bold tracking-wider ${
 remainingSeconds <= 60
 ? "bg-red-50 text-red-700 border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-900 animate-pulse"
 : remainingSeconds <= 300
 ? "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-900"
 : "bg-[var(--bg-subtle)] text-slate-800 border-[var(--border-hairline)] dark:bg-[var(--bg-subtle)] dark:text-slate-200 dark:border-slate-700"
 }`}
 >
 <Clock className="h-4 w-4" />
 <span>{formatTime(remainingSeconds)}</span>
 </div>

 {/* Pause Button */}
 <button
 onClick={handlePause}
 className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[var(--border-hairline)] text-xs font-semibold text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] transition"
 >
 <Pause className="h-3.5 w-3.5" />
 <span className="hidden sm:inline">Pause</span>
 </button>

 {/* Submit Button */}
 <button
 onClick={() => setShowSubmitModal(true)}
 className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold transition"
 >
 <Send className="h-3.5 w-3.5" />
 <span>Submit</span>
 </button>
 </div>
 </div>

 {/* Warning Toast/Banner if low on time */}
 {timeWarning && (
 <div className="flex items-center justify-between p-3 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-900/60 text-xs text-amber-900 dark:text-amber-200">
 <div className="flex items-center gap-2">
 <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" />
 <span className="font-medium">{timeWarning}</span>
 </div>
 <button
 onClick={() => setTimeWarning(null)}
 className="text-[11px] underline text-amber-700 dark:text-amber-400"
 >
 Dismiss
 </button>
 </div>
 )}

 {/* Main Exam Grid: Left Question, Right Navigator */}
 <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
 {/* Active Question Display (3 cols on lg) */}
 <div className="lg:col-span-3 space-y-4">
 {activeQuestion ? (
 <div className="bg-[var(--bg-surface)] rounded-2xl border border-[var(--border-hairline)] p-6 space-y-6 shadow-xs">
 {/* Question Header */}
 <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
 <div className="flex items-center gap-2">
 <span className="px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-[var(--accent-soft)] text-[var(--accent-primary)] uppercase tracking-wide">
 Question {activeQuestion.slot_index}
 </span>
 <span className="text-xs text-[var(--text-muted)] capitalize">
 {activeQuestion.question_type.replace("_", " ")}
 </span>
 </div>

 <span className="text-xs font-bold text-[var(--text-primary)]">
 {activeQuestion.marks} Mark{activeQuestion.marks > 1 ? "s" : ""}
 </span>
 </div>

 {/* Question Statement */}
 <div className="ep-prose font-medium text-[var(--text-primary)]">
 <RichAcademicContent text={activeQuestion.question_text} />
 </div>

 {/* Question Input Controls based on type */}
 <div className="pt-2">
 {activeQuestion.question_type === "mcq" && (
 <div className="space-y-2.5">
 {activeQuestion.options?.map((opt, idx) => {
 const letter = String.fromCharCode(65 + idx)
 const isSelected = answers[activeQuestion.id] === opt
 return (
 <label
 key={idx}
 onClick={() => handleAnswerChange(activeQuestion.id, opt, true)}
 className={`flex items-start gap-3 p-3.5 rounded-xl border text-[length:var(--ep-prose-size,18px)] leading-relaxed cursor-pointer transition ${
 isSelected
 ? "bg-[var(--accent-soft)] border-[var(--accent-primary)] text-[var(--accent-primary)] dark:border-[var(--accent-primary)] font-medium"
 : "border-[var(--border-hairline)] hover:border-[var(--border-strong)] dark:hover:border-slate-700 text-[var(--text-primary)] bg-[var(--bg-subtle)]/30 dark:bg-[var(--bg-subtle)]/20"
 }`}
 >
 <div
 className={`h-5 w-5 rounded-full flex items-center justify-center text-[10px] font-bold shrink-0 mt-0.5 border ${
 isSelected
 ? "bg-[var(--accent-primary)] text-[var(--accent-ink)] border-[var(--accent-primary)]/40"
 : "border-[var(--border-strong)] text-[var(--text-muted)]"
 }`}
 >
 {letter}
 </div>
 <span className="leading-relaxed flex-1">{opt}</span>
 </label>
 )
 })}
 </div>
 )}

 {activeQuestion.question_type === "short_answer" && (
 <div className="space-y-1.5">
 <label className="text-[11px] font-semibold text-[var(--text-muted)] block">
 Your Response:
 </label>
 <textarea
 rows={5}
 value={answers[activeQuestion.id] || ""}
 onChange={(e) => handleAnswerChange(activeQuestion.id, e.target.value)}
 placeholder="Type your concise response here..."
 className="w-full text-[length:var(--ep-prose-size,18px)] leading-relaxed p-3.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] focus:outline-hidden focus:ring-2 focus:ring-[var(--accent-primary)]"
 />
 </div>
 )}

 {activeQuestion.question_type === "long_answer" && (
 <div className="space-y-1.5">
 <label className="text-[11px] font-semibold text-[var(--text-muted)] block">
 Your In-depth Response & Analysis:
 </label>
 <textarea
 rows={10}
 value={answers[activeQuestion.id] || ""}
 onChange={(e) => handleAnswerChange(activeQuestion.id, e.target.value)}
 placeholder="Structure your answer with explanations, points, or derivations..."
 className="w-full text-[length:var(--ep-prose-size,18px)] leading-relaxed p-3.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] focus:outline-hidden focus:ring-2 focus:ring-[var(--accent-primary)]"
 />
 </div>
 )}

 {activeQuestion.question_type === "numerical" && (
 <div className="space-y-2 max-w-sm">
 <label className="text-[11px] font-semibold text-[var(--text-muted)] block">
 Calculated Final Answer (including units if required):
 </label>
 <input
 type="text"
 value={answers[activeQuestion.id] || ""}
 onChange={(e) => handleAnswerChange(activeQuestion.id, e.target.value)}
 placeholder="e.g. 4.0 MHz or 25"
 className="w-full text-[length:var(--ep-prose-size,18px)] p-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] font-mono focus:outline-hidden focus:ring-2 focus:ring-[var(--accent-primary)]"
 />
 </div>
 )}
 </div>

 {/* Prev / Next Bottom Buttons */}
 <div className="flex items-center justify-between pt-4 border-t border-slate-100 dark:border-slate-800">
 <button
 disabled={activeQuestionIdx === 0}
 onClick={() => setActiveQuestionIdx((prev) => Math.max(0, prev - 1))}
 className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] disabled:opacity-40 transition"
 >
 <ArrowLeft className="h-3.5 w-3.5" />
 <span>Previous</span>
 </button>

 <button
 disabled={activeQuestionIdx === attempt.questions.length - 1}
 onClick={() =>
 setActiveQuestionIdx((prev) =>
 Math.min(attempt.questions.length - 1, prev + 1)
 )
 }
 className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-[var(--accent-ink)] disabled:opacity-40 transition"
 >
 <span>Next Question</span>
 <ArrowRight className="h-3.5 w-3.5" />
 </button>
 </div>
 </div>
 ) : (
 <div className="p-8 text-center text-[var(--text-muted)]">No question selected</div>
 )}
 </div>

 {/* Right Column: Question Navigator */}
 <div className="space-y-4">
 <div className="bg-[var(--bg-surface)] rounded-2xl border border-[var(--border-hairline)] p-5 space-y-4 shadow-xs">
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)] flex items-center justify-between">
 <span>Question Navigator</span>
 <span className="text-[11px] font-normal text-[var(--text-muted)]">
 {answeredCount}/{attempt.total_questions}
 </span>
 </h3>

 {/* Question numbers grid */}
 <div className="grid grid-cols-4 sm:grid-cols-5 gap-2">
 {attempt.questions.map((q, idx) => {
 const isCurrent = idx === activeQuestionIdx
 const isAnswered =
 answers[q.id] !== undefined &&
 answers[q.id] !== null &&
 answers[q.id].trim() !== ""

 return (
 <button
 key={q.id}
 onClick={() => setActiveQuestionIdx(idx)}
 className={`h-9 w-full rounded-xl text-xs font-bold transition flex items-center justify-center relative ${
 isCurrent
 ? "bg-[var(--accent-primary)] text-[var(--accent-ink)] ring-2 ring-blue-500 ring-offset-2 dark:ring-offset-slate-900"
 : isAnswered
 ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-800"
 : "border border-[var(--border-hairline)] text-[var(--text-secondary)] hover:border-[var(--border-strong)]"
 }`}
 >
 <span>{q.slot_index}</span>
 {isAnswered && !isCurrent && (
 <span className="absolute top-1 right-1 h-1.5 w-1.5 rounded-full bg-emerald-500" />
 )}
 </button>
 )
 })}
 </div>

 {/* Legend */}
 <div className="pt-3 border-t border-slate-100 dark:border-slate-800 text-[11px] text-[var(--text-muted)] space-y-1.5">
 <div className="flex items-center gap-2">
 <span className="h-2.5 w-2.5 rounded-full bg-[var(--accent-primary)]" />
 <span>Current Question</span>
 </div>
 <div className="flex items-center gap-2">
 <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
 <span>Answered</span>
 </div>
 <div className="flex items-center gap-2">
 <span className="h-2.5 w-2.5 rounded-full border border-[var(--border-strong)]" />
 <span>Unanswered</span>
 </div>
 </div>
 </div>
 </div>
 </div>

 {/* Manual Submit Confirmation Modal */}
 {showSubmitModal && (
 <div className="fixed inset-0 z-50 bg-[var(--bg-surface)]/60 backdrop-blur-xs flex items-center justify-center p-4">
 <div className="bg-[var(--bg-surface)] p-6 rounded-2xl border border-[var(--border-hairline)] max-w-sm w-full space-y-4 shadow-xl">
 <div className="h-10 w-10 bg-emerald-50 dark:bg-emerald-950/60 text-emerald-600 dark:text-emerald-400 rounded-xl flex items-center justify-center border border-emerald-200 dark:border-emerald-800">
 <HelpCircle className="h-5 w-5" />
 </div>

 <div className="space-y-1">
 <h3 className="text-base font-bold text-[var(--text-primary)]">Submit Test?</h3>
 <p className="text-xs text-[var(--text-muted)] leading-relaxed">
 You have answered <strong>{answeredCount}</strong> of{" "}
 <strong>{attempt.total_questions}</strong> questions.
 </p>
 <p className="text-[11px] text-[var(--text-muted)]">
 Once submitted, your answers will be permanently saved and cannot be edited.
 </p>
 </div>

 <div className="flex items-center justify-end gap-2 pt-2">
 <button
 disabled={isSubmitting}
 onClick={() => setShowSubmitModal(false)}
 className="px-4 py-2 rounded-xl text-xs font-semibold text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] transition"
 >
 Cancel
 </button>
 <button
 disabled={isSubmitting}
 onClick={handleManualSubmit}
 className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold transition"
 >
 {isSubmitting ? (
 <>
 <Loader2 className="h-3.5 w-3.5 animate-spin" />
 <span>Submitting...</span>
 </>
 ) : (
 <span>Confirm & Submit</span>
 )}
 </button>
 </div>
 </div>
 </div>
 )}
 </div>
 )
}
