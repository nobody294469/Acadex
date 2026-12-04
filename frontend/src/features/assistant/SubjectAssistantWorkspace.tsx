import React, { useEffect, useMemo, useRef, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  AlertTriangle,
  BookOpen,
  Check,
  ChevronDown,
  ChevronUp,
  Eye,
  Loader2,
  MessageSquare,
  Pencil,
  Plus,
  Send,
  Sparkles,
  Trash2,
  X,
} from "lucide-react"
import {
  assistantApi,
  type AssistantConversation,
  type AssistantMessage,
} from "@/api/assistant"
import { type GroundingMode, studyMaterialsApi } from "@/api/studyMaterials"
import { RichAcademicContent } from "@/components/RichAcademicContent"
import { SourceCitationsBar } from "@/features/study-materials/SourceCitationsBar"
import { SourceGroundingSelector } from "@/features/study-materials/SourceGroundingSelector"

interface AssistantSubjectProp {
  id: number
  name: string
  units?: {
    id: number
    title: string
    topics?: { id: number; title: string }[]
  }[]
}

interface SubjectAssistantWorkspaceProps {
  subject: AssistantSubjectProp
  initialUnitId?: number | null
  initialTopicId?: number | null
  initialPrompt?: string | null
}

const STARTER_PROMPTS = [
  "Explain the core concept clearly with an intuitive example.",
  "Write a 5-mark exam-ready answer with key steps and takeaways.",
  "Walk through a step-by-step worked numerical or algorithmic trace.",
  "Quiz me with one conceptual check question and wait for my answer.",
]

