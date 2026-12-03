import { create } from "zustand"

const STORAGE_KEY = "examprep_selected_units"

function loadStoredUnits(): Record<number, number> {
  if (typeof localStorage === "undefined") return {}
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as Record<number, number>) : {}
  } catch {
    return {}
  }
}

interface UnitContextState {
  selectedUnitBySubject: Record<number, number>
  setSelectedUnit: (subjectId: number, unitId: number | null) => void
  getSelectedUnit: (subjectId: number) => number | null
  clearAllUnits: () => void
}

export const useUnitContextStore = create<UnitContextState>((set, get) => ({
  selectedUnitBySubject: loadStoredUnits(),
  setSelectedUnit: (subjectId: number, unitId: number | null) => {
    set((state) => {
      const next = { ...state.selectedUnitBySubject }
      if (unitId === null) {
        delete next[subjectId]
      } else {
        next[subjectId] = unitId
      }
      if (typeof localStorage !== "undefined") {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
      }
      return { selectedUnitBySubject: next }
    })
  },
  getSelectedUnit: (subjectId: number) => {
    return get().selectedUnitBySubject[subjectId] ?? null
  },
  clearAllUnits: () => {
    if (typeof localStorage !== "undefined") {
      localStorage.removeItem(STORAGE_KEY)
    }
    set({ selectedUnitBySubject: {} })
  },
}))
