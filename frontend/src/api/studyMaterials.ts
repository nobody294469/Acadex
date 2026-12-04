import { apiRequest } from "./client"
import { useAuthStore } from "@/stores/authStore"

const BASE_URL = import.meta.env.VITE_API_URL || "/api"

export type GroundingMode = "syllabus_only" | "selected_sources" | "syllabus_plus_selected_sources"

export interface SourceCitation {
  citation_id: string
  material_id: number
  material_title: string
  original_filename?: string
  locator_type: string
  locator_number?: number | null
  locator_label: string
  passage_index: number
  heading?: string | null
  snippet?: string
  has_non_text_content?: boolean
  non_text_note?: string | null
  related_visual_locators?: { locator_label: string; locator_number: number; non_text_note?: string }[]
  source_available?: boolean
}

export type StudyMaterialResourceType =
  | "lecture_slides"
  | "lecture_notes"
  | "textbook_chapter"
  | "handout"
  | "lab_manual"
  | "reference_material"

export interface StudyMaterial {
  id: number
  subject_id: number
  unit_id: number | null
  topic_id: number | null
  title: string
  original_filename: string
  resource_type: StudyMaterialResourceType | string
  mime_type: string
  file_ext: string
  file_size_bytes: number
  content_hash: string
  processing_status: "pending" | "processing" | "ready" | "ready_with_warnings" | "failed" | string
  extraction_version: string
  page_or_slide_count: number
  passage_count: number
  non_text_count: number
  warnings: string[]
  error_message: string | null
  created_at: string
  updated_at: string
}

export interface StudyMaterialPassage {
  id: number
  material_id: number
  unit_id: number | null
  topic_id: number | null
  passage_index: number
  locator_type: "page" | "slide" | "section" | string
  locator_number: number | null
  locator_label: string
  heading: string | null
  content: string
  speaker_notes: string | null
  has_non_text_content: boolean
  non_text_note: string | null
  char_count: number
  estimated_tokens: number
}

export interface StudyMaterialBatchUploadResponse {
  uploaded: StudyMaterial[]
  errors: { filename: string; detail: string }[]
}

export interface StudyMaterialSearchHit {
  citation_id: string
  passage_id: number
  material_id: number
  material_title: string
  original_filename: string
  resource_type: string
  unit_id: number | null
  topic_id: number | null
  passage_index: number
  locator_type: string
  locator_number: number | null
  locator_label: string
  heading: string | null
  content: string
  speaker_notes: string | null
  has_non_text_content: boolean
  non_text_note: string | null
  estimated_tokens: number
  score: number
}

export interface StudyMaterialSearchResponse {
  query: string
  retrieval_engine: string
  results: StudyMaterialSearchHit[]
  total_estimated_tokens: number
  sufficient_evidence: boolean
  insufficiency_reason: string | null
}

async function parseFetchError(res: Response): Promise<string> {
  try {
    const data = await res.json()
    if (data?.detail) {
      return typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)
    }
  } catch {
    // ignore json parse failure
  }
  return res.statusText || "Request failed"
}

export const studyMaterialsApi = {
  list: (subjectId: number): Promise<StudyMaterial[]> =>
    apiRequest<StudyMaterial[]>(`/subjects/${subjectId}/study-materials`),

  upload: async (
    subjectId: number,
    files: File[],
    opts: {
      title?: string
      resourceType?: string
      unitId?: number | null
      topicId?: number | null
    } = {}
  ): Promise<StudyMaterialBatchUploadResponse> => {
    const form = new FormData()
    files.forEach((f) => form.append("files", f))
    if (opts.title && opts.title.trim()) form.append("title", opts.title.trim())
    if (opts.resourceType) form.append("resource_type", opts.resourceType)
    if (opts.unitId != null) form.append("unit_id", String(opts.unitId))
    if (opts.topicId != null) form.append("topic_id", String(opts.topicId))

    const token = useAuthStore.getState().token
    const res = await fetch(`${BASE_URL}/subjects/${subjectId}/study-materials`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    })
    if (res.status === 401) useAuthStore.getState().clearAuth()
    if (!res.ok) {
      throw new Error(await parseFetchError(res))
    }
    return res.json()
  },

  getPassages: (materialId: number): Promise<StudyMaterialPassage[]> =>
    apiRequest<StudyMaterialPassage[]>(`/study-materials/${materialId}/passages`),

  update: (
    materialId: number,
    payload: {
      title?: string
      resource_type?: string
      unit_id?: number | null
      topic_id?: number | null
      clear_unit?: boolean
      clear_topic?: boolean
    }
  ): Promise<StudyMaterial> =>
    apiRequest<StudyMaterial>(`/study-materials/${materialId}`, {
      method: "PATCH",
      data: payload,
    }),

  reindex: (materialId: number): Promise<StudyMaterial> =>
    apiRequest<StudyMaterial>(`/study-materials/${materialId}/reindex`, {
      method: "POST",
    }),

  delete: (materialId: number): Promise<{ ok: boolean }> =>
    apiRequest<{ ok: boolean }>(`/study-materials/${materialId}`, {
      method: "DELETE",
    }),

  search: (
    subjectId: number,
    payload: {
      query: string
      material_ids?: number[] | null
      unit_id?: number | null
      topic_id?: number | null
      strict_unit_filter?: boolean
      limit?: number
    }
  ): Promise<StudyMaterialSearchResponse> =>
    apiRequest<StudyMaterialSearchResponse>(`/subjects/${subjectId}/study-materials/search`, {
      method: "POST",
      data: payload,
    }),

  openOrDownloadFile: async (material: StudyMaterial, download: boolean): Promise<void> => {
    const token = useAuthStore.getState().token
    const res = await fetch(
      `${BASE_URL}/study-materials/${material.id}/file?download=${download ? "true" : "false"}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }
    )
    if (!res.ok) {
      throw new Error(await parseFetchError(res))
    }
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    if (download) {
      const a = document.createElement("a")
      a.href = url
      a.download = material.original_filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 5000)
    } else {
      window.open(url, "_blank", "noopener,noreferrer")
      setTimeout(() => URL.revokeObjectURL(url), 60000)
    }
  },
}
