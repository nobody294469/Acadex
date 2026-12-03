import { create } from "zustand"
import { persist } from "zustand/middleware"
import type { Student } from "@/types"
import { useUnitContextStore } from "./unitContextStore"

interface AuthState {
  token: string | null;
  student: Student | null;
  isAuthenticated: boolean;
  setAuth: (token: string, student: Student) => void;
  clearAuth: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      student: null,
      isAuthenticated: false,
      setAuth: (token: string, student: Student) =>
        set({ token, student, isAuthenticated: true }),
      clearAuth: () => {
        useUnitContextStore.getState().clearAllUnits()
        set({ token: null, student: null, isAuthenticated: false })
      },
    }),
    {
      name: "study-auth-storage",
    }
  )
)
