import React, { useState } from "react"
import { useNavigate, Link } from "react-router-dom"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  createSubject,
  extractSyllabusFromText,
  extractSyllabusFromFile,
  confirmSubjectSyllabus,
} from "@/api/subjects"
import type {
  DetectedSubjectSection,
  DraftUnit,
  DraftTopic,
  SupplementarySection,
  SyllabusConfirmInput,
  SyllabusExtractionResult,
} from "@/types"
import { DocumentUpload } from "@/components/DocumentUpload"
import {
  ArrowLeft,
  FileText,
  Upload,
  Sparkles,
  CheckCircle2,
  Trash2,
  Plus,
  ArrowUp,
  ArrowDown,
  AlertCircle,
  AlertTriangle,
  Loader2,
  Layers,
  Clock,
  Scissors,
  Merge,
  BookOpen,
  Info,
} from "lucide-react"

type CreationMode = "upload" | "paste" | "manual" | "later"

export const CreateSubjectSyllabusPage: React.FC = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [step, setStep] = useState<"input" | "extracting" | "review">("input")
  const [creationMode, setCreationMode] = useState<CreationMode>("upload")

  const [subjectName, setSubjectName] = useState("")
  const [courseCode, setCourseCode] = useState("")
  const [subjectDescription, setSubjectDescription] = useState("")
  const [pastedText, setPastedText] = useState("")
  const [pageRange, setPageRange] = useState("")
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  // Review state
  const [draftUnits, setDraftUnits] = useState<DraftUnit[]>([])
  const [supplementarySections, setSupplementarySections] = useState<SupplementarySection[]>([])
  const [detectedSubjects, setDetectedSubjects] = useState<DetectedSubjectSection[]>([])
  const [warnings, setWarnings] = useState<string[]>([])
  const [isMockResult, setIsMockResult] = useState(false)
  const [expandedExcerpts, setExpandedExcerpts] = useState<Record<string, boolean>>({})

  const applyExtractionResult = (result: SyllabusExtractionResult) => {
    if (result.subject_name && !subjectName.trim()) {
      setSubjectName(result.subject_name)
    }
    if (result.course_code && !courseCode.trim()) {
      setCourseCode(result.course_code)
    }
    if (result.description && !subjectDescription.trim()) {
      setSubjectDescription(result.description)
    }

    const editableUnits: DraftUnit[] = (result.units || []).map((u, uIdx) => ({
      id: `unit-${Date.now()}-${uIdx}`,
      title: u.title,
      teaching_hours: u.teaching_hours,
      source_page: u.source_page,
      uncertain: u.uncertain,
      topics: (u.topics || []).map((t, tIdx) => ({
        id: `topic-${Date.now()}-${uIdx}-${tIdx}`,
        title: t.title,
        description: t.description || (t.subtopics && t.subtopics.length > 0 ? `Subtopics: ${t.subtopics.join("; ")}` : ""),
        source_page: t.source_page,
        source_excerpt: t.source_excerpt,
        uncertain: t.uncertain,
      })),
    }))
    setDraftUnits(editableUnits)
    setSupplementarySections(result.supplementary_sections || [])
    setDetectedSubjects(result.detected_subjects || [])
    setWarnings(result.warnings || [])
    setIsMockResult(Boolean(result.is_mock))
    setStep("review")
  }

  const extractMutation = useMutation({
    mutationFn: async (overrideText?: { text: string; hint?: string }) => {
      setErrorMessage(null)
      setStep("extracting")
      if (overrideText) {
        return await extractSyllabusFromText(overrideText.text, overrideText.hint)
      }
      if (creationMode === "paste") {
        if (!pastedText.trim() || pastedText.trim().length < 10) {
          throw new Error("Please enter at least a few lines of syllabus content.")
        }
        return await extractSyllabusFromText(
          pastedText,
          subjectName || undefined,
          pageRange || undefined
        )
      }
      if (!selectedFile) {
        throw new Error("Please select a PDF or DOCX file to upload.")
      }
      return await extractSyllabusFromFile(
        selectedFile,
        subjectName || undefined,
        pageRange || undefined
      )
    },
    onSuccess: applyExtractionResult,
    onError: (err: Error) => {
      setErrorMessage(err.message)
      setStep("input")
    },
  })

  const createBlankMutation = useMutation({
    mutationFn: async () => {
      if (!subjectName.trim()) {
        throw new Error("Course name is required.")
      }
      return await createSubject({
        name: subjectName.trim(),
        course_code: courseCode.trim() || undefined,
        description: subjectDescription.trim() || undefined,
      })
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["subjects"] })
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
      navigate(`/subjects/${created.id}`)
    },
    onError: (err: Error) => {
      setErrorMessage(err.message)
    },
  })

  const confirmMutation = useMutation({
    mutationFn: async () => {
      if (!subjectName.trim()) {
        throw new Error("Please provide a name for this course.")
      }
      const payload: SyllabusConfirmInput = {
        name: subjectName.trim(),
        course_code: courseCode.trim() || undefined,
        description: subjectDescription.trim() || undefined,
        units: draftUnits.map((u, uIdx) => ({
          title: u.title.trim() || `Unit ${uIdx + 1}`,
          order: uIdx + 1,
          topics: u.topics
            .filter((t) => t.title.trim().length > 0)
            .map((t, tIdx) => ({
              title: t.title.trim(),
              description: t.description?.trim() || undefined,
              order: tIdx + 1,
            })),
        })),
        supplementary_sections: supplementarySections,
      }
      return await confirmSubjectSyllabus(payload)
    },
    onSuccess: (createdSubject) => {
      queryClient.invalidateQueries({ queryKey: ["subjects"] })
      queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
      navigate(`/subjects/${createdSubject.id}`)
    },
    onError: (err: Error) => {
      setErrorMessage(err.message)
    },
  })

  const handlePrimarySubmit = () => {
    setErrorMessage(null)
    if (creationMode === "later") {
      createBlankMutation.mutate()
      return
    }
    if (creationMode === "manual") {
      if (!subjectName.trim()) {
        setErrorMessage("Please enter a course name before building your syllabus.")
        return
      }
      if (draftUnits.length === 0) {
        setDraftUnits([
          {
            id: `unit-${Date.now()}-0`,
            title: "Unit 1: Core Foundations",
            topics: [{ id: `topic-${Date.now()}-0-0`, title: "Introduction & Key Concepts" }],
          },
        ])
      }
      setStep("review")
      return
    }
    extractMutation.mutate(undefined)
  }

  // Unit & Topic tree editing helpers
  const moveUnit = (index: number, direction: "up" | "down") => {
    const targetIndex = direction === "up" ? index - 1 : index + 1
    if (targetIndex < 0 || targetIndex >= draftUnits.length) return
    const updated = [...draftUnits]
    ;[updated[index], updated[targetIndex]] = [updated[targetIndex], updated[index]]
    setDraftUnits(updated)
  }

  const updateUnitTitle = (unitId: string, title: string) => {
    setDraftUnits(draftUnits.map((u) => (u.id === unitId ? { ...u, title } : u)))
  }

  const deleteUnit = (unitId: string) => {
    setDraftUnits(draftUnits.filter((u) => u.id !== unitId))
  }

  const addUnit = () => {
    setDraftUnits([
      ...draftUnits,
      {
        id: `unit-${Date.now()}-${draftUnits.length}`,
        title: `Unit ${draftUnits.length + 1}: New Unit`,
        topics: [],
      },
    ])
  }

  const moveTopic = (unitId: string, topicIndex: number, direction: "up" | "down") => {
    setDraftUnits(
      draftUnits.map((u) => {
        if (u.id !== unitId) return u
        const targetIndex = direction === "up" ? topicIndex - 1 : topicIndex + 1
        if (targetIndex < 0 || targetIndex >= u.topics.length) return u
        const updatedTopics = [...u.topics]
        ;[updatedTopics[topicIndex], updatedTopics[targetIndex]] = [
          updatedTopics[targetIndex],
          updatedTopics[topicIndex],
        ]
        return { ...u, topics: updatedTopics }
      })
    )
  }

  const moveTopicToUnit = (fromUnitId: string, topicId: string, toUnitId: string) => {
    if (fromUnitId === toUnitId) return
    let movedTopic: DraftTopic | null = null
    const withoutTopic = draftUnits.map((u) => {
      if (u.id !== fromUnitId) return u
      const found = u.topics.find((t) => t.id === topicId)
      if (found) movedTopic = found
      return { ...u, topics: u.topics.filter((t) => t.id !== topicId) }
    })
    if (!movedTopic) return
    setDraftUnits(
      withoutTopic.map((u) =>
        u.id === toUnitId ? { ...u, topics: [...u.topics, movedTopic!] } : u
      )
    )
  }

  const splitTopic = (unitId: string, topicIndex: number) => {
    setDraftUnits(
      draftUnits.map((u) => {
        if (u.id !== unitId) return u
        const target = u.topics[topicIndex]
        const parts = target.title
          .split(/[;,]/)
          .map((s) => s.trim())
          .filter(Boolean)
        if (parts.length <= 1) return u
        const newTopics: DraftTopic[] = parts.map((p, idx) => ({
          id: `${target.id}-split-${idx}-${Date.now()}`,
          title: p,
          source_page: target.source_page,
          source_excerpt: target.source_excerpt,
        }))
        const nextTopics = [...u.topics]
        nextTopics.splice(topicIndex, 1, ...newTopics)
        return { ...u, topics: nextTopics }
      })
    )
  }

  const mergeWithNextTopic = (unitId: string, topicIndex: number) => {
    setDraftUnits(
      draftUnits.map((u) => {
        if (u.id !== unitId || topicIndex >= u.topics.length - 1) return u
        const curr = u.topics[topicIndex]
        const nxt = u.topics[topicIndex + 1]
        const merged: DraftTopic = {
          ...curr,
          title: `${curr.title}; ${nxt.title}`,
        }
        const nextTopics = [...u.topics]
        nextTopics.splice(topicIndex, 2, merged)
        return { ...u, topics: nextTopics }
      })
    )
  }

  const updateTopicField = (
    unitId: string,
    topicId: string,
    field: "title" | "description",
    value: string
  ) => {
    setDraftUnits(
      draftUnits.map((u) =>
        u.id !== unitId
          ? u
          : {
              ...u,
              topics: u.topics.map((t) => (t.id === topicId ? { ...t, [field]: value } : t)),
            }
      )
    )
  }

  const deleteTopic = (unitId: string, topicId: string) => {
    setDraftUnits(
      draftUnits.map((u) =>
        u.id !== unitId ? u : { ...u, topics: u.topics.filter((t) => t.id !== topicId) }
      )
    )
  }

  const addTopic = (unitId: string) => {
    setDraftUnits(
      draftUnits.map((u) =>
        u.id !== unitId
          ? u
          : {
              ...u,
              topics: [
                ...u.topics,
                { id: `topic-${Date.now()}-${u.topics.length}`, title: "New Topic" },
              ],
            }
      )
    )
  }

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--accent-primary)] transition"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Home</span>
        </Link>
      </div>

      {/* Progress Indicator */}
      {creationMode !== "later" && (
        <div className="ep-panel p-4 sm:p-5">
          <div className="flex items-center justify-between max-w-lg mx-auto">
            <div className="flex flex-col items-center">
              <div
                className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold ${
                  step === "input"
                    ? "bg-[var(--accent-primary)] text-white"
                    : "bg-[var(--status-success)] text-white"
                }`}
              >
                {step !== "input" ? <CheckCircle2 className="h-4 w-4" /> : "1"}
              </div>
              <span className="mt-1 text-[11px] font-medium text-[var(--text-secondary)]">
                Course &amp; Source
              </span>
            </div>

            <div
              className={`flex-1 h-px mx-3 ${
                step !== "input" ? "bg-[var(--status-success)]" : "bg-[var(--border-hairline)]"
              }`}
            />

            <div className="flex flex-col items-center">
              <div
                className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold ${
                  step === "extracting"
                    ? "bg-[var(--accent-primary)] text-white animate-pulse"
                    : step === "review"
                    ? "bg-[var(--status-success)] text-white"
                    : "bg-[var(--bg-subtle)] text-[var(--text-muted)]"
                }`}
              >
                {step === "review" ? <CheckCircle2 className="h-4 w-4" /> : "2"}
              </div>
              <span className="mt-1 text-[11px] font-medium text-[var(--text-secondary)]">
                Structure
              </span>
            </div>

            <div
              className={`flex-1 h-px mx-3 ${
                step === "review" ? "bg-[var(--accent-primary)]" : "bg-[var(--border-hairline)]"
              }`}
            />

            <div className="flex flex-col items-center">
              <div
                className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold ${
                  step === "review"
                    ? "bg-[var(--accent-primary)] text-white"
                    : "bg-[var(--bg-subtle)] text-[var(--text-muted)]"
                }`}
              >
                3
              </div>
              <span className="mt-1 text-[11px] font-medium text-[var(--text-secondary)]">
                Review &amp; Confirm
              </span>
            </div>
          </div>
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-sm text-[var(--status-danger)] flex items-start gap-3"
        >
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h4 className="font-semibold">Unable to process request</h4>
            <p className="mt-0.5 text-xs">{errorMessage}</p>
          </div>
        </div>
      )}

      {/* STEP 1: UNIFIED COURSE CREATION */}
      {step === "input" && (
        <div className="ep-panel p-5 sm:p-6 space-y-5">
          <div>
            <h1 className="text-lg font-semibold text-[var(--text-primary)] tracking-tight">
              Create Course
            </h1>
            <p className="text-xs text-[var(--text-secondary)] mt-0.5">
              Set up a new course from a syllabus document, pasted text, manual unit entry, or start empty and add topics later.
            </p>
          </div>

          {/* Course Metadata */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
            <div className="sm:col-span-2">
              <label
                htmlFor="create-course-name"
                className="block text-xs font-medium text-[var(--text-secondary)]"
              >
                Course Name{" "}
                {creationMode === "later" || creationMode === "manual" ? (
                  <span className="text-[var(--status-danger)]">*</span>
                ) : (
                  <span className="text-[var(--text-muted)]">(Optional hint)</span>
                )}
              </label>
              <input
                id="create-course-name"
                type="text"
                placeholder="e.g. Operating Systems"
                value={subjectName}
                onChange={(e) => setSubjectName(e.target.value)}
                className="ep-input mt-1 w-full text-xs"
              />
            </div>

            <div>
              <label
                htmlFor="create-course-code"
                className="block text-xs font-medium text-[var(--text-secondary)]"
              >
                Course Code <span className="text-[var(--text-muted)]">(Optional)</span>
              </label>
              <input
                id="create-course-code"
                type="text"
                placeholder="e.g. CS501"
                value={courseCode}
                onChange={(e) => setCourseCode(e.target.value)}
                className="ep-input mt-1 w-full text-xs"
              />
            </div>

            <div className="sm:col-span-3">
              <label
                htmlFor="create-course-desc"
                className="block text-xs font-medium text-[var(--text-secondary)]"
              >
                Description / Semester <span className="text-[var(--text-muted)]">(Optional)</span>
              </label>
              <input
                id="create-course-desc"
                type="text"
                placeholder="e.g. Semester 5 Core Curriculum"
                value={subjectDescription}
                onChange={(e) => setSubjectDescription(e.target.value)}
                className="ep-input mt-1 w-full text-xs"
              />
            </div>
          </div>

          {/* Unified 4-Way Pathway Selector */}
          <div className="border-t border-[var(--border-hairline)] pt-4 space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {(
                [
                  { id: "upload", label: "Upload Syllabus", icon: Upload },
                  { id: "paste", label: "Paste Text", icon: FileText },
                  { id: "manual", label: "Enter Manually", icon: Layers },
                  { id: "later", label: "Set Up Later", icon: Clock },
                ] as const
              ).map((m) => {
                const Icon = m.icon
                const active = creationMode === m.id
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      setCreationMode(m.id)
                      setErrorMessage(null)
                    }}
                    className={`flex items-center justify-center gap-1.5 px-3 py-2.5 rounded-lg border text-xs font-medium transition ${
                      active
                        ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)] font-semibold"
                        : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:bg-[var(--bg-hover)]"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span>{m.label}</span>
                  </button>
                )
              })}
            </div>

            {creationMode === "upload" && (
              <div className="space-y-3">
                <DocumentUpload
                  selectedFile={selectedFile}
                  onFileSelect={setSelectedFile}
                  isUploading={extractMutation.isPending}
                  progressLabel="Extracting syllabus..."
                />
                <div>
                  <label
                    htmlFor="upload-page-range"
                    className="block text-[11px] font-medium text-[var(--text-muted)]"
                  >
                    Optional Page Range (useful for multi-subject PDFs, e.g. 3-5)
                  </label>
                  <input
                    id="upload-page-range"
                    type="text"
                    placeholder="e.g. 1-4"
                    value={pageRange}
                    onChange={(e) => setPageRange(e.target.value)}
                    className="ep-input mt-1 w-40 text-xs"
                  />
                </div>
              </div>
            )}

            {creationMode === "paste" && (
              <div className="space-y-2">
                <textarea
                  rows={8}
                  placeholder={`Paste your syllabus text here...\n\nExample:\nUnit 1: Process Management\n- Process States, PCB, Context Switch\n- CPU Scheduling Algorithms\n\nUnit 2: Memory Management\n- Paging, Segmentation, Virtual Memory`}
                  value={pastedText}
                  onChange={(e) => setPastedText(e.target.value)}
                  className="ep-input w-full p-3 text-xs font-mono"
                />
                <p className="text-[11px] text-[var(--text-muted)]">
                  Practical experiments, course outcomes, and textbook lists are separated automatically from theory units.
                </p>
              </div>
            )}

            {creationMode === "manual" && (
              <div className="ep-panel p-4 bg-[var(--bg-subtle)]/50 text-xs text-[var(--text-secondary)]">
                Enter your course name above and continue to build your units and topics directly in the structured editor.
              </div>
            )}

            {creationMode === "later" && (
              <div className="ep-panel p-4 bg-[var(--bg-subtle)]/50 text-xs text-[var(--text-secondary)]">
                Creates your course immediately without a syllabus. You can add units manually or import a syllabus inside the course anytime.
              </div>
            )}
          </div>

          <div className="flex justify-end pt-3 border-t border-[var(--border-hairline)]">
            <button
              type="button"
              onClick={handlePrimarySubmit}
              disabled={
                extractMutation.isPending ||
                createBlankMutation.isPending ||
                (creationMode === "paste" && !pastedText.trim()) ||
                (creationMode === "upload" && !selectedFile) ||
                ((creationMode === "later" || creationMode === "manual") && !subjectName.trim())
              }
              className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
            >
              {createBlankMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              <span>
                {creationMode === "later"
                  ? createBlankMutation.isPending
                    ? "Creating Course..."
                    : "Create Course"
                  : creationMode === "manual"
                  ? "Continue to Curriculum Builder"
                  : "Extract & Review Syllabus"}
              </span>
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: EXTRACTING */}
      {step === "extracting" && (
        <div className="ep-panel p-10 text-center space-y-3">
          <Loader2 className="h-8 w-8 text-[var(--accent-primary)] animate-spin mx-auto" />
          <h3 className="text-base font-semibold text-[var(--text-primary)]">
            Structuring Course Curriculum
          </h3>
          <p className="text-xs text-[var(--text-secondary)] max-w-md mx-auto">
            Segmenting sections, separating practicals/references from theory units, and preserving technical notation...
          </p>
        </div>
      )}

      {/* STEP 3: EDITABLE EXTRACTION REVIEW */}
      {step === "review" && (
        <div className="ep-panel p-5 sm:p-6 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-3.5">
            <div>
              <div className="flex items-center gap-2 flex-wrap mb-1">
                <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-emerald-500/10 text-[var(--status-success)] text-[11px] font-medium border border-emerald-500/20">
                  <CheckCircle2 className="h-3 w-3" />
                  <span>Unconfirmed Draft — Review Before Activating</span>
                </span>
                {isMockResult && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-500/10 text-[var(--status-warning)] text-[11px] font-medium">
                    Demo Mode
                  </span>
                )}
              </div>
              <h2 className="text-base sm:text-lg font-semibold text-[var(--text-primary)]">
                Review &amp; Edit Curriculum
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Rename, reorder, move topics between units, split or merge items, and inspect separated supplementary sections before confirming.
              </p>
            </div>

            <button
              type="button"
              onClick={() => setStep("input")}
              className="ep-btn-secondary text-xs self-start"
            >
              Start Over
            </button>
          </div>

          {/* Warnings */}
          {warnings.length > 0 && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3.5 space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--status-warning)]">
                <AlertTriangle className="h-3.5 w-3.5" />
                <span>Extraction Notices</span>
              </div>
              {warnings.map((w, i) => (
                <p key={i} className="text-xs text-[var(--text-primary)]">
                  • {w}
                </p>
              ))}
            </div>
          )}

          {/* Multi-Subject Picker */}
          {detectedSubjects.length > 1 && (
            <div className="rounded-lg border border-[var(--accent-primary)]/30 bg-[var(--accent-soft)] p-3.5 space-y-2">
              <div className="text-xs font-semibold text-[var(--accent-primary)]">
                Multiple Subjects Detected ({detectedSubjects.length}) — Choose Target Course:
              </div>
              <div className="flex flex-wrap gap-2">
                {detectedSubjects.map((ds, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => {
                      setSubjectName(ds.subject_name)
                      setCourseCode(ds.course_code || "")
                      extractMutation.mutate({ text: ds.raw_text, hint: ds.subject_name })
                    }}
                    className={`px-2.5 py-1.5 rounded-md text-xs font-medium border transition ${
                      subjectName.toLowerCase() === ds.subject_name.toLowerCase()
                        ? "bg-[var(--accent-primary)] text-white border-[var(--accent-primary)]"
                        : "bg-[var(--bg-surface)] text-[var(--text-primary)] border-[var(--border-hairline)] hover:border-[var(--accent-primary)]"
                    }`}
                  >
                    {ds.course_code ? `${ds.course_code}: ` : ""}
                    {ds.subject_name}
                    {ds.start_page ? ` (p. ${ds.start_page})` : ""}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Confirmed Course Metadata */}
          <div className="bg-[var(--bg-subtle)]/70 p-3.5 rounded-lg border border-[var(--border-hairline)] grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-[11px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                Course Name <span className="text-[var(--status-danger)]">*</span>
              </label>
              <input
                type="text"
                value={subjectName}
                onChange={(e) => setSubjectName(e.target.value)}
                className="ep-input mt-1 w-full text-xs font-semibold"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                Course Code
              </label>
              <input
                type="text"
                value={courseCode}
                onChange={(e) => setCourseCode(e.target.value)}
                placeholder="Optional"
                className="ep-input mt-1 w-full text-xs"
              />
            </div>
            <div className="sm:col-span-3">
              <label className="block text-[11px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                Description
              </label>
              <input
                type="text"
                value={subjectDescription}
                onChange={(e) => setSubjectDescription(e.target.value)}
                placeholder="e.g. Semester 5 Syllabus"
                className="ep-input mt-1 w-full text-xs"
              />
            </div>
          </div>

          {/* Theory Units & Topics */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold text-[var(--text-secondary)] uppercase tracking-wider">
                Theory Units &amp; Topics ({draftUnits.length} Units)
              </h3>
              <button
                type="button"
                onClick={addUnit}
                className="ep-btn-secondary inline-flex items-center gap-1 text-xs px-2.5 py-1 text-[var(--accent-primary)]"
              >
                <Plus className="h-3 w-3" />
                <span>Add Unit</span>
              </button>
            </div>

            {draftUnits.length === 0 ? (
              <div className="p-6 text-center text-xs text-[var(--text-muted)] border border-dashed border-[var(--border-hairline)] rounded-lg">
                No theory units defined yet. Click &ldquo;Add Unit&rdquo; to create one.
              </div>
            ) : (
              <div className="space-y-3">
                {draftUnits.map((unit, uIdx) => (
                  <div key={unit.id} className="ep-panel overflow-hidden">
                    <div className="flex items-center justify-between p-3 bg-[var(--bg-subtle)]/70 border-b border-[var(--border-hairline)] gap-2">
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <span className="flex h-5 w-5 items-center justify-center rounded bg-[var(--accent-soft)] text-[var(--accent-primary)] font-semibold text-xs shrink-0 tabular-nums">
                          {uIdx + 1}
                        </span>
                        <input
                          type="text"
                          value={unit.title}
                          onChange={(e) => updateUnitTitle(unit.id, e.target.value)}
                          className="flex-1 font-semibold text-xs sm:text-sm text-[var(--text-primary)] bg-transparent border-b border-transparent hover:border-[var(--border-strong)] focus:border-[var(--accent-primary)] focus:outline-none px-1"
                        />
                        {unit.teaching_hours && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-[var(--bg-surface)] text-[var(--text-muted)] border border-[var(--border-hairline)] shrink-0">
                            {unit.teaching_hours}
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => moveUnit(uIdx, "up")}
                          disabled={uIdx === 0}
                          className="p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] disabled:opacity-20 rounded"
                          title="Move Unit Up"
                        >
                          <ArrowUp className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => moveUnit(uIdx, "down")}
                          disabled={uIdx === draftUnits.length - 1}
                          className="p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] disabled:opacity-20 rounded"
                          title="Move Unit Down"
                        >
                          <ArrowDown className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => addTopic(unit.id)}
                          className="inline-flex items-center gap-0.5 text-xs font-medium text-[var(--accent-primary)] px-1.5 py-0.5 rounded hover:bg-[var(--accent-soft)]"
                        >
                          <Plus className="h-3 w-3" />
                          <span>Topic</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteUnit(unit.id)}
                          className="p-1 text-[var(--text-muted)] hover:text-[var(--status-danger)] rounded"
                          title="Delete Unit"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>

                    {unit.topics.length === 0 ? (
                      <div className="p-3 text-center text-xs text-[var(--text-muted)] italic">
                        No topics under this unit. Click &ldquo;Topic&rdquo; to add one.
                      </div>
                    ) : (
                      <ul className="divide-y divide-[var(--border-hairline)]">
                        {unit.topics.map((topic, tIdx) => {
                          const trimmed = topic.title.trim()
                          const isFragment =
                            trimmed.length > 0 &&
                            (trimmed.length < 4 ||
                              /^[a-z]/.test(trimmed) ||
                              /(?:,|-|\b(?:and|or|of|to|in|for|with|by|from|the|a|an))$/i.test(trimmed))
                          const isOversized =
                            trimmed.length > 90 ||
                            trimmed.split(/[,;]/).filter((p) => p.trim().length > 0).length >= 3
                          return (
                          <li key={topic.id} className="px-3.5 py-2 hover:bg-[var(--bg-hover)]/40 transition space-y-1">
                            <div className="flex items-start justify-between gap-2">
                              <div className="flex items-start gap-2 flex-1 min-w-0">
                                <span className="text-xs text-[var(--text-muted)] w-4 tabular-nums pt-0.5 shrink-0">
                                  {tIdx + 1}.
                                </span>
                                <textarea
                                  rows={Math.max(1, Math.ceil(Math.max(1, topic.title.length) / 68))}
                                  value={topic.title}
                                  onChange={(e) =>
                                    updateTopicField(unit.id, topic.id, "title", e.target.value)
                                  }
                                  className="flex-1 text-xs sm:text-[13px] leading-snug text-[var(--text-primary)] bg-transparent border-b border-transparent hover:border-[var(--border-strong)] focus:border-[var(--accent-primary)] focus:outline-none px-1 py-0.5 resize-none overflow-hidden"
                                />
                                {isOversized && (
                                  <span
                                    className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/12 text-[var(--status-warning)] shrink-0 mt-0.5"
                                    title="Long combined topic — consider splitting at commas or semicolons"
                                  >
                                    Combined topic
                                  </span>
                                )}
                                {isFragment && (
                                  <span
                                    className="text-[10px] px-1.5 py-0.5 rounded bg-rose-500/12 text-[var(--status-danger)] shrink-0 mt-0.5"
                                    title="Looks like a sentence fragment — consider merging or completing"
                                  >
                                    Fragment?
                                  </span>
                                )}
                                {topic.uncertain && (
                                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/12 text-[var(--status-warning)] shrink-0 mt-0.5">
                                    Needs review
                                  </span>
                                )}
                                {topic.source_page && (
                                  <span className="text-[10px] text-[var(--text-muted)] tabular-nums shrink-0 mt-0.5">
                                    p.{topic.source_page}
                                  </span>
                                )}
                              </div>

                              <div className="flex items-center gap-0.5 shrink-0">
                                {draftUnits.length > 1 && (
                                  <select
                                    aria-label="Move topic to unit"
                                    value={unit.id}
                                    onChange={(e) =>
                                      moveTopicToUnit(unit.id, topic.id, e.target.value)
                                    }
                                    className="text-[10px] rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] px-1 py-0.5 mr-1 max-w-[95px]"
                                  >
                                    {draftUnits.map((du, di) => (
                                      <option key={du.id} value={du.id}>
                                        Unit {di + 1}
                                      </option>
                                    ))}
                                  </select>
                                )}
                                {(topic.title.includes(",") || topic.title.includes(";")) && (
                                  <button
                                    type="button"
                                    onClick={() => splitTopic(unit.id, tIdx)}
                                    className="p-1 text-[var(--text-muted)] hover:text-[var(--accent-primary)]"
                                    title="Split at comma/semicolon"
                                  >
                                    <Scissors className="h-3 w-3" />
                                  </button>
                                )}
                                {tIdx < unit.topics.length - 1 && (
                                  <button
                                    type="button"
                                    onClick={() => mergeWithNextTopic(unit.id, tIdx)}
                                    className="p-1 text-[var(--text-muted)] hover:text-[var(--accent-primary)]"
                                    title="Merge with next topic"
                                  >
                                    <Merge className="h-3 w-3" />
                                  </button>
                                )}
                                {topic.source_excerpt && (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setExpandedExcerpts((prev) => ({
                                        ...prev,
                                        [topic.id]: !prev[topic.id],
                                      }))
                                    }
                                    className="p-1 text-[var(--text-muted)] hover:text-[var(--accent-primary)]"
                                    title="Inspect source excerpt"
                                  >
                                    <Info className="h-3 w-3" />
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() => moveTopic(unit.id, tIdx, "up")}
                                  disabled={tIdx === 0}
                                  className="p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] disabled:opacity-20"
                                  title="Move Topic Up"
                                >
                                  <ArrowUp className="h-2.5 w-2.5" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => moveTopic(unit.id, tIdx, "down")}
                                  disabled={tIdx === unit.topics.length - 1}
                                  className="p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] disabled:opacity-20"
                                  title="Move Topic Down"
                                >
                                  <ArrowDown className="h-2.5 w-2.5" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => deleteTopic(unit.id, topic.id)}
                                  className="p-1 text-[var(--text-muted)] hover:text-[var(--status-danger)]"
                                  title="Delete Topic"
                                >
                                  <Trash2 className="h-2.5 w-2.5" />
                                </button>
                              </div>
                            </div>

                            {expandedExcerpts[topic.id] && topic.source_excerpt && (
                              <div className="ml-6 text-[11px] text-[var(--text-muted)] bg-[var(--bg-subtle)] px-2.5 py-1.5 rounded border border-[var(--border-hairline)]">
                                Source excerpt: &ldquo;{topic.source_excerpt}&rdquo;
                              </div>
                            )}
                          </li>
                          )
                        })}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Separated Supplementary Sections */}
          {supplementarySections.length > 0 && (
            <div className="space-y-2.5 pt-2 border-t border-[var(--border-hairline)]">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold text-[var(--text-secondary)] uppercase tracking-wider flex items-center gap-1.5">
                  <BookOpen className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                  <span>Separated Supplementary Material ({supplementarySections.length})</span>
                </h3>
                <span className="text-[11px] text-[var(--text-muted)]">
                  Excluded from theory exam &amp; progress totals
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {supplementarySections.map((sec, idx) => (
                  <div key={idx} className="ep-panel p-3.5 bg-[var(--bg-subtle)]/50 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[var(--text-primary)]">
                        {sec.title}
                      </span>
                      <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-[var(--bg-surface)] text-[var(--text-muted)] border border-[var(--border-hairline)]">
                        {sec.section_type}
                      </span>
                    </div>
                    <ul className="space-y-1 text-[11px] text-[var(--text-secondary)] max-h-32 overflow-y-auto">
                      {sec.items.slice(0, 8).map((item, iIdx) => (
                        <li key={iIdx} className="leading-snug">
                          • {item}
                        </li>
                      ))}
                      {sec.items.length > 8 && (
                        <li className="text-[var(--text-muted)] italic">
                          +{sec.items.length - 8} more items
                        </li>
                      )}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Confirm Actions */}
          <div className="flex items-center justify-between pt-4 border-t border-[var(--border-hairline)]">
            <button
              type="button"
              onClick={() => setStep("input")}
              className="ep-btn-secondary text-xs"
            >
              Back to Input
            </button>

            <button
              type="button"
              onClick={() => confirmMutation.mutate()}
              disabled={confirmMutation.isPending || !subjectName.trim()}
              className="ep-btn-primary inline-flex items-center gap-1.5 text-xs"
            >
              {confirmMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              <span>
                {confirmMutation.isPending ? "Saving..." : "Confirm Syllabus & Create Course"}
              </span>
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
