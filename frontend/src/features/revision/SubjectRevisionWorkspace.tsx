import React, { useState, useEffect, useRef, useCallback } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import type { SubjectDetail } from "@/types"
import {
 createRevisionSession,
 listSubjectRevisions,
 getRevisionSession,
 generateRevisionContent,
 generateUnderstandingChecks,
 answerUnderstandingCheck,
 generatePracticeQuestions,
 submitPractice,
 completeRevision,
} from "@/api/revision"
import { fetchSubjectWeakAreas, fetchSubjectMistakes } from "@/api/mistakes"
import {
 Sparkles,
 CheckCircle2,
 AlertTriangle,
 ArrowLeft,
 BookOpen,
 HelpCircle,
 Lightbulb,
 Clock,
 RotateCcw,
 Send,
 Award,
 ChevronRight,
 Check,
 X,
 Target,
} from "lucide-react"

interface SubjectRevisionWorkspaceProps {
 subject: SubjectDetail
 initialTopicId?: number
 initialSourceType?: "topic" | "weak_area" | "mistake"
 initialMistakeId?: number
 onNavigateToLearn?: (topicId: number) => void
 onNavigateToMistakes?: (topicId: number) => void
}

export const SubjectRevisionWorkspace: React.FC<SubjectRevisionWorkspaceProps> = ({
 subject,
 initialTopicId,
 initialSourceType = "topic",
 initialMistakeId,
 onNavigateToLearn,
 onNavigateToMistakes,
}) => {
 const queryClient = useQueryClient()
 const [activeRevisionId, setActiveRevisionId] = useState<number | null>(null)

 // Understanding check student selections (check_id -> selected choice)
 const [checkAnswers, setCheckAnswers] = useState<Record<number, string>>({})
 const [submittingCheckId, setSubmittingCheckId] = useState<number | null>(null)

 // Practice question student inputs (question_id -> text answer)
 const [practiceAnswers, setPracticeAnswers] = useState<Record<string, string>>({})

 // 1. Fetch Revision History
 const { data: revisionHistory = [] } = useQuery({
 queryKey: ["subject-revisions", subject.id],
 queryFn: () => listSubjectRevisions(subject.id),
 })

 // 2. Fetch Weak Areas for the Hub
 const { data: weakAreasData } = useQuery({
 queryKey: ["subject-weak-areas", subject.id],
 queryFn: () => fetchSubjectWeakAreas(subject.id),
 })

 // 3. Fetch Recent Mistakes for the Hub
 const { data: recentMistakes = [] } = useQuery({
 queryKey: ["subject-mistakes-recent", subject.id],
 queryFn: () => fetchSubjectMistakes(subject.id),
 })

 // 4. Fetch Active Revision Session Details
 const {
 data: activeSession,
 isLoading: isLoadingSession,
 refetch: refetchSession,
 } = useQuery({
 queryKey: ["revision-session", activeRevisionId],
 queryFn: () => getRevisionSession(activeRevisionId!),
 enabled: activeRevisionId !== null,
 })

 // Create Session Mutation
 const createSessionMutation = useMutation({
 mutationFn: (payload: { topic_id: number; source_type?: string; source_mistake_id?: number | null }) =>
 createRevisionSession(subject.id, payload),
 onSuccess: async (newSession) => {
 queryClient.invalidateQueries({ queryKey: ["subject-revisions", subject.id] })
 setActiveRevisionId(newSession.id)
 // Auto-trigger content generation if sections empty
 if (newSession.sections.length === 0) {
 await generateContentMutation.mutateAsync({ revisionId: newSession.id, regenerate: false })
 }
 },
 })

 // Generate Content Mutation
 const generateContentMutation = useMutation({
 mutationFn: ({ revisionId, regenerate }: { revisionId: number; regenerate?: boolean }) =>
 generateRevisionContent(revisionId, regenerate),
 onSuccess: (updated) => {
 queryClient.setQueryData(["revision-session", updated.id], updated)
 queryClient.invalidateQueries({ queryKey: ["subject-revisions", subject.id] })
 },
 })

 // Generate Understanding Checks Mutation
 const generateChecksMutation = useMutation({
 mutationFn: (revisionId: number) => generateUnderstandingChecks(revisionId),
 onSuccess: () => {
 refetchSession()
 },
 })

 // Answer Understanding Check Mutation
 const answerCheckMutation = useMutation({
 mutationFn: ({ revisionId, checkId, answer }: { revisionId: number; checkId: number; answer: string }) =>
 answerUnderstandingCheck(revisionId, checkId, answer),
 onSuccess: () => {
 setSubmittingCheckId(null)
 refetchSession()
 },
 onError: () => {
 setSubmittingCheckId(null)
 },
 })

 // Generate Practice Questions Mutation
 const generatePracticeMutation = useMutation({
 mutationFn: (revisionId: number) => generatePracticeQuestions(revisionId),
 onSuccess: () => {
 refetchSession()
 },
 })

 // Submit Practice Answers Mutation
 const submitPracticeMutation = useMutation({
 mutationFn: ({ revisionId, answers }: { revisionId: number; answers: Record<string, string> }) =>
 submitPractice(revisionId, answers),
 onSuccess: () => {
 refetchSession()
 queryClient.invalidateQueries({ queryKey: ["subject-revisions", subject.id] })
 },
 })

 // Complete Revision Mutation
 const completeRevisionMutation = useMutation({
 mutationFn: (revisionId: number) => completeRevision(revisionId),
 onSuccess: (completed) => {
 queryClient.setQueryData(["revision-session", completed.id], completed)
 queryClient.invalidateQueries({ queryKey: ["subject-revisions", subject.id] })
 },
 })

 // Handle start revision from topic / weak area / mistake
 const handleStartRevision = useCallback((topicId: number, sourceType = "topic", mistakeId?: number) => {
 createSessionMutation.mutate({
 topic_id: topicId,
 source_type: sourceType,
 source_mistake_id: mistakeId || null,
 })
 }, [createSessionMutation])

 const initialHandledRef = useRef(false)

 useEffect(() => {
 if (initialTopicId && !activeRevisionId && !initialHandledRef.current) {
 const existing = revisionHistory.find(
 (r) => r.topic_id === initialTopicId && r.status === "in_progress"
 )
 if (existing) {
 initialHandledRef.current = true
 queueMicrotask(() => {
 setActiveRevisionId(existing.id)
 })
 } else {
 initialHandledRef.current = true
 handleStartRevision(initialTopicId, initialSourceType, initialMistakeId)
 }
 }
 }, [initialTopicId, initialSourceType, initialMistakeId, revisionHistory, activeRevisionId, handleStartRevision])

 // Handle answering an understanding check
 const handleAnswerCheck = (checkId: number) => {
 const ans = checkAnswers[checkId]
 if (!ans || !activeRevisionId) return
 setSubmittingCheckId(checkId)
 answerCheckMutation.mutate({
 revisionId: activeRevisionId,
 checkId,
 answer: ans,
 })
 }

 // Handle submitting practice questions
 const handleSubmitPractice = () => {
 if (!activeRevisionId) return
 submitPracticeMutation.mutate({
 revisionId: activeRevisionId,
 answers: practiceAnswers,
 })
 }

 // Filter weak areas that qualify as needing attention
 const weakTopics = weakAreasData?.topics?.filter((t) => t.is_weak_area) || []

 // ---------------------------------------------------------------------------
 // ACTIVE REVISION VIEW
 // ---------------------------------------------------------------------------
 if (activeRevisionId !== null) {
 if (isLoadingSession || !activeSession) {
 return (
 <div className="py-16 text-center space-y-4 animate-pulse">
 <div className="h-8 w-64 bg-[var(--bg-hover)] rounded mx-auto" />
 <div className="h-4 w-96 bg-[var(--bg-subtle)] dark:bg-[var(--bg-surface)] rounded mx-auto" />
 <div className="h-64 max-w-4xl bg-[var(--bg-subtle)] rounded-2xl mx-auto border border-[var(--border-hairline)]" />
 </div>
 )
 }

 const isCompleted = activeSession.status === "completed"
 const isGenerating = generateContentMutation.isPending

 return (
 <div className="space-y-6 max-w-5xl mx-auto pb-16">
 {/* Top Navigation Bar */}
 <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-4">
 <button
 onClick={() => setActiveRevisionId(null)}
 className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--accent-primary)] dark:hover:text-[var(--accent-primary)] transition"
 >
 <ArrowLeft className="h-4 w-4" />
 <span>Back to Revision Hub</span>
 </button>

 <div className="flex items-center gap-3">
 {isCompleted ? (
 <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
 <CheckCircle2 className="h-3.5 w-3.5" />
 <span>Revision Completed</span>
 </span>
 ) : (
 <button
 onClick={() => completeRevisionMutation.mutate(activeSession.id)}
 disabled={completeRevisionMutation.isPending}
 className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition disabled:opacity-50"
 >
 <Check className="h-4 w-4" />
 <span>Mark Completed</span>
 </button>
 )}

 <button
 onClick={() => generateContentMutation.mutate({ revisionId: activeSession.id, regenerate: true })}
 disabled={isGenerating}
 className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] hover:bg-[var(--bg-subtle)] dark:hover:bg-slate-700/80 px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] shadow-xs transition disabled:opacity-50"
 title="Regenerate structured revision sections"
 >
 <RotateCcw className={`h-3.5 w-3.5 ${isGenerating ? "animate-spin text-[var(--accent-primary)]" : ""}`} />
 <span>{isGenerating ? "Generating..." : "Regenerate"}</span>
 </button>
 </div>
 </div>

 {/* Revision Header */}
 <div className="bg-[var(--bg-surface)] border border-[var(--border-hairline)]/80 dark:border-slate-800 rounded-2xl p-6 shadow-xs space-y-4">
 <div className="flex flex-wrap items-center justify-between gap-3">
 <div className="flex flex-wrap items-center gap-2">
 <span className="text-xs font-medium text-[var(--text-muted)]">
 {subject.name} &gt; {activeSession.unit_title || `Unit #${activeSession.unit_id}`}
 </span>
 <span className="text-slate-300 dark:text-[var(--text-primary)]">•</span>
 <span
 className={`px-2 py-0.5 rounded text-[11px] font-semibold uppercase tracking-wider ${
 activeSession.source_type === "weak_area"
 ? "bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300 border border-red-200 dark:border-red-900"
 : activeSession.source_type === "mistake"
 ? "bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300 border border-amber-200 dark:border-amber-900"
 : "bg-[var(--accent-soft)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30"
 }`}
 >
 {activeSession.source_type.replace("_", " ")} Remediation
 </span>
 {activeSession.source_weak_area && activeSession.source_type !== "weak_area" && (
 <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-red-50 text-red-600 dark:bg-red-950/40 dark:text-red-400 border border-red-200 dark:border-red-900/50">
 Identified Weak Area
 </span>
 )}
 </div>

 {/* Quick Action Navigation Buttons */}
 <div className="flex items-center gap-2">
 {onNavigateToLearn && (
 <button
 onClick={() => onNavigateToLearn(activeSession.topic_id)}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] text-xs font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] dark:hover:bg-slate-700 transition"
 title="Study this topic in Learn mode"
 >
 <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
 <span>Review Concept</span>
 </button>
 )}
 {onNavigateToMistakes && (
 <button
 onClick={() => onNavigateToMistakes(activeSession.topic_id)}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] text-xs font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] dark:hover:bg-slate-700 transition"
 title="View specific mistakes for this topic in Mistake Bank"
 >
 <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
 <span>Review Mistakes</span>
 </button>
 )}
 <button
 onClick={() => {
 const el = document.getElementById("practice-section")
 if (el) {
 el.scrollIntoView({ behavior: "smooth" })
 } else if (!activeSession.practice_attempt) {
 generatePracticeMutation.mutate(activeSession.id)
 }
 }}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-xs font-semibold text-white transition shadow-xs"
 >
 <Sparkles className="h-3.5 w-3.5" />
 <span>Practice 3 Questions</span>
 </button>
 </div>
 </div>

 <h1 className="text-2xl font-bold text-[var(--text-primary)]">
 {activeSession.topic_title || `Topic #${activeSession.topic_id}`}
 </h1>

 {/* Explicit reason why this topic was selected */}
 {(() => {
 const topicStat = weakAreasData?.topics?.find((t) => t.topic_id === activeSession.topic_id)
 if (topicStat) {
 return (
 <div className="p-3 rounded-lg bg-red-50/60 dark:bg-red-950/20 border border-red-200 dark:border-red-900/40 text-xs text-red-900 dark:text-red-200 flex items-start gap-2">
 <AlertTriangle className="h-4 w-4 text-red-500 shrink-0 mt-0.5" />
 <div>
 <span className="font-bold">Why Revise: </span>
 <span>
 You have made {topicStat.mistake_count} {topicStat.mistake_count === 1 ? "mistake" : "mistakes"} in recent test evaluations (current mastery score: {topicStat.score_percentage.toFixed(0)}%, losing {topicStat.total_marks_lost.toFixed(1)} marks). This session targets those exact gaps.
 </span>
 </div>
 </div>
 )
 }
 return null
 })()}

 {activeSession.topic_summary ? (
 <p className="text-sm text-[var(--text-secondary)] leading-relaxed border-l-4 border-[var(--accent-primary)] pl-3 py-0.5">
 {activeSession.topic_summary}
 </p>
 ) : isGenerating ? (
 <p className="text-xs text-[var(--accent-primary)] animate-pulse">
 Synthesizing targeted syllabus remediation...
 </p>
 ) : (
 <div className="py-4 text-center">
 <button
 onClick={() => generateContentMutation.mutate({ revisionId: activeSession.id, regenerate: false })}
 className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] font-semibold text-xs hover:bg-[var(--accent-hover)] transition"
 >
 <Sparkles className="h-4 w-4" />
 <span>Generate Revision Content</span>
 </button>
 </div>
 )}
 </div>

 {/* REVISION FOCUS: High-Yield Insights */}
 {(activeSession.focus_points.length > 0 ||
 activeSession.mistake_patterns.length > 0 ||
 activeSession.exam_tips.length > 0) && (
 <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
 {/* Key Focus Points */}
 {activeSession.focus_points.length > 0 && (
 <div className="p-4 rounded-xl border border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] space-y-2">
 <div className="flex items-center gap-1.5 text-[var(--accent-primary)] text-xs font-bold uppercase tracking-wider">
 <Target className="h-4 w-4" />
 <span>Key Focus Points</span>
 </div>
 <ul className="text-xs text-[var(--text-primary)] space-y-1.5">
 {activeSession.focus_points.map((pt, idx) => (
 <li key={idx} className="flex items-start gap-1.5">
 <span className="text-[var(--accent-primary)] font-bold">•</span>
 <span>{pt}</span>
 </li>
 ))}
 </ul>
 </div>
 )}

 {/* Common Mistake Patterns */}
 {activeSession.mistake_patterns.length > 0 && (
 <div className="p-4 rounded-xl border border-amber-200/80 dark:border-amber-900/40 bg-amber-50/50 dark:bg-amber-950/20 space-y-2">
 <div className="flex items-center gap-1.5 text-amber-700 dark:text-amber-400 text-xs font-bold uppercase tracking-wider">
 <AlertTriangle className="h-4 w-4" />
 <span>Mistake Patterns</span>
 </div>
 <ul className="text-xs text-[var(--text-primary)] space-y-1.5">
 {activeSession.mistake_patterns.map((m, idx) => (
 <li key={idx} className="flex items-start gap-1.5">
 <span className="text-amber-500 font-bold">•</span>
 <span>{m}</span>
 </li>
 ))}
 </ul>
 </div>
 )}

 {/* Exam Tips */}
 {activeSession.exam_tips.length > 0 && (
 <div className="p-4 rounded-xl border border-emerald-200/80 dark:border-emerald-900/40 bg-emerald-50/50 dark:bg-emerald-950/20 space-y-2">
 <div className="flex items-center gap-1.5 text-emerald-700 dark:text-emerald-400 text-xs font-bold uppercase tracking-wider">
 <Lightbulb className="h-4 w-4" />
 <span>Exam Tips</span>
 </div>
 <ul className="text-xs text-[var(--text-primary)] space-y-1.5">
 {activeSession.exam_tips.map((tip, idx) => (
 <li key={idx} className="flex items-start gap-1.5">
 <span className="text-emerald-500 font-bold">•</span>
 <span>{tip}</span>
 </li>
 ))}
 </ul>
 </div>
 )}
 </div>
 )}

 {/* STRUCTURED SECTIONS */}
 {activeSession.sections.length > 0 && (
 <div className="space-y-4">
 <h2 className="text-base font-bold text-[var(--text-primary)] flex items-center gap-2">
 <BookOpen className="h-4 w-4 text-[var(--accent-primary)]" />
 <span>Targeted Revision Material</span>
 </h2>

 <div className="space-y-3">
 {activeSession.sections.map((sec) => (
 <div
 key={sec.id}
 className="bg-[var(--bg-surface)] border border-[var(--border-hairline)] rounded-xl p-5 shadow-xs space-y-2"
 >
 <div className="flex items-center justify-between">
 <h3 className="text-sm font-bold text-[var(--text-primary)] flex items-center gap-2">
 <span className="inline-block w-2 h-2 rounded-full bg-[var(--accent-soft)]0" />
 {sec.title}
 </h3>
 <span className="text-[10px] font-semibold text-[var(--text-muted)] uppercase tracking-wider bg-[var(--bg-subtle)] px-2 py-0.5 rounded">
 {sec.section_type.replace("_", " ")}
 </span>
 </div>
 <div className="text-xs text-[var(--text-primary)] leading-relaxed whitespace-pre-wrap">
 {sec.content}
 </div>
 </div>
 ))}
 </div>
 </div>
 )}

 {/* TEST MY UNDERSTANDING */}
 <div className="bg-[var(--bg-surface)] border border-[var(--border-hairline)] rounded-2xl p-6 shadow-xs space-y-5">
 <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-3">
 <div>
 <h2 className="text-base font-bold text-[var(--text-primary)] flex items-center gap-2">
 <HelpCircle className="h-4 w-4 text-purple-600" />
 <span>Test My Understanding</span>
 </h2>
 <p className="text-xs text-[var(--text-muted)]">
 Quick diagnostic checks to verify key concept retention before practice.
 </p>
 </div>

 {activeSession.understanding_checks.length === 0 && (
 <button
 onClick={() => generateChecksMutation.mutate(activeSession.id)}
 disabled={generateChecksMutation.isPending}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-700 text-white font-semibold text-xs transition disabled:opacity-50"
 >
 <Sparkles className="h-3.5 w-3.5" />
 <span>{generateChecksMutation.isPending ? "Generating..." : "Generate Checks"}</span>
 </button>
 )}
 </div>

 {activeSession.understanding_checks.length > 0 ? (
 <div className="space-y-4">
 {activeSession.understanding_checks.map((check, idx) => (
 <div
 key={check.id}
 className={`p-4 rounded-xl border transition ${
 check.is_answered
 ? check.is_correct
 ? "border-emerald-200 bg-emerald-50/40 dark:border-emerald-900/50 dark:bg-emerald-950/20"
 : "border-red-200 bg-red-50/40 dark:border-red-900/50 dark:bg-red-950/20"
 : "border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 dark:border-slate-800 dark:bg-[var(--bg-subtle)]/40"
 }`}
 >
 <div className="space-y-2">
 <div className="flex items-start justify-between gap-2">
 <span className="text-xs font-semibold text-[var(--text-primary)]">
 {idx + 1}. {check.question_text}
 </span>
 {check.is_answered && (
 <span
 className={`shrink-0 inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
 check.is_correct
 ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
 : "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300"
 }`}
 >
 {check.is_correct ? <Check className="h-3 w-3" /> : <X className="h-3 w-3" />}
 <span>{check.is_correct ? "Correct" : "Incorrect"}</span>
 </span>
 )}
 </div>

 {/* Options list */}
 <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
 {check.options.map((opt, optIdx) => {
 const isSelected = checkAnswers[check.id] === opt || check.student_answer === opt
 const isCorrectOption = check.is_answered && check.correct_answer === opt
 return (
 <button
 key={optIdx}
 disabled={check.is_answered}
 onClick={() => setCheckAnswers((prev) => ({ ...prev, [check.id]: opt }))}
 className={`flex items-center gap-2 p-2.5 rounded-lg border text-left text-xs transition ${
 check.is_answered
 ? isCorrectOption
 ? "border-emerald-500 bg-emerald-50 text-emerald-900 dark:bg-emerald-950/80 dark:text-emerald-200 font-semibold"
 : isSelected
 ? "border-red-400 bg-red-50 text-red-900 dark:bg-red-950/80 dark:text-red-200"
 : "border-[var(--border-hairline)] text-[var(--text-muted)] opacity-60"
 : isSelected
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold"
 : "border-[var(--border-hairline)] hover:border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
 }`}
 >
 <span className="w-5 h-5 rounded-full border flex items-center justify-center shrink-0 text-[10px] font-bold">
 {String.fromCharCode(65 + optIdx)}
 </span>
 <span className="flex-1">{opt}</span>
 </button>
 )
 })}
 </div>

 {/* Submit check button or feedback explanation */}
 {!check.is_answered ? (
 <div className="pt-2 flex justify-end">
 <button
 disabled={!checkAnswers[check.id] || submittingCheckId === check.id}
 onClick={() => handleAnswerCheck(check.id)}
 className="px-3 py-1 rounded-md bg-purple-600 hover:bg-purple-700 text-white font-semibold text-xs transition disabled:opacity-40"
 >
 {submittingCheckId === check.id ? "Checking..." : "Submit Answer"}
 </button>
 </div>
 ) : (
 check.explanation && (
 <div className="mt-2 p-2.5 rounded-lg bg-white/80 dark:bg-[var(--bg-surface)]/80 border border-[var(--border-hairline)] text-[11px] text-[var(--text-secondary)]">
 <span className="font-semibold text-[var(--text-primary)]">Explanation: </span>
 {check.explanation}
 </div>
 )
 )}
 </div>
 </div>
 ))}
 </div>
 ) : (
 <div className="py-6 text-center text-[var(--text-muted)] text-xs">
 No understanding checks generated yet. Click "Generate Checks" to create 2–3 comprehension questions.
 </div>
 )}
 </div>

 {/* TARGETED REVISION PRACTICE */}
 <div id="practice-section" className="bg-[var(--bg-surface)] border border-[var(--border-hairline)] rounded-2xl p-6 shadow-xs space-y-5">
 <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-3">
 <div>
 <h2 className="text-base font-bold text-[var(--text-primary)] flex items-center gap-2">
 <Award className="h-4 w-4 text-emerald-600" />
 <span>Targeted Revision Practice (3 Questions)</span>
 </h2>
 <p className="text-xs text-[var(--text-muted)]">
 Targeted problem set derived from your identified weak areas and common mistake patterns.
 </p>
 </div>

 {!activeSession.practice_attempt && (
 <button
 onClick={() => generatePracticeMutation.mutate(activeSession.id)}
 disabled={generatePracticeMutation.isPending}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs transition disabled:opacity-50"
 >
 <Sparkles className="h-3.5 w-3.5" />
 <span>{generatePracticeMutation.isPending ? "Generating..." : "Generate 3 Questions"}</span>
 </button>
 )}
 </div>

 {activeSession.practice_attempt ? (
 <div className="space-y-5">
 {/* Score header if submitted */}
 {activeSession.practice_attempt.status === "submitted" && (
 <div className="p-4 rounded-xl bg-[var(--bg-subtle)] border border-[var(--border-hairline)] flex flex-wrap items-center justify-between gap-4">
 <div>
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] tracking-wider">Practice Result</span>
 <h4 className="text-lg font-bold text-[var(--text-primary)]">
 Score: {activeSession.practice_attempt.obtained_marks} / {activeSession.practice_attempt.total_marks} marks
 </h4>
 </div>
 <div className="text-right">
 <span className="text-2xl font-black text-emerald-600 dark:text-emerald-400">
 {activeSession.practice_attempt.percentage?.toFixed(1)}%
 </span>
 </div>
 </div>
 )}

 {/* Questions or Results */}
 {activeSession.practice_attempt.status === "submitted" && activeSession.practice_attempt.results ? (
 <div className="space-y-4">
 {activeSession.practice_attempt.results.map((res, idx) => (
 <div
 key={res.id}
 className="p-4 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] space-y-3"
 >
 <div className="flex items-center justify-between gap-2">
 <div className="flex items-center gap-2">
 <span className="text-xs font-bold text-[var(--text-primary)]">
 Question {idx + 1}
 </span>
 <span className="text-[10px] font-semibold text-[var(--text-muted)] uppercase bg-[var(--bg-subtle)] px-2 py-0.5 rounded">
 {res.question_type.replace("_", " ")} • {res.max_marks} marks
 </span>
 </div>
 <span
 className={`px-2 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider ${
 res.outcome === "correct"
 ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
 : res.outcome === "partial"
 ? "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300"
 : "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300"
 }`}
 >
 {res.outcome} (+{res.awarded_marks})
 </span>
 </div>

 <p className="text-xs font-medium text-[var(--text-primary)] leading-relaxed">
 {res.question_text}
 </p>

 <div className="space-y-2 text-xs pt-1">
 <div className="p-2.5 rounded-lg bg-[var(--bg-subtle)]/80 border border-[var(--border-hairline)]">
 <span className="font-semibold text-[var(--text-secondary)] block text-[11px]">
 Your Answer:
 </span>
 <span className="text-[var(--text-primary)]">
 {res.student_answer || "(No answer submitted)"}
 </span>
 </div>

 <div className="p-2.5 rounded-lg bg-emerald-50/50 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-900/40">
 <span className="font-semibold text-emerald-800 dark:text-emerald-300 block text-[11px]">
 Model / Reference Answer:
 </span>
 <span className="text-emerald-950 dark:text-emerald-100">
 {res.correct_answer}
 </span>
 </div>

 {res.feedback && (
 <div className="p-2.5 rounded-lg bg-[var(--accent-soft)] border border-[var(--accent-primary)]/30/40 text-[var(--accent-primary)] ">
 <span className="font-semibold block text-[11px]">Feedback:</span>
 <span>{res.feedback}</span>
 </div>
 )}
 </div>
 </div>
 ))}
 </div>
 ) : (
 <div className="space-y-4">
 {activeSession.practice_attempt.questions.map((q, idx) => (
 <div
 key={q.id}
 className="p-4 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] space-y-3"
 >
 <div className="flex items-center justify-between">
 <span className="text-xs font-bold text-[var(--text-primary)]">
 Question {idx + 1}
 </span>
 <span className="text-[10px] font-semibold text-[var(--text-muted)] uppercase bg-[var(--bg-subtle)] px-2 py-0.5 rounded">
 {q.question_type.replace("_", " ")} • {q.marks} marks
 </span>
 </div>

 <p className="text-xs font-medium text-[var(--text-primary)] leading-relaxed">
 {q.question_text}
 </p>

 {/* Input based on type */}
 {q.question_type === "mcq" && q.options ? (
 <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
 {q.options.map((opt, optIdx) => {
 const isSelected = practiceAnswers[String(q.id)] === opt
 return (
 <button
 key={optIdx}
 onClick={() =>
 setPracticeAnswers((prev) => ({ ...prev, [String(q.id)]: opt }))
 }
 className={`flex items-center gap-2 p-2.5 rounded-lg border text-left text-xs transition ${
 isSelected
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold"
 : "border-[var(--border-hairline)] hover:border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
 }`}
 >
 <span className="w-5 h-5 rounded-full border flex items-center justify-center shrink-0 text-[10px] font-bold">
 {String.fromCharCode(65 + optIdx)}
 </span>
 <span>{opt}</span>
 </button>
 )
 })}
 </div>
 ) : (
 <div className="pt-1">
 <textarea
 rows={q.question_type === "short_answer" ? 3 : 2}
 placeholder={
 q.question_type === "numerical"
 ? "Enter numerical value with units (e.g., 2.5 MHz)"
 : "Write concise answer explaining core points..."
 }
 value={practiceAnswers[String(q.id)] || ""}
 onChange={(e) =>
 setPracticeAnswers((prev) => ({ ...prev, [String(q.id)]: e.target.value }))
 }
 className="w-full p-2.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] text-xs text-[var(--text-primary)] focus:outline-hidden focus:border-[var(--accent-primary)]"
 />
 </div>
 )}
 </div>
 ))}

 <div className="pt-2 flex justify-end">
 <button
 onClick={handleSubmitPractice}
 disabled={submitPracticeMutation.isPending}
 className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs shadow-xs transition disabled:opacity-50"
 >
 <Send className="h-3.5 w-3.5" />
 <span>{submitPracticeMutation.isPending ? "Evaluating..." : "Submit Practice"}</span>
 </button>
 </div>
 </div>
 )}
 </div>
 ) : (
 <div className="py-6 text-center text-[var(--text-muted)] text-xs">
 No practice generated yet. Click "Generate Practice" for 3 targeted topic questions.
 </div>
 )}
 </div>
 </div>
 )
 }

 // ---------------------------------------------------------------------------
 // REVISION HUB VIEW
 // ---------------------------------------------------------------------------
 return (
 <div className="space-y-8 max-w-6xl mx-auto pb-16">
 {/* Workspace Subtitle */}
 <div>
 <h2 className="text-xl font-bold text-[var(--text-primary)] flex items-center gap-2">
 <Sparkles className="h-5 w-5 text-[var(--accent-primary)]" />
 <span>Intelligent Revision Engine</span>
 </h2>
 <p className="text-xs text-[var(--text-muted)] mt-1">
 Targeted syllabus remediation anchored to identified weak areas, recurring mistake patterns, and key exam concepts.
 </p>
 </div>

 {/* 1. WEAK AREAS SECTION */}
 <div className="space-y-3">
 <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-2">
 <h3 className="text-sm font-bold text-[var(--text-primary)] flex items-center gap-2">
 <AlertTriangle className="h-4 w-4 text-red-500" />
 <span>Your Weak Areas ({weakTopics.length})</span>
 </h3>
 <span className="text-[11px] text-[var(--text-muted)]">Topics prioritized for remediation based on test mistakes</span>
 </div>

 {weakTopics.length === 0 ? (
 <div className="p-8 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-center text-xs text-[var(--text-muted)]">
 No weak areas detected! Take tests in the Tests tab to identify topics needing remediation.
 </div>
 ) : (
 <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
 {weakTopics.map((w) => (
 <div
 key={w.topic_id}
 className="p-4 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] shadow-xs flex flex-col justify-between gap-3 hover:border-red-300 dark:hover:border-red-900/60 transition"
 >
 <div className="space-y-1">
 <h4 className="text-sm font-bold text-[var(--text-primary)] line-clamp-1">
 {w.topic_title}
 </h4>
 <p className="text-xs text-[var(--text-muted)]">
 <span className="font-semibold text-red-600 dark:text-red-400">
 {w.mistake_count} {w.mistake_count === 1 ? "mistake" : "mistakes"}
 </span>{" "}
 · {w.unit_title}
 </p>
 </div>

 <div className="flex items-center gap-2 pt-1">
 <button
 onClick={() => handleStartRevision(w.topic_id, "weak_area")}
 className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] py-1.5 text-xs font-semibold text-white transition shadow-xs"
 >
 <Sparkles className="h-3.5 w-3.5" />
 <span>Revise</span>
 </button>
 {onNavigateToLearn && (
 <button
 onClick={() => onNavigateToLearn(w.topic_id)}
 className="px-2.5 py-1.5 rounded-lg border border-[var(--border-hairline)] hover:bg-[var(--bg-hover)] text-xs font-medium text-[var(--text-secondary)]"
 title="Review Concept"
 >
 Learn
 </button>
 )}
 {onNavigateToMistakes && (
 <button
 onClick={() => onNavigateToMistakes(w.topic_id)}
 className="px-2.5 py-1.5 rounded-lg border border-[var(--border-hairline)] hover:bg-[var(--bg-hover)] text-xs font-medium text-[var(--text-secondary)]"
 title="Review Mistakes"
 >
 Mistakes
 </button>
 )}
 </div>
 </div>
 ))}
 </div>
 )}
 </div>

 {/* 2. RECENT MISTAKES SECTION */}
 <div className="space-y-3">
 <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-2">
 <h3 className="text-sm font-bold text-[var(--text-primary)] flex items-center gap-2">
 <BookOpen className="h-4 w-4 text-amber-500" />
 <span>Recent Exam Mistakes</span>
 </h3>
 <span className="text-[11px] text-[var(--text-muted)]">Directly revise topics where points were lost</span>
 </div>

 {recentMistakes.length === 0 ? (
 <div className="p-6 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-center text-xs text-[var(--text-muted)]">
 No mistakes recorded yet.
 </div>
 ) : (
 <div className="space-y-2">
 {recentMistakes.slice(0, 4).map((m) => (
 <div
 key={m.id}
 className="p-3.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] flex flex-wrap items-center justify-between gap-3 shadow-xs"
 >
 <div className="space-y-0.5">
 <div className="flex items-center gap-2">
 <span className="text-xs font-bold text-[var(--text-primary)]">
 {m.topic_title}
 </span>
 <span className="text-[10px] font-semibold text-[var(--text-muted)] uppercase bg-[var(--bg-subtle)] px-1.5 py-0.2 rounded">
 {m.question_type}
 </span>
 </div>
 <p className="text-[11px] text-[var(--text-muted)] line-clamp-1 max-w-xl">
 Lost {m.marks_lost.toFixed(1)} marks • {m.mistake_type.replace("_", " ")}
 </p>
 </div>

 <button
 onClick={() => handleStartRevision(m.primary_topic_id, "mistake", m.id)}
 className="inline-flex items-center gap-1 px-3 py-1 rounded-lg border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/40 text-amber-900 dark:text-amber-200 hover:bg-amber-100 text-xs font-semibold transition"
 >
 <span>Revise Topic</span>
 <ChevronRight className="h-3 w-3" />
 </button>
 </div>
 ))}
 </div>
 )}
 </div>

 {/* 3. RECENT REVISION HISTORY */}
 <div className="space-y-3">
 <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-2">
 <h3 className="text-sm font-bold text-[var(--text-primary)] flex items-center gap-2">
 <Clock className="h-4 w-4 text-[var(--accent-primary)]" />
 <span>Revision History ({revisionHistory.length})</span>
 </h3>
 <span className="text-[11px] text-[var(--text-muted)]">Past revision sessions for this subject</span>
 </div>

 {revisionHistory.length === 0 ? (
 <div className="p-8 rounded-xl border-2 border-dashed border-[var(--border-hairline)] text-center text-xs text-[var(--text-muted)]">
 No past revision sessions. Start revising any topic or weak area above!
 </div>
 ) : (
 <div className="space-y-2">
 {revisionHistory.map((rev) => (
 <div
 key={rev.id}
 className="p-3.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] flex flex-wrap items-center justify-between gap-3 shadow-xs hover:border-[var(--accent-primary)] dark:hover:border-[var(--accent-primary)] transition"
 >
 <div className="space-y-0.5">
 <div className="flex items-center gap-2">
 <span className="text-xs font-bold text-[var(--text-primary)]">
 {rev.topic_title}
 </span>
 <span
 className={`text-[10px] font-semibold px-1.5 py-0.2 rounded uppercase ${
 rev.status === "completed"
 ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
 : "bg-[var(--accent-soft)] text-[var(--accent-primary)] "
 }`}
 >
 {rev.status.replace("_", " ")}
 </span>
 </div>
 <div className="flex items-center gap-3 text-[11px] text-[var(--text-muted)]">
 <span>{rev.unit_title}</span>
 <span>•</span>
 <span className="capitalize">Source: {rev.source_type.replace("_", " ")}</span>
 <span>•</span>
 <span>{new Date(rev.started_at).toLocaleDateString()}</span>
 </div>
 </div>

 <button
 onClick={() => setActiveRevisionId(rev.id)}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--bg-subtle)] hover:bg-[var(--accent-hover)] dark:hover:bg-[var(--accent-hover)]/40 text-[var(--text-primary)] hover:text-[var(--accent-primary)] dark:hover:text-[var(--accent-primary)] text-xs font-semibold transition"
 >
 <span>Reopen Revision</span>
 <ChevronRight className="h-3.5 w-3.5" />
 </button>
 </div>
 ))}
 </div>
 )}
 </div>
 </div>
 )
}
