import React from "react"

interface BrandMarkProps {
  size?: number
  showWordmark?: boolean
}

/**
 * Concept A minimalist geometric brand mark for Acadex.
 */
export const BrandMark: React.FC<BrandMarkProps> = ({ size = 24, showWordmark = true }) => {
  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      <svg width={size} height={size} viewBox="0 0 64 64" fill="none" aria-hidden="true">
        <rect x="2" y="2" width="60" height="60" rx="14" fill="#172C29" />
        <path
          fillRule="evenodd"
          clipRule="evenodd"
          d="M32 15L46.5 49H39.8L36.8 41.4H27.2L24.2 49H17.5L32 15ZM29.2 35.8H34.8L32 27.9L29.2 35.8Z"
          fill="#A6DFCB"
        />
        <path
          d="M49.5 10L50.85 13.65L54.5 15L50.85 16.35L49.5 20L48.15 16.35L44.5 15L48.15 13.65L49.5 10Z"
          fill="#F2DDAE"
        />
      </svg>
      {showWordmark && (
        <span className="text-[15.5px] font-semibold tracking-tight text-[var(--text-primary)]">
          Acadex
        </span>
      )}
    </span>
  )
}
