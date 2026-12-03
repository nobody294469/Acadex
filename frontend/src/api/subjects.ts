import { apiRequest } from "./client"
import { useAuthStore } from "@/stores/authStore"
import type {
  SubjectSummary,
  SubjectDetail,
  CreateSubjectInput,
  CreateUnitInput,
  CreateTopicInput,
  Unit,
  Topic,
  SyllabusExtractionResult,
  SyllabusConfirmInput,
  SubjectImportSyllabusInput,
  SubjectImportSyllabusResponse,
} from "@/types"

const BASE_URL = import.meta.env.VITE_API_URL || "/api"

export async function fetchSubjects(): Promise<SubjectSummary[]> {
  return apiRequest<SubjectSummary[]>("/subjects", { method: "GET" })
}

export async function fetchSubjectDetail(subjectId: number): Promise<SubjectDetail> {
  return apiRequest<SubjectDetail>(`/subjects/${subjectId}`, { method: "GET" })
}

export async function createSubject(input: CreateSubjectInput): Promise<SubjectSummary> {
  return apiRequest<SubjectSummary>("/subjects", {
    method: "POST",
    data: input,
  })
}

export async function updateSubject(
  subjectId: number,
  input: Partial<CreateSubjectInput>
): Promise<SubjectSummary> {
  return apiRequest<SubjectSummary>(`/subjects/${subjectId}`, {
    method: "PATCH",
    data: input,
  })
}

export async function deleteSubject(subjectId: number): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/subjects/${subjectId}`, {
    method: "DELETE",
  })
}

export async function extractSyllabusFromText(
  text: string,
  subjectName?: string,
  pageRange?: string
): Promise<SyllabusExtractionResult> {
  return apiRequest<SyllabusExtractionResult>("/subjects/extract-text", {
    method: "POST",
    data: {
      text,
      subject_name: subjectName || null,
      page_range: pageRange || null,
    },
  })
}

export async function extractSyllabusFromFile(
  file: File,
  subjectName?: string,
  pageRange?: string
): Promise<SyllabusExtractionResult> {
  const formData = new FormData()
  formData.append("file", file)
  if (subjectName) {
    formData.append("subject_name", subjectName)
  }
  if (pageRange) {
    formData.append("page_range", pageRange)
  }

  const token = useAuthStore.getState().token
  const headers: Record<string, string> = {}
  if (token) {
    headers["Authorization"] = `Bearer ${token}`
  }

  const response = await fetch(`${BASE_URL}/subjects/extract-file`, {
    method: "POST",
    headers,
    body: formData,
  })

  if (!response.ok) {
    let errorDetail = "Failed to extract syllabus from document."
    try {
      const errJson = await response.json()
      if (errJson.detail) {
        errorDetail =
          typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail)
      }
    } catch {
      errorDetail = response.statusText || errorDetail
    }
    throw new Error(errorDetail)
  }

  return response.json()
}

export async function confirmSubjectSyllabus(
  input: SyllabusConfirmInput
): Promise<SubjectDetail> {
  return apiRequest<SubjectDetail>("/subjects/confirm", {
    method: "POST",
    data: input,
  })
}

export async function importSyllabusIntoSubject(
  subjectId: number,
  input: SubjectImportSyllabusInput
): Promise<SubjectImportSyllabusResponse> {
  return apiRequest<SubjectImportSyllabusResponse>(`/subjects/${subjectId}/import-syllabus`, {
    method: "POST",
    data: input,
  })
}

// Units
export async function addUnit(subjectId: number, input: CreateUnitInput): Promise<Unit> {
  return apiRequest<Unit>(`/subjects/${subjectId}/units`, {
    method: "POST",
    data: input,
  })
}

export async function updateUnit(
  unitId: number,
  input: { title?: string; order?: number }
): Promise<Unit> {
  return apiRequest<Unit>(`/units/${unitId}`, {
    method: "PATCH",
    data: input,
  })
}

export async function reorderUnits(subjectId: number, unitIds: number[]): Promise<Unit[]> {
  return apiRequest<Unit[]>(`/subjects/${subjectId}/units/reorder`, {
    method: "PUT",
    data: { unit_ids: unitIds },
  })
}

export async function deleteUnit(unitId: number): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/units/${unitId}`, {
    method: "DELETE",
  })
}

// Topics
export async function addTopic(unitId: number, input: CreateTopicInput): Promise<Topic> {
  return apiRequest<Topic>(`/units/${unitId}/topics`, {
    method: "POST",
    data: input,
  })
}

export async function updateTopic(
  topicId: number,
  input: { title?: string; description?: string | null; order?: number }
): Promise<Topic> {
  return apiRequest<Topic>(`/topics/${topicId}`, {
    method: "PATCH",
    data: input,
  })
}

export async function reorderTopics(unitId: number, topicIds: number[]): Promise<Topic[]> {
  return apiRequest<Topic[]>(`/units/${unitId}/topics/reorder`, {
    method: "PUT",
    data: { topic_ids: topicIds },
  })
}

export async function moveTopic(
  topicId: number,
  targetUnitId: number,
  targetOrder?: number
): Promise<Topic> {
  return apiRequest<Topic>(`/topics/${topicId}/move`, {
    method: "POST",
    data: { target_unit_id: targetUnitId, target_order: targetOrder ?? null },
  })
}

export async function deleteTopic(topicId: number): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/topics/${topicId}`, {
    method: "DELETE",
  })
}
