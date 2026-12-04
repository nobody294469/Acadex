import React from "react"
import type {
  PageSize,
  VisualBlock,
  VisualRevisionContent,
  VisualTheme,
} from "@/api/visualRevision"
import { MathText } from "./MathText"
import { MathProse } from "./MathProse"
import { FlowchartSvg, MindMapSvg, TreeSvg, VerifiedPrimitiveSvg } from "./DiagramRenderer"
import { ArrowUp, ArrowDown, Trash2 } from "lucide-react"

const THEME_STYLES: Record<VisualTheme, {
  outer: string
  page: string
  heading: string
  accentBox: string
  card: string
  warnCard: string
  tableHead: string
}> = {
  academic_infographic: {
    outer: "bg-slate-100 text-slate-900",
    page: "bg-white border-slate-300 text-slate-900",
    heading: "text-blue-700 border-blue-600",
    accentBox: "bg-blue-50 border-blue-200 text-blue-950",
    card: "bg-white border-slate-200",
    warnCard: "bg-amber-50 border-amber-300",
    tableHead: "bg-blue-50 text-slate-900",
  },
  notebook_handwritten: {
    outer: "bg-amber-50/70 text-stone-900",
    page: "bg-[#fffdf5] border-stone-300 text-stone-900 font-serif",
    heading: "text-amber-800 border-amber-600",
    accentBox: "bg-amber-100/70 border-amber-300 text-amber-950",
    card: "bg-[#fffef9] border-stone-300",
    warnCard: "bg-rose-50 border-rose-300",
    tableHead: "bg-amber-100/80 text-stone-900",
  },
  minimal_exam: {
    outer: "bg-white text-gray-900",
    page: "bg-white border-gray-300 text-gray-900",
    heading: "text-gray-900 border-gray-900",
    accentBox: "bg-gray-100 border-gray-300 text-gray-900",
    card: "bg-white border-gray-300",
    warnCard: "bg-gray-50 border-gray-400",
    tableHead: "bg-gray-100 text-gray-900",
  },
  dark_study: {
    outer: "bg-slate-950 text-slate-100",
    page: "bg-slate-900 border-slate-700 text-slate-100",
    heading: "text-blue-400 border-blue-500",
    accentBox: "bg-slate-800 border-slate-700 text-slate-100",
    card: "bg-slate-900 border-slate-700",
    warnCard: "bg-amber-950/40 border-amber-700",
    tableHead: "bg-slate-800 text-slate-100",
  },
  monochrome_print: {
    outer: "bg-white text-black",
    page: "bg-white border-black text-black",
    heading: "text-black border-black",
    accentBox: "bg-neutral-100 border-black text-black",
    card: "bg-white border-neutral-400",
    warnCard: "bg-neutral-100 border-black",
    tableHead: "bg-neutral-200 text-black",
  },
}

const PAGE_WIDTH_CLASS: Record<PageSize, string> = {
  a4_portrait: "max-w-[794px]",
  a4_landscape: "max-w-[1123px]",
  digital_infographic: "max-w-[960px]",
  mobile_card: "max-w-[430px]",
}

interface VisualSheetRendererProps {
  content: VisualRevisionContent
  theme: VisualTheme
  pageSize: PageSize
  activePageIndex: number
  zoom?: number
  editMode?: boolean
  onUpdateBlock?: (pageIdx: number, blockIdx: number, updated: VisualBlock) => void
  onMoveBlock?: (pageIdx: number, blockIdx: number, dir: -1 | 1) => void
  onDeleteBlock?: (pageIdx: number, blockIdx: number) => void
}

function isCodeLikeExpression(expr: string): boolean {
  const s = (expr || "").trim()
  if (!s) return false
  const markers = ["->", "|=", "&=", "^=", "<<", ">>", ";", "#include", "void ", "uint32_t", "uint16_t", "uint8_t", "GPIO", "RCC", "NVIC_", "SysTick", "def ", "return "]
  return markers.some((m) => s.includes(m))
}

