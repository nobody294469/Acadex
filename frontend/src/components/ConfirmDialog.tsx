import React from "react"
import { AlertTriangle, Loader2, X } from "lucide-react"

interface ConfirmDialogProps {
  open: boolean
  title: string
  resourceName: string
  description: string
  impactNote?: string
  confirmLabel?: string
  cancelLabel?: string
  isPending?: boolean
  onConfirm: () => void
  onCancel: () => void
}

export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  open,
  title,
  resourceName,
  description,
  impactNote,
  confirmLabel = "Delete Permanently",
  cancelLabel = "Cancel",
  isPending = false,
  onConfirm,
  onCancel,
}) => {
  if (!open) return null

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div
        className="ep-panel w-full max-w-md p-5 sm:p-6 space-y-4"
        style={{ backgroundColor: "var(--bg-elevated)" }}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-red-500/12 text-[var(--status-danger)] flex items-center justify-center shrink-0">
              <AlertTriangle className="h-4.5 w-4.5" />
            </div>
            <div>
              <h3
                id="confirm-dialog-title"
                className="text-sm sm:text-base font-semibold text-[var(--text-primary)]"
              >
                {title}
              </h3>
              <p className="text-xs font-medium text-[var(--text-secondary)] truncate max-w-[260px]">
                {resourceName}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onCancel}
            disabled={isPending}
            aria-label="Close dialog"
            className="p-1 rounded text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-xs text-[var(--text-secondary)] leading-relaxed">{description}</p>

        {impactNote && (
          <div className="rounded-lg border border-red-500/25 bg-red-500/8 px-3 py-2 text-[11px] text-[var(--status-danger)] leading-relaxed">
            {impactNote}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onCancel}
            disabled={isPending}
            className="ep-btn-secondary text-xs"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={isPending}
            className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold text-white transition disabled:opacity-50"
            style={{ backgroundColor: "var(--status-danger)" }}
          >
            {isPending && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            <span>{isPending ? "Deleting..." : confirmLabel}</span>
          </button>
        </div>
      </div>
    </div>
  )
}
