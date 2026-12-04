import React, { useEffect, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import type { SubjectDetail } from "@/types"
import {
 deleteVisualRevision,
 downloadVisualRevisionExport,
 duplicateVisualRevision,
 generateVisualRevision,
 getVisualRevision,
 listSubjectVisualRevisions,
 recommendVisualFormat,
 updateVisualRevision,
 type DetailLevel,
 type PageSize,
 type ScopeType,
 type StudyPurposeOption,
 type VisualBlock,
 type VisualFormat,
 type VisualRevisionContent,
 type VisualRevisionRead,
 type VisualTheme,
} from "@/api/visualRevision"
import { VisualSheetRenderer } from "./VisualSheetRenderer"
import { ProvenanceBadge } from "@/components/ProvenanceBadge"
import { WorkflowPreflightBanner } from "@/components/WorkflowPreflightBanner"
import type { GroundingMode } from "@/api/studyMaterials"
import { SourceGroundingSelector } from "@/features/study-materials/SourceGroundingSelector"
import { SourceCitationsBar } from "@/features/study-materials/SourceCitationsBar"
import { useWorkflowPreflight } from "@/hooks/useWorkflowPreflight"
import {
 Sparkles,
 Download,
 FileText,
 Edit3,
 Save,
 Copy,
 Trash2,
 RefreshCw,
 ChevronLeft,
 ChevronRight,
 ChevronDown,
 SlidersHorizontal,
 ZoomIn,
 ZoomOut,
 Plus,
} from "lucide-react"

interface Props {
 subject: SubjectDetail
 initialUnitId?: number
 initialTopicId?: number
 onUnitChange?: (unitId: number) => void
}

const PRIMARY_FORMATS: { value: VisualFormat | "auto"; label: string }[] = [
 { value: "auto", label: "Choose automatically" },
 { value: "quick_infographic", label: "Visual summary" },
 { value: "formula_sheet", label: "Formula sheet" },
 { value: "solved_example", label: "Solved problems" },
 { value: "mind_map", label: "Mind map" },
]

const FORMAT_OPTIONS: { value: VisualFormat; label: string }[] = [
 { value: "quick_infographic", label: "Visual summary" },
 { value: "formula_sheet", label: "Formula sheet" },
 { value: "solved_example", label: "Solved problems" },
 { value: "mind_map", label: "Mind map" },
 { value: "handwritten_sheet", label: "Handwritten-style sheet" },
 { value: "flowchart", label: "Working principle / Flowchart" },
 { value: "comparison_sheet", label: "Comparison sheet" },
 { value: "exam_ready_sheet", label: "Exam-ready revision sheet" },
]

const THEME_OPTIONS: { value: VisualTheme; label: string }[] = [
 { value: "academic_infographic", label: "Academic Infographic" },
 { value: "notebook_handwritten", label: "Notebook / Handwritten" },
 { value: "minimal_exam", label: "Minimal Exam Revision" },
 { value: "dark_study", label: "Dark Study Mode" },
 { value: "monochrome_print", label: "Monochrome Print" },
]

const PAGE_SIZE_OPTIONS: { value: PageSize; label: string }[] = [
 { value: "a4_portrait", label: "A4 Portrait" },
 { value: "a4_landscape", label: "A4 Landscape" },
 { value: "digital_infographic", label: "Digital Infographic" },
 { value: "mobile_card", label: "Mobile Card" },
]

export const SubjectVisualRevisionWorkspace: React.FC<Props> = ({
 subject,
 initialUnitId,
 initialTopicId,
 onUnitChange,
}) => {
 const queryClient = useQueryClient()
  const { canGenerate } = useWorkflowPreflight("revision")
 const allTopics = subject.units.flatMap((u) => u.topics.map((t) => ({ ...t, unitId: u.id, unitTitle: u.title })))
 const defaultTopicId = initialTopicId ?? allTopics[0]?.id
 const resolvedDefaultUnitId =
 (initialUnitId && subject.units.some((u) => u.id === initialUnitId) ? initialUnitId : undefined) ??
 subject.units[0]?.id

 const [scopeType, setScopeType] = useState<ScopeType>(initialTopicId ? "topic" : "unit")
 const [selectedUnitId, setSelectedUnitId] = useState<number | undefined>(resolvedDefaultUnitId)
 const [selectedTopicIds, setSelectedTopicIds] = useState<number[]>(defaultTopicId ? [defaultTopicId] : [])
 const [visualFormat, setVisualFormat] = useState<VisualFormat | "auto">("auto")
 const [detailLevel, setDetailLevel] = useState<DetailLevel>("standard")
 const [theme, setTheme] = useState<VisualTheme>("notebook_handwritten")
 const [pageSize, setPageSize] = useState<PageSize>("a4_portrait")
 const [studyPurpose, setStudyPurpose] = useState<StudyPurposeOption | "">("")
 const [customInstruction, setCustomInstruction] = useState("")
 const [groundingMode, setGroundingMode] = useState<GroundingMode>("syllabus_only")
 const [selectedMaterialIds, setSelectedMaterialIds] = useState<number[]>([])
 const [showAdvanced, setShowAdvanced] = useState(false)
 const [mobileShowSidebar, setMobileShowSidebar] = useState(true)

 const [activeId, setActiveId] = useState<number | null>(null)
 const [activePageIndex, setActivePageIndex] = useState(0)
 const [zoom, setZoom] = useState(100)
 const [editMode, setEditMode] = useState(false)
 const [draftContent, setDraftContent] = useState<VisualRevisionContent | null>(null)
 const [exportStatus, setExportStatus] = useState<string | null>(null)

 const { data: list = [], isLoading: listLoading, isFetched: listFetched } = useQuery({
 queryKey: ["visual-revisions", subject.id],
 queryFn: () => listSubjectVisualRevisions(subject.id),
 })

 // Sync external initialUnitId
 useEffect(() => {
 if (initialUnitId && subject.units.some((u) => u.id === initialUnitId) && initialUnitId !== selectedUnitId) {
 setSelectedUnitId(initialUnitId)
 setScopeType("unit")
 }
 // eslint-disable-next-line react-hooks/exhaustive-deps
 }, [initialUnitId])

 // Saved-first auto-open for matching unit or latest saved visual sheet
 useEffect(() => {
 if (!listFetched || activeId !== null || list.length === 0) return
 const unitMatch =
 selectedUnitId !== undefined
 ? list.find((s) => s.scope_type === "unit" && s.unit_id === selectedUnitId)
 : undefined
 const target = unitMatch ?? list[0]
 if (target) setActiveId(target.id)
 // eslint-disable-next-line react-hooks/exhaustive-deps
 }, [listFetched, list.length, selectedUnitId])

 const { data: recommendation } = useQuery({
 queryKey: [
 "visual-format-recommend",
 subject.id,
 scopeType,
 selectedUnitId,
 selectedTopicIds,
 studyPurpose,
 ],
 queryFn: () =>
 recommendVisualFormat({
 subject_id: subject.id,
 scope_type: scopeType,
 unit_id: scopeType === "unit" ? selectedUnitId : undefined,
 topic_ids: scopeType === "topic" || scopeType === "multi_topic" ? selectedTopicIds : [],
 study_purpose: studyPurpose ? (studyPurpose as StudyPurposeOption) : undefined,
 }),
 enabled:
 allTopics.length > 0 &&
 (scopeType !== "topic" || selectedTopicIds.length === 1) &&
 (scopeType !== "multi_topic" || selectedTopicIds.length > 0) &&
 (scopeType !== "unit" || Boolean(selectedUnitId)),
 })

 const { data: activeRevision } = useQuery<VisualRevisionRead>({
 queryKey: ["visual-revision", activeId],
 queryFn: () => getVisualRevision(activeId!),
 enabled: activeId !== null,
 })

 const generateMutation = useMutation({
 mutationFn: () =>
 generateVisualRevision({
 subject_id: subject.id,
 scope_type: scopeType,
 unit_id: scopeType === "unit" ? selectedUnitId : undefined,
 topic_ids: scopeType === "topic" || scopeType === "multi_topic" ? selectedTopicIds : [],
 visual_format: visualFormat,
 detail_level: detailLevel,
 theme,
 page_size: pageSize,
 study_purpose: studyPurpose ? (studyPurpose as StudyPurposeOption) : undefined,
 custom_instruction: customInstruction.trim() || undefined,
 grounding_mode: groundingMode,
 selected_material_ids: groundingMode === "syllabus_only" ? undefined : selectedMaterialIds,
 }),
 onSuccess: (created) => {
 queryClient.invalidateQueries({ queryKey: ["visual-revisions", subject.id] })
 queryClient.invalidateQueries({ queryKey: ["dashboard-overview"] })
 setActiveId(created.id)
 setActivePageIndex(0)
 setEditMode(false)
 setDraftContent(null)
 setMobileShowSidebar(false)
 },
 })

 const updateMutation = useMutation({
 mutationFn: (payload: { title?: string; theme?: VisualTheme; page_size?: PageSize; content?: VisualRevisionContent }) =>
 updateVisualRevision(activeId!, payload),
 onSuccess: (updated) => {
 queryClient.setQueryData(["visual-revision", updated.id], updated)
 queryClient.invalidateQueries({ queryKey: ["visual-revisions", subject.id] })
 setEditMode(false)
 setDraftContent(null)
 },
 })

 const duplicateMutation = useMutation({
 mutationFn: (id: number) => duplicateVisualRevision(id),
 onSuccess: (dup) => {
 queryClient.invalidateQueries({ queryKey: ["visual-revisions", subject.id] })
 setActiveId(dup.id)
 },
 })

 const deleteMutation = useMutation({
 mutationFn: (id: number) => deleteVisualRevision(id),
 onSuccess: (_, deletedId) => {
 queryClient.invalidateQueries({ queryKey: ["visual-revisions", subject.id] })
 if (activeId === deletedId) {
 setActiveId(null)
 setEditMode(false)
 setDraftContent(null)
 }
 },
 })

 const handleThemeChange = (nextTheme: VisualTheme) => {
 setTheme(nextTheme)
 if (activeRevision) {
 updateMutation.mutate({ theme: nextTheme })
 }
 }

 const handlePageSizeChange = (nextSize: PageSize) => {
 setPageSize(nextSize)
 if (activeRevision) {
 updateMutation.mutate({ page_size: nextSize })
 }
 }

 const handleExport = async (fmt: "png" | "pdf") => {
 if (!activeRevision) return
 setExportStatus(`Exporting ${fmt.toUpperCase()}...`)
 try {
 await downloadVisualRevisionExport(activeRevision.id, fmt, activeRevision.title)
 setExportStatus(`Exported ${fmt.toUpperCase()} successfully.`)
 } catch (err) {
 setExportStatus((err as Error).message)
 }
 }

 const displayedContent = editMode && draftContent ? draftContent : activeRevision?.content
 const displayedTheme = activeRevision?.theme ?? theme
 const displayedSize = activeRevision?.page_size ?? pageSize

 const handleUpdateBlock = (pageIdx: number, blockIdx: number, updated: VisualBlock) => {
 if (!draftContent) return
 const nextPages = draftContent.pages.map((p, pi) =>
 pi === pageIdx ? { ...p, blocks: p.blocks.map((b, bi) => (bi === blockIdx ? updated : b)) } : p
 )
 setDraftContent({ ...draftContent, pages: nextPages })
 }

 const handleMoveBlock = (pageIdx: number, blockIdx: number, dir: -1 | 1) => {
 if (!draftContent) return
 const p = draftContent.pages[pageIdx]
 const targetIdx = blockIdx + dir
 if (!p || targetIdx < 0 || targetIdx >= p.blocks.length) return
 const nextBlocks = [...p.blocks]
 const [moved] = nextBlocks.splice(blockIdx, 1)
 nextBlocks.splice(targetIdx, 0, moved)
 const nextPages = draftContent.pages.map((pg, pi) => (pi === pageIdx ? { ...pg, blocks: nextBlocks } : pg))
 setDraftContent({ ...draftContent, pages: nextPages })
 }

 const handleDeleteBlock = (pageIdx: number, blockIdx: number) => {
 if (!draftContent) return
 const p = draftContent.pages[pageIdx]
 if (!p || p.blocks.length <= 1) return
 const nextPages = draftContent.pages.map((pg, pi) =>
 pi === pageIdx ? { ...pg, blocks: pg.blocks.filter((_, bi) => bi !== blockIdx) } : pg
 )
 setDraftContent({ ...draftContent, pages: nextPages })
 }

 const packSheets = activeRevision?.pack_id
 ? list.filter((s) => s.pack_id === activeRevision.pack_id)
 : []

 return (
 <div className="space-y-4">
 {activeRevision && (
 <div className="flex lg:hidden items-center justify-between">
 <button
 type="button"
 onClick={() => setMobileShowSidebar((v) => !v)}
 className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] text-xs font-medium"
 >
 <SlidersHorizontal className="h-3.5 w-3.5" />
 <span>{mobileShowSidebar ? "Hide Controls" : "New Sheet & Library"}</span>
 </button>
 </div>
 )}
 <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
 {/* Left Sidebar: Generator & Saved Sheets */}
 <div className={`lg:col-span-4 space-y-4 ${!mobileShowSidebar && activeRevision ? "hidden lg:block" : ""}`}>
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-3">
 <div className="flex items-center gap-2">
 <Sparkles className="h-4 w-4 text-[var(--accent-primary)]" />
 <h3 className="text-sm font-bold text-[var(--text-primary)]">Create Visual Revision</h3>
 </div>

 <div className="space-y-3 text-xs">
 <div>
 <label className="block font-semibold text-[var(--text-secondary)] mb-1">1. Scope</label>
 <select
 aria-label="Academic Scope"
 value={scopeType}
 onChange={(e) => setScopeType(e.target.value as ScopeType)}
 className="ep-input w-full text-xs py-1.5"
 >
 <option value="unit">Entire Unit</option>
 <option value="subject">Entire Course</option>
 <option value="multi_topic">Selected Topics</option>
 <option value="topic">Individual Topic</option>
 </select>
 </div>

 {scopeType === "unit" && (
 <div>
 <label className="block font-semibold text-[var(--text-secondary)] mb-1">Unit</label>
 <select
 aria-label="Unit"
 value={selectedUnitId ?? ""}
 onChange={(e) => {
 const nextU = Number(e.target.value)
 setSelectedUnitId(nextU)
 onUnitChange?.(nextU)
 }}
 className="ep-input w-full text-xs py-1.5"
 >
 {subject.units.map((u) => (
 <option key={u.id} value={u.id}>{u.title}</option>
 ))}
 </select>
 </div>
 )}

 {scopeType === "topic" && (
 <div>
 <label className="block font-semibold text-[var(--text-secondary)] mb-1">Topic</label>
 <select
 aria-label="Topic"
 value={selectedTopicIds[0] ?? ""}
 onChange={(e) => setSelectedTopicIds([Number(e.target.value)])}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5"
 >
 {allTopics.map((t) => (
 <option key={t.id} value={t.id}>{t.unitTitle} — {t.title}</option>
 ))}
 </select>
 </div>
 )}

 {scopeType === "multi_topic" && (
 <div className="max-h-32 overflow-y-auto border border-[var(--border-hairline)] rounded-lg p-2 space-y-1">
 {allTopics.map((t) => (
 <label key={t.id} className="flex items-center gap-2 text-[11px]">
 <input
 type="checkbox"
 checked={selectedTopicIds.includes(t.id)}
 onChange={(e) => {
 setSelectedTopicIds((prev) =>
 e.target.checked ? [...prev, t.id] : prev.filter((id) => id !== t.id)
 )
 }}
 />
 <span className="truncate">{t.title}</span>
 </label>
 ))}
 </div>
 )}

 <div>
 <label className="block font-semibold text-[var(--text-secondary)] mb-1.5">2. Revision Format</label>
 <div className="grid grid-cols-2 gap-1.5 mb-2">
 {PRIMARY_FORMATS.map((pf) => (
 <button
 key={pf.value}
 type="button"
 onClick={() => setVisualFormat(pf.value)}
 className={`px-2.5 py-1.5 rounded-lg border text-left text-[11.5px] font-medium transition cursor-pointer ${
 visualFormat === pf.value
 ? "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)] font-semibold"
 : "bg-[var(--bg-surface)] text-[var(--text-secondary)] border-[var(--border-hairline)] hover:bg-[var(--bg-hover)]"
 } ${pf.value === "auto" ? "col-span-2" : ""}`}
 >
 {pf.value === "auto" && recommendation
 ? `Choose automatically (${FORMAT_OPTIONS.find((f) => f.value === recommendation.recommended_format)?.label ?? recommendation.recommended_format})`
 : pf.label}
 </button>
 ))}
 </div>
 {visualFormat === "auto" && recommendation && (
 <p className="mt-1 text-[11px] text-[var(--text-muted)]">
 {recommendation.reason}
 </p>
 )}
 </div>

 <div className="border-t border-[var(--border-hairline)] pt-2">
 <button
 type="button"
 onClick={() => setShowAdvanced((v) => !v)}
 className="flex items-center gap-1.5 text-[11px] font-semibold text-[var(--accent-primary)] hover:underline"
 >
 <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showAdvanced ? "rotate-180" : ""}`} />
 <span>Advanced Options &amp; Customize</span>
 </button>

 {showAdvanced && (
 <div className="mt-2.5 space-y-2.5">
 <div>
 <label className="block font-semibold text-[var(--text-secondary)] mb-1">Study Purpose (Optional)</label>
 <select
 aria-label="Study Purpose"
 value={studyPurpose}
 onChange={(e) => setStudyPurpose(e.target.value as StudyPurposeOption | "")}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5"
 >
 <option value="">Default (Balanced)</option>
 <option value="learn_from_scratch">Learn from Scratch</option>
 <option value="exam_prep">Exam Preparation</option>
 <option value="quick_revision">Quick Revision</option>
 <option value="problem_solving">Problem Solving</option>
 </select>
 </div>

 <div>
 <label htmlFor="vr-custom-instr" className="block font-semibold text-[var(--text-secondary)] mb-1">
 Custom Visual Instructions (Optional)
 </label>
 <textarea
 id="vr-custom-instr"
 rows={2}
 maxLength={500}
 value={customInstruction}
 onChange={(e) => setCustomInstruction(e.target.value)}
 placeholder="e.g., Include more solved examples, focus on important formulas, show circuit working principles..."
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
 />
 </div>

 <div className="grid grid-cols-2 gap-2">
 <div>
 <label className="block font-semibold text-[var(--text-secondary)] mb-1">Detail</label>
 <select
 aria-label="Detail Level"
 value={detailLevel}
 onChange={(e) => setDetailLevel(e.target.value as DetailLevel)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1.5"
 >
 <option value="last_minute">Last-Minute</option>
 <option value="standard">Standard</option>
 <option value="comprehensive">Comprehensive</option>
 </select>
 </div>
 <div>
 <label className="block font-semibold text-[var(--text-secondary)] mb-1">Theme</label>
 <select
 aria-label="Theme"
 value={theme}
 onChange={(e) => setTheme(e.target.value as VisualTheme)}
 className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1.5"
 >
 {THEME_OPTIONS.map((th) => (
 <option key={th.value} value={th.value}>{th.label}</option>
 ))}
 </select>
 </div>
 </div>
 </div>
 )}
 </div>

 {generateMutation.error && (
 <div className="p-2 rounded bg-red-50 text-red-700 text-[11px] border border-red-200">
 {(generateMutation.error as Error).message}
 </div>
 )}

 <SourceGroundingSelector
   subjectId={subject.id}
   unitId={scopeType === "unit" ? selectedUnitId : null}
   groundingMode={groundingMode}
   onGroundingModeChange={setGroundingMode}
   selectedMaterialIds={selectedMaterialIds}
   onSelectedMaterialIdsChange={setSelectedMaterialIds}
 />

 <button
 type="button"
 onClick={() => generateMutation.mutate()}
 disabled={!canGenerate || generateMutation.isPending || allTopics.length === 0}
 className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-[var(--accent-primary)] hover:bg-[var(--accent-hover)] text-white px-3 py-2 text-xs font-semibold disabled:opacity-50"
 >
 <Plus className="h-3.5 w-3.5" />
 <span>
 {generateMutation.isPending
 ? "Generating..."
 : scopeType === "subject"
 ? "Generate Subject Revision Pack"
 : "Generate Visual Sheet"}
 </span>
 </button>
 </div>
 </div>

 {/* Saved Visual Revisions List */}
 <WorkflowPreflightBanner workflow="revision" />
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 space-y-2.5">
 <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)]">
 Saved Visual Sheets ({list.length})
 </h3>
 {listLoading ? (
 <p className="text-xs text-[var(--text-muted)]">Loading saved sheets...</p>
 ) : list.length === 0 ? (
 <p className="text-xs text-[var(--text-muted)]">No visual revision sheets generated yet.</p>
 ) : (
 <div className="space-y-2 max-h-80 overflow-y-auto">
 {list.map((item) => (
 <div
 key={item.id}
 onClick={() => {
 setActiveId(item.id)
 setActivePageIndex(0)
 setEditMode(false)
 setDraftContent(null)
 }}
 className={`p-2.5 rounded-lg border cursor-pointer transition ${
 activeId === item.id
 ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] "
 : "border-[var(--border-hairline)] hover:border-[var(--border-strong)]"
 }`}
 >
 <div className="flex items-start justify-between gap-2">
 <p className="text-xs font-semibold text-[var(--text-primary)] line-clamp-1">{item.title}</p>
 <div className="flex items-center gap-1 shrink-0">
 <button
 type="button"
 onClick={(e) => { e.stopPropagation(); duplicateMutation.mutate(item.id) }}
 className="p-1 text-[var(--text-muted)] hover:text-[var(--accent-primary)]"
 title="Duplicate"
 >
 <Copy className="h-3 w-3" />
 </button>
 <button
 type="button"
 onClick={(e) => { e.stopPropagation(); deleteMutation.mutate(item.id) }}
 className="p-1 text-[var(--text-muted)] hover:text-red-600"
 title="Delete"
 >
 <Trash2 className="h-3 w-3" />
 </button>
 </div>
 </div>
 <div className="flex items-center gap-1.5 mt-1 text-[10px] text-[var(--text-muted)]">
 <span className="capitalize">{item.visual_format.replace(/_/g, " ")}</span>
 {item.is_edited && (
 <span className="px-1 py-0.2 rounded bg-amber-100 text-amber-800 font-semibold">Edited</span>
 )}
 <ProvenanceBadge provenance={item.provenance} provider={item.provider} model={item.model} />
 </div>
 </div>
 ))}
 </div>
 )}
 </div>
 </div>

 {/* Right Preview & Editor */}
 <div className="lg:col-span-8 space-y-3">
 {!activeRevision || !displayedContent ? (
 <div className="rounded-xl border-2 border-dashed border-[var(--border-hairline)] bg-[var(--bg-surface)] p-12 text-center space-y-2">
 <FileText className="h-10 w-10 text-slate-300 mx-auto" />
 <h3 className="text-sm font-bold text-[var(--text-primary)]">Visual Revision Studio</h3>
 <p className="text-xs text-[var(--text-muted)] max-w-md mx-auto">
 Generate a structured infographic, mind map, flowchart, formula sheet, comparison table, or solved example sheet from your syllabus, or open a saved sheet from the left.
 </p>
 </div>
 ) : (
 <>
 {/* Toolbar */}
 <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 flex flex-wrap items-center justify-between gap-2">
 <div className="flex flex-wrap items-center gap-2">
 <select
 value={displayedTheme}
 onChange={(e) => handleThemeChange(e.target.value as VisualTheme)}
 className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1 text-xs"
 title="Switch theme (zero AI calls)"
 >
 {THEME_OPTIONS.map((th) => (
 <option key={th.value} value={th.value}>{th.label}</option>
 ))}
 </select>

 <select
 value={displayedSize}
 onChange={(e) => handlePageSizeChange(e.target.value as PageSize)}
 className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1 text-xs"
 title="Switch page size (zero AI calls)"
 >
 {PAGE_SIZE_OPTIONS.map((ps) => (
 <option key={ps.value} value={ps.value}>{ps.label}</option>
 ))}
 </select>

 <div className="flex items-center gap-1 border border-[var(--border-hairline)] rounded-lg px-1.5 py-0.5 text-xs">
 <button type="button" onClick={() => setZoom((z) => Math.max(60, z - 10))} title="Zoom out">
 <ZoomOut className="h-3.5 w-3.5" />
 </button>
 <span className="w-9 text-center font-mono text-[11px]">{zoom}%</span>
 <button type="button" onClick={() => setZoom((z) => Math.min(130, z + 10))} title="Zoom in">
 <ZoomIn className="h-3.5 w-3.5" />
 </button>
 <button
 type="button"
 onClick={() => setZoom(100)}
 className="px-1.5 py-0.5 text-[10px] font-medium rounded hover:bg-[var(--bg-hover)]"
 title="Fit to width (100%)"
 >
 Fit
 </button>
 </div>

 {packSheets.length > 1 && (
 <div className="flex items-center gap-1 text-xs">
 <span className="text-[11px] text-[var(--text-muted)]">Pack:</span>
 {packSheets.map((ps, idx) => (
 <button
 key={ps.id}
 type="button"
 onClick={() => {
 setActiveId(ps.id)
 setActivePageIndex(0)
 }}
 className={`px-2 py-0.5 rounded text-[11px] font-medium border ${
 ps.id === activeRevision?.id
 ? "bg-[var(--accent-soft)] border-[var(--accent-primary)]/40 text-[var(--accent-primary)]"
 : "border-[var(--border-hairline)] text-[var(--text-secondary)]"
 }`}
 >
 {idx + 1}
 </button>
 ))}
 </div>
 )}

 {displayedContent.pages.length > 1 && (
 <div className="flex items-center gap-1 text-xs">
 <button
 type="button"
 disabled={activePageIndex === 0}
 onClick={() => setActivePageIndex((i) => Math.max(0, i - 1))}
 className="p-1 rounded border border-[var(--border-hairline)] disabled:opacity-40"
 >
 <ChevronLeft className="h-3.5 w-3.5" />
 </button>
 <span className="text-[11px] font-medium">
 Page {activePageIndex + 1}/{displayedContent.pages.length}
 </span>
 <button
 type="button"
 disabled={activePageIndex >= displayedContent.pages.length - 1}
 onClick={() => setActivePageIndex((i) => Math.min(displayedContent.pages.length - 1, i + 1))}
 className="p-1 rounded border border-[var(--border-hairline)] disabled:opacity-40"
 >
 <ChevronRight className="h-3.5 w-3.5" />
 </button>
 </div>
 )}
 </div>

 <div className="flex flex-wrap items-center gap-1.5">
 {!editMode ? (
 <button
 type="button"
 onClick={() => {
 setDraftContent(structuredClone(activeRevision.content))
 setEditMode(true)
 }}
 className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-strong)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--bg-hover)]"
 >
 <Edit3 className="h-3.5 w-3.5" />
 <span>Edit</span>
 </button>
 ) : (
 <>
 <button
 type="button"
 onClick={() => draftContent && updateMutation.mutate({ content: draftContent })}
 disabled={updateMutation.isPending}
 className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 text-white px-2.5 py-1 text-xs font-semibold hover:bg-emerald-500"
 >
 <Save className="h-3.5 w-3.5" />
 <span>{updateMutation.isPending ? "Saving..." : "Save"}</span>
 </button>
 <button
 type="button"
 onClick={() => { setEditMode(false); setDraftContent(null) }}
 className="rounded-lg border border-[var(--border-strong)] px-2.5 py-1 text-xs"
 >
 Cancel
 </button>
 </>
 )}

 <button
 type="button"
 onClick={() => generateMutation.mutate()}
 disabled={generateMutation.isPending}
 className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-strong)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--bg-hover)]"
 title="Regenerate using AI"
 >
 <RefreshCw className="h-3.5 w-3.5" />
 <span>Regenerate</span>
 </button>

 <button
 type="button"
 onClick={() => handleExport("png")}
 className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-default)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-2.5 py-1 text-xs font-semibold hover:bg-[var(--bg-subtle)]"
 >
 <Download className="h-3.5 w-3.5" />
 <span>PNG</span>
 </button>

 <button
 type="button"
 onClick={() => handleExport("pdf")}
 className="inline-flex items-center gap-1 rounded-lg bg-[var(--accent-primary)] text-[var(--accent-ink)] px-2.5 py-1 text-xs font-semibold hover:bg-[var(--accent-hover)]"
 >
 <Download className="h-3.5 w-3.5" />
 <span>PDF</span>
 </button>
 </div>
 </div>

 {exportStatus && (
 <div className="px-3 py-1.5 rounded-lg bg-[var(--bg-subtle)] text-xs text-[var(--text-primary)]">
 {exportStatus}
 </div>
 )}

 <SourceCitationsBar
   subjectId={subject.id}
   groundingMode={activeRevision?.grounding_mode}
   citations={activeRevision?.citations}
   groundingWarnings={activeRevision?.grounding_warnings}
 />

 <VisualSheetRenderer
 content={displayedContent}
 theme={displayedTheme}
 pageSize={displayedSize}
 activePageIndex={activePageIndex}
 zoom={zoom}
 editMode={editMode}
 onUpdateBlock={handleUpdateBlock}
 onMoveBlock={handleMoveBlock}
 onDeleteBlock={handleDeleteBlock}
 />
 </>
 )}
 </div>
 </div>
 </div>
 )
}
