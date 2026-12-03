import { apiRequest } from "./client"

export interface ActivityItem {
  id: string
  activity_type: string
  title: string
  description: string
  topic_id?: number | null
  topic_title?: string | null
  unit_title?: string | null
  timestamp: string
  badge: string
  badge_color: string
}

export interface SubjectActivityTimelineResponse {
  subject_id: number
  subject_name: string
  activities: ActivityItem[]
}

export async function fetchSubjectHistory(
  subjectId: number
): Promise<SubjectActivityTimelineResponse> {
  return apiRequest<SubjectActivityTimelineResponse>(`/subjects/${subjectId}/history`, {
    method: "GET",
  })
}