const LIGHT_SHEET_VARS: React.CSSProperties = {
  ["--text-primary" as string]: "#0f172a",
  ["--text-secondary" as string]: "#334155",
  ["--text-muted" as string]: "#475569",
  ["--bg-surface" as string]: "#ffffff",
  ["--bg-subtle" as string]: "#f8fafc",
  ["--border-hairline" as string]: "#cbd5e1",
}

const DARK_SHEET_VARS: React.CSSProperties = {
  ["--text-primary" as string]: "#f1f5f9",
  ["--text-secondary" as string]: "#cbd5e1",
  ["--text-muted" as string]: "#94a3b8",
  ["--bg-surface" as string]: "#0f172a",
  ["--bg-subtle" as string]: "#1e293b",
  ["--border-hairline" as string]: "#334155",
}

export const VisualSheetRenderer: React.FC<VisualSheetRendererProps> = ({
  content,
  theme,
  pageSize,
  activePageIndex,
  zoom = 100,
  editMode = false,
  onUpdateBlock,
  onMoveBlock,
  onDeleteBlock,
}) => {
  const styles = THEME_STYLES[theme] ?? THEME_STYLES.academic_infographic
  const page = content.pages[activePageIndex] ?? content.pages[0]
  if (!page) return null

  const renderBlock = (block: VisualBlock, bIdx: number) => {
    const controls = editMode && (
      <div className="flex items-center gap-1 mb-2 pb-1.5 border-b border-dashed border-slate-300 dark:border-slate-700 text-[11px]">
        <span className="font-mono uppercase text-slate-400 mr-auto">{block.block_type}</span>
        {onMoveBlock && (
          <>
            <button
              type="button"
              onClick={() => onMoveBlock(activePageIndex, bIdx, -1)}
              className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800"
              title="Move up"
            >
              <ArrowUp className="h-3 w-3" />
            </button>
            <button
              type="button"
              onClick={() => onMoveBlock(activePageIndex, bIdx, 1)}
              className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800"
              title="Move down"
            >
              <ArrowDown className="h-3 w-3" />
            </button>
          </>
        )}
        {onDeleteBlock && (
          <button
            type="button"
            onClick={() => onDeleteBlock(activePageIndex, bIdx)}
            className="p-1 rounded text-red-500 hover:bg-red-50 dark:hover:bg-red-950/40"
            title="Remove block"
          >
            <Trash2 className="h-3 w-3" />
          </button>
        )}
      </div>
    )

    switch (block.block_type) {
      case "heading":
        return (
          <div key={block.id} className="pt-1">
            {controls}
            {editMode && onUpdateBlock ? (
              <input
                type="text"
                value={block.text}
                onChange={(e) => onUpdateBlock(activePageIndex, bIdx, { ...block, text: e.target.value })}
                className="w-full font-bold text-base bg-transparent border border-slate-300 rounded px-2 py-1"
              />
            ) : (
              <h3 className={`text-base font-bold ${styles.heading.split(" ")[0]}`}>{block.text}</h3>
            )}
          </div>
        )

      case "text":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.card}`}>
            {controls}
            {block.title && <p className="font-bold text-xs mb-1">{block.title}</p>}
            {editMode && onUpdateBlock ? (
              <textarea
                rows={3}
                value={block.content}
                onChange={(e) => onUpdateBlock(activePageIndex, bIdx, { ...block, content: e.target.value })}
                className="w-full text-xs bg-transparent border border-slate-300 rounded p-1.5"
              />
            ) : (
              <p className="text-xs leading-relaxed"><MathProse text={block.content} /></p>
            )}
          </div>
        )

      case "bullet_list":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.card}`}>
            {controls}
            {block.title && <p className="font-bold text-xs mb-1.5">{block.title}</p>}
            {editMode && onUpdateBlock ? (
              <textarea
                rows={Math.max(3, block.items.length)}
                value={block.items.join("\n")}
                onChange={(e) =>
                  onUpdateBlock(activePageIndex, bIdx, {
                    ...block,
                    items: e.target.value.split("\n").filter((l) => l.trim().length > 0),
                  })
                }
                className="w-full text-xs bg-transparent border border-slate-300 rounded p-1.5"
              />
            ) : (
              <ul className="list-disc pl-5 space-y-1 text-xs">
                {block.items.map((it, idx) => (
                  <li key={idx}>{it}</li>
                ))}
              </ul>
            )}
          </div>
        )

      case "definition":
        return (
          <div key={block.id} className={`rounded-lg border border-l-4 p-3 ${styles.card} ${styles.heading.split(" ")[1]}`}>
            {controls}
            {editMode && onUpdateBlock ? (
              <div className="space-y-1.5">
                <input
                  type="text"
                  value={block.term}
                  onChange={(e) => onUpdateBlock(activePageIndex, bIdx, { ...block, term: e.target.value })}
                  className="w-full font-bold text-xs bg-transparent border border-slate-300 rounded px-2 py-1"
                />
                <textarea
                  rows={2}
                  value={block.definition}
                  onChange={(e) => onUpdateBlock(activePageIndex, bIdx, { ...block, definition: e.target.value })}
                  className="w-full text-xs bg-transparent border border-slate-300 rounded p-1.5"
                />
              </div>
            ) : (
              <>
                <p className="font-bold text-xs">{block.term}</p>
                <p className="text-xs mt-1 leading-relaxed"><MathProse text={block.definition} /></p>
                {block.context && <p className="text-[11px] opacity-75 mt-1"><MathProse text={block.context} /></p>}
              </>
            )}
          </div>
        )

      case "formula":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.accentBox}`}>
            {controls}
            <p className="font-bold text-xs mb-1.5">{block.title}</p>
            {editMode && onUpdateBlock ? (
              <input
                type="text"
                value={block.expression}
                onChange={(e) => onUpdateBlock(activePageIndex, bIdx, { ...block, expression: e.target.value })}
                className="w-full font-mono text-xs bg-white/80 dark:bg-slate-900 border border-slate-300 rounded px-2 py-1.5 mb-2"
              />
            ) : null}
            <div className={`rounded-md border p-2.5 overflow-x-auto visual-sheet-math ${styles.card}`}>
              <MathText tex={block.expression} displayMode />
            </div>
            {block.variables.length > 0 && (
              <ul className="mt-2 space-y-0.5 text-[11px]">
                {block.variables.map((v, i) => (
                  <li key={i}>
                    <MathText tex={v.symbol} />: <MathProse text={v.meaning} />
                    {v.unit ? <span className="opacity-75"> (<MathProse text={v.unit} />)</span> : null}
                  </li>
                ))}
              </ul>
            )}
            {block.assumptions.length > 0 && (
              <p className="text-[11px] opacity-80 mt-1.5">
                <strong>Assumptions:</strong> <MathProse text={block.assumptions.join("; ")} />
              </p>
            )}
            {block.example && (
              <p className="text-[11px] opacity-80 mt-1">
                <strong>Example:</strong> {block.example}
              </p>
            )}
          </div>
        )

      case "comparison_table":
      case "numerical_table": {
        const highlightLast = block.block_type === "numerical_table" && block.highlight_last_row
        return (
          <div key={block.id} className={`rounded-lg border p-3 overflow-x-auto ${styles.card}`}>
            {controls}
            <p className="font-bold text-xs mb-2">{block.title}</p>
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr>
                  {block.headers.map((h, i) => (
                    <th key={i} className={`border border-slate-300 dark:border-slate-700 px-2.5 py-1.5 text-left font-bold ${styles.tableHead}`}>
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {block.rows.map((row, rIdx) => {
                  const isLast = highlightLast && rIdx === block.rows.length - 1
                  return (
                    <tr key={rIdx} className={isLast ? styles.accentBox : ""}>
                      {row.map((cell, cIdx) => (
                        <td key={cIdx} className={`border border-slate-300 dark:border-slate-700 px-2.5 py-1.5 ${isLast ? "font-bold" : ""}`}>
                          {editMode && onUpdateBlock ? (
                            <input
                              type="text"
                              value={cell}
                              onChange={(e) => {
                                const nextRows = block.rows.map((r, ri) =>
                                  ri === rIdx ? r.map((c, ci) => (ci === cIdx ? e.target.value : c)) : r
                                )
                                onUpdateBlock(activePageIndex, bIdx, { ...block, rows: nextRows })
                              }}
                              className="w-full bg-transparent border border-slate-300 rounded px-1 py-0.5 text-xs"
                            />
                          ) : (
                            cell
                          )}
                        </td>
                      ))}
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {block.block_type === "numerical_table" && block.units_note && (
              <p className="text-[11px] opacity-75 mt-1.5">{block.units_note}</p>
            )}
          </div>
        )
      }

      case "step_sequence":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.card}`}>
            {controls}
            <p className="font-bold text-xs mb-2">{block.title}</p>
            <ol className="list-decimal pl-5 space-y-1 text-xs">
              {block.steps.map((s) => (
                <li key={s.step_number}>
                  <strong>{s.label}:</strong> {s.detail}
                </li>
              ))}
            </ol>
          </div>
        )

      case "worked_example":
        return (
          <div key={block.id} className={`rounded-lg border p-3 space-y-2 ${styles.card}`}>
            {controls}
            <p className="font-bold text-xs">{block.title}</p>
            <p className="text-xs"><strong>Problem:</strong> <MathProse text={block.problem_statement} /></p>
            <p className="text-[11px] opacity-80">
              <strong>Given:</strong> {block.given.join(", ") || "—"} | <strong>Required:</strong> {block.required}
            </p>
            <p className="text-[11px] opacity-80"><strong>Method:</strong> {block.method}</p>
            <ol className="list-decimal pl-5 space-y-1.5 text-xs">
              {block.steps.map((st, idx) => (
                <li key={idx}>
                  <div>{st.description}</div>
                  {st.expression && (
                    isCodeLikeExpression(st.expression) ? (
                      <pre className="my-1 rounded-md border border-slate-300 dark:border-slate-700 bg-slate-100/90 dark:bg-slate-950 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs font-mono whitespace-pre-wrap break-words">
                        <code>{st.expression}</code>
                      </pre>
                    ) : (
                      <div className="my-1 overflow-x-auto">
                        <MathText tex={st.expression} displayMode />
                      </div>
                    )
                  )}
                  {st.intermediate_result && (
                    <div className="text-[11px] opacity-75">Result: {st.intermediate_result}</div>
                  )}
                </li>
              ))}
            </ol>
            <div className={`rounded border-l-4 p-2 text-xs font-semibold ${styles.accentBox} ${styles.heading.split(" ")[1]}`}>
              Final Answer: <MathProse text={block.final_answer} />
            </div>
            {block.exam_presentation_tip && (
              <p className="text-[11px] opacity-75"><strong>Presentation Tip:</strong> {block.exam_presentation_tip}</p>
            )}
          </div>
        )

      case "flowchart":
      case "concept_relationship":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.card}`}>
            {controls}
            <p className="font-bold text-xs mb-2">{block.title}</p>
            <FlowchartSvg
              direction={block.block_type === "flowchart" ? block.direction : "TD"}
              nodes={block.nodes}
              edges={block.edges}
            />
          </div>
        )

      case "mind_map":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.card}`}>
            {controls}
            <p className="font-bold text-xs mb-2">{block.title}</p>
            <MindMapSvg centerLabel={block.center_label} branches={block.branches} />
          </div>
        )

      case "tree_diagram":
        return (
          <div key={block.id} className={`rounded-lg border p-3 md:col-span-2 ${styles.card}`}>
            {controls}
            <p className="font-bold text-xs mb-2">{block.title}</p>
            <TreeSvg nodes={block.nodes} />
          </div>
        )

      case "verified_diagram":
        return (
          <div key={block.id} className={`rounded-lg border p-3 md:col-span-2 ${styles.card}`}>
            {controls}
            <p className="font-bold text-xs mb-2">{block.title}</p>
            <VerifiedPrimitiveSvg primitiveId={block.primitive_id} />
            {block.caption && <p className="text-[11px] opacity-75 mt-1.5">{block.caption}</p>}
          </div>
        )

      case "key_takeaway":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.accentBox}`}>
            {controls}
            <p className="font-bold text-xs mb-1.5">{block.title || "Key Takeaways"}</p>
            <ul className="list-disc pl-5 space-y-1 text-xs">
              {block.points.map((p, i) => <li key={i}>{p}</li>)}
            </ul>
          </div>
        )

      case "exam_tip":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.accentBox}`}>
            {controls}
            <p className="font-bold text-xs mb-1.5">{block.title || "Exam Tips"}</p>
            {editMode && onUpdateBlock ? (
              <textarea
                rows={Math.max(2, block.tips.length)}
                value={block.tips.join("\n")}
                onChange={(e) =>
                  onUpdateBlock(activePageIndex, bIdx, {
                    ...block,
                    tips: e.target.value.split("\n").filter((l) => l.trim().length > 0),
                  })
                }
                className="w-full text-xs bg-white/80 dark:bg-slate-900 border border-slate-300 rounded p-1.5"
              />
            ) : (
              <ul className="list-disc pl-5 space-y-1 text-xs">
                {block.tips.map((t, i) => <li key={i}><MathProse text={t} /></li>)}
              </ul>
            )}
          </div>
        )

      case "common_mistake":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.warnCard}`}>
            {controls}
            <p className="font-bold text-xs mb-1.5">{block.title || "Common Mistakes to Avoid"}</p>
            <ul className="space-y-1.5 text-xs">
              {block.mistakes.map((m, i) => (
                <li key={i}>
                  <span className="font-bold text-red-600 dark:text-red-400">Mistake:</span> {m.mistake}
                  <br />
                  <span className="font-bold text-emerald-700 dark:text-emerald-400">Fix:</span> {m.correction}
                </li>
              ))}
            </ul>
          </div>
        )

      case "warning":
        return (
          <div key={block.id} className={`rounded-lg border p-3 ${styles.warnCard}`}>
            {controls}
            <p className="font-bold text-xs mb-1">{block.title || "Important Note"}</p>
            <p className="text-xs">{block.message}</p>
          </div>
        )
    }
  }

  return (
    <div className={`rounded-xl p-4 overflow-x-auto ${styles.outer}`}>
      <div
        className={`mx-auto rounded-xl border p-5 sm:p-6 shadow-sm space-y-3 transition-all ${styles.page} ${PAGE_WIDTH_CLASS[pageSize]}`}
        style={{
          ...(theme === "dark_study" ? DARK_SHEET_VARS : LIGHT_SHEET_VARS),
          transform: zoom !== 100 ? `scale(${zoom / 100})` : undefined,
          transformOrigin: "top center",
        }}
      >
        {activePageIndex === 0 ? (
          <div className={`border-b-2 pb-3 ${styles.heading.split(" ")[1]}`}>
            <h2 className={`text-lg font-bold ${styles.heading.split(" ")[0]}`}>{content.title}</h2>
            {content.subtitle && <p className="text-xs opacity-75 mt-0.5">{content.subtitle}</p>}
            <div className={`mt-2 rounded px-2.5 py-1.5 text-[11px] border ${styles.accentBox}`}>
              <strong>Objective:</strong> {content.learning_objective}
            </div>
          </div>
        ) : (
          <div className="flex justify-between text-[11px] opacity-70 border-b border-slate-300 pb-2">
            <span>{content.title}</span>
            <span>Page {page.page_number} of {content.pages.length}</span>
          </div>
        )}

        <p className="text-[11px] font-bold uppercase tracking-wider opacity-65">{page.page_title}</p>

        <div className={
          (page.layout_mode === "infographic_grid" || page.layout_mode === "two_column" ||
            (!page.layout_mode || page.layout_mode === "auto") && (content.visual_format === "quick_infographic" || content.visual_format === "formula_sheet"))
            && pageSize !== "mobile_card"
            ? "grid grid-cols-1 md:grid-cols-2 gap-3 items-start"
            : "space-y-3"
        }>
          {page.blocks.map((blk, bIdx) => {
            const spanFull = blk.layout_hint === "full" || ["heading", "comparison_table", "numerical_table", "worked_example", "flowchart", "mind_map", "tree_diagram", "concept_relationship", "verified_diagram"].includes(blk.block_type)
            return (
              <div key={blk.id} className={spanFull ? "md:col-span-2" : ""}>
                {renderBlock(blk, bIdx)}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
