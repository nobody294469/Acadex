import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Sparkles,
  BookOpen,
  MessageSquare,
  HelpCircle,
  RotateCcw,
  CheckCircle2,
  XCircle,
  Send,
  Loader2,
  AlertCircle,
  Lightbulb,
  FileQuestion,
  ChevronRight,
  Zap,
  PanelLeftClose,
  PanelLeftOpen,
  Type,
} from "lucide-react"
import { learnApi } from "../../api/learn"
import type { ExplanationMode } from "../../api/learn"
import type { SubjectDetail, Unit, Topic } from "@/types"
import { ProvenanceBadge } from "../../components/ProvenanceBadge"
import { RichAcademicContent } from "../../components/RichAcademicContent"
import { MultiScopeStudio } from "../../components/MultiScopeStudio"
import { useThemeStore } from "../../stores/themeStore"
import { useWorkflowPreflight } from "@/hooks/useWorkflowPreflight"

interface TopicLearnWorkspaceProps {
  subject: SubjectDetail
  initialUnitId?: number | null
  initialTopicId?: number | null
  onUnitChange?: (unitId: number) => void
  onNavigateToNotes?: (topicId: number) => void
  onNavigateToRevision?: () => void
}

const PRIMARY_LEARN_MODES: {
  id: "simple" | "detailed" | "custom"
  label: string
  subtitle: string
}[] = [
    { id: "simple", label: "Simple", subtitle: "Intuitive foundation & key points" },
    { id: "detailed", label: "Detailed", subtitle: "Rigorous depth, mechanisms & nuances" },
    { id: "custom", label: "Custom", subtitle: "Targeted angle, analogies, or student guidance" },
  ]

const CUSTOM_QUICK_ACTIONS = [
  { label: "Give an Analogy", instruction: "Explain this using an extended, intuitive real-world analogy" },
  { label: "Give an Example", instruction: "Focus heavily on concrete worked examples and practical applications" },
  { label: "Explain Step-by-Step", instruction: "Break down the core mechanism and lifecycle step-by-step in logical order" },
  { label: "Compare Concepts", instruction: "Provide a comparative analysis contrasting key concepts, trade-offs, and alternatives" },
  { label: "Focus on Exam Perspective", instruction: "Highlight high-probability exam questions, key marks weightings, and common pitfalls" },
  { label: "Explain My Confusion", instruction: "Address common points of student confusion, subtle distinctions, and counter-intuitive aspects" },
]

