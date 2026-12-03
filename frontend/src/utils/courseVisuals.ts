import {
  Atom,
  BookOpen,
  Calculator,
  CircuitBoard,
  Code2,
  Cpu,
  Database,
  GitBranch,
  Globe,
  Layers,
  type LucideIcon,
} from "lucide-react"

export interface CourseVisualIdentity {
  icon: LucideIcon
  color: string
  softBg: string
  customEmoji: string | null
}

const PALETTE = [
  { color: "#526E60", softBg: "rgba(82, 110, 96, 0.13)" },
  { color: "#4C5F7A", softBg: "rgba(76, 95, 122, 0.13)" },
  { color: "#9C5D46", softBg: "rgba(156, 93, 70, 0.13)" },
  { color: "#685C80", softBg: "rgba(104, 92, 128, 0.13)" },
  { color: "#4B736E", softBg: "rgba(75, 115, 110, 0.13)" },
]

const CUSTOM_ICON_PREFIX = "examprep_course_icon_"

export function getCustomCourseEmoji(subjectId: number): string | null {
  if (typeof localStorage === "undefined") return null
  const val = localStorage.getItem(`${CUSTOM_ICON_PREFIX}${subjectId}`)
  return val && val.trim().length > 0 ? val.trim() : null
}

export function setCustomCourseEmoji(subjectId: number, emoji: string): void {
  if (typeof localStorage === "undefined") return
  const trimmed = emoji.trim()
  if (trimmed) {
    localStorage.setItem(`${CUSTOM_ICON_PREFIX}${subjectId}`, trimmed)
  } else {
    localStorage.removeItem(`${CUSTOM_ICON_PREFIX}${subjectId}`)
  }
}

export function getCourseVisualIdentity(
  subjectId: number,
  courseName: string
): CourseVisualIdentity {
  const lower = courseName.toLowerCase()
  let icon: LucideIcon = BookOpen

  if (/algorithm|dsa|data structure|graph|tree|automata|complexity/.test(lower)) {
    icon = GitBranch
  } else if (/operating|system|kernel|process|microprocessor|embedded|architecture/.test(lower)) {
    icon = Cpu
  } else if (/network|internet|web|cloud|communication|protocol|wireless/.test(lower)) {
    icon = Globe
  } else if (/database|sql|dbms|storage|data mining/.test(lower)) {
    icon = Database
  } else if (/circuit|vlsi|signal|digital|electronic|analog|control/.test(lower)) {
    icon = CircuitBoard
  } else if (/math|calculus|linear|algebra|probability|statistics|discrete/.test(lower)) {
    icon = Calculator
  } else if (/software|programming|compiler|code|object|java|python/.test(lower)) {
    icon = Code2
  } else if (/physics|chemistry|quantum|semiconductor|electromagnetic/.test(lower)) {
    icon = Atom
  } else if (/ai|machine|deep|neural|pattern|vision/.test(lower)) {
    icon = Layers
  }

  const palette = PALETTE[Math.abs(subjectId) % PALETTE.length]
  return {
    icon,
    color: palette.color,
    softBg: palette.softBg,
    customEmoji: getCustomCourseEmoji(subjectId),
  }
}
