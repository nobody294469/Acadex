import React from "react"
import { MathText } from "../features/visual-revision/MathText"

interface RichAcademicContentProps {
  text: string
  className?: string
  inline?: boolean
  mathMode?: "auto" | "formula"
}

const DISPLAY_BLOCK_RE = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\])/g
const INLINE_MATH_RE = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\$[^$\n]+?\$|\\\([\s\S]+?\\\))/g
const BARE_LATEX_RE =
  /\\(?:text\{|frac\{|times\b|cdot\b|sqrt[[{]|sum\b|int\b|prod\b|alpha\b|beta\b|gamma\b|delta\b|Delta\b|theta\b|Theta\b|omega\b|Omega\b|lambda\b|mu\b|sigma\b|pi\b|le\b|ge\b|approx\b|neq\b|pm\b|div\b|left[[(|.]|right[\])|.])|\^\{[^}]+\}|_\{[^}]+\}/

function isBareLatexFormula(text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed || trimmed.includes("$") || trimmed.includes("\\(") || trimmed.includes("\\[") || trimmed.includes("`")) {
    return false
  }
  return BARE_LATEX_RE.test(trimmed)
}
const LEGACY_CMD_RE =
  /\\(?:Theta|theta|Omega|omega|log_?[a-zA-Z0-9{}]*|ge|le|cdot|implies|epsilon|varepsilon|times|frac\{[^}]+\}\{[^}]+\}|text\{[^}]+\})/

function isLikelyCurrency(inner: string): boolean {
  const trimmed = inner.trim()
  if (!trimmed) return true
  if (/^\d+(?:[.,]\d+)?(?:\s+(?:to|and|or|per|each|only|USD|INR|EUR))?/i.test(trimmed) && !/[\\^_=+\-*/<>]/.test(trimmed)) {
    return true
  }
  return false
}

function normalizeLegacyCommands(text: string): string {
  if (!LEGACY_CMD_RE.test(text) || text.includes("<")) return text
  return text
    .replace(/\\ge\b/g, "≥")
    .replace(/\\le\b/g, "≤")
    .replace(/\\cdot\b/g, "·")
    .replace(/\\implies\b/g, "⇒")
    .replace(/\\varepsilon\b/g, "ε")
    .replace(/\\epsilon\b/g, "ε")
    .replace(/\\Theta\b/g, "Θ")
    .replace(/\\theta\b/g, "θ")
    .replace(/\\Omega\b/g, "Ω")
    .replace(/\\omega\b/g, "ω")
    .replace(/\\log_\{?([a-zA-Z0-9]+)\}?\(([^)]+)\)/g, "log_$1($2)")
    .replace(/\\log\b/g, "log")
}

function renderInlineMarkdownSegment(segment: string, keyPrefix: string): React.ReactNode {
  const normalized = normalizeLegacyCommands(segment)
  const tokenRe = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g
  const parts = normalized.split(tokenRe)
  return parts.map((p, idx) => {
    const k = `${keyPrefix}-${idx}`
    if (p.startsWith("`") && p.endsWith("`") && p.length > 2) {
      return (
        <code
          key={k}
          className="font-mono text-[0.88em] px-1 py-0.5 rounded bg-[var(--bg-subtle)] text-[var(--text-primary)] border border-[var(--border-hairline)]"
        >
          {p.slice(1, -1)}
        </code>
      )
    }
    if (p.startsWith("**") && p.endsWith("**") && p.length > 4) {
      return <strong key={k} className="font-semibold text-[var(--text-primary)]">{p.slice(2, -2)}</strong>
    }
    if (p.startsWith("*") && p.endsWith("*") && p.length > 2) {
      return <em key={k} className="italic">{p.slice(1, -1)}</em>
    }
    return <React.Fragment key={k}>{p}</React.Fragment>
  })
}

