import { create } from "zustand"

export type ThemeMode = "light" | "dark" | "system"
export type AppearancePreset = "parchment" | "midnight" | "forest" | "sepia" | "lavender"

interface ThemeState {
  theme: ThemeMode
  setTheme: (theme: ThemeMode) => void
  appearancePreset: AppearancePreset
  setAppearancePreset: (preset: AppearancePreset) => void
  readingFontSize: number
  setReadingFontSize: (size: number) => void
  readingSerif: boolean
  setReadingSerif: (serif: boolean) => void
  sidebarCollapsed: boolean
  setSidebarCollapsed: (collapsed: boolean) => void
}

const STORAGE_KEY = "examprep_theme"
const PRESET_KEY = "examprep_appearance_preset"
const READING_SIZE_KEY = "examprep_reading_size"
const SERIF_KEY = "examprep_reading_serif"
const SIDEBAR_KEY = "examprep_sidebar_collapsed"

const LIGHT_PRESETS: AppearancePreset[] = ["parchment", "forest", "sepia", "lavender"]
const DEFAULT_READING_SIZE = 18

function clampReadingSize(size: number): number {
  if (!Number.isFinite(size)) return DEFAULT_READING_SIZE
  return Math.min(22, Math.max(16, Math.round(size)))
}

function applyAppearance(theme: ThemeMode, preset: AppearancePreset) {
  if (typeof document === "undefined") return
  const root = document.documentElement
  const isDark =
    theme === "dark" ||
    (theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches)

  if (isDark) {
    root.classList.add("dark")
    root.setAttribute("data-appearance", "midnight")
  } else {
    root.classList.remove("dark")
    const lightPreset = LIGHT_PRESETS.includes(preset) ? preset : "parchment"
    root.setAttribute("data-appearance", lightPreset)
  }
}

function applyReadingSize(size: number) {
  if (typeof document === "undefined") return
  document.documentElement.style.setProperty("--ep-prose-size", `${clampReadingSize(size)}px`)
}

function applySerif(serif: boolean) {
  if (typeof document === "undefined") return
  if (serif) {
    document.documentElement.classList.add("reading-serif")
  } else {
    document.documentElement.classList.remove("reading-serif")
  }
}

const stored = (typeof localStorage !== "undefined" && (localStorage.getItem(STORAGE_KEY) as ThemeMode)) || "system"
const storedPresetRaw =
  typeof localStorage !== "undefined" ? (localStorage.getItem(PRESET_KEY) as AppearancePreset | null) : null
const storedPreset: AppearancePreset =
  storedPresetRaw && ["parchment", "midnight", "forest", "sepia", "lavender"].includes(storedPresetRaw)
    ? storedPresetRaw
    : stored === "dark"
      ? "midnight"
      : "parchment"
const storedReadingSizeRaw =
  typeof localStorage !== "undefined" ? Number(localStorage.getItem(READING_SIZE_KEY)) : DEFAULT_READING_SIZE
const storedReadingSize = clampReadingSize(storedReadingSizeRaw || DEFAULT_READING_SIZE)
const storedSerif = typeof localStorage !== "undefined" && localStorage.getItem(SERIF_KEY) === "true"
const storedCollapsed = typeof localStorage !== "undefined" && localStorage.getItem(SIDEBAR_KEY) === "true"

applyAppearance(stored, storedPreset)
applyReadingSize(storedReadingSize)
applySerif(storedSerif)

if (typeof window !== "undefined") {
  const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)")
  mediaQuery.addEventListener("change", () => {
    const currentTheme = (localStorage.getItem(STORAGE_KEY) as ThemeMode) || "system"
    const currentPreset = (localStorage.getItem(PRESET_KEY) as AppearancePreset) || "parchment"
    if (currentTheme === "system") {
      applyAppearance("system", currentPreset)
    }
  })
}

export const useThemeStore = create<ThemeState>((set, get) => ({
  theme: stored,
  setTheme: (theme: ThemeMode) => {
    localStorage.setItem(STORAGE_KEY, theme)
    let nextPreset = get().appearancePreset
    if (theme === "dark") {
      nextPreset = "midnight"
    } else if (theme === "light" && nextPreset === "midnight") {
      nextPreset = "parchment"
    }
    localStorage.setItem(PRESET_KEY, nextPreset)
    applyAppearance(theme, nextPreset)
    set({ theme, appearancePreset: nextPreset })
  },
  appearancePreset: storedPreset,
  setAppearancePreset: (preset: AppearancePreset) => {
    const nextTheme: ThemeMode = preset === "midnight" ? "dark" : "light"
    localStorage.setItem(PRESET_KEY, preset)
    localStorage.setItem(STORAGE_KEY, nextTheme)
    applyAppearance(nextTheme, preset)
    set({ appearancePreset: preset, theme: nextTheme })
  },
  readingFontSize: storedReadingSize,
  setReadingFontSize: (size: number) => {
    const clamped = clampReadingSize(size)
    localStorage.setItem(READING_SIZE_KEY, String(clamped))
    applyReadingSize(clamped)
    set({ readingFontSize: clamped })
  },
  readingSerif: storedSerif,
  setReadingSerif: (readingSerif: boolean) => {
    localStorage.setItem(SERIF_KEY, String(readingSerif))
    applySerif(readingSerif)
    set({ readingSerif })
  },
  sidebarCollapsed: storedCollapsed,
  setSidebarCollapsed: (sidebarCollapsed: boolean) => {
    localStorage.setItem(SIDEBAR_KEY, String(sidebarCollapsed))
    set({ sidebarCollapsed })
  },
}))
