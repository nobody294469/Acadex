import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  FileText,
  Sparkles,
  BookOpen,
  Edit3,
  Save,
  RotateCcw,
  CheckCircle2,
  Trash2,
  Loader2,
  AlertCircle,
  HelpCircle,
  ChevronRight,
  Zap,
  Send,
  PanelLeftClose,
  PanelLeftOpen,
  Type,
} from "lucide-react"
import { notesApi } from "../../api/notes"
import type { NoteType, NoteRead, StructuredNoteContent } from "../../api/notes"
import type { SubjectDetail, Unit, Topic } from "@/types"
import { ProvenanceBadge } from "../../components/ProvenanceBadge"
import { RichAcademicContent } from "../../components/RichAcademicContent"
import { MultiScopeStudio } from "../../components/MultiScopeStudio"
import { useThemeStore } from "../../stores/themeStore"

interface TopicNotesWorkspaceProps {
  subject: SubjectDetail
  initialUnitId?: number | null
  initialTopicId?: number | null
  onUnitChange?: (unitId: number) => void
  onNavigateToLearn?: (topicId: number) => void
  onNavigateToRevision?: () => void
}

const PRIMARY_NOTE_CHOICES: {
  id: "detailed" | "custom"
  label: string
  subtitle: string
}[] = [
    {
      id: "detailed",
      label: "Detailed Notes",
      subtitle: "Complete textbook notes (theory, definitions, formulas, takeaways)",
    },
    {
      id: "custom",
      label: "Custom Notes",
      subtitle: "Targeted study templates & student instructions",
    },
  ]

const CUSTOM_NOTE_TEMPLATES = [
  {
    id: "exam_oriented",
    label: "Exam-Oriented",
    instruction: "Exam-Oriented: High-probability questions, proofs, marking schemes, and exam traps",
  },
  {
    id: "qa",
    label: "Q&A",
    instruction: "Q&A: Conceptual and numerical questions with model answers and marks weighting",
  },
  {
    id: "definitions",
    label: "Important Definitions",
    instruction: "Important Definitions: Essential terminology, formal academic meanings, and key examples",
  },
  {
    id: "formula_sheet",
    label: "Numericals & Formulas",
    instruction: "Numericals & Formulas: Key equations with LaTeX notation, variable definitions, and units",
  },
  {
    id: "compare_concepts",
    label: "Compare Concepts",
    instruction: "Compare Concepts: Structural comparison of mechanisms, trade-offs, and alternatives",
  },
  {
    id: "last_minute",
    label: "Last-Minute Revision",
    instruction: "Last-Minute Revision: High-yield rapid recall bullet points, mnemonics, and must-know facts",
  },
]

function getNoteBadge(note: { note_type: string; custom_instruction?: string | null }) {
  if (note.note_type === "detailed") {
    return {
      label: "Detailed Notes",
      color: "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/20",
    }
  }
  if (note.custom_instruction) {
    const tmpl = CUSTOM_NOTE_TEMPLATES.find((t) => t.instruction === note.custom_instruction)
    if (tmpl) {
      return {
        label: tmpl.label,
        color: "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/20",
      }
    }
    const truncated =
      note.custom_instruction.length > 25
        ? `${note.custom_instruction.slice(0, 22)}...`
        : note.custom_instruction
    return {
      label: truncated,
      color: "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/20",
    }
  }
  if (note.note_type === "custom") {
    return {
      label: "Custom Notes",
      color: "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/20",
    }
  }
  const legacyLabels: Record<string, string> = {
    short: "Short Notes",
    exam_oriented: "Exam-Oriented",
    qa: "Q&A Notes",
    definitions: "Definitions",
    formula_sheet: "Formula Sheet",
    last_minute: "Last-Minute",
  }
  return {
    label: legacyLabels[note.note_type] || note.note_type,
    color: "bg-[var(--bg-subtle)] text-[var(--text-secondary)] border-[var(--border-hairline)]",
  }
}

