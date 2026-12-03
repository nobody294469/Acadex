import React from "react"
import type { DiagramEdge, DiagramNode, MindMapBranch, TreeNode, VerifiedPrimitiveID } from "@/api/visualRevision"

function wrapLines(text: string, maxChars = 26, maxLines = 3): string[] {
  const words = text.trim().split(/\s+/)
  const lines: string[] = []
  let current = ""
  for (const w of words) {
    if (!current) {
      current = w
    } else if ((current + " " + w).length <= maxChars) {
      current += " " + w
    } else {
      lines.push(current)
      current = w
    }
  }
  if (current) lines.push(current)
  return lines.slice(0, maxLines)
}

export const VerifiedPrimitiveSvg: React.FC<{ primitiveId: VerifiedPrimitiveID }> = ({ primitiveId }) => {
  if (primitiveId === "cmos_inverter") {
    return (
      <svg viewBox="0 0 640 310" className="w-full max-h-[310px] block">
        <rect x="8" y="8" width="624" height="294" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.2" />
        <text x="20" y="28" fontSize="10.5" fontWeight="700" fill="currentColor" opacity="0.6">
          CONCEPTUAL CMOS INVERTER (NOT A PHYSICAL SCHEMATIC)
        </text>
        <line x1="210" y1="52" x2="370" y2="52" stroke="#2563eb" strokeWidth="2.5" />
        <text x="290" y="45" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#2563eb">VDD (Logic 1)</text>
        <line x1="235" y1="268" x2="345" y2="268" stroke="currentColor" strokeWidth="2.5" />
        <text x="290" y="285" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">GND (Logic 0)</text>
        <line x1="290" y1="52" x2="290" y2="78" stroke="currentColor" strokeWidth="2" />
        <line x1="290" y1="138" x2="290" y2="180" stroke="currentColor" strokeWidth="2" />
        <line x1="290" y1="240" x2="290" y2="268" stroke="currentColor" strokeWidth="2" />
        <rect x="230" y="78" width="120" height="60" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.8" />
        <text x="290" y="102" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">PMOS Pull-Up</text>
        <text x="290" y="120" textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.7">ON when A = 0</text>
        <circle cx="222" cy="108" r="6" fill="white" stroke="#2563eb" strokeWidth="1.8" />
        <rect x="230" y="180" width="120" height="60" rx="8" fill="rgba(245,158,11,0.12)" stroke="#d97706" strokeWidth="1.8" />
        <text x="290" y="204" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">NMOS Pull-Down</text>
        <text x="290" y="222" textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.7">ON when A = 1</text>
        <line x1="65" y1="159" x2="155" y2="159" stroke="currentColor" strokeWidth="2.2" />
        <circle cx="155" cy="159" r="4" fill="currentColor" />
        <line x1="155" y1="108" x2="155" y2="210" stroke="currentColor" strokeWidth="2" />
        <line x1="155" y1="108" x2="216" y2="108" stroke="currentColor" strokeWidth="2" />
        <line x1="155" y1="210" x2="230" y2="210" stroke="currentColor" strokeWidth="2" />
        <rect x="20" y="141" width="66" height="36" rx="6" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.5" />
        <text x="53" y="163" textAnchor="middle" fontSize="12" fontWeight="700" fill="currentColor">Input A</text>
        <circle cx="290" cy="159" r="4.5" fill="#2563eb" />
        <line x1="290" y1="159" x2="395" y2="159" stroke="#2563eb" strokeWidth="2.2" />
        <rect x="395" y="140" width="110" height="38" rx="6" fill="#2563eb" />
        <text x="450" y="164" textAnchor="middle" fontSize="12" fontWeight="700" fill="#ffffff">Output Y = A&apos;</text>
        <rect x="395" y="70" width="220" height="54" rx="6" fill="rgba(148,163,184,0.12)" stroke="currentColor" strokeOpacity="0.25" />
        <text x="405" y="90" fontSize="10.5" fontWeight="700" fill="currentColor">A = 0: PMOS ON, NMOS OFF → Y = 1</text>
        <text x="405" y="110" fontSize="10.5" fontWeight="700" fill="currentColor">A = 1: PMOS OFF, NMOS ON → Y = 0</text>
      </svg>
    )
  }
  if (primitiveId === "cmos_nand_2") {
    return (
      <svg viewBox="0 0 640 320" className="w-full max-h-[320px] block">
        <rect x="8" y="8" width="624" height="304" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.2" />
        <text x="20" y="28" fontSize="10.5" fontWeight="700" fill="currentColor" opacity="0.6">
          CONCEPTUAL 2-INPUT CMOS NAND: Y = (A · B)&apos;
        </text>
        <line x1="150" y1="52" x2="390" y2="52" stroke="#2563eb" strokeWidth="2.5" />
        <text x="270" y="45" textAnchor="middle" fontSize="11" fontWeight="700" fill="#2563eb">VDD</text>
        <line x1="190" y1="52" x2="190" y2="75" stroke="currentColor" strokeWidth="1.8" />
        <line x1="350" y1="52" x2="350" y2="75" stroke="currentColor" strokeWidth="1.8" />
        <rect x="135" y="75" width="110" height="48" rx="7" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.6" />
        <text x="190" y="97" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">PMOS (Gate A)</text>
        <text x="190" y="113" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Parallel Pull-Up</text>
        <rect x="295" y="75" width="110" height="48" rx="7" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.6" />
        <text x="350" y="97" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">PMOS (Gate B)</text>
        <text x="350" y="113" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Parallel Pull-Up</text>
        <line x1="190" y1="123" x2="190" y2="146" stroke="currentColor" strokeWidth="1.8" />
        <line x1="350" y1="123" x2="350" y2="146" stroke="currentColor" strokeWidth="1.8" />
        <line x1="190" y1="146" x2="350" y2="146" stroke="currentColor" strokeWidth="2" />
        <circle cx="270" cy="146" r="4.5" fill="#2563eb" />
        <line x1="270" y1="146" x2="435" y2="146" stroke="#2563eb" strokeWidth="2.2" />
        <rect x="435" y="128" width="145" height="36" rx="6" fill="#2563eb" />
        <text x="507" y="150" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#ffffff">Output Y = (A·B)&apos;</text>
        <line x1="270" y1="146" x2="270" y2="168" stroke="currentColor" strokeWidth="1.8" />
        <rect x="205" y="168" width="130" height="44" rx="7" fill="rgba(245,158,11,0.12)" stroke="#d97706" strokeWidth="1.6" />
        <text x="270" y="188" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">NMOS (Gate A)</text>
        <text x="270" y="203" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Series Pull-Down</text>
        <line x1="270" y1="212" x2="270" y2="228" stroke="currentColor" strokeWidth="1.8" />
        <rect x="205" y="228" width="130" height="44" rx="7" fill="rgba(245,158,11,0.12)" stroke="#d97706" strokeWidth="1.6" />
        <text x="270" y="248" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">NMOS (Gate B)</text>
        <text x="270" y="263" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Series Pull-Down</text>
        <line x1="270" y1="272" x2="270" y2="290" stroke="currentColor" strokeWidth="1.8" />
        <line x1="215" y1="290" x2="325" y2="290" stroke="currentColor" strokeWidth="2.5" />
        <text x="270" y="305" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">GND</text>
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 640 240" className="w-full max-h-[240px] block">
      <rect x="8" y="8" width="624" height="224" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.2" />
      <text x="320" y="125" textAnchor="middle" fontSize="12" fontWeight="600" fill="currentColor">
        Verified Educational Diagram: {primitiveId.replace(/_/g, " ")}
      </text>
    </svg>
  )
}

export const FlowchartSvg: React.FC<{
  direction?: "TD" | "LR"
  nodes: DiagramNode[]
  edges: DiagramEdge[]
}> = ({ direction = "TD", nodes, edges }) => {
  const isLR = direction === "LR"
  const nodeIdxMap = new Map(nodes.map((n, i) => [n.id, i]))
  const positions = new Map<string, [number, number]>()
  let w = 720
  let h = 260

  if (isLR) {
    w = Math.max(720, nodes.length * 195 + 40)
    h = 260
    nodes.forEach((n, idx) => positions.set(n.id, [105 + idx * 190, 120]))
  } else {
    const sideNodes = new Set<string>()
    edges.forEach((e) => {
      if (e.label && /\b(no|pend|false|else)\b/i.test(e.label) && e.target !== nodes[0]?.id) {
        const sIdx = nodeIdxMap.get(e.source) ?? 0
        const tIdx = nodeIdxMap.get(e.target) ?? 0
        if (tIdx > sIdx && tIdx < nodes.length - 1) sideNodes.add(e.target)
      }
    })
    let yCursor = 52
    const rowY = new Map<string, number>()
    nodes.forEach((n, idx) => {
      if (sideNodes.has(n.id)) {
        const prevY = rowY.get(nodes[Math.max(0, idx - 1)].id) ?? yCursor
        positions.set(n.id, [555, prevY])
        rowY.set(n.id, prevY)
      } else {
        positions.set(n.id, [275, yCursor])
        rowY.set(n.id, yCursor)
        const lines = wrapLines(n.label, 28)
        yCursor += n.node_type === "decision" ? 92 : 68 + (lines.length - 1) * 14
      }
    })
    h = Math.max(240, yCursor + 20)
  }

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full max-h-[620px] block">
      <defs>
        <marker id="vis-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="currentColor" />
        </marker>
      </defs>
      {edges.map((e, idx) => {
        const p1 = positions.get(e.source)
        const p2 = positions.get(e.target)
        if (!p1 || !p2 || e.source === e.target) return null
        const [x1, y1] = p1
        const [x2, y2] = p2
        const sIdx = nodeIdxMap.get(e.source) ?? 0
        const tIdx = nodeIdxMap.get(e.target) ?? 0
        const srcNode = nodes[sIdx]
        const tgtNode = nodes[tIdx]

        if (!isLR && x1 !== x2) {
          const sx = x1 + (srcNode?.node_type === "decision" ? 92 : 135)
          const tx = x2 - 115
          return (
            <g key={`${e.source}-${e.target}-${idx}`}>
              <line x1={sx} y1={y1} x2={tx} y2={y2} stroke="#d97706" strokeWidth={1.8} markerEnd="url(#vis-arrow)" />
              {e.label && (
                <text x={(sx + tx) / 2} y={y1 - 6} textAnchor="middle" fontSize="10" fontWeight="700" fill="#d97706">
                  {e.label}
                </text>
              )}
            </g>
          )
        }
        const sy = isLR ? y1 : y1 + (srcNode?.node_type === "decision" ? 30 : 24)
        const ty = isLR ? y2 : y2 - (tgtNode?.node_type === "decision" ? 30 : 24)
        const sx = isLR ? x1 + 78 : x1
        const tx = isLR ? x2 - 78 : x2
        return (
          <g key={`${e.source}-${e.target}-${idx}`}>
            <line x1={sx} y1={sy} x2={tx} y2={ty} stroke="currentColor" strokeWidth={1.8} markerEnd="url(#vis-arrow)" className="opacity-70" />
            {e.label && (
              <text x={isLR ? (sx + tx) / 2 : x1 + 12} y={(sy + ty) / 2 + 3} textAnchor={isLR ? "middle" : "start"} fontSize="9.5" fontWeight="700" fill="currentColor" className="opacity-75">
                {e.label}
              </text>
            )}
          </g>
        )
      })}
      {nodes.map((n) => {
        const pos = positions.get(n.id)
        if (!pos) return null
        const [cx, cy] = pos
        const lines = wrapLines(n.label, n.node_type === "decision" ? 20 : !isLR && cx > 400 ? 22 : 28, n.node_type === "decision" ? 2 : 3)
        const startY = cy - (lines.length - 1) * 6.5 + 4
        return (
          <g key={n.id}>
            {n.node_type === "decision" ? (
              <polygon
                points={`${cx},${cy - 32} ${cx + 98},${cy} ${cx},${cy + 32} ${cx - 98},${cy}`}
                fill="rgba(245, 158, 11, 0.14)"
                stroke="#d97706"
                strokeWidth={1.6}
              />
            ) : (
              <rect
                x={cx - (isLR ? 78 : cx > 400 ? 110 : 135)}
                y={cy - Math.max(42, 22 + lines.length * 14) / 2}
                width={isLR ? 156 : cx > 400 ? 220 : 270}
                height={Math.max(42, 22 + lines.length * 14)}
                rx={n.node_type === "start" || n.node_type === "end" ? 22 : 8}
                fill="rgba(37, 99, 235, 0.10)"
                stroke="currentColor"
                strokeWidth={1.5}
              />
            )}
            {lines.map((line, lIdx) => (
              <text key={lIdx} x={cx} y={startY + lIdx * 13} textAnchor="middle" fontSize="11" fontWeight="600" fill="currentColor">
                {line}
              </text>
            ))}
          </g>
        )
      })}
    </svg>
  )
}

