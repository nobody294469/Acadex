import React, { useRef, useState } from "react"
import { Upload, FileText, X, RefreshCw, AlertCircle, Loader2 } from "lucide-react"

interface DocumentUploadProps {
  selectedFile: File | null
  onFileSelect: (file: File | null) => void
  accept?: string
  maxSizeBytes?: number
  disabled?: boolean
  isUploading?: boolean
  progressLabel?: string
  helperText?: string
  inputId?: string
}

const DEFAULT_ACCEPT =
  ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
const DEFAULT_MAX_BYTES = 10 * 1024 * 1024

export const DocumentUpload: React.FC<DocumentUploadProps> = ({
  selectedFile,
  onFileSelect,
  accept = DEFAULT_ACCEPT,
  maxSizeBytes = DEFAULT_MAX_BYTES,
  disabled = false,
  isUploading = false,
  progressLabel,
  helperText = "PDF or Word (.docx) up to 10 MB. Text layer required.",
  inputId = "document-upload-input",
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [validationError, setValidationError] = useState<string | null>(null)

  const validateAndAccept = (files: FileList | null) => {
    setValidationError(null)
    if (!files || files.length === 0) return

    if (files.length > 1) {
      setValidationError("Please upload one file at a time.")
      return
    }

    const file = files[0]
    const lower = file.name.toLowerCase()
    const validExt = lower.endsWith(".pdf") || lower.endsWith(".docx")
    if (!validExt) {
      setValidationError(
        `Unsupported file type for "${file.name}". Only PDF (.pdf) and Word (.docx) files are supported.`
      )
      return
    }

    if (file.size === 0) {
      setValidationError(`"${file.name}" is empty (0 bytes). Please choose a valid document.`)
      return
    }

    if (file.size > maxSizeBytes) {
      const mb = Math.round(maxSizeBytes / (1024 * 1024))
      setValidationError(`"${file.name}" exceeds the ${mb} MB size limit.`)
      return
    }

    onFileSelect(file)
  }

  const handleDragEnter = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (!disabled && !isUploading) setIsDragging(true)
  }

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (!disabled && !isUploading) setIsDragging(true)
  }

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
    if (disabled || isUploading) return
    validateAndAccept(e.dataTransfer.files)
  }

  const openPicker = () => {
    if (disabled || isUploading) return
    inputRef.current?.click()
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault()
      openPicker()
    }
  }

  return (
    <div className="space-y-2.5">
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept={accept}
        disabled={disabled || isUploading}
        className="sr-only"
        onChange={(e) => {
          validateAndAccept(e.target.files)
          e.target.value = ""
        }}
      />

      {!selectedFile ? (
        <div
          role="button"
          tabIndex={disabled || isUploading ? -1 : 0}
          aria-label="Upload syllabus document"
          onClick={openPicker}
          onKeyDown={handleKeyDown}
          onDragEnter={handleDragEnter}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`rounded-xl border-2 border-dashed p-6 text-center transition cursor-pointer focus-visible:outline-none ${
            isDragging
              ? "border-[var(--accent-primary)] bg-[var(--accent-soft)]"
              : "border-[var(--border-strong)] bg-[var(--bg-subtle)]/50 hover:border-[var(--accent-primary)]"
          } ${disabled || isUploading ? "opacity-60 cursor-not-allowed" : ""}`}
        >
          <Upload
            className={`h-8 w-8 mx-auto mb-2 ${
              isDragging ? "text-[var(--accent-primary)]" : "text-[var(--text-muted)]"
            }`}
          />
          <p className="text-xs">
            <span className="font-semibold text-[var(--accent-primary)] hover:underline">
              Click to browse
            </span>
            <span className="text-[var(--text-secondary)]"> or drag and drop your file here</span>
          </p>
          <p className="text-[11px] text-[var(--text-muted)] mt-1">{helperText}</p>
        </div>
      ) : (
        <div
          onDragEnter={handleDragEnter}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`ep-panel p-3.5 flex items-center justify-between gap-3 ${
            isDragging ? "border-[var(--accent-primary)] bg-[var(--accent-soft)]" : ""
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="h-9 w-9 rounded-lg bg-[var(--accent-soft)] text-[var(--accent-primary)] flex items-center justify-center shrink-0">
              {isUploading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <FileText className="h-4 w-4" />
              )}
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold text-[var(--text-primary)] truncate">
                {selectedFile.name}
              </div>
              <div className="text-[11px] text-[var(--text-muted)] tabular-nums">
                {(selectedFile.size / 1024).toFixed(1)} KB
                {isUploading && progressLabel ? ` · ${progressLabel}` : ""}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={openPicker}
              disabled={disabled || isUploading}
              className="ep-btn-secondary px-2.5 py-1 text-[11px] inline-flex items-center gap-1"
            >
              <RefreshCw className="h-3 w-3" />
              <span>Replace</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setValidationError(null)
                onFileSelect(null)
              }}
              disabled={disabled || isUploading}
              aria-label="Remove selected file"
              className="ep-btn-secondary px-2 py-1 text-[11px] text-[var(--status-danger)] inline-flex items-center gap-1"
            >
              <X className="h-3 w-3" />
              <span>Remove</span>
            </button>
          </div>
        </div>
      )}

      {validationError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-[var(--status-danger)]"
        >
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{validationError}</span>
        </div>
      )}
    </div>
  )
}
