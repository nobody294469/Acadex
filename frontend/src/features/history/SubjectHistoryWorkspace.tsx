import React, { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import type { SubjectDetail } from "@/types"
import { fetchSubjectHistory, type ActivityItem } from "@/api/history"
import {
 Clock,
 BookOpen,
 FileText,
 Award,
 Sparkles,
 Calendar,
} from "lucide-react"

interface SubjectHistoryWorkspaceProps {
 subject: SubjectDetail
 onNavigateToLearn?: (topicId: number) => void
 onNavigateToNotes?: (topicId: number) => void
 onNavigateToRevision?: (topicId: number) => void
}

export const SubjectHistoryWorkspace: React.FC<SubjectHistoryWorkspaceProps> = ({
 subject,
 onNavigateToLearn,
 onNavigateToNotes,
 onNavigateToRevision,
}) => {
 const [filterType, setFilterType] = useState<string>("all")

 const {
 data: historyData,
 isLoading,
 error,
 } = useQuery({
 queryKey: ["subject-history", subject.id],
 queryFn: () => fetchSubjectHistory(subject.id),
 })

 const activities = historyData?.activities || []

 const filteredActivities = activities.filter((act) => {
 if (filterType === "all") return true
 return act.activity_type === filterType
 })

 // Group activities by date bucket (Today, Yesterday, Earlier)
 const groupActivitiesByDate = (items: ActivityItem[]) => {
 const today = new Date()
 today.setHours(0, 0, 0, 0)
 const yesterday = new Date(today)
 yesterday.setDate(yesterday.getDate() - 1)

 const groups: { label: string; items: ActivityItem[] }[] = [
 { label: "Today", items: [] },
 { label: "Yesterday", items: [] },
 { label: "Earlier", items: [] },
 ]

 items.forEach((item) => {
 const itemDate = new Date(item.timestamp)
 const itemDateMidnight = new Date(itemDate)
 itemDateMidnight.setHours(0, 0, 0, 0)

 if (itemDateMidnight.getTime() === today.getTime()) {
 groups[0].items.push(item)
 } else if (itemDateMidnight.getTime() === yesterday.getTime()) {
 groups[1].items.push(item)
 } else {
 groups[2].items.push(item)
 }
 })

 return groups.filter((g) => g.items.length > 0)
 }

 const grouped = groupActivitiesByDate(filteredActivities)

 const getActivityIcon = (type: string) => {
 switch (type) {
 case "test":
 return <Award className="h-4 w-4 text-purple-500" />
 case "revision":
 return <Sparkles className="h-4 w-4 text-emerald-500" />
 case "notes":
 return <FileText className="h-4 w-4 text-amber-500" />
 case "learn":
 default:
 return <BookOpen className="h-4 w-4 text-[var(--accent-primary)]" />
 }
 }

 const getBadgeStyle = (badgeColor: string) => {
 switch (badgeColor) {
 case "purple":
 return "bg-purple-100 text-purple-800 dark:bg-purple-950/80 dark:text-purple-300 border-purple-200 dark:border-purple-800"
 case "emerald":
 return "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800"
 case "amber":
 return "bg-amber-100 text-amber-800 dark:bg-amber-950/80 dark:text-amber-300 border-amber-200 dark:border-amber-800"
 case "blue":
 default:
 return "bg-[var(--accent-soft)] text-[var(--accent-primary)] border-[var(--accent-primary)]/30"
 }
 }

 return (
 <div className="space-y-6 max-w-4xl mx-auto pb-16">
 {/* Header */}
 <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[var(--border-hairline)] pb-4">
 <div>
 <h2 className="text-xl font-bold text-[var(--text-primary)] tracking-tight flex items-center gap-2">
 <Clock className="h-5 w-5 text-[var(--accent-primary)]" />
 <span>Activity Timeline</span>
 </h2>
 <p className="text-xs text-[var(--text-muted)] mt-1">
 Chronological academic log answering "What have I been studying and practicing?"
 </p>
 </div>

 {/* Filter Pills */}
 <div className="flex items-center gap-1.5 overflow-x-auto">
 {[
 { id: "all", label: "All Activity" },
 { id: "test", label: "Tests" },
 { id: "revision", label: "Revision" },
 { id: "learn", label: "Learn" },
 { id: "notes", label: "Notes" },
 ].map((f) => (
 <button
 key={f.id}
 onClick={() => setFilterType(f.id)}
 className={`px-2.5 py-1 rounded-md text-xs font-semibold transition ${
 filterType === f.id
 ? "bg-[var(--accent-primary)] text-[var(--accent-ink)] shadow-xs"
 : "bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
 }`}
 >
 {f.label}
 </button>
 ))}
 </div>
 </div>

 {isLoading ? (
 <div className="py-12 text-center animate-pulse space-y-3">
 <div className="h-6 w-48 bg-[var(--bg-hover)] rounded mx-auto" />
 <div className="h-20 bg-[var(--bg-subtle)] dark:bg-[var(--bg-surface)] rounded-xl" />
 <div className="h-20 bg-[var(--bg-subtle)] dark:bg-[var(--bg-surface)] rounded-xl" />
 </div>
 ) : error ? (
 <div className="p-6 rounded-xl border border-red-200 dark:border-red-900/40 bg-red-50 dark:bg-red-950/20 text-center text-xs text-red-600 dark:text-red-400">
 Failed to load study activity history.
 </div>
 ) : activities.length === 0 ? (
 <div className="p-12 text-center rounded-xl border-2 border-dashed border-[var(--border-hairline)] text-[var(--text-muted)]">
 <Calendar className="h-8 w-8 mx-auto mb-2 opacity-50" />
 <p className="text-sm font-semibold text-[var(--text-primary)]">
 No activity recorded yet
 </p>
 <p className="text-xs text-[var(--text-muted)] mt-1">
 Study topics in Learn, generate Notes, take Tests, or complete Revision sessions to see your progress here.
 </p>
 </div>
 ) : (
 <div className="space-y-8">
 {grouped.map((group) => (
 <div key={group.label} className="space-y-3">
 <div className="sticky top-0 z-10 py-1 bg-[var(--bg-subtle)]/90 dark:bg-slate-950/90 backdrop-blur-xs flex items-center gap-2">
 <span className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)]">
 {group.label}
 </span>
 <div className="flex-1 h-px bg-[var(--bg-hover)]" />
 </div>

 <div className="space-y-2.5">
 {group.items.map((act) => (
 <div
 key={act.id}
 className="p-3.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] flex items-start justify-between gap-3 shadow-xs hover:border-[var(--border-strong)] dark:hover:border-slate-700 transition"
 >
 <div className="flex items-start gap-3">
 <div className="mt-0.5 p-2 rounded-lg bg-[var(--bg-subtle)] shrink-0">
 {getActivityIcon(act.activity_type)}
 </div>

 <div className="space-y-1">
 <div className="flex flex-wrap items-center gap-2">
 <span className="text-xs sm:text-sm font-bold text-[var(--text-primary)]">
 {act.title}
 </span>
 <span
 className={`px-1.5 py-0.2 rounded text-[10px] font-semibold border ${getBadgeStyle(
 act.badge_color
 )}`}
 >
 {act.badge}
 </span>
 </div>

 <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
 {act.description}
 </p>

 {(act.topic_title || act.unit_title) && (
 <div className="flex items-center gap-2 text-[11px] text-[var(--text-muted)] pt-0.5">
 {act.unit_title && <span>{act.unit_title}</span>}
 {act.unit_title && act.topic_title && <span>•</span>}
 {act.topic_title && (
 <span className="text-[var(--text-secondary)] font-medium">
 {act.topic_title}
 </span>
 )}
 </div>
 )}

 {act.topic_id && (
 <div className="flex items-center gap-2 pt-1.5">
 {onNavigateToLearn && (
 <button
 onClick={() => onNavigateToLearn(act.topic_id!)}
 className="text-[11px] font-semibold text-[var(--accent-primary)] hover:underline"
 >
 Learn
 </button>
 )}
 {onNavigateToNotes && (
 <button
 onClick={() => onNavigateToNotes(act.topic_id!)}
 className="text-[11px] font-semibold text-amber-600 dark:text-amber-400 hover:underline"
 >
 Notes
 </button>
 )}
 {onNavigateToRevision && (
 <button
 onClick={() => onNavigateToRevision(act.topic_id!)}
 className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400 hover:underline"
 >
 Revise
 </button>
 )}
 </div>
 )}
 </div>
 </div>

 <div className="text-right shrink-0">
 <span className="text-[11px] text-[var(--text-muted)]">
 {new Date(act.timestamp).toLocaleTimeString([], {
 hour: "2-digit",
 minute: "2-digit",
 })}
 </span>
 </div>
 </div>
 ))}
 </div>
 </div>
 ))}
 </div>
 )}
 </div>
 )
}