export const SubjectAssistantWorkspace: React.FC<SubjectAssistantWorkspaceProps> = ({
  subject,
  initialUnitId = null,
  initialTopicId = null,
  initialPrompt = null,
}) => {
  const queryClient = useQueryClient()
  const messagesEndRef = useRef<HTMLDivElement | null>(null)

  const [activeConversationId, setActiveConversationId] = useState<number | null>(null)
  const [unitId, setUnitId] = useState<number | null>(initialUnitId ?? null)
  const [topicId, setTopicId] = useState<number | null>(initialTopicId ?? null)
  const [groundingMode, setGroundingMode] = useState<GroundingMode>("syllabus_plus_selected_sources")
  const [selectedMaterialIds, setSelectedMaterialIds] = useState<number[]>([])

  const [showGroundingPanel, setShowGroundingPanel] = useState(false)
  const [targetMaterialId, setTargetMaterialId] = useState<number | null>(null)
  const [targetLocatorInput, setTargetLocatorInput] = useState("")
  const [includeVisualAnalysis, setIncludeVisualAnalysis] = useState(false)

  const [inputText, setInputText] = useState(initialPrompt || "")
  const [askError, setAskError] = useState<string | null>(null)
  const [renamingId, setRenamingId] = useState<number | null>(null)
  const [renameDraft, setRenameDraft] = useState("")

  const { data: conversations = [], isLoading: loadingConversations } = useQuery({
    queryKey: ["assistant-conversations", subject.id],
    queryFn: () => assistantApi.listConversations(subject.id),
  })

  const { data: materials = [] } = useQuery({
    queryKey: ["study-materials", subject.id],
    queryFn: () => studyMaterialsApi.list(subject.id),
  })

  const readyPdfMaterials = useMemo(
    () =>
      materials.filter(
        (m) =>
          (m.processing_status === "ready" || m.processing_status === "ready_with_warnings") &&
          m.file_ext.toLowerCase() === ".pdf"
      ),
    [materials]
  )

  const effectiveConversationId = useMemo(() => {
    if (activeConversationId !== null && conversations.some((c) => c.id === activeConversationId)) {
      return activeConversationId
    }
    return conversations[0]?.id ?? null
  }, [activeConversationId, conversations])

  const { data: activeDetail, isLoading: loadingDetail } = useQuery({
    queryKey: ["assistant-conversation", effectiveConversationId],
    queryFn: () => assistantApi.getConversation(effectiveConversationId!),
    enabled: effectiveConversationId !== null,
  })

  const selectConversation = (conv: AssistantConversation) => {
    setActiveConversationId(conv.id)
    setUnitId(conv.unit_id ?? null)
    setTopicId(conv.topic_id ?? null)
    setGroundingMode((conv.grounding_mode as GroundingMode) || "syllabus_plus_selected_sources")
    setSelectedMaterialIds(conv.selected_material_ids || [])
    setAskError(null)
  }

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [activeDetail?.messages?.length])

  const availableTopics = useMemo(() => {
    const units = subject.units || []
    if (unitId) {
      const unit = units.find((u) => u.id === unitId)
      return unit?.topics || []
    }
    return units.flatMap((u) => u.topics || [])
  }, [subject.units, unitId])

  const createConversationMutation = useMutation({
    mutationFn: () =>
      assistantApi.createConversation(subject.id, {
        unit_id: unitId,
        topic_id: topicId,
        grounding_mode: groundingMode,
        selected_material_ids: selectedMaterialIds,
      }),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["assistant-conversations", subject.id] })
      setActiveConversationId(created.id)
      setAskError(null)
    },
  })

  const renameConversationMutation = useMutation({
    mutationFn: ({ id, title }: { id: number; title: string }) =>
      assistantApi.updateConversation(id, { title }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["assistant-conversations", subject.id] })
      if (effectiveConversationId) {
        queryClient.invalidateQueries({ queryKey: ["assistant-conversation", effectiveConversationId] })
      }
      setRenamingId(null)
    },
  })

  const deleteConversationMutation = useMutation({
    mutationFn: (id: number) => assistantApi.deleteConversation(id),
    onSuccess: (_data, deletedId) => {
      queryClient.invalidateQueries({ queryKey: ["assistant-conversations", subject.id] })
      if (effectiveConversationId === deletedId) {
        setActiveConversationId(null)
      }
    },
  })

  const askMutation = useMutation({
    mutationFn: async (promptText: string) => {
      let targetConvId = effectiveConversationId
      if (!targetConvId) {
        const created = await assistantApi.createConversation(subject.id, {
          unit_id: unitId,
          topic_id: topicId,
          grounding_mode: groundingMode,
          selected_material_ids: selectedMaterialIds,
        })
        targetConvId = created.id
        setActiveConversationId(created.id)
      }
      const parsedLocator = targetLocatorInput.trim() ? Number(targetLocatorInput.trim()) : null
      return assistantApi.askMessage(targetConvId, {
        message: promptText,
        grounding_mode: groundingMode,
        selected_material_ids: selectedMaterialIds,
        unit_id: unitId,
        topic_id: topicId,
        target_material_id: targetMaterialId,
        target_locator_number: parsedLocator && !isNaN(parsedLocator) ? parsedLocator : null,
        include_visual_analysis: includeVisualAnalysis,
      })
    },
    onSuccess: (_reply, _vars) => {
      setAskError(null)
      setInputText("")
      queryClient.invalidateQueries({ queryKey: ["assistant-conversations", subject.id] })
      if (effectiveConversationId) {
        queryClient.invalidateQueries({ queryKey: ["assistant-conversation", effectiveConversationId] })
      }
    },
    onError: (err: Error) => {
      setAskError(err.message || "Failed to generate assistant response. Your question is preserved below.")
      queryClient.invalidateQueries({ queryKey: ["assistant-conversations", subject.id] })
      if (effectiveConversationId) {
        queryClient.invalidateQueries({ queryKey: ["assistant-conversation", effectiveConversationId] })
      }
    },
  })

  const handleSend = (textOverride?: string) => {
    const trimmed = (textOverride ?? inputText).trim()
    if (!trimmed || askMutation.isPending) return
    setAskError(null)
    askMutation.mutate(trimmed)
  }

  const startRename = (conv: AssistantConversation) => {
    setRenamingId(conv.id)
    setRenameDraft(conv.title)
  }

  const commitRename = (id: number) => {
    const trimmed = renameDraft.trim()
    if (!trimmed) {
      setRenamingId(null)
      return
    }
    renameConversationMutation.mutate({ id, title: trimmed })
  }

  const messages: AssistantMessage[] = activeDetail?.messages || []

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      {/* Left Sidebar: Conversations */}
      <aside className="lg:col-span-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 flex flex-col gap-3 max-h-[760px]">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)] flex items-center gap-1.5">
            <MessageSquare className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
            Conversations
          </h2>
          <button
            type="button"
            onClick={() => createConversationMutation.mutate()}
            disabled={createConversationMutation.isPending}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] text-xs font-medium hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" />
            New Chat
          </button>
        </div>

        <div className="flex-1 overflow-y-auto space-y-1.5 pr-0.5">
          {loadingConversations ? (
            <div className="py-6 text-center text-xs text-[var(--text-muted)]">Loading chats...</div>
          ) : conversations.length === 0 ? (
            <div className="py-6 px-2 text-center text-xs text-[var(--text-muted)]">
              No chats yet. Ask any question on the right to start your first grounded thread.
            </div>
          ) : (
            conversations.map((conv) => {
              const isActive = conv.id === effectiveConversationId
              const isRenaming = renamingId === conv.id
              return (
                <div
                  key={conv.id}
                  className={`group rounded-lg border px-2.5 py-2 transition ${
                    isActive
                      ? "border-[var(--accent-primary)]/40 bg-[var(--accent-soft)]"
                      : "border-transparent hover:bg-[var(--bg-hover)]"
                  }`}
                >
                  {isRenaming ? (
                    <div className="flex items-center gap-1">
                      <input
                        type="text"
                        value={renameDraft}
                        onChange={(e) => setRenameDraft(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") commitRename(conv.id)
                          if (e.key === "Escape") setRenamingId(null)
                        }}
                        aria-label="Rename conversation"
                        className="flex-1 min-w-0 px-2 py-1 text-xs rounded border border-[var(--border-hairline)] bg-[var(--bg-base)] text-[var(--text-primary)]"
                        autoFocus
                      />
                      <button
                        type="button"
                        onClick={() => commitRename(conv.id)}
                        aria-label="Save title"
                        className="p-1 text-emerald-600 hover:bg-emerald-500/10 rounded"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setRenamingId(null)}
                        aria-label="Cancel rename"
                        className="p-1 text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] rounded"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : (
                    <div className="flex items-start justify-between gap-1.5">
                      <button
                        type="button"
                        onClick={() => selectConversation(conv)}
                        className="flex-1 min-w-0 text-left"
                      >
                        <div className="text-xs font-medium text-[var(--text-primary)] truncate">
                          {conv.title}
                        </div>
                        <div className="text-[11px] text-[var(--text-muted)] mt-0.5">
                          {conv.message_count} {conv.message_count === 1 ? "message" : "messages"}
                        </div>
                      </button>
                      <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition">
                        <button
                          type="button"
                          onClick={() => startRename(conv)}
                          title="Rename conversation"
                          aria-label={`Rename ${conv.title}`}
                          className="p-1 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteConversationMutation.mutate(conv.id)}
                          title="Delete conversation"
                          aria-label={`Delete ${conv.title}`}
                          className="p-1 rounded text-[var(--text-muted)] hover:text-red-500 hover:bg-red-500/10"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )
            })
          )}
        </div>
      </aside>

      {/* Main Chat Area */}
      <section className="lg:col-span-9 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] flex flex-col min-h-[620px] max-h-[760px]">
        {/* Scope & Grounding Toolbar */}
        <div className="p-3.5 border-b border-[var(--border-hairline)] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={unitId ?? ""}
                onChange={(e) => {
                  const nextUnit = e.target.value ? Number(e.target.value) : null
                  setUnitId(nextUnit)
                  setTopicId(null)
                }}
                aria-label="Filter assistant by unit"
                className="px-2.5 py-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-base)] text-xs text-[var(--text-primary)]"
              >
                <option value="">All Course Units</option>
                {(subject.units || []).map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.title}
                  </option>
                ))}
              </select>

              <select
                value={topicId ?? ""}
                onChange={(e) => setTopicId(e.target.value ? Number(e.target.value) : null)}
                aria-label="Filter assistant by topic"
                className="px-2.5 py-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-base)] text-xs text-[var(--text-primary)] max-w-[240px]"
              >
                <option value="">All Topics</option>
                {availableTopics.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title}
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              onClick={() => setShowGroundingPanel((v) => !v)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
            >
              <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
              <span>
                Sources ({groundingMode === "syllabus_only" ? "Syllabus" : `${selectedMaterialIds.length || "Auto"}`})
              </span>
              {showGroundingPanel ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          </div>

          {showGroundingPanel && (
            <div className="space-y-3 pt-1">
              <SourceGroundingSelector
                subjectId={subject.id}
                unitId={unitId}
                groundingMode={groundingMode}
                onGroundingModeChange={setGroundingMode}
                selectedMaterialIds={selectedMaterialIds}
                onSelectedMaterialIdsChange={setSelectedMaterialIds}
              />

              {/* Optional Page/Slide Focus + Visual Page Analysis */}
              {readyPdfMaterials.length > 0 && (
                <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-base)] p-2.5 flex flex-wrap items-center gap-2.5 text-xs">
                  <span className="font-medium text-[var(--text-secondary)]">Optional Page Focus:</span>
                  <select
                    value={targetMaterialId ?? ""}
                    onChange={(e) => setTargetMaterialId(e.target.value ? Number(e.target.value) : null)}
                    aria-label="Target material for page focus"
                    className="px-2 py-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-xs text-[var(--text-primary)] max-w-[220px]"
                  >
                    <option value="">Auto / Any Selected Material</option>
                    {readyPdfMaterials.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.title}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min={1}
                    placeholder="Page #"
                    value={targetLocatorInput}
                    onChange={(e) => setTargetLocatorInput(e.target.value)}
                    aria-label="Target page or slide number"
                    className="w-20 px-2 py-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-xs text-[var(--text-primary)]"
                  />
                  <label className="inline-flex items-center gap-1.5 cursor-pointer text-[var(--text-secondary)]">
                    <input
                      type="checkbox"
                      checked={includeVisualAnalysis}
                      onChange={(e) => setIncludeVisualAnalysis(e.target.checked)}
                      className="rounded border-[var(--border-hairline)]"
                    />
                    <Eye className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                    <span>Analyze Diagram / Page Image</span>
                  </label>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Messages Thread */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {loadingDetail && effectiveConversationId !== null ? (
            <div className="py-12 text-center text-xs text-[var(--text-muted)]">
              Loading conversation...
            </div>
          ) : messages.length === 0 ? (
            <div className="py-8 max-w-2xl mx-auto text-center space-y-4">
              <div className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-[var(--accent-soft)] text-[var(--accent-primary)]">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                  Ask your {subject.name} Academic Assistant
                </h3>
                <p className="text-xs text-[var(--text-secondary)] mt-1">
                  Grounded in your syllabus and uploaded Study Materials with clickable page/slide citations.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => handleSend(prompt)}
                    disabled={askMutation.isPending}
                    className="p-2.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 hover:bg-[var(--bg-hover)] text-xs text-[var(--text-primary)] transition text-left"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {msg.role === "user" ? (
                  <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-[var(--accent-primary)] text-[var(--accent-ink)] px-4 py-2.5 text-sm shadow-sm whitespace-pre-wrap">
                    {msg.content}
                  </div>
                ) : (
                  <div className="w-full max-w-[94%] rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-base)] p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                      <span className="font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
                        <Sparkles className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                        Academic Assistant
                      </span>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {msg.visual_analysis_used && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 border border-indigo-500/20">
                            <Eye className="h-3 w-3" />
                            Visual: {msg.visual_locator_label || "Page"}
                          </span>
                        )}
                        {msg.provider && (
                          <span className="px-2 py-0.5 rounded-full bg-[var(--bg-subtle)] border border-[var(--border-hairline)]">
                            {msg.provider}
                            {msg.model ? ` · ${msg.model}` : ""}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="prose prose-sm max-w-none text-[var(--text-primary)]">
                      <RichAcademicContent text={msg.content} />
                    </div>

                    {(msg.citations?.length > 0 ||
                      msg.grounding_warnings?.length > 0 ||
                      msg.grounding_mode !== "syllabus_only") && (
                      <SourceCitationsBar
                        subjectId={subject.id}
                        groundingMode={msg.grounding_mode}
                        citations={msg.citations}
                        groundingWarnings={msg.grounding_warnings}
                      />
                    )}

                    {msg.follow_up_suggestions && msg.follow_up_suggestions.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {msg.follow_up_suggestions.map((suggestion) => (
                          <button
                            key={suggestion}
                            type="button"
                            onClick={() => handleSend(suggestion)}
                            disabled={askMutation.isPending}
                            className="px-2.5 py-1 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] hover:bg-[var(--bg-hover)] text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition"
                          >
                            {suggestion}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))
          )}

          {askMutation.isPending && (
            <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)] px-2">
              <Loader2 className="h-4 w-4 animate-spin text-[var(--accent-primary)]" />
              <span>Searching course sources and drafting explanation...</span>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Error Banner */}
        {askError && (
          <div className="mx-4 mb-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-300 flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              {askError}
            </span>
            <button
              type="button"
              onClick={() => setAskError(null)}
              className="text-[11px] underline shrink-0"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            handleSend()
          }}
          className="p-3.5 border-t border-[var(--border-hairline)] flex items-end gap-2"
        >
          <textarea
            rows={2}
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault()
                handleSend()
              }
            }}
            placeholder="Ask a course question, request a 5-mark answer, solve a numerical, or ask about a specific page..."
            aria-label="Ask academic assistant"
            className="flex-1 resize-none rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-base)] px-3 py-2 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/30"
          />
          <button
            type="submit"
            disabled={!inputText.trim() || askMutation.isPending}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] text-xs font-semibold hover:bg-[var(--accent-hover)] disabled:opacity-50 shrink-0"
          >
            {askMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
            <span>Send</span>
          </button>
        </form>
      </section>
    </div>
  )
}
