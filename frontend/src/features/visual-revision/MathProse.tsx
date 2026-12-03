import React from "react"
import { RichAcademicContent } from "../../components/RichAcademicContent"

interface MathProseProps {
  text: string
  className?: string
}

/**
 * Safely renders mixed academic prose and inline/display LaTeX ($...$, $$...$$, \(...\)).
 * Falls back conservatively to readable text if delimiters are missing or malformed.
 */
export const MathProse: React.FC<MathProseProps> = ({ text, className = "" }) => {
  if (!text) return null
  return <RichAcademicContent text={text} className={`whitespace-pre-line ${className}`} inline />
}
