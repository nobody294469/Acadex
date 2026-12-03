import React from "react"
import { getCourseVisualIdentity } from "@/utils/courseVisuals"

interface CourseIconProps {
  subjectId: number
  courseName: string
  size?: "sm" | "lg"
}

export const CourseIcon: React.FC<CourseIconProps> = ({
  subjectId,
  courseName,
  size = "sm",
}) => {
  const { icon: Icon, color, softBg, customEmoji } = getCourseVisualIdentity(
    subjectId,
    courseName
  )

  const boxClass =
    size === "lg"
      ? "h-10 w-10 rounded-[10px] text-[19px]"
      : "h-6 w-6 rounded-[6px] text-[13px]"

  return (
    <span
      className={`inline-flex items-center justify-center shrink-0 ${boxClass}`}
      style={{ backgroundColor: softBg, color }}
      aria-hidden="true"
    >
      {customEmoji ? (
        <span>{customEmoji}</span>
      ) : (
        <Icon className={size === "lg" ? "h-5 w-5" : "h-3.5 w-3.5"} />
      )}
    </span>
  )
}
