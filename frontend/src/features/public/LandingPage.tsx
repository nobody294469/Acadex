import React from "react"
import { Link } from "react-router-dom"
import { BrandMark } from "@/components/BrandMark"
import {
  ArrowRight,
  BookOpen,
  Brain,
  ClipboardCheck,
  ExternalLink,
  FileSearch,
  MessageSquare,
  ShieldCheck,
} from "lucide-react"

const CAPABILITIES = [
  {
    icon: BookOpen,
    title: "Syllabus-Anchored Study",
    desc: "Organize courses into Units and Topics, generate structured Learn explanations and Notes, and track real coverage.",
  },
  {
    icon: FileSearch,
    title: "Source-Grounded Citations",
    desc: "Upload PDF, PPTX, and DOCX lecture materials with local FTS5/PostgreSQL search and clickable page/slide citations.",
  },
  {
    icon: MessageSquare,
    title: "Interactive Academic Assistant",
    desc: "Ask course-, unit-, topic-, or page-specific questions with bounded history and selective diagram analysis.",
  },
  {
    icon: ClipboardCheck,
    title: "Practice & Mistake Recovery",
    desc: "Take timed mock papers with rubric integrity, review Mistake Bank diagnostics, and target weak or unassessed topics.",
  },
  {
    icon: Brain,
    title: "Visual Revision Sheets",
    desc: "Condense units into formula sheets, architecture diagrams, and comparison tables rendered locally.",
  },
  {
    icon: ShieldCheck,
    title: "Private Student Workspaces",
    desc: "Each student account has isolated courses, uploaded documents, assessments, and optional encrypted BYOK keys.",
  },
]

export const LandingPage: React.FC = () => {
  return (
    <div
      className="min-h-screen flex flex-col"
      style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}
    >
      {/* Top Bar */}
      <header
        className="border-b px-4 sm:px-8 py-3.5 flex items-center justify-between gap-4"
        style={{ borderColor: "var(--border-hairline)", backgroundColor: "var(--bg-surface)" }}
      >
        <BrandMark size={26} />
        <nav className="flex items-center gap-3 text-xs sm:text-sm">
          <a
            href="https://github.com/nobody294469/Acadex"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <span>GitHub</span>
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
          <Link to="/login" className="ep-btn-secondary text-xs h-8 px-3">
            Sign In
          </Link>
          <Link to="/login?mode=register" className="ep-btn-primary text-xs h-8 px-3">
            Invite Register
          </Link>
        </nav>
      </header>

      {/* Hero */}
      <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-8 py-12 sm:py-16 space-y-14">
        <section className="max-w-3xl space-y-5">
          <div
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium border"
            style={{
              backgroundColor: "var(--accent-soft)",
              borderColor: "var(--border-hairline)",
              color: "var(--accent-primary)",
            }}
          >
            Invite-Based Academic Beta · Ages 18+ · ₹0 Free-Tier Architecture
          </div>
          <h1 className="text-3xl sm:text-5xl font-bold tracking-tight leading-tight">
            Acadex — Your personal academic workspace.
          </h1>
          <p className="text-base sm:text-lg leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            Combine syllabus-based learning, source-grounded studying from your professor&apos;s lecture slides,
            timed examination practice, visual revision, and personalized mistake recovery in one private workspace.
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link to="/login?mode=register" className="ep-btn-primary text-sm h-10 px-5">
              <span>Join with Invite Code</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link to="/login" className="ep-btn-secondary text-sm h-10 px-5">
              Sign In
            </Link>
          </div>
        </section>

        {/* Capabilities Grid */}
        <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {CAPABILITIES.map((cap) => {
            const Icon = cap.icon
            return (
              <div key={cap.title} className="ep-panel p-5 space-y-2">
                <div
                  className="inline-flex items-center justify-center w-9 h-9 rounded-lg"
                  style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
                >
                  <Icon className="h-4 w-4" />
                </div>
                <h2 className="text-sm font-semibold">{cap.title}</h2>
                <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {cap.desc}
                </p>
              </div>
            )
          })}
        </section>

        {/* Honest Beta & AI Availability Disclosure */}
        <section
          className="ep-panel p-5 sm:p-6 space-y-2.5"
          style={{ backgroundColor: "var(--bg-subtle)" }}
        >
          <h2 className="text-sm font-semibold">Honest Beta &amp; AI Availability Notice</h2>
          <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            Acadex operates strictly on free-tier infrastructure and free-tier AI quotas. Shared AI generation may be
            rate-limited or disabled by the administrator when capacity is reached, or you can attach your own free-tier
            provider key (encrypted server-side). Syllabus management, uploaded Study Materials, search, and saved notes
            remain accessible even when AI generation is unavailable.
          </p>
        </section>
      </main>

      {/* Footer */}
      <footer
        className="border-t px-4 sm:px-8 py-5 text-xs flex flex-wrap items-center justify-between gap-3"
        style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
      >
        <span>Acadex — Your personal academic workspace.</span>
        <div className="flex items-center gap-4">
          <Link to="/privacy" className="hover:underline">
            Provisional Privacy Notice
          </Link>
          <Link to="/terms" className="hover:underline">
            Acceptable Use Terms
          </Link>
          <a
            href="https://github.com/nobody294469/Acadex"
            target="_blank"
            rel="noreferrer"
            className="hover:underline"
          >
            GitHub
          </a>
        </div>
      </footer>
    </div>
  )
}
