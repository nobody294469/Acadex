import React from "react"
import katex from "katex"
import "katex/dist/katex.min.css"

interface MathTextProps {
  tex: string
  displayMode?: boolean
  className?: string
}

export const MathText: React.FC<MathTextProps> = ({ tex, displayMode = false, className = "" }) => {
  let renderedHtml: string | null = null
  try {
    renderedHtml = katex.renderToString(tex, {
      displayMode,
      throwOnError: true,
      trust: false,
      strict: false,
    })
  } catch {
    renderedHtml = null
  }

  if (renderedHtml === null) {
    return (
      <code className={`font-mono text-xs px-1.5 py-0.5 rounded bg-amber-50 dark:bg-amber-950/50 text-amber-800 dark:text-amber-200 border border-amber-200 dark:border-amber-800 ${className}`}>
        {tex}
      </code>
    )
  }

  return (
    <span
      className={className}
      dangerouslySetInnerHTML={{ __html: renderedHtml }}
    />
  )
}
