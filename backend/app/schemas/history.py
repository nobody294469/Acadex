from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class ActivityItem(BaseModel):
    id: str
    activity_type: str  # test_completed, revised_topic, studied_topic, generated_notes
    title: str
    description: str
    topic_id: Optional[int] = None
    topic_title: Optional[str] = None
    unit_title: Optional[str] = None
    timestamp: datetime
    badge: str
    badge_color: str  # blue, purple, amber, emerald


class SubjectActivityTimelineResponse(BaseModel):
    subject_id: int
    subject_name: str
    activities: List[ActivityItem] = Field(default_factory=list)