function renderInlineRich(text: string, keyPrefix = "in"): React.ReactNode {
  if (!text) return null
  const parts = text.split(INLINE_MATH_RE)
  return parts.map((part, idx) => {
    const k = `${keyPrefix}-${idx}`
    if (part.startsWith("$$") && part.endsWith("$$") && part.length > 4) {
      return (
        <span key={k} className="block overflow-x-auto max-w-full my-1.5">
          <MathText tex={part.slice(2, -2).trim()} displayMode />
        </span>
      )
    }
    if (part.startsWith("\\[") && part.endsWith("\\]") && part.length > 4) {
      return (
        <span key={k} className="block overflow-x-auto max-w-full my-1.5">
          <MathText tex={part.slice(2, -2).trim()} displayMode />
        </span>
      )
    }
    if (part.startsWith("\\(") && part.endsWith("\\)") && part.length > 4) {
      return <MathText key={k} tex={part.slice(2, -2).trim()} />
    }
    if (part.startsWith("$") && part.endsWith("$") && part.length > 2) {
      const inner = part.slice(1, -1)
      if (part[1] === " " || isLikelyCurrency(inner)) {
        return <React.Fragment key={k}>{renderInlineMarkdownSegment(part, k)}</React.Fragment>
      }
      return <MathText key={k} tex={inner.trim()} />
    }
    return <React.Fragment key={k}>{renderInlineMarkdownSegment(part, k)}</React.Fragment>
  })
}

function isTableSeparatorLine(line: string): boolean {
  const t = line.trim()
  return t.startsWith("|") && /^\|[\s:-]+\|/.test(t) && !/[a-zA-Z0-9]/.test(t.replace(/[:\-|\s]/g, ""))
}

function parseTableRow(line: string): string[] {
  const t = line.trim().replace(/^\|/, "").replace(/\|$/, "")
  return t.split("|").map((c) => c.trim())
}

