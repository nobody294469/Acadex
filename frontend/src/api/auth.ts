import { apiRequest } from "./client"
import type { AuthResponse, Student } from "@/types"

export async function registerStudent(
  email: string,
  full_name: string,
  password: string,
  invite_code?: string,
  age_confirmed_18_plus: boolean = true
): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/register", {
    method: "POST",
    data: {
      email,
      full_name,
      password,
      invite_code: invite_code?.trim() || undefined,
      age_confirmed_18_plus,
    },
  })
}

export async function loginStudent(email: string, password: string): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/login", {
    method: "POST",
    data: { email, password },
  })
}

export async function fetchCurrentStudent(): Promise<Student> {
  return apiRequest<Student>("/auth/me", {
    method: "GET",
  })
}

export async function deleteMyAccount(): Promise<void> {
  return apiRequest<void>("/auth/account", {
    method: "DELETE",
  })
}