export const MindMapSvg: React.FC<{ centerLabel: string; branches: MindMapBranch[] }> = ({ centerLabel, branches }) => {
  const w = 760
  const h = 400
  const cx = w / 2
  const cy = h / 2
  const count = Math.max(1, branches.length)

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full max-h-[400px] block">
      {branches.map((br, i) => {
        const angle = (2 * Math.PI * i) / count - Math.PI / 2
        const bx = cx + 235 * Math.cos(angle)
        const by = cy + 135 * Math.sin(angle)
        const subLines = wrapLines(br.subtopics.slice(0, 3).join(" • "), 28, 2)
        const bh = 36 + subLines.length * 12
        return (
          <g key={br.id}>
            <line x1={cx} y1={cy} x2={bx} y2={by} stroke="currentColor" strokeWidth={2} className="opacity-65" />
            <rect x={bx - 100} y={by - bh / 2} width={200} height={bh} rx={10} fill="rgba(37, 99, 235, 0.10)" stroke="currentColor" strokeWidth={1.4} />
            <text x={bx} y={by - bh / 2 + 17} textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">
              {br.label}
            </text>
            {subLines.map((sl, idx) => (
              <text key={idx} x={bx} y={by - bh / 2 + 32 + idx * 12} textAnchor="middle" fontSize="9.5" fill="currentColor" className="opacity-75">
                {sl}
              </text>
            ))}
          </g>
        )
      })}
      <rect x={cx - 105} y={cy - 28} width={210} height={56} rx={28} fill="currentColor" />
      <text x={cx} y={cy + 5} textAnchor="middle" fontSize="12.5" fontWeight="700" fill="#ffffff" style={{ mixBlendMode: "difference" }}>
        {centerLabel}
      </text>
    </svg>
  )
}

