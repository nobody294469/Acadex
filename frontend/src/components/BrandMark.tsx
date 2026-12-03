import React from "react"

interface BrandMarkProps {
  size?: number
  showWordmark?: boolean
}

/**
 * Restrained academic open-book & prism brand mark for ExamPrepAI.
 */
export const BrandMark: React.FC<BrandMarkProps> = ({ size = 22, showWordmark = true }) => {
  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M4 6.5C4 5.4 4.9 4.5 6 4.5H11.5V19.5H6C4.9 19.5 4 18.6 4 17.5V6.5Z"
          stroke="var(--accent-primary)"
          strokeWidth="1.9"
        />
        <path
          d="M20 6.5C20 5.4 19.1 4.5 18 4.5H12.5V19.5H18C19.1 19.5 20 18.6 20 17.5V6.5Z"
          stroke="var(--text-primary)"
          strokeWidth="1.9"
        />
        <circle cx="16.2" cy="9.5" r="1.4" fill="var(--accent-primary)" />
      </svg>
      {showWordmark && (
        <span className="text-[15.5px] font-semibold tracking-tight text-[var(--text-primary)]">
          ExamPrepAI
        </span>
      )}
    </span>
  )
}
