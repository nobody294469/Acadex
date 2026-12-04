import React, { useState, useMemo } from "react"
import { useMutation, useQuery } from "@tanstack/react-query"
import type { SubjectDetail, Unit } from "@/types"
import { testsApi } from "@/api/tests"
import type { GroundingMode } from "@/api/studyMaterials"
import { SourceGroundingSelector } from "@/features/study-materials/SourceGroundingSelector"
import type {
 TestScope,
 TestDifficulty,
 QuestionType,
 QuestionEmphasis,
 TestConfigureRequest,
 TestDistributionPlan,
 TestRead,
} from "@/api/tests"
import {
 Check,
 AlertCircle,
 Clock,
 Sparkles,
 BarChart3,
 ArrowLeft,
 Loader2,
} from "lucide-react"

interface ConfigureTestFormProps {
 subject: SubjectDetail
 initialUnitId?: number
 initialScope?: TestScope
 onSuccess: (test: TestRead) => void
 onCancel: () => void
}

interface QuestionTypeState {
 enabled: boolean
 question_count: number
 marks_per_question: number
}

const QUESTION_TYPE_LABELS: Record<QuestionType, { label: string; defaultMarks: number }> = {
 mcq: { label: "Multiple Choice (MCQ)", defaultMarks: 1 },
 short_answer: { label: "Short Answer", defaultMarks: 2 },
 long_answer: { label: "Long Answer", defaultMarks: 5 },
 numerical: { label: "Numerical Problem", defaultMarks: 4 },
}

