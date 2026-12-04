import React, { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import type { SubjectDetail } from "@/types"
import {
 fetchMistakeBank,
 fetchSubjectWeakAreas,
 fetchMistakeDetail,
} from "@/api/mistakes"
import type { MistakeBankTopicItem, MistakeListItem } from "@/api/mistakes"
import { RichAcademicContent } from "@/components/RichAcademicContent"
import {
 AlertTriangle,
 CheckCircle2,
 Filter,
 X,
 BookOpen,
 AlertCircle,
 ArrowLeft,
 ChevronRight,
 Sparkles,
 Clock,
} from "lucide-react"

interface SubjectMistakesWorkspaceProps {
 subject: SubjectDetail
 initialSubTab?: "bank" | "weak_areas"
 onReviseTopic?: (topicId: number, sourceType: "weak_area" | "mistake", mistakeId?: number) => void
 onReviewTopicInLearn?: (topicId: number) => void
 onAskAssistant?: (topicId: number, prompt: string) => void
 onPracticeMistakeTopic?: () => void
}

export const SubjectMistakesWorkspace: React.FC<SubjectMistakesWorkspaceProps> = ({
 subject,
 initialSubTab = "bank",
 onReviseTopic,
 onReviewTopicInLearn,
 onAskAssistant,
 onPracticeMistakeTopic,
}) => {
 const [activeTab, setActiveTab] = useState<"bank" | "weak_areas">(initialSubTab)
 const [selectedTopicId, setSelectedTopicId] = useState<number | null>(null)
 const [selectedUnitFilter, setSelectedUnitFilter] = useState<string>("all")
 const [sortBy, setSortBy] = useState<"most_frequent" | "most_recent">("most_frequent")
 const [inspectingMistakeId, setInspectingMistakeId] = useState<number | null>(null)

 // 1. Fetch Mistake Bank aggregated by topic
 const {
 data: mistakeBank,
 isLoading: isLoadingBank,
 error: bankError,
 } = useQuery({
 queryKey: ["subject-mistake-bank", subject.id],
 queryFn: () => fetchMistakeBank(subject.id),
 })

 // 2. Fetch Weak Areas for comparison
 const {
 data: weakAreasData,
 isLoading: isLoadingWeakAreas,
 } = useQuery({
 queryKey: ["subject-weak-areas", subject.id],
 queryFn: () => fetchSubjectWeakAreas(subject.id),
 })

 // 3. Fetch Detail of inspected mistake
 const {
 data: activeDetail,
 } = useQuery({
 queryKey: ["mistake-detail", inspectingMistakeId],
 queryFn: () => fetchMistakeDetail(inspectingMistakeId!),
 enabled: inspectingMistakeId !== null,
 })

 const topicsList = mistakeBank?.topics || []

 // Filter topics by unit
 const filteredTopics = topicsList.filter((t) => {
 if (selectedUnitFilter !== "all" && String(t.unit_id) !== selectedUnitFilter) {
 return false
 }
 return true
 })

 // Sort topics
 const sortedTopics = [...filteredTopics].sort((a, b) => {
 if (sortBy === "most_frequent") {
 return b.mistake_count - a.mistake_count
 }
 return new Date(b.last_mistake_at).getTime() - new Date(a.last_mistake_at).getTime()
 })

 // Currently focused topic in the bank
 const activeBankTopic = topicsList.find((t) => t.topic_id === selectedTopicId)

 return (
 <div className="space-y-6">
 {/* Header & Sub-Navigation */}
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[var(--border-hairline)] pb-4">
 <div>
 <h2 className="text-xl font-bold text-[var(--text-primary)] tracking-tight flex items-center gap-2">
 <AlertTriangle className="h-5 w-5 text-amber-500" />
 <span>Mistake Bank & Diagnostics</span>
 </h2>
 <p className="text-xs text-[var(--text-muted)] mt-0.5">
 Topic-anchored mistake repository derived deterministically from completed mock examinations.
 </p>
 </div>

 {/* Tab switch: Mistake Bank vs Weak Areas */}
 <div className="inline-flex bg-[var(--bg-subtle)] p-1 rounded-lg border border-[var(--border-hairline)]">
 <button
 onClick={() => {
 setActiveTab("bank")
 setSelectedTopicId(null)
 }}
 className={`px-3 py-1.5 text-xs font-semibold rounded-md transition ${
 activeTab === "bank"
 ? "bg-white dark:bg-slate-700 text-[var(--text-primary)] shadow-xs"
 : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
 }`}
 >
 Mistake Bank ({mistakeBank?.total_mistakes || 0})
 </button>
 <button
 onClick={() => setActiveTab("weak_areas")}
 className={`px-3 py-1.5 text-xs font-semibold rounded-md transition ${
 activeTab === "weak_areas"
 ? "bg-white dark:bg-slate-700 text-[var(--text-primary)] shadow-xs"
 : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
 }`}
 >
 Weak Areas ({weakAreasData?.weak_areas_count || 0})
 </button>
 </div>
 </div>

 {/* ======================================================== */}
 {/* VIEW A: MISTAKE BANK (PRIMARY VIEW) */}
 {/* ======================================================== */}
 {activeTab === "bank" && (
 <div className="space-y-5">
 {bankError && (
 <div className="flex items-center gap-2.5 p-3.5 rounded-xl border border-red-200 bg-red-50 dark:border-red-900/50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-xs">
 <AlertCircle className="h-4 w-4 shrink-0" />
 <span>Failed to load mistake bank: {(bankError as Error).message}</span>
 </div>
 )}

 {isLoadingBank && (
 <div className="py-12 text-center animate-pulse space-y-3">
 <div className="h-5 w-48 bg-[var(--bg-hover)] rounded mx-auto" />
 <div className="h-28 max-w-4xl bg-[var(--bg-subtle)] dark:bg-[var(--bg-surface)] rounded-xl mx-auto" />
 </div>
 )}

 {!isLoadingBank && topicsList.length === 0 && (
 <div className="p-12 text-center rounded-2xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
 <div className="h-12 w-12 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 text-emerald-600 dark:text-emerald-400 flex items-center justify-center mx-auto mb-3 border border-emerald-100 dark:border-emerald-900">
 <CheckCircle2 className="h-6 w-6" />
 </div>
 <h3 className="text-base font-bold text-[var(--text-primary)]">
 No Mistakes Recorded
 </h3>
 <p className="text-xs text-[var(--text-muted)] max-w-sm mx-auto mt-1 leading-relaxed">
 When you attempt mock tests, any incorrect or partially correct questions will automatically be cataloged into your Mistake Bank by topic.
 </p>
 </div>
 )}

 {/* OVERVIEW STATS BANNER */}
 {!isLoadingBank && topicsList.length > 0 && !selectedTopicId && (
 <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
 <div className="p-4 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-hairline)] shadow-xs">
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] block tracking-wider">
 Total Mistakes
 </span>
 <span className="text-2xl font-black text-rose-600 dark:text-rose-400">
 {mistakeBank?.total_mistakes}
 </span>
 </div>
 <div className="p-4 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-hairline)] shadow-xs">
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] block tracking-wider">
 Topics Affected
 </span>
 <span className="text-2xl font-black text-amber-600 dark:text-amber-400">
 {mistakeBank?.total_topics_affected}
 </span>
 </div>
 <div className="p-4 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-hairline)] shadow-xs">
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] block tracking-wider">
 Identified Weak Areas
 </span>
 <span className="text-2xl font-black text-purple-600 dark:text-purple-400">
 {weakAreasData?.weak_areas_count || 0}
 </span>
 </div>
 <div className="p-4 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-hairline)] shadow-xs">
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] block tracking-wider">
 Remediation Action
 </span>
 <span className="text-xs font-semibold text-[var(--text-secondary)] block mt-1">
 Revision practice ready
 </span>
 </div>
 </div>
 )}

 {/* TOPIC LIST VIEW (Default Bank View) */}
 {!isLoadingBank && topicsList.length > 0 && !selectedTopicId && (
 <div className="space-y-4">
 {/* Controls bar: Unit filter & Sort */}
 <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl bg-[var(--bg-subtle)]/60 border border-[var(--border-hairline)] text-xs">
 <div className="flex items-center gap-2">
 <Filter className="h-3.5 w-3.5 text-[var(--text-muted)]" />
 <span className="font-semibold text-[var(--text-primary)]">Filter Unit:</span>
 <select
 value={selectedUnitFilter}
 onChange={(e) => setSelectedUnitFilter(e.target.value)}
 className="px-2.5 py-1 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] text-xs"
 >
 <option value="all">All Units ({topicsList.length} topics)</option>
 {subject.units.map((u) => (
 <option key={u.id} value={String(u.id)}>
 {u.title}
 </option>
 ))}
 </select>
 </div>

 <div className="flex items-center gap-2">
 <span className="font-semibold text-[var(--text-primary)]">Sort by:</span>
 <div className="inline-flex bg-[var(--bg-surface)] p-0.5 rounded-md border border-[var(--border-hairline)]">
 <button
 onClick={() => setSortBy("most_frequent")}
 className={`px-2.5 py-1 rounded text-[11px] font-medium transition ${
 sortBy === "most_frequent"
 ? "bg-[var(--bg-hover)] text-[var(--text-primary)] font-bold"
 : "text-[var(--text-muted)]"
 }`}
 >
 Most Mistakes
 </button>
 <button
 onClick={() => setSortBy("most_recent")}
 className={`px-2.5 py-1 rounded text-[11px] font-medium transition ${
 sortBy === "most_recent"
 ? "bg-[var(--bg-hover)] text-[var(--text-primary)] font-bold"
 : "text-[var(--text-muted)]"
 }`}
 >
 Most Recent
 </button>
 </div>
 </div>
 </div>

 {/* Topics Grid */}
 <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
 {sortedTopics.map((topicItem: MistakeBankTopicItem) => (
 <div
 key={topicItem.topic_id}
 className="p-5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] dark:hover:border-slate-700 transition space-y-3.5 shadow-xs"
 >
 <div className="flex items-start justify-between gap-3">
 <div>
 <span className="text-[10px] font-semibold text-[var(--text-muted)] uppercase tracking-wider block mb-0.5">
 {topicItem.unit_title}
 </span>
 <h3 className="text-base font-bold text-[var(--text-primary)] leading-snug">
 {topicItem.topic_title}
 </h3>
 </div>

 <span className="px-2.5 py-1 rounded-full text-xs font-black bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-400 border border-rose-200 dark:border-rose-800 shrink-0">
 {topicItem.mistake_count} {topicItem.mistake_count === 1 ? "mistake" : "mistakes"}
 </span>
 </div>

 <div className="flex items-center justify-between text-xs text-[var(--text-muted)] pt-1 border-t border-slate-100 dark:border-slate-800/80">
 <div className="flex items-center gap-3">
 <span>Across {topicItem.tests_count} {topicItem.tests_count === 1 ? "test" : "tests"}</span>
 <span>•</span>
 <span className="flex items-center gap-1">
 <Clock className="h-3 w-3" />
 <span>Last: {new Date(topicItem.last_mistake_at).toLocaleDateString()}</span>
 </span>
 </div>

 <button
 onClick={() => setSelectedTopicId(topicItem.topic_id)}
 className="inline-flex items-center gap-1 px-3 py-1 rounded-md text-xs font-bold bg-[var(--bg-surface)] hover:bg-[var(--bg-subtle)] text-white dark:bg-[var(--bg-subtle)] dark:hover:bg-slate-200 dark:text-[var(--text-primary)] transition shadow-xs"
 >
 <span>Review</span>
 <ChevronRight className="h-3.5 w-3.5" />
 </button>
 </div>
 </div>
 ))}
 </div>
 </div>
 )}

 {/* TOPIC DETAIL VIEW (When a topic is selected) */}
 {!isLoadingBank && selectedTopicId && activeBankTopic && (
 <div className="space-y-4">
 {/* Back to all topics button & Header */}
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-xl bg-[var(--bg-subtle)]/60 border border-[var(--border-hairline)]">
 <div className="space-y-1">
 <button
 onClick={() => setSelectedTopicId(null)}
 className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--accent-primary)] hover:underline mb-1"
 >
 <ArrowLeft className="h-3.5 w-3.5" />
 <span>Back to Mistake Bank Overview</span>
 </button>
 <h3 className="text-lg font-bold text-[var(--text-primary)]">
 {activeBankTopic.topic_title}
 </h3>
 <p className="text-xs text-[var(--text-muted)]">
 {activeBankTopic.unit_title} • {activeBankTopic.mistake_count} recorded mistakes across {activeBankTopic.tests_count} tests
 </p>
 </div>

 <div className="flex items-center gap-2 shrink-0">
 {onReviewTopicInLearn && (
 <button
 onClick={() => onReviewTopicInLearn(activeBankTopic.topic_id)}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] text-xs font-semibold transition"
 >
 <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
 <span>Review in Learn</span>
 </button>
 )}

 {onReviseTopic && (
 <button
 onClick={() => onReviseTopic(activeBankTopic.topic_id, "mistake")}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-700 text-white text-xs font-semibold transition shadow-xs"
 >
 <Sparkles className="h-3.5 w-3.5" />
 <span>Go to Revision</span>
 </button>
 )}
 </div>
 </div>

 {/* List of individual mistakes for this topic */}
 <div className="space-y-4">
 {activeBankTopic.mistakes.map((m: MistakeListItem, idx) => (
 <div
 key={m.id}
 className="p-5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] space-y-4 shadow-xs"
 >
 {/* Header: Question Number, Test title, Date, Outcome */}
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-3">
 <div className="flex items-center gap-2 flex-wrap">
 <span className="text-xs font-bold text-[var(--text-primary)]">
 Question #{idx + 1}
 </span>
 <span className="text-[10px] font-semibold text-[var(--text-muted)] uppercase bg-[var(--bg-subtle)] px-2 py-0.5 rounded">
 {m.question_type.replace("_", " ")} • {m.difficulty}
 </span>
 <span className="text-[11px] text-[var(--text-muted)]">
 from <strong>{m.test_title || "Mock Test"}</strong> on {new Date(m.created_at).toLocaleDateString()}
 </span>
 </div>

 <div className="flex items-center gap-2">
 <span
 className={`px-2.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
 m.outcome === "partial"
 ? "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300 border border-amber-200"
 : "bg-red-50 text-red-700 dark:bg-red-950/50 dark:text-red-300 border border-red-200"
 }`}
 >
 {m.outcome} (+{m.awarded_marks}/{m.max_marks} marks)
 </span>

 <button
 onClick={() => setInspectingMistakeId(m.id)}
 className="px-2 py-0.5 rounded text-[11px] font-semibold text-[var(--accent-primary)] hover:underline"
 >
 Inspect Detail
 </button>
 </div>
 </div>

 {/* Question text */}
 <div className="text-sm font-medium text-[var(--text-primary)] leading-relaxed">
 <RichAcademicContent text={m.question_text ?? ""} />
 </div>

 {/* Feedback if available */}
 {m.feedback_snapshot && (
 <div className="p-3 rounded-lg bg-amber-50/50 dark:bg-amber-950/20 border border-amber-200/80 dark:border-amber-900/40 text-xs text-amber-900 dark:text-amber-200 leading-relaxed">
 <strong className="block text-[10px] uppercase tracking-wider text-amber-800 dark:text-amber-400 mb-0.5">
 Evaluation Feedback:
 </strong>
 <RichAcademicContent text={m.feedback_snapshot} />
 </div>
 )}
 </div>
 ))}
 </div>
 </div>
 )}
 </div>
 )}

 {/* ======================================================== */}
 {/* VIEW B: WEAK AREAS (DETERMINISTIC AGGREGATION) */}
 {/* ======================================================== */}
 {activeTab === "weak_areas" && (
 <div className="space-y-4">
 {isLoadingWeakAreas && (
 <div className="py-12 text-center animate-pulse space-y-3">
 <div className="h-5 w-48 bg-[var(--bg-hover)] rounded mx-auto" />
 <div className="h-28 max-w-4xl bg-[var(--bg-subtle)] dark:bg-[var(--bg-surface)] rounded-xl mx-auto" />
 </div>
 )}

 {!isLoadingWeakAreas && weakAreasData && weakAreasData.topics.length === 0 && (
 <div className="p-12 text-center rounded-2xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
 <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-500 mb-3" />
 <h3 className="text-base font-bold text-[var(--text-primary)]">
 No Weak Areas Detected
 </h3>
 <p className="text-xs text-[var(--text-muted)] max-w-sm mx-auto mt-1 leading-relaxed">
 As you take more mock tests, the deterministic diagnostic engine calculates topics requiring remediation.
 </p>
 </div>
 )}

 {!isLoadingWeakAreas && weakAreasData && weakAreasData.topics.length > 0 && (
 <div className="space-y-3">
 {weakAreasData.topics.map((item) => (
 <div
 key={item.topic_id}
 className="p-5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] dark:hover:border-slate-700 transition space-y-3 shadow-xs"
 >
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
 <div>
 <div className="flex items-center gap-2 mb-1">
 <span className="text-[10px] font-bold uppercase tracking-wider text-purple-600 dark:text-purple-400">
 {item.unit_title}
 </span>
 {item.is_weak_area && (
 <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-400 border border-rose-200">
 High Priority Weak Area
 </span>
 )}
 </div>
 <h4 className="text-base font-bold text-[var(--text-primary)]">
 {item.topic_title}
 </h4>
 </div>

 <div className="flex items-center gap-3 bg-[var(--bg-subtle)]/80 px-3.5 py-2 rounded-lg border border-[var(--border-hairline)] shrink-0">
 <div>
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] block leading-tight">
 Accuracy
 </span>
 <span className="text-sm font-black text-[var(--text-primary)]">
 {Math.round(item.accuracy_percentage)}%
 </span>
 </div>
 <div>
 <span className="text-[10px] uppercase font-bold text-[var(--text-muted)] block leading-tight">
 Mistakes
 </span>
 <span className="text-sm font-black text-rose-600 dark:text-rose-400">
 {item.mistake_count}
 </span>
 </div>
 </div>
 </div>

 {item.reasons.length > 0 && (
 <div className="text-xs text-[var(--text-secondary)] space-y-1 pt-1 border-t border-slate-100 dark:border-slate-800">
 <strong className="text-[11px] font-semibold text-[var(--text-primary)] block">
 Diagnostic Evaluation:
 </strong>
 <ul className="space-y-0.5 pl-3 list-disc">
 {item.reasons.map((r, rIdx) => (
 <li key={rIdx}>{r}</li>
 ))}
 </ul>
 </div>
 )}

 {onReviseTopic && (
 <div className="pt-2 flex justify-end">
 <button
 onClick={() => onReviseTopic(item.topic_id, "weak_area")}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-700 text-white text-xs font-semibold transition shadow-xs"
 >
 <Sparkles className="h-3.5 w-3.5" />
 <span>Revise Weak Area</span>
 </button>
 </div>
 )}
 </div>
 ))}
 </div>
 )}
 </div>
 )}

 {/* INSPECT MISTAKE MODAL */}
 {inspectingMistakeId && activeDetail && (
 <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 overflow-y-auto">
 <div className="bg-[var(--bg-surface)] rounded-2xl max-w-2xl w-full p-6 space-y-5 border border-[var(--border-hairline)] shadow-xl max-h-[90vh] overflow-y-auto">
 <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
 <div>
 <span className="text-[10px] font-bold uppercase tracking-wider text-rose-600 dark:text-rose-400">
 Mistake Inspection
 </span>
 <h3 className="text-base font-bold text-[var(--text-primary)]">
 {activeDetail.topic_title}
 </h3>
 </div>
 <button
 onClick={() => setInspectingMistakeId(null)}
 className="p-1 rounded-lg text-[var(--text-muted)] hover:text-[var(--text-primary)] dark:hover:text-slate-200"
 >
 <X className="h-5 w-5" />
 </button>
 </div>

 {/* Question */}
 <div className="space-y-1.5">
 <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--text-muted)]">Question</span>
 <div className="text-xs font-medium text-[var(--text-primary)] leading-relaxed">
 <RichAcademicContent text={activeDetail.question_text ?? ""} />
 </div>
 </div>

 {/* Student submitted answer */}
 <div className="p-3 rounded-lg bg-rose-50/50 dark:bg-rose-950/20 border border-rose-200 dark:border-rose-900/40 space-y-1 text-xs">
 <span className="font-bold text-rose-800 dark:text-rose-300 block text-[11px]">
 Your Submitted Answer:
 </span>
 <p className="text-[var(--text-primary)]">
 {activeDetail.student_answer || "(No answer submitted)"}
 </p>
 </div>

 {/* Reference answer */}
 {(activeDetail.correct_answer_snapshot || activeDetail.reference_answer_snapshot) && (
 <div className="p-3 rounded-lg bg-emerald-50/50 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-900/40 space-y-1 text-xs">
 <span className="font-bold text-emerald-800 dark:text-emerald-300 block text-[11px]">
 Model / Reference Answer:
 </span>
 <p className="text-[var(--text-primary)]">
 {activeDetail.correct_answer_snapshot || activeDetail.reference_answer_snapshot}
 </p>
 </div>
 )}

 {/* Explanation snapshot */}
 {activeDetail.explanation_snapshot && (
 <div className="p-3 rounded-lg bg-[var(--bg-subtle)]/80 border border-[var(--border-hairline)] space-y-1 text-xs">
 <span className="font-bold text-[var(--text-primary)] block text-[11px]">
 Explanation:
 </span>
 <p className="text-[var(--text-secondary)] leading-relaxed">
 {activeDetail.explanation_snapshot}
 </p>
 </div>
 )}

 <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
 {onAskAssistant && activeDetail.primary_topic_id && (
 <button
 type="button"
 onClick={() => {
  const qSnippet = (activeDetail.question_text || "").slice(0, 180)
  onAskAssistant(
   activeDetail.primary_topic_id,
   `Explain why my answer to this question was wrong and walk me through the correct solution:\n${qSnippet}`
  )
  setInspectingMistakeId(null)
 }}
 className="px-3 py-2 rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] text-xs font-semibold hover:bg-[var(--accent-hover)]"
 >
 Ask Assistant Why
 </button>
 )}
 {onPracticeMistakeTopic && (
 <button
 type="button"
 onClick={() => {
  onPracticeMistakeTopic()
  setInspectingMistakeId(null)
 }}
 className="px-3 py-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] text-xs font-semibold hover:bg-[var(--bg-hover)]"
 >
 Practice Mistake Topics
 </button>
 )}
 <button
 onClick={() => setInspectingMistakeId(null)}
 className="px-4 py-2 rounded-lg bg-[var(--bg-subtle)] text-[var(--text-primary)] text-xs font-semibold hover:bg-slate-200"
 >
 Close
 </button>
 </div>
 </div>
 </div>
 )}
 </div>
 )
}
