"""Academically verified conceptual SVG diagram primitives for Phase 8.1.

Each primitive is deterministically laid out with explicit conceptual
boundaries (not physical SPICE/PCB schematics).
"""

import html


def _esc(val: str) -> str:
    return html.escape(val, quote=True)


def render_verified_primitive_svg(primitive_id: str) -> str:
    if primitive_id == "cmos_inverter":
        return """<svg viewBox="0 0 640 310" width="100%" style="max-height:310px;display:block;" xmlns="http://www.w3.org/2000/svg">
  <rect x="8" y="8" width="624" height="294" rx="10" fill="var(--page-bg)" stroke="var(--border)" stroke-width="1"/>
  <text x="20" y="28" font-size="10.5" font-weight="700" fill="var(--muted)">CONCEPTUAL CMOS INVERTER (NOT A PHYSICAL SCHEMATIC)</text>
  <!-- VDD and GND rails -->
  <line x1="210" y1="52" x2="370" y2="52" stroke="var(--accent)" stroke-width="2.5"/>
  <text x="290" y="45" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--accent)">VDD (Logic 1)</text>
  <line x1="235" y1="268" x2="345" y2="268" stroke="var(--text)" stroke-width="2.5"/>
  <text x="290" y="285" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">GND (Logic 0)</text>
  <!-- Vertical drain-source spine -->
  <line x1="290" y1="52" x2="290" y2="78" stroke="var(--text)" stroke-width="2"/>
  <line x1="290" y1="138" x2="290" y2="180" stroke="var(--text)" stroke-width="2"/>
  <line x1="290" y1="240" x2="290" y2="268" stroke="var(--text)" stroke-width="2"/>
  <!-- PMOS Pull-Up -->
  <rect x="230" y="78" width="120" height="60" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.8"/>
  <text x="290" y="102" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">PMOS Pull-Up</text>
  <text x="290" y="120" text-anchor="middle" font-size="10" fill="var(--muted)">ON when A = 0</text>
  <circle cx="222" cy="108" r="6" fill="var(--page-bg)" stroke="var(--accent)" stroke-width="1.8"/>
  <!-- NMOS Pull-Down -->
  <rect x="230" y="180" width="120" height="60" rx="8" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.8"/>
  <text x="290" y="204" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">NMOS Pull-Down</text>
  <text x="290" y="222" text-anchor="middle" font-size="10" fill="var(--muted)">ON when A = 1</text>
  <!-- Shared Input A connected to BOTH gates -->
  <line x1="65" y1="159" x2="155" y2="159" stroke="var(--text)" stroke-width="2.2"/>
  <circle cx="155" cy="159" r="4" fill="var(--text)"/>
  <line x1="155" y1="108" x2="155" y2="210" stroke="var(--text)" stroke-width="2"/>
  <line x1="155" y1="108" x2="216" y2="108" stroke="var(--text)" stroke-width="2"/>
  <line x1="155" y1="210" x2="230" y2="210" stroke="var(--text)" stroke-width="2"/>
  <rect x="20" y="141" width="66" height="36" rx="6" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.5"/>
  <text x="53" y="163" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text)">Input A</text>
  <!-- Shared Output Node Y -->
  <circle cx="290" cy="159" r="4.5" fill="var(--accent)"/>
  <line x1="290" y1="159" x2="395" y2="159" stroke="var(--accent)" stroke-width="2.2"/>
  <rect x="395" y="140" width="110" height="38" rx="6" fill="var(--accent)" />
  <text x="450" y="164" text-anchor="middle" font-size="12" font-weight="700" fill="#ffffff">Output Y = A'</text>
  <!-- Behavior summary box -->
  <rect x="395" y="70" width="220" height="54" rx="6" fill="var(--formula-bg)" stroke="var(--border)" stroke-width="1"/>
  <text x="405" y="90" font-size="10.5" font-weight="700" fill="var(--text)">A = 0: PMOS ON, NMOS OFF → Y = 1</text>
  <text x="405" y="110" font-size="10.5" font-weight="700" fill="var(--text)">A = 1: PMOS OFF, NMOS ON → Y = 0</text>
</svg>"""

    if primitive_id == "cmos_nand_2":
        return """<svg viewBox="0 0 640 320" width="100%" style="max-height:320px;display:block;" xmlns="http://www.w3.org/2000/svg">
  <rect x="8" y="8" width="624" height="304" rx="10" fill="var(--page-bg)" stroke="var(--border)" stroke-width="1"/>
  <text x="20" y="28" font-size="10.5" font-weight="700" fill="var(--muted)">CONCEPTUAL 2-INPUT CMOS NAND: Y = (A · B)'</text>
  <line x1="150" y1="52" x2="390" y2="52" stroke="var(--accent)" stroke-width="2.5"/>
  <text x="270" y="45" text-anchor="middle" font-size="11" font-weight="700" fill="var(--accent)">VDD</text>
  <!-- Parallel PMOS -->
  <line x1="190" y1="52" x2="190" y2="75" stroke="var(--text)" stroke-width="1.8"/>
  <line x1="350" y1="52" x2="350" y2="75" stroke="var(--text)" stroke-width="1.8"/>
  <rect x="135" y="75" width="110" height="48" rx="7" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>
  <text x="190" y="97" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">PMOS (Gate A)</text>
  <text x="190" y="113" text-anchor="middle" font-size="9.5" fill="var(--muted)">Parallel Pull-Up</text>
  <rect x="295" y="75" width="110" height="48" rx="7" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>
  <text x="350" y="97" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">PMOS (Gate B)</text>
  <text x="350" y="113" text-anchor="middle" font-size="9.5" fill="var(--muted)">Parallel Pull-Up</text>
  <line x1="190" y1="123" x2="190" y2="146" stroke="var(--text)" stroke-width="1.8"/>
  <line x1="350" y1="123" x2="350" y2="146" stroke="var(--text)" stroke-width="1.8"/>
  <line x1="190" y1="146" x2="350" y2="146" stroke="var(--text)" stroke-width="2"/>
  <!-- Output node -->
  <circle cx="270" cy="146" r="4.5" fill="var(--accent)"/>
  <line x1="270" y1="146" x2="435" y2="146" stroke="var(--accent)" stroke-width="2.2"/>
  <rect x="435" y="128" width="145" height="36" rx="6" fill="var(--accent)"/>
  <text x="507" y="150" text-anchor="middle" font-size="11.5" font-weight="700" fill="#ffffff">Output Y = (A·B)'</text>
  <!-- Series NMOS -->
  <line x1="270" y1="146" x2="270" y2="168" stroke="var(--text)" stroke-width="1.8"/>
  <rect x="205" y="168" width="130" height="44" rx="7" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.6"/>
  <text x="270" y="188" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">NMOS (Gate A)</text>
  <text x="270" y="203" text-anchor="middle" font-size="9.5" fill="var(--muted)">Series Pull-Down</text>
  <line x1="270" y1="212" x2="270" y2="228" stroke="var(--text)" stroke-width="1.8"/>
  <rect x="205" y="228" width="130" height="44" rx="7" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.6"/>
  <text x="270" y="248" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">NMOS (Gate B)</text>
  <text x="270" y="263" text-anchor="middle" font-size="9.5" fill="var(--muted)">Series Pull-Down</text>
  <line x1="270" y1="272" x2="270" y2="290" stroke="var(--text)" stroke-width="1.8"/>
  <line x1="215" y1="290" x2="325" y2="290" stroke="var(--text)" stroke-width="2.5"/>
  <text x="270" y="305" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">GND</text>
</svg>"""

    if primitive_id == "cmos_nor_2":
        return """<svg viewBox="0 0 640 320" width="100%" style="max-height:320px;display:block;" xmlns="http://www.w3.org/2000/svg">
  <rect x="8" y="8" width="624" height="304" rx="10" fill="var(--page-bg)" stroke="var(--border)" stroke-width="1"/>
  <text x="20" y="28" font-size="10.5" font-weight="700" fill="var(--muted)">CONCEPTUAL 2-INPUT CMOS NOR: Y = (A + B)'</text>
  <line x1="215" y1="50" x2="325" y2="50" stroke="var(--accent)" stroke-width="2.5"/>
  <text x="270" y="43" text-anchor="middle" font-size="11" font-weight="700" fill="var(--accent)">VDD</text>
  <line x1="270" y1="50" x2="270" y2="66" stroke="var(--text)" stroke-width="1.8"/>
  <!-- Series PMOS -->
  <rect x="205" y="66" width="130" height="44" rx="7" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>
  <text x="270" y="86" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">PMOS (Gate A)</text>
  <text x="270" y="101" text-anchor="middle" font-size="9.5" fill="var(--muted)">Series Pull-Up</text>
  <line x1="270" y1="110" x2="270" y2="124" stroke="var(--text)" stroke-width="1.8"/>
  <rect x="205" y="124" width="130" height="44" rx="7" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>
  <text x="270" y="144" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">PMOS (Gate B)</text>
  <text x="270" y="159" text-anchor="middle" font-size="9.5" fill="var(--muted)">Series Pull-Up</text>
  <!-- Output -->
  <line x1="270" y1="168" x2="270" y2="190" stroke="var(--text)" stroke-width="1.8"/>
  <circle cx="270" cy="190" r="4.5" fill="var(--accent)"/>
  <line x1="270" y1="190" x2="435" y2="190" stroke="var(--accent)" stroke-width="2.2"/>
  <rect x="435" y="172" width="145" height="36" rx="6" fill="var(--accent)"/>
  <text x="507" y="194" text-anchor="middle" font-size="11.5" font-weight="700" fill="#ffffff">Output Y = (A+B)'</text>
  <!-- Parallel NMOS -->
  <line x1="190" y1="190" x2="350" y2="190" stroke="var(--text)" stroke-width="2"/>
  <line x1="190" y1="190" x2="190" y2="212" stroke="var(--text)" stroke-width="1.8"/>
  <line x1="350" y1="190" x2="350" y2="212" stroke="var(--text)" stroke-width="1.8"/>
  <rect x="135" y="212" width="110" height="48" rx="7" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.6"/>
  <text x="190" y="234" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">NMOS (Gate A)</text>
  <text x="190" y="250" text-anchor="middle" font-size="9.5" fill="var(--muted)">Parallel Pull-Down</text>
  <rect x="295" y="212" width="110" height="48" rx="7" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.6"/>
  <text x="350" y="234" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">NMOS (Gate B)</text>
  <text x="350" y="250" text-anchor="middle" font-size="9.5" fill="var(--muted)">Parallel Pull-Down</text>
  <line x1="190" y1="260" x2="190" y2="288" stroke="var(--text)" stroke-width="1.8"/>
  <line x1="350" y1="260" x2="350" y2="288" stroke="var(--text)" stroke-width="1.8"/>
  <line x1="150" y1="288" x2="390" y2="288" stroke="var(--text)" stroke-width="2.5"/>
  <text x="270" y="305" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">GND</text>
</svg>"""

    if primitive_id == "processor_memory_bus":
        return """<svg viewBox="0 0 680 240" width="100%" style="max-height:240px;display:block;" xmlns="http://www.w3.org/2000/svg">
  <rect x="8" y="8" width="664" height="224" rx="10" fill="var(--page-bg)" stroke="var(--border)" stroke-width="1"/>
  <rect x="24" y="30" width="180" height="72" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.8"/>
  <text x="114" y="60" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text)">ARM Cortex-M Core</text>
  <text x="114" y="78" text-anchor="middle" font-size="10" fill="var(--muted)">R0-R15, ALU, Thumb-2</text>
  <rect x="24" y="138" width="180" height="62" rx="8" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.8"/>
  <text x="114" y="165" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text)">NVIC Controller</text>
  <text x="114" y="182" text-anchor="middle" font-size="10" fill="var(--muted)">Vector Table &amp; Priorities</text>
  <rect x="260" y="40" width="140" height="150" rx="8" fill="var(--formula-bg)" stroke="var(--accent)" stroke-width="1.8"/>
  <text x="330" y="110" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text)">AHB-Lite /</text>
  <text x="330" y="128" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text)">Bus Matrix</text>
  <rect x="460" y="28" width="190" height="50" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.5"/>
  <text x="555" y="50" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">Flash (Code Bus)</text>
  <text x="555" y="66" text-anchor="middle" font-size="9.5" fill="var(--muted)">0x0000_0000</text>
  <rect x="460" y="94" width="190" height="50" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.5"/>
  <text x="555" y="116" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">SRAM (System Bus)</text>
  <text x="555" y="132" text-anchor="middle" font-size="9.5" fill="var(--muted)">0x2000_0000</text>
  <rect x="460" y="160" width="190" height="50" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.5"/>
  <text x="555" y="182" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">Peripherals (APB)</text>
  <text x="555" y="198" text-anchor="middle" font-size="9.5" fill="var(--muted)">UART, SPI, I2C, Timers</text>
  <line x1="204" y1="66" x2="260" y2="66" stroke="var(--accent)" stroke-width="2"/>
  <line x1="204" y1="169" x2="260" y2="169" stroke="var(--accent)" stroke-width="2"/>
  <line x1="114" y1="102" x2="114" y2="138" stroke="var(--warn-border)" stroke-width="1.8"/>
  <line x1="400" y1="53" x2="460" y2="53" stroke="var(--accent)" stroke-width="2"/>
  <line x1="400" y1="119" x2="460" y2="119" stroke="var(--accent)" stroke-width="2"/>
  <line x1="400" y1="185" x2="460" y2="185" stroke="var(--accent)" stroke-width="2"/>
</svg>"""

    if primitive_id == "cortex_m_interrupt_flow":
        return """<svg viewBox="0 0 680 280" width="100%" style="max-height:280px;display:block;" xmlns="http://www.w3.org/2000/svg">
  <rect x="8" y="8" width="664" height="264" rx="10" fill="var(--page-bg)" stroke="var(--border)" stroke-width="1"/>
  <text x="20" y="28" font-size="10.5" font-weight="700" fill="var(--muted)">ARM CORTEX-M EXCEPTION / INTERRUPT LIFECYCLE (NVIC)</text>
  <defs><marker id="cm-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent)"/></marker></defs>
  <rect x="24" y="48" width="136" height="58" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>
  <text x="92" y="72" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">1. IRQ Asserted</text>
  <text x="92" y="89" text-anchor="middle" font-size="9.5" fill="var(--muted)">Pending in NVIC</text>
  <line x1="160" y1="77" x2="188" y2="77" stroke="var(--accent)" stroke-width="2" marker-end="url(#cm-arrow)"/>
  <rect x="190" y="48" width="144" height="58" rx="8" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.6"/>
  <text x="262" y="72" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">2. Priority Check</text>
  <text x="262" y="89" text-anchor="middle" font-size="9.5" fill="var(--muted)">Preempt vs Tail-Chain</text>
  <line x1="334" y1="77" x2="362" y2="77" stroke="var(--accent)" stroke-width="2" marker-end="url(#cm-arrow)"/>
  <rect x="364" y="48" width="146" height="58" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>
  <text x="437" y="72" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">3. Auto-Stacking</text>
  <text x="437" y="89" text-anchor="middle" font-size="9.5" fill="var(--muted)">R0-R3,R12,LR,PC,xPSR</text>
  <line x1="510" y1="77" x2="536" y2="77" stroke="var(--accent)" stroke-width="2" marker-end="url(#cm-arrow)"/>
  <rect x="538" y="48" width="120" height="58" rx="8" fill="var(--accent)" />
  <text x="598" y="72" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">4. Vector Fetch</text>
  <text x="598" y="89" text-anchor="middle" font-size="9.5" fill="#e2e8f0">VTOR + 4*(16+N)</text>
  <line x1="598" y1="106" x2="598" y2="146" stroke="var(--accent)" stroke-width="2" marker-end="url(#cm-arrow)"/>
  <rect x="448" y="148" width="210" height="58" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.8"/>
  <text x="553" y="172" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">5. Execute ISR (Handler Mode)</text>
  <text x="553" y="189" text-anchor="middle" font-size="9.5" fill="var(--muted)">Uses MSP; clear peripheral IRQ flag</text>
  <line x1="448" y1="177" x2="366" y2="177" stroke="var(--accent)" stroke-width="2" marker-end="url(#cm-arrow)"/>
  <rect x="190" y="148" width="174" height="58" rx="8" fill="var(--formula-bg)" stroke="var(--border)" stroke-width="1.6"/>
  <text x="277" y="172" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">6. EXC_RETURN</text>
  <text x="277" y="189" text-anchor="middle" font-size="9.5" fill="var(--muted)">0xFFFFFFF9/D unstacks or tail-chains</text>
  <line x1="190" y1="177" x2="162" y2="177" stroke="var(--accent)" stroke-width="2" marker-end="url(#cm-arrow)"/>
  <rect x="24" y="148" width="136" height="58" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>
  <text x="92" y="172" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">7. Thread Mode</text>
  <text x="92" y="189" text-anchor="middle" font-size="9.5" fill="var(--muted)">Resume MSP / PSP</text>
  <rect x="24" y="222" width="634" height="36" rx="6" fill="var(--formula-bg)" stroke="var(--border)" stroke-width="1"/>
  <text x="341" y="244" text-anchor="middle" font-size="10" font-weight="600" fill="var(--text)">Tail-chaining skips unstack+restack between back-to-back ISRs (~6 cycles); hardware stacking is ~12 cycles on Cortex-M4.</text>
</svg>"""

    # Default fallback / binary_recursion_tree
    return """<svg viewBox="0 0 640 240" width="100%" style="max-height:240px;display:block;" xmlns="http://www.w3.org/2000/svg">
  <rect x="8" y="8" width="624" height="224" rx="10" fill="var(--page-bg)" stroke="var(--border)" stroke-width="1"/>
  <line x1="320" y1="54" x2="180" y2="112" stroke="var(--accent)" stroke-width="1.8"/>
  <line x1="320" y1="54" x2="460" y2="112" stroke="var(--accent)" stroke-width="1.8"/>
  <line x1="180" y1="138" x2="110" y2="188" stroke="var(--accent)" stroke-width="1.6"/>
  <line x1="180" y1="138" x2="250" y2="188" stroke="var(--accent)" stroke-width="1.6"/>
  <line x1="460" y1="138" x2="390" y2="188" stroke="var(--accent)" stroke-width="1.6"/>
  <line x1="460" y1="138" x2="530" y2="188" stroke="var(--accent)" stroke-width="1.6"/>
  <rect x="255" y="24" width="130" height="32" rx="8" fill="var(--accent)" />
  <text x="320" y="44" text-anchor="middle" font-size="11.5" font-weight="700" fill="#ffffff">T(n) — cost cn</text>
  <rect x="120" y="106" width="120" height="32" rx="8" fill="var(--accent-soft)" stroke="var(--accent)"/>
  <text x="180" y="126" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">T(n/2)</text>
  <rect x="400" y="106" width="120" height="32" rx="8" fill="var(--accent-soft)" stroke="var(--accent)"/>
  <text x="460" y="126" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">T(n/2)</text>
  <rect x="65" y="182" width="90" height="30" rx="6" fill="var(--formula-bg)" stroke="var(--border)"/>
  <text x="110" y="201" text-anchor="middle" font-size="10.5" fill="var(--text)">T(n/4)</text>
  <rect x="205" y="182" width="90" height="30" rx="6" fill="var(--formula-bg)" stroke="var(--border)"/>
  <text x="250" y="201" text-anchor="middle" font-size="10.5" fill="var(--text)">T(n/4)</text>
  <rect x="345" y="182" width="90" height="30" rx="6" fill="var(--formula-bg)" stroke="var(--border)"/>
  <text x="390" y="201" text-anchor="middle" font-size="10.5" fill="var(--text)">T(n/4)</text>
  <rect x="485" y="182" width="90" height="30" rx="6" fill="var(--formula-bg)" stroke="var(--border)"/>
  <text x="530" y="201" text-anchor="middle" font-size="10.5" fill="var(--text)">T(n/4)</text>
</svg>"""
