export interface Student {
  id: number;
  email: string;
  full_name: string;
  is_admin?: boolean;
  is_suspended?: boolean;
  age_verified_18_plus?: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  student: Student;
}

export interface Topic {
  id: number;
  unit_id: number;
  title: string;
  description?: string | null;
  order: number;
  created_at: string;
}

export interface Unit {
  id: number;
  subject_id: number;
  title: string;
  order: number;
  created_at: string;
  topics: Topic[];
}

export interface SupplementarySection {
  section_type: string;
  title: string;
  items: string[];
  source_page?: number | null;
}

export interface DetectedSubjectSection {
  subject_name: string;
  course_code?: string | null;
  start_page?: number | null;
  end_page?: number | null;
  excerpt: string;
  raw_text: string;
}

export interface SubjectSummary {
  id: number;
  student_id: number;
  name: string;
  course_code?: string | null;
  description?: string | null;
  created_at: string;
  updated_at: string;
  unit_count: number;
  topic_count: number;
}

export interface SubjectDetail {
  id: number;
  student_id: number;
  name: string;
  course_code?: string | null;
  description?: string | null;
  created_at: string;
  updated_at: string;
  units: Unit[];
  supplementary_sections?: SupplementarySection[];
}

export interface CreateSubjectInput {
  name: string;
  course_code?: string;
  description?: string;
}

export interface CreateUnitInput {
  title: string;
  order?: number;
}

export interface CreateTopicInput {
  title: string;
  description?: string;
  order?: number;
}

export interface ExtractedTopic {
  title: string;
  order: number;
  description?: string | null;
  subtopics?: string[];
  source_page?: number | null;
  source_excerpt?: string | null;
  uncertain?: boolean;
}

export interface ExtractedUnit {
  title: string;
  order: number;
  teaching_hours?: string | null;
  source_page?: number | null;
  uncertain?: boolean;
  topics: ExtractedTopic[];
}

export interface SyllabusExtractionResult {
  subject_name?: string | null;
  course_code?: string | null;
  description?: string | null;
  teaching_hours?: string | null;
  units: ExtractedUnit[];
  supplementary_sections?: SupplementarySection[];
  detected_subjects?: DetectedSubjectSection[];
  warnings?: string[];
  is_mock?: boolean;
}

export interface SyllabusConfirmInput {
  name: string;
  course_code?: string | null;
  description?: string | null;
  units: {
    title: string;
    order: number;
    topics: {
      title: string;
      description?: string | null;
      order: number;
    }[];
  }[];
  supplementary_sections?: SupplementarySection[];
}

export interface SubjectImportSyllabusInput {
  mode: "merge" | "replace";
  units: {
    title: string;
    order: number;
    topics: {
      title: string;
      description?: string | null;
      order: number;
    }[];
  }[];
  supplementary_sections?: SupplementarySection[] | null;
}

export interface SubjectImportSyllabusResponse {
  subject: SubjectDetail;
  added_units: number;
  added_topics: number;
  skipped_duplicates: number;
}

export interface DraftTopic {
  id: string;
  title: string;
  description?: string;
  source_page?: number | null;
  source_excerpt?: string | null;
  uncertain?: boolean;
}

export interface DraftUnit {
  id: string;
  title: string;
  teaching_hours?: string | null;
  source_page?: number | null;
  uncertain?: boolean;
  topics: DraftTopic[];
}
