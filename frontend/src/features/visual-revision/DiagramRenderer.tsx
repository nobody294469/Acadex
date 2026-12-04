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
  if (primitiveId === "cmos_nor_2") {
    return (
      <svg viewBox="0 0 640 320" className="w-full max-h-[320px] block">
        <rect x="8" y="8" width="624" height="304" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.16" />
        <text x="20" y="28" fontSize="10.5" fontWeight="700" fill="currentColor" opacity="0.65">
          CONCEPTUAL 2-INPUT CMOS NOR: Y = (A + B)&apos;
        </text>
        <line x1="215" y1="50" x2="325" y2="50" stroke="#2563eb" strokeWidth="2.5" />
        <text x="270" y="43" textAnchor="middle" fontSize="11" fontWeight="700" fill="#2563eb">VDD</text>
        <line x1="270" y1="50" x2="270" y2="66" stroke="currentColor" strokeWidth="1.8" />
        <rect x="205" y="66" width="130" height="44" rx="7" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.6" />
        <text x="270" y="86" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">PMOS (Gate A)</text>
        <text x="270" y="101" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Series Pull-Up</text>
        <line x1="270" y1="110" x2="270" y2="124" stroke="currentColor" strokeWidth="1.8" />
        <rect x="205" y="124" width="130" height="44" rx="7" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.6" />
        <text x="270" y="144" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">PMOS (Gate B)</text>
        <text x="270" y="159" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Series Pull-Up</text>
        <line x1="270" y1="168" x2="270" y2="190" stroke="currentColor" strokeWidth="1.8" />
        <circle cx="270" cy="190" r="4.5" fill="#2563eb" />
        <line x1="270" y1="190" x2="435" y2="190" stroke="#2563eb" strokeWidth="2.2" />
        <rect x="435" y="172" width="145" height="36" rx="6" fill="#2563eb" />
        <text x="507" y="194" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#ffffff">Output Y = (A+B)&apos;</text>
        <line x1="190" y1="190" x2="350" y2="190" stroke="currentColor" strokeWidth="2" />
        <line x1="190" y1="190" x2="190" y2="212" stroke="currentColor" strokeWidth="1.8" />
        <line x1="350" y1="190" x2="350" y2="212" stroke="currentColor" strokeWidth="1.8" />
        <rect x="135" y="212" width="110" height="48" rx="7" fill="rgba(245,158,11,0.12)" stroke="#d97706" strokeWidth="1.6" />
        <text x="190" y="234" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">NMOS (Gate A)</text>
        <text x="190" y="250" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Parallel Pull-Down</text>
        <rect x="295" y="212" width="110" height="48" rx="7" fill="rgba(245,158,11,0.12)" stroke="#d97706" strokeWidth="1.6" />
        <text x="350" y="234" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">NMOS (Gate B)</text>
        <text x="350" y="250" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">Parallel Pull-Down</text>
        <line x1="190" y1="260" x2="190" y2="288" stroke="currentColor" strokeWidth="1.8" />
        <line x1="350" y1="260" x2="350" y2="288" stroke="currentColor" strokeWidth="1.8" />
        <line x1="150" y1="288" x2="390" y2="288" stroke="currentColor" strokeWidth="2.5" />
        <text x="270" y="305" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">GND</text>
      </svg>
    )
  }
  if (primitiveId === "processor_memory_bus") {
    return (
      <svg viewBox="0 0 680 240" className="w-full max-h-[260px] block">
        <rect x="8" y="8" width="664" height="224" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.16" />
        <rect x="24" y="30" width="180" height="72" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.8" />
        <text x="114" y="60" textAnchor="middle" fontSize="12" fontWeight="700" fill="currentColor">ARM Cortex-M Core</text>
        <text x="114" y="78" textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.7">R0-R15, ALU, Thumb-2</text>
        <rect x="24" y="138" width="180" height="62" rx="8" fill="rgba(245,158,11,0.12)" stroke="#d97706" strokeWidth="1.8" />
        <text x="114" y="165" textAnchor="middle" fontSize="12" fontWeight="700" fill="currentColor">NVIC Controller</text>
        <text x="114" y="182" textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.7">Vector Table &amp; Priorities</text>
        <rect x="260" y="40" width="140" height="150" rx="8" fill="rgba(100,116,139,0.10)" stroke="#2563eb" strokeWidth="1.8" />
        <text x="330" y="110" textAnchor="middle" fontSize="12" fontWeight="700" fill="currentColor">AHB-Lite /</text>
        <text x="330" y="128" textAnchor="middle" fontSize="12" fontWeight="700" fill="currentColor">Bus Matrix</text>
        <rect x="460" y="28" width="190" height="50" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.5" />
        <text x="555" y="50" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">Flash (Code Bus)</text>
        <text x="555" y="66" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">0x0000_0000</text>
        <rect x="460" y="94" width="190" height="50" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.5" />
        <text x="555" y="116" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">SRAM (System Bus)</text>
        <text x="555" y="132" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">0x2000_0000</text>
        <rect x="460" y="160" width="190" height="50" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.5" />
        <text x="555" y="182" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">Peripherals (APB)</text>
        <text x="555" y="198" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.7">UART, SPI, I2C, Timers</text>
        <line x1="204" y1="66" x2="260" y2="66" stroke="#2563eb" strokeWidth="2" />
        <line x1="204" y1="169" x2="260" y2="169" stroke="#2563eb" strokeWidth="2" />
        <line x1="114" y1="102" x2="114" y2="138" stroke="#d97706" strokeWidth="1.8" />
        <line x1="400" y1="53" x2="460" y2="53" stroke="#2563eb" strokeWidth="2" />
        <line x1="400" y1="119" x2="460" y2="119" stroke="#2563eb" strokeWidth="2" />
        <line x1="400" y1="185" x2="460" y2="185" stroke="#2563eb" strokeWidth="2" />
      </svg>
    )
  }
  if (primitiveId === "cortex_m_interrupt_flow") {
    return (
      <svg viewBox="0 0 680 280" className="w-full max-h-[290px] block">
        <defs>
          <marker id="cm-flow-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#2563eb" />
          </marker>
        </defs>
        <rect x="8" y="8" width="664" height="264" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.16" />
        <text x="20" y="28" fontSize="10.5" fontWeight="700" fill="currentColor" opacity="0.65">
          ARM CORTEX-M EXCEPTION / INTERRUPT LIFECYCLE (NVIC)
        </text>
        <rect x="24" y="48" width="136" height="58" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.6" />
        <text x="92" y="72" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">1. IRQ Asserted</text>
        <text x="92" y="89" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.72">Pending in NVIC</text>
        <line x1="160" y1="77" x2="188" y2="77" stroke="#2563eb" strokeWidth="2" markerEnd="url(#cm-flow-arrow)" />
        <rect x="190" y="48" width="144" height="58" rx="8" fill="rgba(245,158,11,0.12)" stroke="#d97706" strokeWidth="1.6" />
        <text x="262" y="72" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">2. Priority Check</text>
        <text x="262" y="89" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.72">Preempt vs Tail-Chain</text>
        <line x1="334" y1="77" x2="362" y2="77" stroke="#2563eb" strokeWidth="2" markerEnd="url(#cm-flow-arrow)" />
        <rect x="364" y="48" width="146" height="58" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.6" />
        <text x="437" y="72" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">3. Auto-Stacking</text>
        <text x="437" y="89" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.72">R0-R3,R12,LR,PC,xPSR</text>
        <line x1="510" y1="77" x2="536" y2="77" stroke="#2563eb" strokeWidth="2" markerEnd="url(#cm-flow-arrow)" />
        <rect x="538" y="48" width="120" height="58" rx="8" fill="#2563eb" />
        <text x="598" y="72" textAnchor="middle" fontSize="11" fontWeight="700" fill="#ffffff">4. Vector Fetch</text>
        <text x="598" y="89" textAnchor="middle" fontSize="9.5" fill="#e2e8f0">VTOR + 4*(16+N)</text>
        <line x1="598" y1="106" x2="598" y2="146" stroke="#2563eb" strokeWidth="2" markerEnd="url(#cm-flow-arrow)" />
        <rect x="448" y="148" width="210" height="58" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.8" />
        <text x="553" y="172" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="currentColor">5. Execute ISR (Handler Mode)</text>
        <text x="553" y="189" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.72">Uses MSP; clear peripheral flag</text>
        <line x1="448" y1="177" x2="366" y2="177" stroke="#2563eb" strokeWidth="2" markerEnd="url(#cm-flow-arrow)" />
        <rect x="190" y="148" width="174" height="58" rx="8" fill="rgba(100,116,139,0.10)" stroke="currentColor" strokeOpacity="0.28" strokeWidth="1.6" />
        <text x="277" y="172" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">6. EXC_RETURN</text>
        <text x="277" y="189" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.72">0xFFFFFFF9/D unstacks</text>
        <line x1="190" y1="177" x2="162" y2="177" stroke="#2563eb" strokeWidth="2" markerEnd="url(#cm-flow-arrow)" />
        <rect x="24" y="148" width="136" height="58" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" strokeWidth="1.6" />
        <text x="92" y="172" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">7. Thread Mode</text>
        <text x="92" y="189" textAnchor="middle" fontSize="9.5" fill="currentColor" opacity="0.72">Resume MSP / PSP</text>
        <rect x="24" y="222" width="634" height="36" rx="6" fill="rgba(100,116,139,0.08)" stroke="currentColor" strokeOpacity="0.2" />
        <text x="341" y="244" textAnchor="middle" fontSize="10" fontWeight="600" fill="currentColor">
          Tail-chaining skips unstack+restack between back-to-back ISRs (~6 cycles); hardware stacking is ~12 cycles on Cortex-M4.
        </text>
      </svg>
    )
  }
  if (primitiveId === "binary_recursion_tree") {
    return (
      <svg viewBox="0 0 640 240" className="w-full max-h-[250px] block">
        <rect x="8" y="8" width="624" height="224" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.16" />
        <line x1="320" y1="54" x2="180" y2="112" stroke="#2563eb" strokeWidth="1.8" />
        <line x1="320" y1="54" x2="460" y2="112" stroke="#2563eb" strokeWidth="1.8" />
        <line x1="180" y1="138" x2="110" y2="188" stroke="#2563eb" strokeWidth="1.6" />
        <line x1="180" y1="138" x2="250" y2="188" stroke="#2563eb" strokeWidth="1.6" />
        <line x1="460" y1="138" x2="390" y2="188" stroke="#2563eb" strokeWidth="1.6" />
        <line x1="460" y1="138" x2="530" y2="188" stroke="#2563eb" strokeWidth="1.6" />
        <rect x="255" y="24" width="130" height="32" rx="8" fill="#2563eb" />
        <text x="320" y="44" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#ffffff">T(n) — cost cn</text>
        <rect x="120" y="106" width="120" height="32" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" />
        <text x="180" y="126" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">T(n/2)</text>
        <rect x="400" y="106" width="120" height="32" rx="8" fill="rgba(37,99,235,0.12)" stroke="#2563eb" />
        <text x="460" y="126" textAnchor="middle" fontSize="11" fontWeight="700" fill="currentColor">T(n/2)</text>
        <rect x="65" y="182" width="90" height="30" rx="6" fill="rgba(100,116,139,0.08)" stroke="currentColor" strokeOpacity="0.25" />
        <text x="110" y="201" textAnchor="middle" fontSize="10.5" fill="currentColor">T(n/4)</text>
        <rect x="205" y="182" width="90" height="30" rx="6" fill="rgba(100,116,139,0.08)" stroke="currentColor" strokeOpacity="0.25" />
        <text x="250" y="201" textAnchor="middle" fontSize="10.5" fill="currentColor">T(n/4)</text>
        <rect x="345" y="182" width="90" height="30" rx="6" fill="rgba(100,116,139,0.08)" stroke="currentColor" strokeOpacity="0.25" />
        <text x="390" y="201" textAnchor="middle" fontSize="10.5" fill="currentColor">T(n/4)</text>
        <rect x="485" y="182" width="90" height="30" rx="6" fill="rgba(100,116,139,0.08)" stroke="currentColor" strokeOpacity="0.25" />
        <text x="530" y="201" textAnchor="middle" fontSize="10.5" fill="currentColor">T(n/4)</text>
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 640 160" className="w-full max-h-[160px] block">
      <rect x="8" y="8" width="624" height="144" rx="10" fill="none" stroke="currentColor" strokeOpacity="0.2" />
      <text x="320" y="85" textAnchor="middle" fontSize="12" fontWeight="600" fill="currentColor">
        Diagram unavailable for primitive: {String(primitiveId).replace(/_/g, " ")}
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