export function TopicLearnWorkspace({
  subject,
  initialUnitId,
  initialTopicId,
  onUnitChange,
  onNavigateToNotes,
  onNavigateToRevision,
}: TopicLearnWorkspaceProps) {
  const queryClient = useQueryClient()
  const { readingSerif, setReadingSerif } = useThemeStore()

  const allTopics = subject.units.flatMap((unit: Unit) =>
    unit.topics.map((t: Topic) => ({ ...t, unitTitle: unit.title }))
  )

  const [selectedTopicId, setSelectedTopicId] = useState<number | null>(
    initialTopicId || (allTopics.length > 0 ? allTopics[0].id : null)
  )
  const [selectedMode, setSelectedMode] = useState<ExplanationMode>("simple")
  const [customRequestText, setCustomRequestText] = useState("")
  const [activeCustomAction, setActiveCustomAction] = useState<string | null>(null)
  const [followUpQuestion, setFollowUpQuestion] = useState("")
  const [outlineOpen, setOutlineOpen] = useState(true)
  const [scopeTab, setScopeTab] = useState<"single" | "multi">(initialTopicId ? "single" : "multi")
  const learnPreflight = useWorkflowPreflight("learn")
  const learnModes = learnPreflight.modes
  const effectiveMode: ExplanationMode =
    learnModes && learnModes[selectedMode] === false && learnModes.detailed !== false
      ? "detailed"
      : selectedMode

  const activeTopic = allTopics.find((t: Topic & { unitTitle: string }) => t.id === selectedTopicId)

  const {
    data: sessionData,
    isLoading: isSessionLoading,
    error: sessionError,
  } = useQuery({
    queryKey: ["learnSession", selectedTopicId, effectiveMode],
    queryFn: () => (selectedTopicId ? learnApi.getTopicSession(selectedTopicId, effectiveMode) : null),
    enabled: !!selectedTopicId,
  })

  const explainMutation = useMutation({
    mutationFn: ({
      mode,
      differently,
      customInstruction,
    }: {
      mode: ExplanationMode
      differently?: boolean
      customInstruction?: string
    }) => {
      if (!selectedTopicId) throw new Error("No topic selected")
      return learnApi.explainTopic(selectedTopicId, mode, !!differently, customInstruction)
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["learnSession", selectedTopicId, data.mode], data)
      queryClient.invalidateQueries({ queryKey: ["learnSession", selectedTopicId] })
    },
  })

  const followUpMutation = useMutation({
    mutationFn: (question: string) => {
      if (!selectedTopicId) throw new Error("No topic selected")
      return learnApi.askFollowUp(selectedTopicId, question)
    },
    onSuccess: () => {
      setFollowUpQuestion("")
      queryClient.invalidateQueries({ queryKey: ["learnSession", selectedTopicId] })
    },
  })

  const checkMutation = useMutation({
    mutationFn: () => {
      if (!selectedTopicId) throw new Error("No topic selected")
      return learnApi.generateUnderstandingChecks(selectedTopicId)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["learnSession", selectedTopicId] })
    },
  })

  const answerMutation = useMutation({
    mutationFn: ({ checkId, answer }: { checkId: number; answer: string }) => {
      if (!selectedTopicId) throw new Error("No topic selected")
      return learnApi.answerUnderstandingCheck(selectedTopicId, checkId, answer)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["learnSession", selectedTopicId] })
    },
  })

  const handleGenerateExplanation = (
    mode: ExplanationMode,
    differently: boolean = false,
    customInstruction?: string
  ) => {
    setSelectedMode(mode)
    explainMutation.mutate({ mode, differently, customInstruction })
  }

  const handleQuickActionClick = (action: (typeof CUSTOM_QUICK_ACTIONS)[0]) => {
    setActiveCustomAction(action.label)
    setCustomRequestText(action.instruction)
    handleGenerateExplanation("custom", false, action.instruction)
  }

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const text = customRequestText.trim()
    if (!text) return
    setActiveCustomAction(text)
    handleGenerateExplanation("custom", false, text)
  }

  if (allTopics.length === 0) {
    return (
      <div className="ep-panel p-12 text-center">
        <BookOpen className="mx-auto h-10 w-10 text-[var(--text-muted)] mb-3" />
        <h3 className="text-base font-semibold text-[var(--text-primary)]">
          No Topics in this Syllabus
        </h3>
        <p className="mt-1 text-xs text-[var(--text-muted)] max-w-sm mx-auto">
          Add units and topics in the Syllabus Overview first before starting Learn Mode.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {scopeTab === "multi" ? (
        <MultiScopeStudio
          subject={subject}
          materialType="learn_guide"
          initialUnitId={initialUnitId}
          onUnitChange={onUnitChange}
          onNavigateToNotes={() => onNavigateToNotes?.(selectedTopicId ?? allTopics[0]?.id ?? 0)}
          onNavigateToRevision={onNavigateToRevision}
          onOpenSingleTopic={() => setScopeTab("single")}
        />
      ) : (
        <>
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setScopeTab("multi")}
              className="ep-btn-secondary text-xs h-8"
            >
              ← Unit-First Learn
            </button>
          </div>
        <div className="flex flex-col lg:flex-row gap-6 items-start">
          {/* Mobile Compact Topic Selector */}
          <div className="w-full lg:hidden">
            <label
              htmlFor="mobile-learn-topic-select"
              className="block text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-1"
            >
              Switch Topic
            </label>
            <select
              id="mobile-learn-topic-select"
              value={selectedTopicId ?? ""}
              onChange={(e) => setSelectedTopicId(Number(e.target.value))}
              className="ep-input w-full text-xs font-medium"
            >
              {subject.units.map((unit) => (
                <optgroup key={unit.id} label={unit.title}>
                  {unit.topics.map((topic) => (
                    <option key={topic.id} value={topic.id}>
                      {topic.title}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>

          {/* Desktop Collapsible Topic Outline */}
          {outlineOpen && (
            <aside className="hidden lg:block w-[236px] shrink-0 ep-panel p-3 space-y-3 sticky top-16">
              <div className="flex items-center justify-between px-1.5 pt-0.5">
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Topic Outline
                </h3>
                <button
                  type="button"
                  onClick={() => setOutlineOpen(false)}
                  title="Collapse topic outline"
                  className="p-1 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition"
                >
                  <PanelLeftClose className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="space-y-3 max-h-[calc(100vh-200px)] overflow-y-auto pr-1">
                {subject.units.map((unit: Unit) => (
                  <div key={unit.id} className="space-y-1">
                    <span className="text-[11px] font-semibold text-[var(--text-secondary)] line-clamp-1 px-1.5">
                      {unit.title}
                    </span>
                    <div className="space-y-0.5">
                      {unit.topics.map((topic: Topic) => {
                        const isSelected = topic.id === selectedTopicId
                        return (
                          <button
                            key={topic.id}
                            onClick={() => setSelectedTopicId(topic.id)}
                            className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs transition flex items-center justify-between ${isSelected
                              ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold"
                              : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                              }`}
                          >
                            <span className="line-clamp-1 leading-snug">{topic.title}</span>
                            {isSelected && <ChevronRight className="h-3 w-3 shrink-0 ml-1.5" />}
                          </button>
                        )
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </aside>
          )}

          {/* Open Academic Reading Canvas */}
          <main className="flex-1 min-w-0 w-full max-w-full space-y-6">
            {/* Reading Toolbar & Mode Bar */}
            <section className="pb-4 border-b border-[var(--border-hairline)] space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-xs font-medium text-[var(--accent-primary)] mb-1">
                    {!outlineOpen && (
                      <button
                        type="button"
                        onClick={() => setOutlineOpen(true)}
                        className="hidden lg:inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-[var(--border-hairline)] mr-1"
                      >
                        <PanelLeftOpen className="h-3 w-3" />
                        <span>Topics</span>
                      </button>
                    )}
                    <span className="truncate">{activeTopic?.unitTitle}</span>
                  </div>
                  <h2 className="text-xl sm:text-2xl font-semibold text-[var(--text-primary)] tracking-tight">
                    {activeTopic?.title}
                  </h2>
                </div>

                <div className="flex items-center gap-2 flex-wrap shrink-0">
                  <button
                    type="button"
                    onClick={() => setReadingSerif(!readingSerif)}
                    className={`ep-btn-secondary inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 ${readingSerif ? "border-[var(--accent-primary)] text-[var(--accent-primary)]" : ""
                      }`}
                    title="Toggle editorial serif reading font"
                  >
                    <Type className="h-3.5 w-3.5" />
                    <span>{readingSerif ? "Serif" : "Sans"}</span>
                  </button>

                  {onNavigateToNotes && activeTopic && (
                    <button
                      onClick={() => onNavigateToNotes(activeTopic.id)}
                      className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs px-3 py-1.5 text-[var(--accent-primary)]"
                    >
                      <BookOpen className="h-3.5 w-3.5" />
                      <span>Topic Notes</span>
                    </button>
                  )}

                  {sessionData?.explanation && (
                    <button
                      onClick={() => handleGenerateExplanation(effectiveMode, true)}
                      disabled={explainMutation.isPending || learnModes?.explain_differently === false}
                      className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs px-3 py-1.5 text-[var(--status-warning)] disabled:opacity-45 disabled:cursor-not-allowed"
                      title={
                        learnModes?.explain_differently === false
                          ? "Explain Differently is not authorized for the active model/tier"
                          : "Generate alternative pedagogical breakdown"
                      }
                    >
                      {explainMutation.isPending ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <RotateCcw className="h-3.5 w-3.5" />
                      )}
                      <span>Explain Differently</span>
                    </button>
                  )}
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="inline-flex bg-[var(--bg-subtle)] p-1 rounded-lg border border-[var(--border-hairline)] self-start">
                  {PRIMARY_LEARN_MODES.map((mode) => {
                    const isActive = effectiveMode === mode.id
                    const modeAllowed = learnModes ? learnModes[mode.id] !== false : true
                    return (
                      <button
                        key={mode.id}
                        onClick={() => {
                          if (!modeAllowed) return
                          setSelectedMode(mode.id)
                          if (mode.id !== "custom") {
                            setActiveCustomAction(null)
                            handleGenerateExplanation(mode.id, false)
                          }
                        }}
                        disabled={explainMutation.isPending || !modeAllowed}
                        title={modeAllowed ? mode.label : `${mode.label} is not authorized for the active model/tier`}
                        className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded-md transition disabled:opacity-45 disabled:cursor-not-allowed ${isActive
                          ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs font-semibold"
                          : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                          }`}
                      >
                        {mode.id === "simple" && <Zap className="h-3.5 w-3.5 text-[var(--status-warning)]" />}
                        {mode.id === "detailed" && (
                          <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                        )}
                        {mode.id === "custom" && (
                          <Sparkles className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                        )}
                        <span>{mode.label}</span>
                      </button>
                    )
                  })}
                </div>

                {activeCustomAction && selectedMode === "custom" && (
                  <span className="text-[11px] font-medium text-[var(--accent-primary)] bg-[var(--accent-soft)] px-2.5 py-0.5 rounded border border-[var(--accent-primary)]/20">
                    Custom: {activeCustomAction}
                  </span>
                )}
              </div>

              {selectedMode === "custom" && (
                <div className="ep-panel p-4 space-y-3">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="custom-learn-input"
                      className="text-xs font-semibold text-[var(--text-primary)] block"
                    >
                      How would you like this explained?
                    </label>
                    <form onSubmit={handleCustomSubmit} className="flex items-center gap-2">
                      <input
                        id="custom-learn-input"
                        type="text"
                        placeholder="e.g. Explain specifically how memory paging prevents fragmentation..."
                        value={customRequestText}
                        onChange={(e) => setCustomRequestText(e.target.value)}
                        disabled={explainMutation.isPending}
                        className="ep-input flex-1 text-xs"
                      />
                      <button
                        type="submit"
                        disabled={explainMutation.isPending || !customRequestText.trim()}
                        className="ep-btn-primary inline-flex items-center gap-1.5 text-xs shrink-0"
                      >
                        {explainMutation.isPending ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Send className="h-3.5 w-3.5" />
                        )}
                        <span>Explain</span>
                      </button>
                    </form>
                  </div>

                  <div className="space-y-1.5 pt-1">
                    <span className="text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider block">
                      Quick explanations
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {CUSTOM_QUICK_ACTIONS.map((action, idx) => {
                        const isSelected = activeCustomAction === action.label
                        return (
                          <button
                            key={idx}
                            type="button"
                            onClick={() => handleQuickActionClick(action)}
                            disabled={explainMutation.isPending}
                            className={`px-2.5 py-1 rounded-md text-[11px] font-medium border transition ${isSelected
                              ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/40 font-semibold"
                              : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
                              }`}
                          >
                            {action.label}
                          </button>
                        )
                      })}
                    </div>
                  </div>
                </div>
              )}
            </section>

            {/* Loading States */}
            {explainMutation.isPending && (
              <div className="ep-panel p-8 text-center space-y-3">
                <div className="flex items-center justify-center gap-2.5 text-[var(--accent-primary)]">
                  <Loader2 className="h-5 w-5 animate-spin" />
                  <span className="text-sm font-semibold text-[var(--text-primary)]">
                    Generating academic explanation for &ldquo;{activeTopic?.title}&rdquo;...
                  </span>
                </div>
                <p className="text-xs text-[var(--text-secondary)] max-w-md mx-auto">
                  Synthesizing conceptual intuition, structuring technical sections, and extracting key takeaways.
                </p>
              </div>
            )}

            {isSessionLoading && !explainMutation.isPending && (
              <div className="ep-panel p-8 text-center">
                <Loader2 className="h-5 w-5 text-[var(--accent-primary)] animate-spin mx-auto mb-2" />
                <p className="text-xs text-[var(--text-muted)]">Loading topic learning context...</p>
              </div>
            )}

            {sessionError && !explainMutation.isPending && (
              <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 flex items-start gap-2.5 text-[var(--status-danger)]">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <div className="text-xs">
                  <h4 className="font-semibold">Failed to load topic context</h4>
                  <p className="mt-0.5 opacity-90">{(sessionError as Error).message}</p>
                </div>
              </div>
            )}

            {/* Empty State */}
            {!isSessionLoading && !explainMutation.isPending && !sessionData?.explanation && (
              <div className="ep-panel p-10 text-center space-y-3">
                <Sparkles className="mx-auto h-9 w-9 text-[var(--accent-primary)]" />
                <div className="max-w-md mx-auto space-y-1">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    Ready to study &ldquo;{activeTopic?.title}&rdquo;
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Generate a tailored academic explanation anchored to your syllabus.
                  </p>
                </div>
                <button
                  onClick={() => handleGenerateExplanation(effectiveMode, false)}
                  disabled={explainMutation.isPending || (learnModes ? learnModes[effectiveMode] === false : false)}
                  className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
                >
                  <Zap className="h-3.5 w-3.5" />
                  <span>Generate Explanation ({effectiveMode})</span>
                </button>
              </div>
            )}

            {/* Open Editorial Reading Canvas */}
            {!isSessionLoading && !explainMutation.isPending && sessionData?.explanation && (
              <article className="ep-prose min-w-0 w-full max-w-full space-y-8">
                <div className="flex flex-wrap items-center gap-2">
                  {sessionData.explanation.approach_used && (
                    <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[var(--bg-subtle)] text-[var(--text-secondary)] text-xs font-medium border border-[var(--border-hairline)]">
                      <Lightbulb className="h-3.5 w-3.5 text-[var(--status-warning)]" />
                      <span>Approach: {sessionData.explanation.approach_used}</span>
                    </div>
                  )}
                  <ProvenanceBadge
                    provenance={sessionData.provenance}
                    provider={sessionData.provider}
                    model={sessionData.model}
                  />
                </div>

                <section className="space-y-1.5">
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Overview
                  </h3>
                  <div className="ep-prose-body text-[var(--text-primary)]">
                    <RichAcademicContent text={sessionData.explanation.overview} />
                  </div>
                </section>

                {sessionData.explanation.sections?.length > 0 && (
                  <section className="space-y-6 border-t border-[var(--border-hairline)] pt-6">
                    {sessionData.explanation.sections.map((section, idx) => (
                      <div key={idx} className="space-y-2">
                        <h3 className="text-[1.1em] font-semibold text-[var(--text-primary)] tracking-tight">
                          {section.heading}
                        </h3>
                        <div className="ep-prose-body text-[var(--text-secondary)]">
                          <RichAcademicContent text={section.content} />
                        </div>
                      </div>
                    ))}
                  </section>
                )}

                {sessionData.explanation.examples?.length > 0 && (
                  <section className="space-y-3 border-t border-[var(--border-hairline)] pt-6">
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] flex items-center gap-1.5">
                      <FileQuestion className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                      <span>Examples &amp; Practical Applications</span>
                    </h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                      {sessionData.explanation.examples.map((ex, idx) => (
                        <div
                          key={idx}
                          className="ep-panel p-4 bg-[var(--bg-subtle)]/50 space-y-1.5"
                        >
                          <span className="inline-block text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-[var(--accent-soft)] text-[var(--accent-primary)]">
                            {ex.type === "worked" ? "Worked Example" : "Conceptual Example"}
                          </span>
                          <h4 className="text-xs font-semibold text-[var(--text-primary)]">{ex.title}</h4>
                          <div className="text-xs text-[var(--text-secondary)] leading-relaxed">
                            <RichAcademicContent text={ex.description} />
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>
                )}

                {sessionData.explanation.key_points?.length > 0 && (
                  <section className="p-4 sm:p-5 rounded-xl border-l-4 border-l-[var(--accent-primary)] bg-[var(--accent-soft)]/50 border border-[var(--border-hairline)] space-y-2.5">
                    <div className="flex items-center justify-between">
                      <h3 className="text-xs font-semibold text-[var(--text-primary)] uppercase tracking-wider flex items-center gap-1.5">
                        <CheckCircle2 className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                        <span>High-Yield Key Points</span>
                      </h3>
                      <span className="text-[10px] uppercase font-semibold tracking-wider px-2 py-0.5 rounded bg-[var(--bg-surface)] text-[var(--accent-primary)] border border-[var(--border-hairline)]">
                        Summary
                      </span>
                    </div>
                    <ul className="space-y-1.5">
                      {sessionData.explanation.key_points.map((pt, idx) => (
                        <li
                          key={idx}
                          className="text-xs sm:text-sm text-[var(--text-primary)] flex items-start gap-2"
                        >
                          <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-primary)] mt-2 shrink-0" />
                          <span className="leading-relaxed">
                            <RichAcademicContent text={pt} inline />
                          </span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}

                {/* Test My Understanding */}
                <section className="border-t border-[var(--border-hairline)] pt-6 space-y-4">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-[var(--text-primary)] flex items-center gap-2">
                        <HelpCircle className="h-4 w-4 text-[var(--accent-primary)]" />
                        <span>Test My Understanding</span>
                      </h3>
                      <p className="text-xs text-[var(--text-secondary)] mt-0.5">
                        Quick comprehension check scoped to this syllabus topic.
                      </p>
                    </div>

                    <button
                      onClick={() => checkMutation.mutate()}
                      disabled={checkMutation.isPending}
                      className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs text-[var(--accent-primary)] self-start"
                    >
                      {checkMutation.isPending ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Sparkles className="h-3.5 w-3.5" />
                      )}
                      <span>Generate Quick Check</span>
                    </button>
                  </div>

                  {sessionData?.checks && sessionData.checks.length > 0 ? (
                    <div className="space-y-3 pt-1">
                      {sessionData.checks.map((check, qIdx) => (
                        <div key={check.id} className="ep-panel p-4 space-y-2.5">
                          <div className="flex items-start justify-between gap-2">
                            <h4 className="text-xs sm:text-sm font-semibold text-[var(--text-primary)]">
                              {qIdx + 1}. {check.question}
                            </h4>
                            {check.answered && (
                              <span
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold shrink-0 ${check.is_correct
                                  ? "bg-emerald-500/12 text-[var(--status-success)]"
                                  : "bg-red-500/12 text-[var(--status-danger)]"
                                  }`}
                              >
                                {check.is_correct ? (
                                  <CheckCircle2 className="h-3 w-3" />
                                ) : (
                                  <XCircle className="h-3 w-3" />
                                )}
                                <span>{check.is_correct ? "Correct" : "Incorrect"}</span>
                              </span>
                            )}
                          </div>

                          <div className="grid grid-cols-1 gap-1.5">
                            {check.options.map((opt, oIdx) => {
                              const isSelected = check.student_answer === opt
                              const isCorrect = check.correct_answer === opt
                              let optStyle =
                                "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"

                              if (check.answered) {
                                if (isCorrect) {
                                  optStyle =
                                    "border-[var(--status-success)] bg-emerald-500/10 text-[var(--status-success)] font-semibold"
                                } else if (isSelected && !check.is_correct) {
                                  optStyle =
                                    "border-[var(--status-danger)] bg-red-500/10 text-[var(--status-danger)]"
                                } else {
                                  optStyle =
                                    "border-[var(--border-hairline)] bg-[var(--bg-surface)] opacity-60 text-[var(--text-muted)]"
                                }
                              }

                              return (
                                <button
                                  key={oIdx}
                                  disabled={check.answered || answerMutation.isPending}
                                  onClick={() =>
                                    answerMutation.mutate({ checkId: check.id, answer: opt })
                                  }
                                  className={`w-full text-left px-3 py-2 rounded-lg border text-xs transition flex items-center justify-between ${optStyle}`}
                                >
                                  <span>{opt}</span>
                                  {check.answered && isCorrect && (
                                    <CheckCircle2 className="h-3.5 w-3.5 text-[var(--status-success)] shrink-0 ml-2" />
                                  )}
                                </button>
                              )
                            })}
                          </div>

                          {check.answered && check.feedback && (
                            <div className="p-2.5 rounded-lg text-xs leading-relaxed bg-[var(--bg-subtle)] text-[var(--text-primary)] border border-[var(--border-hairline)]">
                              <strong>Explanation: </strong>
                              <span>{check.feedback}</span>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-center py-5 border border-dashed border-[var(--border-hairline)] rounded-xl">
                      <p className="text-xs text-[var(--text-muted)]">
                        No understanding checks generated yet. Click &ldquo;Generate Quick Check&rdquo; above.
                      </p>
                    </div>
                  )}
                </section>

                {/* Follow-up Q&A */}
                <section className="border-t border-[var(--border-hairline)] pt-6 space-y-3">
                  <div className="flex items-center gap-2">
                    <MessageSquare className="h-4 w-4 text-[var(--accent-primary)]" />
                    <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                      Topic Follow-up Questions
                    </h3>
                  </div>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Ask clarifying questions strictly scoped to &ldquo;{activeTopic?.title}&rdquo;.
                  </p>

                  {sessionData?.messages && sessionData.messages.length > 0 && (
                    <div className="space-y-2.5 pt-1 max-h-80 overflow-y-auto pr-1">
                      {sessionData.messages.map((msg) => (
                        <div
                          key={msg.id}
                          className={`flex gap-2 text-xs ${msg.role === "user" ? "justify-end" : "justify-start"
                            }`}
                        >
                          <div
                            className={`p-3 rounded-lg max-w-lg ${msg.role === "user"
                              ? "bg-[var(--accent-primary)] text-white"
                              : "bg-[var(--bg-subtle)] text-[var(--text-primary)] border border-[var(--border-hairline)]"
                              }`}
                          >
                            {msg.role === "user" ? (
                              <p className="whitespace-pre-line leading-relaxed">{msg.content}</p>
                            ) : (
                              <RichAcademicContent text={msg.content} className="leading-relaxed" />
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  <form
                    onSubmit={(e) => {
                      e.preventDefault()
                      if (followUpQuestion.trim()) {
                        followUpMutation.mutate(followUpQuestion.trim())
                      }
                    }}
                    className="flex gap-2 pt-1"
                  >
                    <input
                      type="text"
                      placeholder={
                        learnModes?.follow_up === false
                          ? "Follow-up questions are not authorized for the active model/tier"
                          : `Ask a follow-up about ${activeTopic?.title}...`
                      }
                      value={followUpQuestion}
                      onChange={(e) => setFollowUpQuestion(e.target.value)}
                      disabled={followUpMutation.isPending || learnModes?.follow_up === false}
                      className="ep-input flex-1 text-xs disabled:opacity-50"
                    />
                    <button
                      type="submit"
                      disabled={followUpMutation.isPending || !followUpQuestion.trim() || learnModes?.follow_up === false}
                      className="ep-btn-primary inline-flex items-center gap-1.5 text-xs shrink-0"
                    >
                      {followUpMutation.isPending ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Send className="h-3.5 w-3.5" />
                      )}
                      <span>Ask</span>
                    </button>
                  </form>
                </section>
              </article>
            )}
          </main>
        </div>
        </>
      )}
    </div>
  )
}
