import { apiRequest } from "./client"

export type NoteType =
  | "detailed"
  | "short"
  | "exam_oriented"
  | "qa"
  | "definitions"
  | "formula_sheet"
  | "last_minute"
  | "custom"

export interface NoteSection {
  heading: string
  content: string
  subsections?: string[]
}

export interface NoteQAItem {
  question: string
  answer: string
  marks_weight?: string | null
}

export interface NoteDefinitionItem {
  term: string
  definition: string
  context_or_example?: string | null
}

export interface NoteFormulaItem {
  name: string
  formula: string
  variable_definitions?: string[]
  units_or_notes?: string | null
}

export interface StructuredNoteContent {
  title: string
  subtitle?: string | null
  summary: string
  note_type: NoteType
  sections: NoteSection[]
  qa_pairs: NoteQAItem[]
  definitions: NoteDefinitionItem[]
  formulas: NoteFormulaItem[]
  key_takeaways: string[]
  custom_notes_metadata?: string | null
}

export interface NoteGenerateRequest {
  note_type: NoteType
  unit_id: number
  topic_id?: number | null
  custom_instruction?: string | null
  force_regenerate?: boolean
}

export interface NoteUpdateRequest {
  title?: string
  content: StructuredNoteContent
}

export interface NoteRead {
  id: number
  student_id: number
  subject_id: number
  unit_id: number
  topic_id?: number | null
  note_type: NoteType
  title: string
  custom_instruction?: string | null
  content: StructuredNoteContent
  is_edited: boolean
  provenance?: string | null
  provider?: string | null
  model?: string | null
  created_at: string
  updated_at: string
  unit_title?: string | null
  topic_title?: string | null
  subject_name?: string | null
}

export interface NoteListItem {
  id: number
  subject_id: number
  unit_id: number
  topic_id?: number | null
  note_type: NoteType
  title: string
  custom_instruction?: string | null
  is_edited: boolean
  provenance?: string | null
  provider?: string | null
  model?: string | null
  created_at: string
  updated_at: string
  unit_title?: string | null
  topic_title?: string | null
}

export const notesApi = {
  generateNote: async (payload: NoteGenerateRequest): Promise<NoteRead> => {
    return apiRequest<NoteRead>("/notes/generate", {
      method: "POST",
      data: payload,
    })
  },

  getNote: async (noteId: number): Promise<NoteRead> => {
    return apiRequest<NoteRead>(`/notes/${noteId}`, {
      method: "GET",
    })
  },

  updateNote: async (noteId: number, payload: NoteUpdateRequest): Promise<NoteRead> => {
    return apiRequest<NoteRead>(`/notes/${noteId}`, {
      method: "PUT",
      data: payload,
    })
  },

  deleteNote: async (noteId: number): Promise<{ ok: boolean; message: string }> => {
    return apiRequest<{ ok: boolean; message: string }>(`/notes/${noteId}`, {
      method: "DELETE",
    })
  },

  listNotesForSubject: async (
    subjectId: number,
    params?: { unitId?: number; topicId?: number; noteType?: string }
  ): Promise<NoteListItem[]> => {
    const query = new URLSearchParams()
    if (params?.unitId) query.append("unit_id", params.unitId.toString())
    if (params?.topicId) query.append("topic_id", params.topicId.toString())
    if (params?.noteType) query.append("note_type", params.noteType)
    
    const qs = query.toString() ? `?${query.toString()}` : ""
    return apiRequest<NoteListItem[]>(`/notes/subject/${subjectId}${qs}`, {
      method: "GET",
    })
  },
}
