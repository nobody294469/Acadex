import { useAuthStore } from "@/stores/authStore"

const BASE_URL = import.meta.env.VITE_API_URL || "/api"

interface RequestOptions extends RequestInit {
  data?: unknown;
}

export async function apiRequest<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const { data, headers: customHeaders, ...customOptions } = options
  const token = useAuthStore.getState().token

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(customHeaders as Record<string, string>),
  }

  if (token) {
    headers["Authorization"] = `Bearer ${token}`
  }

  const config: RequestInit = {
    ...customOptions,
    headers,
  }

  if (data !== undefined) {
    config.body = JSON.stringify(data)
  }

  const startTime = performance.now()
  const response = await fetch(`${BASE_URL}${endpoint}`, config)
  const totalFrontendDuration = (performance.now() - startTime) / 1000

  const backendTimeHeader = response.headers.get("X-Process-Time")
  if (import.meta.env.DEV && (endpoint.includes("/explain") || endpoint.includes("/generate") || endpoint.includes("/follow-up"))) {
    console.log(
      `[API Timing] ${config.method || "GET"} ${endpoint} | Total: ${totalFrontendDuration.toFixed(2)}s | Backend: ${backendTimeHeader || "N/A"}`
    )
  }

  if (response.status === 401) {
    useAuthStore.getState().clearAuth()
  }

  if (!response.ok) {
    let errorMessage = "An error occurred while communicating with the server."
    try {
      const errorData = await response.json()
      if (errorData.detail) {
        errorMessage = typeof errorData.detail === "string" 
          ? errorData.detail 
          : JSON.stringify(errorData.detail)
      }
    } catch {
      errorMessage = response.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return {} as T
  }

  return response.json()
}