export const TreeSvg: React.FC<{ nodes: TreeNode[] }> = ({ nodes }) => {
  const children = new Map<string | null, TreeNode[]>()
  nodes.forEach((n) => {
    const k = n.parent_id ?? null
    children.set(k, [...(children.get(k) ?? []), n])
  })
  const roots = children.get(null) ?? nodes.slice(0, 1)
  const w = 720
  const h = 270
  const pos = new Map<string, [number, number]>()
  if (roots[0]) {
    pos.set(roots[0].id, [w / 2, 42])
    const lvl1 = children.get(roots[0].id) ?? []
    lvl1.forEach((c, idx) => {
      const x = (w / (lvl1.length + 1)) * (idx + 1)
      pos.set(c.id, [x, 140])
      const lvl2 = children.get(c.id) ?? []
      lvl2.forEach((gc, j) => {
        pos.set(gc.id, [x + (j - (lvl2.length - 1) / 2) * 115, 224])
      })
    })
  }

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full max-h-[270px] block">
      {nodes.map((n) => {
        if (!n.parent_id) return null
        const p1 = pos.get(n.parent_id)
        const p2 = pos.get(n.id)
        if (!p1 || !p2) return null
        return <line key={`e-${n.id}`} x1={p1[0]} y1={p1[1] + 20} x2={p2[0]} y2={p2[1] - 20} stroke="currentColor" strokeWidth={1.6} className="opacity-65" />
      })}
      {nodes.map((n) => {
        const p = pos.get(n.id)
        if (!p) return null
        return (
          <g key={n.id}>
            <rect x={p[0] - 86} y={p[1] - 20} width={172} height={40} rx={8} fill="rgba(37, 99, 235, 0.10)" stroke="currentColor" strokeWidth={1.4} />
            <text x={p[0]} y={p[1] + 4} textAnchor="middle" fontSize="11" fontWeight="600" fill="currentColor">
              {n.label}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
