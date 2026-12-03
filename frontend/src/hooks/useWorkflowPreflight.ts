import { useQuery } from "@tanstack/react-query"
import { apiRequest } from "@/api/client"

export interface WorkflowEntry {
  status: string
  can_generate: boolean
  reason: string
}

interface AIQuotaLite {
  workflow_availability?: Record<string, WorkflowEntry>
}

export function useWorkflowPreflight(workflow: "learn" | "notes" | "revision" | "practice" | "exam_resources") {
  const { data } = useQuery({
    queryKey: ["ai-quota"],
    queryFn: () => apiRequest<AIQuotaLite>("/system/ai-quota"),
    staleTime: 15_000,
  })
  const entry = data?.workflow_availability?.[workflow]
  return {
    canGenerate: entry ? entry.can_generate : true,
    status: entry?.status ?? "available",
    reason: entry?.reason ?? "",
  }
}