function renderTextBlocks(blockText: string, keyPrefix: string): React.ReactNode[] {
  const lines = blockText.split(/\r?\n/)
  const nodes: React.ReactNode[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      i += 1
      continue
    }

    // Fenced code block
    if (trimmed.startsWith("```")) {
      const codeLines: string[] = []
      i += 1
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i])
        i += 1
      }
      if (i < lines.length) i += 1
      nodes.push(
        <pre
          key={`${keyPrefix}-code-${i}`}
          className="my-2 p-3 rounded-lg bg-[var(--bg-subtle)] border border-[var(--border-hairline)] overflow-x-auto whitespace-pre-wrap break-words max-w-full text-[0.86em] font-mono text-[var(--text-primary)]"
        >
          <code>{codeLines.join("\n")}</code>
        </pre>
      )
      continue
    }

    // Markdown table
    if (trimmed.startsWith("|") && i + 1 < lines.length && isTableSeparatorLine(lines[i + 1])) {
      const headers = parseTableRow(trimmed)
      i += 2
      const rows: string[][] = []
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(parseTableRow(lines[i]))
        i += 1
      }
      nodes.push(
        <div
          key={`${keyPrefix}-tbl-${i}`}
          className="my-3 overflow-x-auto max-w-full rounded-lg border border-[var(--border-hairline)]"
        >
          <table className="w-full text-left border-collapse text-[length:var(--ep-prose-size,16px)]">
            <thead className="bg-[var(--bg-subtle)] border-b border-[var(--border-hairline)]">
              <tr>
                {headers.map((h, hi) => (
                  <th key={hi} className="px-3 py-2 font-semibold text-[var(--text-primary)] whitespace-nowrap">
                    {renderInlineRich(h, `${keyPrefix}-th-${i}-${hi}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-hairline)]">
              {rows.map((r, ri) => (
                <tr key={ri} className="bg-[var(--bg-surface)]">
                  {headers.map((_, ci) => (
                    <td key={ci} className="px-3 py-2 text-[var(--text-secondary)]">
                      {renderInlineRich(r[ci] ?? "", `${keyPrefix}-td-${i}-${ri}-${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
      continue
    }

    // Headings
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const cls =
        level <= 2
          ? "text-[1.12em] font-bold text-[var(--text-primary)] mt-3 mb-1"
          : "text-[1.04em] font-semibold text-[var(--text-primary)] mt-2.5 mb-1"
      nodes.push(
        <div key={`${keyPrefix}-h-${i}`} className={cls}>
          {renderInlineRich(headingMatch[2], `${keyPrefix}-ht-${i}`)}
        </div>
      )
      i += 1
      continue
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = []
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""))
        i += 1
      }
      nodes.push(
        <ol key={`${keyPrefix}-ol-${i}`} className="list-decimal pl-5 my-1.5 space-y-1">
          {items.map((it, li) => (
            <li key={li}>{renderInlineRich(it, `${keyPrefix}-oli-${i}-${li}`)}</li>
          ))}
        </ol>
      )
      continue
    }

    // Unordered list
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = []
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""))
        i += 1
      }
      nodes.push(
        <ul key={`${keyPrefix}-ul-${i}`} className="list-disc pl-5 my-1.5 space-y-1">
          {items.map((it, li) => (
            <li key={li}>{renderInlineRich(it, `${keyPrefix}-uli-${i}-${li}`)}</li>
          ))}
        </ul>
      )
      continue
    }

    // Paragraph (accumulate consecutive plain lines)
    const paraLines: string[] = []
    while (i < lines.length) {
      const cur = lines[i].trim()
      if (
        !cur ||
        cur.startsWith("```") ||
        cur.startsWith("#") ||
        /^\d+\.\s+/.test(cur) ||
        /^[-*•]\s+/.test(cur) ||
        (cur.startsWith("|") && i + 1 < lines.length && isTableSeparatorLine(lines[i + 1]))
      ) {
        break
      }
      paraLines.push(lines[i])
      i += 1
    }
    if (paraLines.length > 0) {
      nodes.push(
        <p key={`${keyPrefix}-p-${i}`} className="my-1.5 leading-relaxed whitespace-pre-line">
          {renderInlineRich(paraLines.join("\n"), `${keyPrefix}-pt-${i}`)}
        </p>
      )
    }
  }
  return nodes
}

/**
 * Safely renders academic prose with local KaTeX math ($...$, $$...$$, \(...\), \[...\]),
 * Markdown tables, lists, headings, bold/italic, inline code, and fenced code blocks.
 * Never executes raw HTML or scripts.
 */
export const RichAcademicContent: React.FC<RichAcademicContentProps> = ({
  text,
  className = "",
  inline = false,
  mathMode = "auto",
}) => {
  if (!text) return null
  if (mathMode === "formula" && isBareLatexFormula(text)) {
    return (
      <span className={`inline-block overflow-x-auto max-w-full align-middle ${className}`}>
        <MathText tex={text.trim()} />
      </span>
    )
  }
  if (inline) {
    return <span className={className}>{renderInlineRich(text, "inl")}</span>
  }

  const segments = text.split(DISPLAY_BLOCK_RE)
  return (
    <div className={`space-y-1 ${className}`}>
      {segments.map((seg, idx) => {
        if (seg.startsWith("$$") && seg.endsWith("$$") && seg.length > 4) {
          return (
            <div key={`dm-${idx}`} className="overflow-x-auto max-w-full my-2 py-0.5">
              <MathText tex={seg.slice(2, -2).trim()} displayMode />
            </div>
          )
        }
        if (seg.startsWith("\\[") && seg.endsWith("\\]") && seg.length > 4) {
          return (
            <div key={`dm-${idx}`} className="overflow-x-auto max-w-full my-2 py-0.5">
              <MathText tex={seg.slice(2, -2).trim()} displayMode />
            </div>
          )
        }
        return <React.Fragment key={`blk-${idx}`}>{renderTextBlocks(seg, `b-${idx}`)}</React.Fragment>
      })}
    </div>
  )
}