export const ConfigureTestForm: React.FC<ConfigureTestFormProps> = ({
 subject,
 initialUnitId,
 initialScope,
 onSuccess,
 onCancel,
}) => {
 // Title
 const [title, setTitle] = useState("")

 // Scope
 const [scope, setScope] = useState<TestScope>(
 initialScope ?? (initialUnitId ? "select_units" : "entire_syllabus")
 )
 const [selectedUnitIds, setSelectedUnitIds] = useState<number[]>(
 initialUnitId && (initialScope ?? "select_units") === "select_units"
 ? [initialUnitId]
 : subject.units.map((u: Unit) => u.id)
 )
 const [selectedTopicIds, setSelectedTopicIds] = useState<number[]>([])

 // Difficulty
 const [difficulty, setDifficulty] = useState<TestDifficulty>("medium")

 // Question Types Configuration
 const [questionTypes, setQuestionTypes] = useState<Record<QuestionType, QuestionTypeState>>({
 mcq: { enabled: true, question_count: Math.max(subject.units.length, 6), marks_per_question: 1 },
 short_answer: { enabled: true, question_count: Math.max(subject.units.length, 4), marks_per_question: 2 },
 long_answer: { enabled: false, question_count: Math.max(subject.units.length, 2), marks_per_question: 5 },
 numerical: { enabled: false, question_count: Math.max(subject.units.length, 2), marks_per_question: 4 },
 })

 // Time Limit in Minutes
 const [timeLimitMins, setTimeLimitMins] = useState<number>(60)

 // Question Emphasis & Special Instructions (Optional)
 const [questionEmphasis, setQuestionEmphasis] = useState<QuestionEmphasis>("balanced")
 const [customInstruction, setCustomInstruction] = useState<string>("")
 const [groundingMode, setGroundingMode] = useState<GroundingMode>("syllabus_only")
 const [selectedMaterialIds, setSelectedMaterialIds] = useState<number[]>([])

 // Distribution Preview State
 const [previewPlan, setPreviewPlan] = useState<TestDistributionPlan | null>(null)
 const [formError, setFormError] = useState<string | null>(null)
 const [showAdvanced, setShowAdvanced] = useState(false)
 const [activeFocusKey, setActiveFocusKey] = useState<string | null>(null)

 const { data: practiceTargets } = useQuery({
  queryKey: ["targeted-practice-targets", subject.id],
  queryFn: () => testsApi.getTargetedPracticeTargets(subject.id),
 })

 const applyTargetPreset = (
  key: "weak" | "mistakes" | "unassessed" | "revision",
  topicIds: number[],
  defaultTitle: string
 ) => {
  if (topicIds.length === 0) return
  setScope("select_topics")
  setSelectedTopicIds(topicIds)
  setActiveFocusKey(key)
  setPreviewPlan(null)
  if (!title.trim()) {
   setTitle(defaultTitle)
  }
 }

 // Toggle unit selection
 const handleToggleUnit = (unitId: number) => {
 setSelectedUnitIds((prev) =>
 prev.includes(unitId) ? prev.filter((id) => id !== unitId) : [...prev, unitId]
 )
 setPreviewPlan(null)
 }

 // Toggle topic selection
 const handleToggleTopic = (topicId: number) => {
 setSelectedTopicIds((prev) =>
 prev.includes(topicId) ? prev.filter((id) => id !== topicId) : [...prev, topicId]
 )
 setPreviewPlan(null)
 }

 // Toggle select all units
 const handleToggleAllUnits = () => {
 if (selectedUnitIds.length === subject.units.length) {
 setSelectedUnitIds([])
 } else {
 setSelectedUnitIds(subject.units.map((u: Unit) => u.id))
 }
 setPreviewPlan(null)
 }

 // Derived Totals (Read-Only)
 const { derivedTotalQuestions, derivedTotalMarks, activeQuestionTypesList } = useMemo(() => {
 const activeList = Object.entries(questionTypes)
 .filter(([, state]) => state.enabled)
 .map(([type, state]) => ({
 question_type: type as QuestionType,
 question_count: Number(state.question_count) || 0,
 marks_per_question: Number(state.marks_per_question) || 0,
 }))

 const totalQ = activeList.reduce((sum, item) => sum + item.question_count, 0)
 const totalM = activeList.reduce(
 (sum, item) => sum + item.question_count * item.marks_per_question,
 0
 )

 return {
 derivedTotalQuestions: totalQ,
 derivedTotalMarks: totalM,
 activeQuestionTypesList: activeList,
 }
 }, [questionTypes])

 // Build the request payload
 const buildPayload = (): TestConfigureRequest => {
 return {
 title: title.trim() || null,
 scope,
 selected_unit_ids: scope === "select_units" ? selectedUnitIds : [],
 selected_topic_ids: scope === "select_topics" ? selectedTopicIds : [],
 difficulty,
 question_types: activeQuestionTypesList,
 time_limit_mins: Number(timeLimitMins) || 0,
 question_emphasis: questionEmphasis,
 custom_instruction: customInstruction.trim() || null,
 grounding_mode: groundingMode,
 selected_material_ids: groundingMode === "syllabus_only" ? null : selectedMaterialIds,
 }
 }

 // Preview Distribution Mutation
 const previewMutation = useMutation({
 mutationFn: (payload: TestConfigureRequest) =>
 testsApi.previewDistribution(subject.id, payload),
 onSuccess: (data) => {
 setPreviewPlan(data)
 setFormError(null)
 },
 onError: (err: Error) => {
 setFormError(err.message)
 setPreviewPlan(null)
 },
 })

 // Create Test Mutation
 const createMutation = useMutation({
 mutationFn: (payload: TestConfigureRequest) =>
 testsApi.createTest(subject.id, payload),
 onSuccess: (data) => {
 setFormError(null)
 onSuccess(data)
 },
 onError: (err: Error) => {
 setFormError(err.message)
 },
 })

 const handlePreview = () => {
 setFormError(null)
 if (activeQuestionTypesList.length === 0) {
 setFormError("Please select at least one question type.")
 return
 }
 if (scope === "select_units" && selectedUnitIds.length === 0) {
 setFormError("Please select at least one unit for unit-scoped tests.")
 return
 }
 if (scope === "select_topics" && selectedTopicIds.length === 0) {
 setFormError("Please select at least one topic for topic-scoped tests.")
 return
 }
 previewMutation.mutate(buildPayload())
 }

 const handleSubmit = (e: React.FormEvent) => {
 e.preventDefault()
 setFormError(null)
 if (activeQuestionTypesList.length === 0) {
 setFormError("Please select at least one question type.")
 return
 }
 if (scope === "select_units" && selectedUnitIds.length === 0) {
 setFormError("Please select at least one unit for unit-scoped tests.")
 return
 }
 if (scope === "select_topics" && selectedTopicIds.length === 0) {
 setFormError("Please select at least one topic for topic-scoped tests.")
 return
 }
 createMutation.mutate(buildPayload())
 }

 return (
 <div className="space-y-6">
 {/* Header */}
 <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-4">
 <div>
 <button
 onClick={onCancel}
 className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--accent-primary)] dark:text-[var(--text-muted)] dark:hover:text-[var(--accent-primary)] mb-1 transition"
 >
 <ArrowLeft className="h-3.5 w-3.5" />
 <span>Back to Tests</span>
 </button>
 <h2 className="text-xl font-bold text-[var(--text-primary)] tracking-tight">
 Configure Mock Test
 </h2>
 <p className="text-xs text-[var(--text-muted)]">
 Define syllabus scope, difficulty, per-type question distribution, and exam time limit.
 </p>
 </div>
 </div>

 {formError && (
 <div className="flex items-start gap-2.5 p-3.5 rounded-xl border border-red-200 bg-red-50 dark:border-red-900/50 dark:bg-red-950/40 text-red-700 dark:text-red-300 text-xs">
 <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
 <div className="flex-1">{formError}</div>
 </div>
 )}

 <form onSubmit={handleSubmit} className="space-y-6">
 {/* Test Title (Optional) */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-2">
 <label className="block text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
 Test Title <span className="font-normal text-[var(--text-muted)]">(Optional)</span>
 </label>
 <input
 type="text"
 placeholder={`e.g. ${subject.name} - Midterm Assessment`}
 value={title}
 onChange={(e) => setTitle(e.target.value)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-subtle)] px-3.5 py-2 text-sm text-[var(--text-primary)] placeholder-slate-400 focus:border-[var(--accent-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--accent-primary)] transition"
 />
 </div>

 {/* 1. Scope Selection */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-4">
 <div>
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
 1. Syllabus Scope
 </h3>
 <p className="text-xs text-[var(--text-muted)] mt-0.5">
 Choose whether questions are distributed across the entire syllabus, specific units, or targeted study priorities.
 </p>
 </div>

 {/* Phase 14 Targeted Practice Presets */}
 {practiceTargets && (
  <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-3 space-y-2">
   <div className="text-[11px] font-semibold text-[var(--text-secondary)]">
    Targeted Practice Focus (auto-selects matching topics):
   </div>
   <div className="flex flex-wrap gap-2">
    <button
     type="button"
     disabled={practiceTargets.weak_topic_ids.length === 0}
     onClick={() =>
      applyTargetPreset(
       "weak",
       practiceTargets.weak_topic_ids,
       `${subject.name} — Weak Topics Practice`
      )
     }
     className={`px-2.5 py-1 rounded-full text-xs font-medium border transition disabled:opacity-40 ${
      activeFocusKey === "weak"
       ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
       : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
     }`}
    >
     Weak Topics ({practiceTargets.weak_topic_ids.length})
    </button>
    <button
     type="button"
     disabled={practiceTargets.mistake_topic_ids.length === 0}
     onClick={() =>
      applyTargetPreset(
       "mistakes",
       practiceTargets.mistake_topic_ids,
       `${subject.name} — Mistake Recovery Practice`
      )
     }
     className={`px-2.5 py-1 rounded-full text-xs font-medium border transition disabled:opacity-40 ${
      activeFocusKey === "mistakes"
       ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
       : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
     }`}
    >
     Mistake Topics ({practiceTargets.mistake_topic_ids.length})
    </button>
    <button
     type="button"
     disabled={practiceTargets.unassessed_topic_ids.length === 0}
     onClick={() =>
      applyTargetPreset(
       "unassessed",
       practiceTargets.unassessed_topic_ids,
       `${subject.name} — Unassessed Topics Check`
      )
     }
     className={`px-2.5 py-1 rounded-full text-xs font-medium border transition disabled:opacity-40 ${
      activeFocusKey === "unassessed"
       ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
       : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
     }`}
    >
     Unassessed Topics ({practiceTargets.unassessed_topic_ids.length})
    </button>
    <button
     type="button"
     disabled={practiceTargets.revision_due_topic_ids.length === 0}
     onClick={() =>
      applyTargetPreset(
       "revision",
       practiceTargets.revision_due_topic_ids,
       `${subject.name} — Revision Due Practice`
      )
     }
     className={`px-2.5 py-1 rounded-full text-xs font-medium border transition disabled:opacity-40 ${
      activeFocusKey === "revision"
       ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
       : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
     }`}
    >
     Due for Revision ({practiceTargets.revision_due_topic_ids.length})
    </button>
   </div>
  </div>
 )}

 <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
 <label
 className={`flex items-start gap-3 p-3.5 rounded-xl border cursor-pointer transition ${
 scope === "entire_syllabus"
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] dark:border-[var(--accent-primary)] "
 : "border-[var(--border-hairline)] hover:bg-[var(--bg-hover)]/40"
 }`}
 >
 <input
 type="radio"
 name="test_scope"
 value="entire_syllabus"
 checked={scope === "entire_syllabus"}
 onChange={() => {
 setScope("entire_syllabus")
 setPreviewPlan(null)
 }}
 className="mt-0.5 text-[var(--accent-primary)] focus:ring-[var(--accent-primary)]"
 />
 <div>
 <span className="text-sm font-semibold text-[var(--text-primary)] block">
 Entire Syllabus
 </span>
 <span className="text-xs text-[var(--text-muted)] mt-0.5 block">
 All {subject.units.length} confirmed course units are eligible for uniform distribution.
 </span>
 </div>
 </label>

 <label
 className={`flex items-start gap-3 p-3.5 rounded-xl border cursor-pointer transition ${
 scope === "select_units"
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] dark:border-[var(--accent-primary)] "
 : "border-[var(--border-hairline)] hover:bg-[var(--bg-hover)]/40"
 }`}
 >
 <input
 type="radio"
 name="test_scope"
 value="select_units"
 checked={scope === "select_units"}
 onChange={() => {
 setScope("select_units")
 setPreviewPlan(null)
 }}
 className="mt-0.5 text-[var(--accent-primary)] focus:ring-[var(--accent-primary)]"
 />
 <div>
 <span className="text-sm font-semibold text-[var(--text-primary)] block">
 Select Units
 </span>
 <span className="text-xs text-[var(--text-muted)] mt-0.5 block">
 Select specific units for focused assessment or unit exams.
 </span>
 </div>
 </label>

 <label
 className={`flex items-start gap-3 p-3.5 rounded-xl border cursor-pointer transition ${
 scope === "select_topics"
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] dark:border-[var(--accent-primary)] "
 : "border-[var(--border-hairline)] hover:bg-[var(--bg-hover)]/40"
 }`}
 >
 <input
 type="radio"
 name="test_scope"
 value="select_topics"
 checked={scope === "select_topics"}
 onChange={() => {
 setScope("select_topics")
 setPreviewPlan(null)
 }}
 className="mt-0.5 text-[var(--accent-primary)] focus:ring-[var(--accent-primary)]"
 />
 <div>
 <span className="text-sm font-semibold text-[var(--text-primary)] block">
 Select Topics
 </span>
 <span className="text-xs text-[var(--text-muted)] mt-0.5 block">
 Pinpoint exact syllabus topics across units for targeted practice.
 </span>
 </div>
 </label>
 </div>

 {/* Unit Checkboxes (Shown when Select Units is selected) */}
 {scope === "select_units" && (
 <div className="pt-2 border-t border-slate-100 dark:border-slate-800/80 space-y-3">
 <div className="flex items-center justify-between">
 <span className="text-xs font-semibold text-[var(--text-primary)]">
 Select Units ({selectedUnitIds.length} of {subject.units.length} selected):
 </span>
 <button
 type="button"
 onClick={handleToggleAllUnits}
 className="text-xs text-[var(--accent-primary)] hover:underline"
 >
 {selectedUnitIds.length === subject.units.length ? "Deselect All" : "Select All"}
 </button>
 </div>

 <div className="grid grid-cols-1 gap-2 max-h-60 overflow-y-auto pr-1">
 {subject.units.map((unit: Unit) => {
 const isChecked = selectedUnitIds.includes(unit.id)
 return (
 <label
 key={unit.id}
 className={`flex items-center justify-between p-2.5 rounded-lg border text-xs cursor-pointer transition ${
 isChecked
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--text-primary)]"
 : "border-[var(--border-hairline)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]/40"
 }`}
 >
 <div className="flex items-center gap-2.5">
 <input
 type="checkbox"
 checked={isChecked}
 onChange={() => handleToggleUnit(unit.id)}
 className="rounded text-[var(--accent-primary)] focus:ring-[var(--accent-primary)]"
 />
 <span className="font-medium">{unit.title}</span>
 </div>
 <span className="text-[11px] text-[var(--text-muted)]">
 {unit.topics.length} topics
 </span>
 </label>
 )
 })}
 </div>
 </div>
 )}

 {/* Topic Checkboxes (Shown when Select Topics is selected) */}
 {scope === "select_topics" && (
 <div className="pt-2 border-t border-slate-100 dark:border-slate-800/80 space-y-3">
 <div className="flex items-center justify-between">
 <span className="text-xs font-semibold text-[var(--text-primary)]">
 Select Topics ({selectedTopicIds.length} selected):
 </span>
 {selectedTopicIds.length > 0 && (
 <button
 type="button"
 onClick={() => {
 setSelectedTopicIds([])
 setPreviewPlan(null)
 }}
 className="text-xs text-[var(--accent-primary)] hover:underline"
 >
 Clear Selection
 </button>
 )}
 </div>

 <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
 {subject.units.map((unit: Unit) => (
 <div
 key={unit.id}
 className="rounded-lg border border-[var(--border-hairline)] p-2.5 space-y-1.5"
 >
 <div className="text-xs font-bold text-[var(--text-primary)]">
 {unit.title}
 </div>
 <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
 {unit.topics.map((topic) => {
 const checked = selectedTopicIds.includes(topic.id)
 return (
 <label
 key={topic.id}
 className={`flex items-center gap-2 p-2 rounded-md border text-xs cursor-pointer transition ${
 checked
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--text-primary)]"
 : "border-[var(--border-hairline)]/80 dark:border-slate-800 text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]/40"
 }`}
 >
 <input
 type="checkbox"
 checked={checked}
 onChange={() => handleToggleTopic(topic.id)}
 className="rounded text-[var(--accent-primary)] focus:ring-[var(--accent-primary)]"
 />
 <span className="line-clamp-1">{topic.title}</span>
 </label>
 )
 })}
 </div>
 </div>
 ))}
 </div>
 </div>
 )}
 </div>

 {/* 2. Difficulty */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-3">
 <div>
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
 2. Test Difficulty
 </h3>
 <p className="text-xs text-[var(--text-muted)] mt-0.5">
 Determines the depth and complexity of exam questions.
 </p>
 </div>

 <div className="grid grid-cols-3 gap-3">
 {[
 { id: "easy", label: "Easy", desc: "Fundamental definitions & direct recall" },
 { id: "medium", label: "Medium", desc: "Standard university exam problems" },
 { id: "hard", label: "Hard", desc: "In-depth derivation & multi-step analysis" },
 ].map((d) => (
 <label
 key={d.id}
 className={`p-3 rounded-xl border cursor-pointer text-center transition ${
 difficulty === d.id
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] dark:border-[var(--accent-primary)] text-[var(--accent-primary)] font-semibold"
 : "border-[var(--border-hairline)] text-[var(--text-primary)] dark:text-[var(--text-muted)] hover:bg-[var(--bg-hover)]/40"
 }`}
 >
 <input
 type="radio"
 name="test_difficulty"
 value={d.id}
 checked={difficulty === d.id}
 onChange={() => {
 setDifficulty(d.id as TestDifficulty)
 setPreviewPlan(null)
 }}
 className="sr-only"
 />
 <span className="block text-sm font-bold capitalize">{d.label}</span>
 <span className="block text-[11px] text-[var(--text-muted)] mt-0.5 leading-tight">
 {d.desc}
 </span>
 </label>
 ))}
 </div>
 </div>

 {/* Advanced Settings Toggle */}
 <SourceGroundingSelector
   subjectId={subject.id}
   unitId={scope === "select_units" && selectedUnitIds.length === 1 ? selectedUnitIds[0] : null}
   groundingMode={groundingMode}
   onGroundingModeChange={setGroundingMode}
   selectedMaterialIds={selectedMaterialIds}
   onSelectedMaterialIdsChange={setSelectedMaterialIds}
 />
 <div className="flex items-center justify-between pt-1">
 <button
 type="button"
 onClick={() => setShowAdvanced((v) => !v)}
 className="ep-btn-secondary text-xs h-8"
 >
 {showAdvanced ? "Hide Advanced Settings" : "Advanced Settings (Question Types, Marks & Plan Preview)"}
 </button>
 </div>

 {/* 3. Question Types & Distribution */}
 {showAdvanced && (
 <>
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-4">
 <div>
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
 3. Question Types & Marks Distribution
 </h3>
 <p className="text-xs text-[var(--text-muted)] mt-0.5">
 Select which question types to include, specify question count and marks per question.
 </p>
 </div>

 <div className="space-y-3">
 {(Object.keys(QUESTION_TYPE_LABELS) as QuestionType[]).map((type) => {
 const state = questionTypes[type]
 const info = QUESTION_TYPE_LABELS[type]

 return (
 <div
 key={type}
 className={`p-3.5 rounded-xl border transition ${
 state.enabled
 ? "border-[var(--accent-primary)]/30/60 bg-[var(--accent-soft)] "
 : "border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 dark:bg-[var(--bg-subtle)]/20 opacity-70"
 }`}
 >
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
 <label className="flex items-center gap-2.5 cursor-pointer">
 <input
 type="checkbox"
 checked={state.enabled}
 onChange={(e) => {
 setQuestionTypes((prev) => ({
 ...prev,
 [type]: { ...prev[type], enabled: e.target.checked },
 }))
 setPreviewPlan(null)
 }}
 className="rounded text-[var(--accent-primary)] focus:ring-[var(--accent-primary)]"
 />
 <span className="text-xs sm:text-sm font-semibold text-[var(--text-primary)]">
 {info.label}
 </span>
 </label>

 {state.enabled && (
 <div className="flex items-center gap-3 self-end sm:self-auto">
 <div className="flex items-center gap-1.5">
 <label className="text-[11px] font-medium text-[var(--text-muted)]">
 Questions:
 </label>
 <input
 type="number"
 min="1"
 max="100"
 value={state.question_count}
 onChange={(e) => {
 const val = parseInt(e.target.value) || 0
 setQuestionTypes((prev) => ({
 ...prev,
 [type]: { ...prev[type], question_count: val },
 }))
 setPreviewPlan(null)
 }}
 className="w-16 rounded-md border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-center text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
 />
 </div>

 <div className="flex items-center gap-1.5">
 <label className="text-[11px] font-medium text-[var(--text-muted)]">
 Marks each:
 </label>
 <input
 type="number"
 min="1"
 max="100"
 value={state.marks_per_question}
 onChange={(e) => {
 const val = parseInt(e.target.value) || 0
 setQuestionTypes((prev) => ({
 ...prev,
 [type]: { ...prev[type], marks_per_question: val },
 }))
 setPreviewPlan(null)
 }}
 className="w-16 rounded-md border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-center text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
 />
 </div>

 <span className="text-xs font-semibold text-[var(--text-primary)] min-w-16 text-right">
 = {state.question_count * state.marks_per_question} marks
 </span>
 </div>
 )}
 </div>
 </div>
 )
 })}
 </div>
 </div>

 {/* 4. Time Limit & Derived Totals */}
 <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
 <div className="bg-[var(--bg-surface)] rounded-xl p-4 border border-[var(--border-hairline)] space-y-1.5">
 <label className="block text-xs font-bold uppercase tracking-wider text-[var(--text-primary)] flex items-center gap-1.5">
 <Clock className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
 <span>Time Limit</span>
 </label>
 <div className="flex items-center gap-2">
 <input
 type="number"
 min="1"
 max="360"
 value={timeLimitMins}
 onChange={(e) => {
 setTimeLimitMins(parseInt(e.target.value) || 0)
 setPreviewPlan(null)
 }}
 className="w-24 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-subtle)] px-3 py-1.5 text-sm font-semibold text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
 />
 <span className="text-xs text-[var(--text-muted)] font-medium">Minutes</span>
 </div>
 </div>

 <div className="bg-[var(--bg-surface)] rounded-xl p-4 border border-[var(--border-hairline)] space-y-1">
 <span className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)] block">
 Total Questions (Derived)
 </span>
 <span className="text-2xl font-bold text-[var(--text-primary)] block">
 {derivedTotalQuestions}
 </span>
 <span className="text-[11px] text-[var(--text-muted)]">Sum of per-type question counts</span>
 </div>

 <div className="bg-[var(--bg-surface)] rounded-xl p-4 border border-[var(--border-hairline)] space-y-1">
 <span className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)] block">
 Maximum Marks (Derived)
 </span>
 <span className="text-2xl font-bold text-[var(--accent-primary)] block">
 {derivedTotalMarks}
 </span>
 <span className="text-[11px] text-[var(--text-muted)]">Sum of (count × marks per question)</span>
 </div>
 </div>

 {/* 4b. Question Emphasis & Special Instructions (Optional) */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-4">
 <div>
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)]">
 Question Emphasis &amp; Special Instructions (Optional)
 </h3>
 <p className="text-xs text-[var(--text-muted)] mt-0.5">
 Guide the style of questions independently of difficulty while keeping your exact syllabus scope, marks, and validation rules.
 </p>
 </div>

 <div className="flex flex-wrap gap-2">
 {(
 [
 { id: "balanced", label: "Balanced" },
 { id: "conceptual", label: "Conceptual Understanding" },
 { id: "numerical_problem_solving", label: "Numerical & Problem Solving" },
 { id: "application", label: "Application-Based" },
 { id: "theory_descriptive", label: "Theory & Descriptive" },
 ] as const
 ).map((opt) => (
 <button
 key={opt.id}
 type="button"
 onClick={() => setQuestionEmphasis(opt.id)}
 className={`px-3 py-1.5 rounded-lg border text-xs font-medium transition ${
 questionEmphasis === opt.id
 ? "bg-[var(--accent-soft)] border-[var(--accent-primary)] text-[var(--accent-primary)] font-semibold"
 : "bg-[var(--bg-subtle)] border-[var(--border-hairline)] text-[var(--text-primary)] hover:border-[var(--border-strong)]"
 }`}
 >
 {opt.label}
 </button>
 ))}
 </div>

 <div>
 <label
 htmlFor="test-custom-instruction"
 className="block text-xs font-semibold text-[var(--text-primary)] mb-1"
 >
 Special Instructions (Optional)
 </label>
 <textarea
 id="test-custom-instruction"
 rows={2}
 maxLength={500}
 value={customInstruction}
 onChange={(e) => setCustomInstruction(e.target.value)}
 placeholder="e.g., Focus on application-based questions, include more numerical problems, ask for step-by-step calculations, include DP traces..."
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-subtle)] px-3 py-2 text-xs text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
 />
 </div>
 </div>

 {/* 5. Distribution Preview Section */}
 <div className="bg-[var(--bg-surface)] rounded-xl p-5 border border-[var(--border-hairline)] space-y-4">
 <div className="flex items-center justify-between flex-wrap gap-2">
 <div>
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-primary)] flex items-center gap-1.5">
 <BarChart3 className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
 <span>Question &amp; Marks Plan Preview</span>
 </h3>
 <p className="text-xs text-[var(--text-muted)] mt-0.5">
 Preview how questions and marks are distributed across your selected units.
 </p>
 </div>

 <button
 type="button"
 onClick={handlePreview}
 disabled={previewMutation.isPending}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--accent-primary)] text-xs font-semibold hover:bg-[var(--accent-soft)] dark:hover:bg-[var(--accent-hover)]/60 transition disabled:opacity-50"
 >
 {previewMutation.isPending ? (
 <>
 <Loader2 className="h-3.5 w-3.5 animate-spin" />
 <span>Calculating...</span>
 </>
 ) : (
 <>
 <Sparkles className="h-3.5 w-3.5" />
 <span>{previewPlan ? "Recalculate Preview" : "Calculate Preview"}</span>
 </>
 )}
 </button>
 </div>

 {previewPlan && (
 <div className="space-y-3 pt-2 border-t border-slate-100 dark:border-slate-800">
 {previewPlan.warnings && previewPlan.warnings.length > 0 && (
 <div className="rounded-lg border border-amber-200 bg-amber-50 dark:border-amber-900/50 dark:bg-amber-950/40 p-3 text-xs text-amber-800 dark:text-amber-200 space-y-1">
 {previewPlan.warnings.map((w, idx) => (
 <div key={idx} className="flex items-start gap-1.5">
 <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
 <span>{w}</span>
 </div>
 ))}
 </div>
 )}

 <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
 {previewPlan.by_unit.map((u) => (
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
 Total: {u.total_questions} questions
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

 {previewPlan.planned_slots && previewPlan.planned_slots.length > 0 && (
 <div className="rounded-xl border border-[var(--border-hairline)] p-3.5 space-y-2">
 <div className="text-xs font-bold text-[var(--text-primary)]">
 Planned Question Blueprint ({previewPlan.total_questions} questions · {previewPlan.total_marks} marks)
 </div>
 <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
 {previewPlan.planned_slots.map((slot) => (
 <div
 key={slot.slot_index}
 className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)]/80 dark:border-slate-700/60 bg-[var(--bg-surface)]/60 px-3 py-2 text-xs"
 >
 <div className="min-w-0">
 <div className="font-semibold text-[var(--text-primary)] truncate">
 Q{slot.slot_index}: {slot.topic_title}
 </div>
 <div className="text-[11px] text-[var(--text-muted)] truncate">
 {slot.unit_title}
 </div>
 </div>
 <span className="shrink-0 text-[11px] font-semibold text-[var(--accent-primary)] capitalize">
 {slot.question_type.replace("_", " ")} · {slot.marks}M
 </span>
 </div>
 ))}
 </div>
 </div>
 )}
 </div>
 )}

 {/* Topic Checkboxes (Shown when Select Topics is selected) */}
 {scope === "select_topics" && (
 <div className="pt-2 border-t border-slate-100 dark:border-slate-800/80 space-y-3">
 <div className="flex items-center justify-between">
 <span className="text-xs font-semibold text-[var(--text-primary)]">
 Select Topics ({selectedTopicIds.length} selected):
 </span>
 {selectedTopicIds.length > 0 && (
 <button
 type="button"
 onClick={() => {
 setSelectedTopicIds([])
 setPreviewPlan(null)
 }}
 className="text-xs text-[var(--accent-primary)] hover:underline"
 >
 Clear Selection
 </button>
 )}
 </div>

 <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
 {subject.units.map((unit: Unit) => (
 <div
 key={unit.id}
 className="rounded-lg border border-[var(--border-hairline)] p-2.5 space-y-1.5"
 >
 <div className="text-xs font-bold text-[var(--text-primary)]">
 {unit.title}
 </div>
 <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
 {unit.topics.map((topic) => {
 const checked = selectedTopicIds.includes(topic.id)
 return (
 <label
 key={topic.id}
 className={`flex items-center gap-2 p-2 rounded-md border text-xs cursor-pointer transition ${
 checked
 ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)] text-[var(--text-primary)]"
 : "border-[var(--border-hairline)]/80 dark:border-slate-800 text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]/40"
 }`}
 >
 <input
 type="checkbox"
 checked={checked}
 onChange={() => handleToggleTopic(topic.id)}
 className="rounded text-[var(--accent-primary)] focus:ring-[var(--accent-primary)]"
 />
 <span className="line-clamp-1">{topic.title}</span>
 </label>
 )
 })}
 </div>
 </div>
 ))}
 </div>
 </div>
 )}
 </div>
 </>
 )}

 {/* Submit Actions */}
 <div className="flex items-center justify-end gap-3 pt-4 border-t border-[var(--border-hairline)]">
 <button
 type="button"
 onClick={onCancel}
 className="px-4 py-2 rounded-lg text-xs font-semibold text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] transition"
 >
 Cancel
 </button>

 <button
 type="submit"
 disabled={createMutation.isPending || activeQuestionTypesList.length === 0}
 className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] text-xs font-bold hover:bg-[var(--accent-hover)] shadow-sm transition disabled:opacity-50"
 >
 {createMutation.isPending ? (
 <>
 <Loader2 className="h-4 w-4 animate-spin" />
 <span>Saving Configuration...</span>
 </>
 ) : (
 <>
 <Check className="h-4 w-4" />
 <span>Prepare Practice Test</span>
 </>
 )}
 </button>
 </div>
 </form>
 </div>
 )
}