export function TopicNotesWorkspace({
  subject,
  initialUnitId,
  initialTopicId,
  onUnitChange,
  onNavigateToLearn,
  onNavigateToRevision,
}: TopicNotesWorkspaceProps) {
  const queryClient = useQueryClient()
  const { readingSerif, setReadingSerif } = useThemeStore()

  const allTopics = subject.units.flatMap((unit: Unit) =>
    unit.topics.map((t: Topic) => ({ ...t, unitTitle: unit.title, unitId: unit.id }))
  )

  const [selectedTopicId, setSelectedTopicId] = useState<number | null>(
    initialTopicId || (allTopics.length > 0 ? allTopics[0].id : null)
  )
  const [selectedPrimaryChoice, setSelectedPrimaryChoice] = useState<"detailed" | "custom">("detailed")
  const [userExplicitChoice, setUserExplicitChoice] = useState(false)
  const [activeTemplateInstruction, setActiveTemplateInstruction] = useState<string | null>(null)
  const [customFreeText, setCustomFreeText] = useState("")
  const [selectedNoteId, setSelectedNoteId] = useState<number | null>(null)
  const [isEditing, setIsEditing] = useState(false)
  const [editedContent, setEditedContent] = useState<StructuredNoteContent | null>(null)
  const [confirmRegenerate, setConfirmRegenerate] = useState(false)
  const [outlineOpen, setOutlineOpen] = useState(true)
  const [scopeTab, setScopeTab] = useState<"single" | "multi">(initialTopicId ? "single" : "multi")

  const activeTopic = allTopics.find((t) => t.id === selectedTopicId)
  const activeUnitId = activeTopic ? activeTopic.unitId : subject.units[0]?.id || 0

  const { data: subjectNotes } = useQuery({
    queryKey: ["subjectNotes", subject.id],
    queryFn: () => notesApi.listNotesForSubject(subject.id),
  })

  const topicNotes = subjectNotes?.filter((n) => n.topic_id === selectedTopicId) || []

  const effectivePrimaryChoice: "detailed" | "custom" =
    !userExplicitChoice &&
    !selectedNoteId &&
    topicNotes.length > 0 &&
    !topicNotes.some((n) => n.note_type === "detailed")
      ? "custom"
      : selectedPrimaryChoice

  const activeNoteSummary = (() => {
    if (selectedNoteId) {
      const found = topicNotes.find((n) => n.id === selectedNoteId)
      if (found) return found
    }
    if (!userExplicitChoice && topicNotes.length > 0) {
      return topicNotes.find((n) => n.note_type === "detailed") || topicNotes[0]
    }
    if (effectivePrimaryChoice === "detailed") {
      return topicNotes.find((n) => n.note_type === "detailed")
    }
    if (activeTemplateInstruction) {
      const match = topicNotes.find((n) => n.custom_instruction === activeTemplateInstruction)
      if (match) return match
    }
    return topicNotes.find((n) => n.note_type !== "detailed")
  })()

  const {
    data: activeNoteDetail,
    isLoading: isNoteLoading,
    error: noteError,
  } = useQuery({
    queryKey: ["noteDetail", activeNoteSummary?.id],
    queryFn: () => (activeNoteSummary ? notesApi.getNote(activeNoteSummary.id) : null),
    enabled: !!activeNoteSummary,
  })

  const [prevTopicId, setPrevTopicId] = useState(selectedTopicId)
  if (prevTopicId !== selectedTopicId) {
    setPrevTopicId(selectedTopicId)
    setSelectedNoteId(null)
    setSelectedPrimaryChoice("detailed")
    setUserExplicitChoice(false)
    setActiveTemplateInstruction(null)
    setCustomFreeText("")
  }

  const [prevNoteId, setPrevNoteId] = useState<number | null>(activeNoteDetail?.id ?? null)
  if (activeNoteDetail && activeNoteDetail.id !== prevNoteId) {
    setPrevNoteId(activeNoteDetail.id)
    setEditedContent(JSON.parse(JSON.stringify(activeNoteDetail.content)))
    setIsEditing(false)
    setConfirmRegenerate(false)
  } else if (!activeNoteDetail && prevNoteId !== null) {
    setPrevNoteId(null)
    setEditedContent(null)
    setIsEditing(false)
  }

  const generateMutation = useMutation({
    mutationFn: ({
      noteType,
      customInstruction,
      forceRegenerate,
    }: {
      noteType: NoteType
      customInstruction?: string
      forceRegenerate: boolean
    }) => {
      return notesApi.generateNote({
        note_type: noteType,
        unit_id: activeUnitId,
        topic_id: selectedTopicId,
        custom_instruction: customInstruction,
        force_regenerate: forceRegenerate,
      })
    },
    onSuccess: (data: NoteRead) => {
      setConfirmRegenerate(false)
      setIsEditing(false)
      setSelectedNoteId(data.id)
      queryClient.invalidateQueries({ queryKey: ["subjectNotes", subject.id] })
      queryClient.setQueryData(["noteDetail", data.id], data)
    },
  })

  const saveMutation = useMutation({
    mutationFn: () => {
      if (!activeNoteDetail || !editedContent) throw new Error("No active note to save")
      return notesApi.updateNote(activeNoteDetail.id, {
        title: editedContent.title,
        content: editedContent,
      })
    },
    onSuccess: (data: NoteRead) => {
      setIsEditing(false)
      queryClient.invalidateQueries({ queryKey: ["subjectNotes", subject.id] })
      queryClient.setQueryData(["noteDetail", data.id], data)
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (noteId: number) => notesApi.deleteNote(noteId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["subjectNotes", subject.id] })
    },
  })

  const handleTemplateClick = (tmpl: { id: string; label: string; instruction: string }) => {
    setActiveTemplateInstruction(tmpl.instruction)
    setCustomFreeText(tmpl.instruction)
    const existing = topicNotes.find((n) => n.custom_instruction === tmpl.instruction)
    if (existing) {
      setSelectedNoteId(existing.id)
    }
  }

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const instruction = customFreeText.trim()
    if (!instruction) return
    setActiveTemplateInstruction(instruction)
    generateMutation.mutate({
      noteType: "custom",
      customInstruction: instruction,
      forceRegenerate: false,
    })
  }

  if (allTopics.length === 0) {
    return (
      <div className="ep-panel p-12 text-center">
        <BookOpen className="mx-auto h-10 w-10 text-[var(--text-muted)] mb-3" />
        <h3 className="text-base font-semibold text-[var(--text-primary)]">
          No Topics in this Syllabus
        </h3>
        <p className="mt-1 text-xs text-[var(--text-muted)] max-w-sm mx-auto">
          Add syllabus topics before creating structured study notes.
        </p>
      </div>
    )
  }

  const currentContent = isEditing ? editedContent : activeNoteDetail?.content

  return (
    <div className="space-y-4">
      {scopeTab === "multi" ? (
        <MultiScopeStudio
          subject={subject}
          materialType="notes_guide"
          initialUnitId={initialUnitId}
          onUnitChange={onUnitChange}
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
              ← Unit-First Notes
            </button>
          </div>
        <div className="flex flex-col lg:flex-row gap-6 items-start">
          {/* Mobile Compact Topic Selector */}
          <div className="w-full lg:hidden">
            <label
              htmlFor="mobile-notes-topic-select"
              className="block text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-1"
            >
              Switch Topic
            </label>
            <select
              id="mobile-notes-topic-select"
              value={selectedTopicId ?? ""}
              onChange={(e) => {
                setSelectedTopicId(Number(e.target.value))
                setIsEditing(false)
                setConfirmRegenerate(false)
              }}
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
                        const topicNotesCount =
                          subjectNotes?.filter((n) => n.topic_id === topic.id).length || 0

                        return (
                          <button
                            key={topic.id}
                            onClick={() => {
                              setSelectedTopicId(topic.id)
                              setIsEditing(false)
                              setConfirmRegenerate(false)
                            }}
                            className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs transition flex items-center justify-between ${isSelected
                              ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold"
                              : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                              }`}
                          >
                            <span className="line-clamp-1 leading-snug">{topic.title}</span>
                            <div className="flex items-center gap-1 shrink-0 ml-1.5">
                              {topicNotesCount > 0 && (
                                <span
                                  className={`text-[10px] px-1.5 py-0.2 rounded font-medium tabular-nums ${isSelected
                                    ? "bg-[var(--accent-primary)] text-white"
                                    : "bg-[var(--bg-subtle)] text-[var(--text-muted)]"
                                    }`}
                                >
                                  {topicNotesCount}
                                </span>
                              )}
                              {isSelected && <ChevronRight className="h-3 w-3" />}
                            </div>
                          </button>
                        )
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </aside>
          )}

          {/* Open Editorial Notes Workspace */}
          <main className="flex-1 min-w-0 w-full max-w-full space-y-6">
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

                <div className="flex items-center gap-2 shrink-0">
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

                  {onNavigateToLearn && activeTopic && (
                    <button
                      onClick={() => onNavigateToLearn(activeTopic.id)}
                      className="ep-btn-secondary inline-flex items-center gap-1.5 text-xs px-3 py-1.5 text-[var(--accent-primary)]"
                    >
                      <Zap className="h-3.5 w-3.5" />
                      <span>Open Learn Mode</span>
                    </button>
                  )}
                </div>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="inline-flex bg-[var(--bg-subtle)] p-1 rounded-lg border border-[var(--border-hairline)] self-start">
                  {PRIMARY_NOTE_CHOICES.map((choice) => {
                    const isActive = effectivePrimaryChoice === choice.id
                    return (
                      <button
                        key={choice.id}
                        onClick={() => {
                          setUserExplicitChoice(true)
                          setSelectedPrimaryChoice(choice.id)
                          setSelectedNoteId(null)
                          setIsEditing(false)
                          setConfirmRegenerate(false)
                        }}
                        className={`inline-flex items-center gap-2 px-3.5 py-1.5 text-xs font-medium rounded-md transition ${isActive
                          ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs font-semibold"
                          : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                          }`}
                      >
                        {choice.id === "detailed" ? (
                          <FileText className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                        ) : (
                          <Sparkles className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                        )}
                        <span>{choice.label}</span>
                      </button>
                    )
                  })}
                </div>

                {topicNotes.length > 0 && (
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider">
                      Saved:
                    </span>
                    {topicNotes.map((note) => {
                      const isCurrent = activeNoteSummary?.id === note.id || selectedNoteId === note.id
                      const badge = getNoteBadge(note)
                      return (
                        <button
                          key={note.id}
                          onClick={() => {
                            setUserExplicitChoice(true)
                            setSelectedNoteId(note.id)
                            setSelectedPrimaryChoice(note.note_type === "detailed" ? "detailed" : "custom")
                            setIsEditing(false)
                          }}
                          className={`text-[11px] px-2 py-0.5 rounded-md border font-medium transition ${isCurrent
                            ? "bg-[var(--accent-primary)] text-white border-[var(--accent-primary)]"
                            : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
                            }`}
                        >
                          {badge.label}
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>

              {selectedPrimaryChoice === "custom" && (
                <div className="ep-panel p-4 space-y-3">
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label
                        htmlFor="custom-notes-input"
                        className="text-xs font-semibold text-[var(--text-primary)]"
                      >
                        What kind of study notes do you want?
                      </label>
                      {activeTemplateInstruction && (
                        <span className="text-[11px] text-[var(--accent-primary)]">
                          Active:{" "}
                          {CUSTOM_NOTE_TEMPLATES.find((t) => t.instruction === activeTemplateInstruction)
                            ?.label || "Custom Request"}
                        </span>
                      )}
                    </div>

                    <form onSubmit={handleCustomSubmit} className="flex items-center gap-2">
                      <input
                        id="custom-notes-input"
                        type="text"
                        placeholder="Type your request here (or choose a quick template below)..."
                        value={customFreeText}
                        onChange={(e) => setCustomFreeText(e.target.value)}
                        disabled={generateMutation.isPending}
                        className="ep-input flex-1 text-xs"
                      />
                      <button
                        type="submit"
                        disabled={generateMutation.isPending || !customFreeText.trim()}
                        className="ep-btn-primary inline-flex items-center gap-1.5 text-xs shrink-0"
                      >
                        {generateMutation.isPending ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Send className="h-3.5 w-3.5" />
                        )}
                        <span>Generate</span>
                      </button>
                    </form>
                  </div>

                  <div className="space-y-1.5 pt-1">
                    <span className="text-[11px] font-semibold text-[var(--text-muted)] uppercase tracking-wider block">
                      Quick templates
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {CUSTOM_NOTE_TEMPLATES.map((tmpl) => {
                        const isSelected =
                          activeTemplateInstruction === tmpl.instruction ||
                          customFreeText === tmpl.instruction
                        return (
                          <button
                            key={tmpl.id}
                            type="button"
                            onClick={() => handleTemplateClick(tmpl)}
                            disabled={generateMutation.isPending}
                            className={`px-2.5 py-1 rounded-md text-[11px] font-medium border transition ${isSelected
                              ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/40 font-semibold"
                              : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
                              }`}
                          >
                            {tmpl.label}
                          </button>
                        )
                      })}
                    </div>
                  </div>
                </div>
              )}
            </section>

            {generateMutation.isPending && (
              <div className="ep-panel p-8 text-center space-y-3">
                <div className="flex items-center justify-center gap-2.5 text-[var(--accent-primary)]">
                  <Loader2 className="h-5 w-5 animate-spin" />
                  <span className="text-sm font-semibold text-[var(--text-primary)]">
                    Generating study notes for &ldquo;{activeTopic?.title}&rdquo;...
                  </span>
                </div>
                <p className="text-xs text-[var(--text-secondary)] max-w-md mx-auto">
                  Synthesizing definitions, verifying formulas, and assembling high-yield revision points.
                </p>
              </div>
            )}

            {isNoteLoading && !generateMutation.isPending && (
              <div className="ep-panel p-8 text-center">
                <Loader2 className="h-5 w-5 text-[var(--accent-primary)] animate-spin mx-auto mb-2" />
                <p className="text-xs text-[var(--text-muted)]">Loading topic notes...</p>
              </div>
            )}

            {noteError && !generateMutation.isPending && (
              <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 flex items-start gap-2.5 text-[var(--status-danger)]">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <div className="text-xs">
                  <h4 className="font-semibold">Unable to load note</h4>
                  <p className="mt-0.5 opacity-90">{(noteError as Error).message}</p>
                </div>
              </div>
            )}

            {!isNoteLoading && !generateMutation.isPending && !activeNoteDetail && (
              <div className="ep-panel p-10 text-center space-y-3">
                <FileText className="mx-auto h-9 w-9 text-[var(--text-muted)]" />
                <div className="max-w-md mx-auto space-y-1">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    {selectedPrimaryChoice === "detailed"
                      ? "No Detailed Notes Generated Yet"
                      : "No Custom Notes Generated Yet"}
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)]">
                    {selectedPrimaryChoice === "detailed"
                      ? `Generate comprehensive textbook study notes for "${activeTopic?.title}".`
                      : `Type your custom request above or choose a quick template to create notes for "${activeTopic?.title}".`}
                  </p>
                </div>

                {selectedPrimaryChoice === "detailed" && (
                  <button
                    onClick={() =>
                      generateMutation.mutate({
                        noteType: "detailed",
                        customInstruction: undefined,
                        forceRegenerate: false,
                      })
                    }
                    className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>Generate Detailed Notes</span>
                  </button>
                )}
              </div>
            )}

            {/* Open Editorial Note Document */}
            {!isNoteLoading && !generateMutation.isPending && activeNoteDetail && currentContent && (
              <article className="ep-prose min-w-0 w-full max-w-full space-y-8">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[var(--border-hairline)]">
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      {(() => {
                        const badge = getNoteBadge(activeNoteDetail)
                        return (
                          <span
                            className={`text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded border ${badge.color}`}
                          >
                            {badge.label}
                          </span>
                        )
                      })()}
                      {activeNoteDetail.is_edited && (
                        <span className="text-[10px] font-semibold text-[var(--status-warning)] bg-amber-500/10 border border-amber-500/25 px-2 py-0.5 rounded">
                          Edited by You
                        </span>
                      )}
                      <ProvenanceBadge
                        provenance={activeNoteDetail.provenance}
                        provider={activeNoteDetail.provider}
                        model={activeNoteDetail.model}
                      />
                    </div>

                    {isEditing ? (
                      <input
                        type="text"
                        value={currentContent.title}
                        onChange={(e) =>
                          setEditedContent({ ...currentContent, title: e.target.value })
                        }
                        className="ep-input text-base font-semibold w-full"
                      />
                    ) : (
                      <h2 className="text-xl sm:text-2xl font-semibold text-[var(--text-primary)] tracking-tight">
                        {currentContent.title}
                      </h2>
                    )}
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    {isEditing ? (
                      <>
                        <button
                          onClick={() => saveMutation.mutate()}
                          disabled={saveMutation.isPending}
                          className="ep-btn-primary inline-flex items-center gap-1 text-xs"
                        >
                          {saveMutation.isPending ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Save className="h-3.5 w-3.5" />
                          )}
                          <span>Save</span>
                        </button>
                        <button
                          onClick={() => {
                            setIsEditing(false)
                            setEditedContent(JSON.parse(JSON.stringify(activeNoteDetail.content)))
                          }}
                          className="ep-btn-secondary text-xs"
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <>
                        <button
                          onClick={() => setIsEditing(true)}
                          className="ep-btn-secondary inline-flex items-center gap-1 text-xs"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                          <span>Edit</span>
                        </button>

                        {confirmRegenerate ? (
                          <div className="flex items-center gap-1 bg-amber-500/10 p-1 rounded-lg border border-amber-500/30">
                            <span className="text-[11px] font-medium text-[var(--status-warning)] px-1">
                              Replace?
                            </span>
                            <button
                              onClick={() =>
                                generateMutation.mutate({
                                  noteType: activeNoteDetail.note_type,
                                  customInstruction: activeNoteDetail.custom_instruction || undefined,
                                  forceRegenerate: true,
                                })
                              }
                              disabled={generateMutation.isPending}
                              className="px-2 py-0.5 rounded bg-[var(--status-warning)] text-white text-[11px] font-semibold"
                            >
                              Yes
                            </button>
                            <button
                              onClick={() => setConfirmRegenerate(false)}
                              className="px-1.5 py-0.5 rounded text-[var(--text-secondary)] text-[11px]"
                            >
                              No
                            </button>
                          </div>
                        ) : (
                          <button
                            onClick={() => {
                              if (activeNoteDetail.is_edited) {
                                setConfirmRegenerate(true)
                              } else {
                                generateMutation.mutate({
                                  noteType: activeNoteDetail.note_type,
                                  customInstruction: activeNoteDetail.custom_instruction || undefined,
                                  forceRegenerate: true,
                                })
                              }
                            }}
                            disabled={generateMutation.isPending}
                            className="ep-btn-secondary inline-flex items-center gap-1 text-xs"
                            title="Regenerate with AI"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            <span>Regenerate</span>
                          </button>
                        )}

                        <button
                          onClick={() => {
                            if (window.confirm("Are you sure you want to delete this study note?")) {
                              deleteMutation.mutate(activeNoteDetail.id)
                            }
                          }}
                          className="p-1.5 rounded-lg text-[var(--text-muted)] hover:text-[var(--status-danger)] hover:bg-red-500/10 transition"
                          title="Delete Note"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {/* Executive Summary */}
                <section className="space-y-1.5">
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Executive Summary
                  </h3>
                  {isEditing ? (
                    <textarea
                      value={currentContent.summary}
                      onChange={(e) =>
                        setEditedContent({ ...currentContent, summary: e.target.value })
                      }
                      rows={2}
                      className="ep-input w-full text-xs"
                    />
                  ) : (
                    <div className="ep-prose-body text-[var(--text-primary)]">
                      <RichAcademicContent text={currentContent.summary} />
                    </div>
                  )}
                </section>

                {/* Main Content Sections */}
                {currentContent.sections?.length > 0 && (
                  <section className="space-y-6 pt-2">
                    {currentContent.sections.map((section, idx) => (
                      <div
                        key={idx}
                        className="space-y-2 border-t border-[var(--border-hairline)] pt-5"
                      >
                        {isEditing ? (
                          <div className="space-y-2">
                            <input
                              type="text"
                              value={section.heading}
                              onChange={(e) => {
                                const newSecs = [...currentContent.sections]
                                newSecs[idx].heading = e.target.value
                                setEditedContent({ ...currentContent, sections: newSecs })
                              }}
                              className="ep-input font-semibold text-sm w-full"
                            />
                            <textarea
                              value={section.content}
                              onChange={(e) => {
                                const newSecs = [...currentContent.sections]
                                newSecs[idx].content = e.target.value
                                setEditedContent({ ...currentContent, sections: newSecs })
                              }}
                              rows={4}
                              className="ep-input text-xs w-full"
                            />
                          </div>
                        ) : (
                          <>
                            <h3 className="text-[1.1em] font-semibold text-[var(--text-primary)] tracking-tight">
                              {section.heading}
                            </h3>
                            <div className="ep-prose-body text-[var(--text-secondary)] pt-0.5">
                              <RichAcademicContent text={section.content} />
                            </div>
                            {section.subsections && section.subsections.length > 0 && (
                              <div className="space-y-1.5 pl-3 border-l-2 border-[var(--border-strong)] mt-2">
                                {section.subsections.map((sub, sIdx) => (
                                  <div
                                    key={sIdx}
                                    className="ep-prose-body text-[var(--text-secondary)]"
                                  >
                                    <RichAcademicContent text={sub} />
                                  </div>
                                ))}
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    ))}
                  </section>
                )}

                {/* Definitions */}
                {currentContent.definitions?.length > 0 && (
                  <section className="space-y-3 border-t border-[var(--border-hairline)] pt-5">
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] flex items-center gap-1.5">
                      <BookOpen className="h-3.5 w-3.5 text-[var(--status-warning)]" />
                      <span>Important Terminology &amp; Definitions</span>
                    </h3>
                    <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {currentContent.definitions.map((def, idx) => (
                        <div key={idx} className="ep-panel p-3.5 bg-[var(--bg-subtle)]/50 space-y-1">
                          <dt className="text-xs font-semibold text-[var(--text-primary)]">
                            {def.term}
                          </dt>
                          <dd className="text-xs text-[var(--text-secondary)] leading-snug">
                            <RichAcademicContent text={def.definition} inline />
                          </dd>
                          {def.context_or_example && (
                            <dd className="text-[11px] text-[var(--text-muted)] italic pt-0.5">
                              Context: <RichAcademicContent text={def.context_or_example} inline />
                            </dd>
                          )}
                        </div>
                      ))}
                    </dl>
                  </section>
                )}

                {/* Formulas */}
                {currentContent.formulas?.length > 0 && (
                  <section className="space-y-3 border-t border-[var(--border-hairline)] pt-5">
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] flex items-center gap-1.5">
                      <Zap className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                      <span>Key Formulas &amp; Equations</span>
                    </h3>
                    <div className="space-y-3">
                      {currentContent.formulas.map((form, idx) => (
                        <div key={idx} className="ep-panel p-4 space-y-2">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-semibold text-[var(--text-primary)]">
                              {form.name}
                            </span>
                            {form.units_or_notes && (
                              <span className="text-[10px] text-[var(--accent-primary)] bg-[var(--accent-soft)] px-2 py-0.5 rounded font-medium">
                                <RichAcademicContent text={form.units_or_notes} inline />
                              </span>
                            )}
                          </div>
                          <div className="bg-[var(--bg-subtle)] p-2.5 rounded-md border border-[var(--border-hairline)] text-sm text-center text-[var(--text-primary)] overflow-x-auto max-w-full">
                            <RichAcademicContent text={form.formula} />
                          </div>
                          {form.variable_definitions && form.variable_definitions.length > 0 && (
                            <div className="text-[11px] text-[var(--text-secondary)] space-y-0.5 pt-0.5 pl-1">
                              {form.variable_definitions.map((v, vIdx) => (
                                <div key={vIdx}>• <RichAcademicContent text={v} inline /></div>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </section>
                )}

                {/* Exam Q&A Pairs */}
                {currentContent.qa_pairs?.length > 0 && (
                  <section className="space-y-3 border-t border-[var(--border-hairline)] pt-5">
                    <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] flex items-center gap-1.5">
                      <HelpCircle className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                      <span>Exam Questions &amp; Model Answers</span>
                    </h3>
                    <div className="space-y-3">
                      {currentContent.qa_pairs.map((qa, idx) => (
                        <div key={idx} className="ep-panel p-4 space-y-2">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-[var(--text-primary)]">
                              Q{idx + 1}: <RichAcademicContent text={qa.question} inline />
                            </span>
                            {qa.marks_weight && (
                              <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-[var(--accent-soft)] text-[var(--accent-primary)] shrink-0">
                                {qa.marks_weight}
                              </span>
                            )}
                          </div>
                          <div className="text-xs sm:text-sm text-[var(--text-secondary)] leading-relaxed bg-[var(--bg-subtle)]/70 p-3 rounded-lg border border-[var(--border-hairline)]">
                            <strong className="text-[var(--text-primary)]">Answer: </strong>
                            <RichAcademicContent text={qa.answer} inline />
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>
                )}

                {/* High-Yield Revision Takeaways */}
                {currentContent.key_takeaways?.length > 0 && (
                  <section className="p-4 sm:p-5 rounded-xl border-l-4 border-l-[var(--status-success)] bg-emerald-500/5 border border-[var(--border-hairline)] space-y-2">
                    <h3 className="text-xs font-semibold text-[var(--status-success)] uppercase tracking-wider flex items-center gap-1.5">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>High-Yield Revision Takeaways</span>
                    </h3>
                    <ul className="space-y-1.5">
                      {currentContent.key_takeaways.map((pt, idx) => (
                        <li
                          key={idx}
                          className="text-xs sm:text-sm text-[var(--text-primary)] flex items-start gap-2"
                        >
                          <span className="text-[var(--status-success)] font-bold">•</span>
                          <span><RichAcademicContent text={pt} inline /></span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </article>
            )}
          </main>
        </div>
        </>
      )}
    </div>
  )
}
