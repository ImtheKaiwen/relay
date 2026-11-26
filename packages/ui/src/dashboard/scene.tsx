/**
 * The stand-in for the 3D vehicle until WP-05D: a brand-neutral side profile on a studio floor.
 * The floor rings mark where the model will turn. Neutral decoration plus one honest sentence.
 */
export function StagePlaceholder({ note = "3D araç sahnesi sonraki aşamada eklenecek." }: { note?: string }) {
  const line = { fill: "none", stroke: "var(--input)", strokeLinejoin: "round", strokeLinecap: "round" } as const;
  const faint = { fill: "none", stroke: "var(--border)" } as const;
  return (
    <div data-slot="stage-placeholder" className="flex size-full min-h-0 flex-col items-center justify-center gap-1 px-4 pt-11 pb-3 [@media(max-height:599px)]:pt-8 [@media(max-height:599px)]:pb-1">
      <svg
        viewBox="55 130 710 265"
        role="img"
        aria-label="Araç silueti"
        preserveAspectRatio="xMidYMid meet"
        className="min-h-0 w-full max-w-5xl flex-1"
      >
        <defs>
          <radialGradient id="relay-stage-pool">
            <stop offset="0" style={{ stopColor: "var(--stage-light)" }} />
            <stop offset="1" style={{ stopColor: "var(--stage-light)", stopOpacity: 0 }} />
          </radialGradient>
          <radialGradient id="relay-stage-shadow">
            <stop offset="0" style={{ stopColor: "#000000", stopOpacity: 0.22 }} />
            <stop offset="1" style={{ stopColor: "#000000", stopOpacity: 0 }} />
          </radialGradient>
          <linearGradient id="relay-stage-body" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: "var(--hover)" }} />
            <stop offset="1" style={{ stopColor: "var(--card)" }} />
          </linearGradient>
        </defs>
        <ellipse cx="410" cy="316" rx="355" ry="78" style={{ fill: "url(#relay-stage-pool)" }} />
        <ellipse cx="410" cy="328" rx="345" ry="54" style={faint} />
        <ellipse cx="410" cy="328" rx="275" ry="42" style={{ ...faint, strokeDasharray: "2 7" }} />
        <ellipse cx="410" cy="326" rx="308" ry="17" style={{ fill: "url(#relay-stage-shadow)" }} />
        <path
          d="M128 272C126 248 142 235 172 229L262 214C302 182 348 158 414 156C480 154 532 176 576 208C634 214 674 224 684 245C690 258 688 270 676 278L624 281C622 246 598 222 566 222C534 222 510 246 508 281L309 281C307 246 283 222 251 222C219 222 195 246 193 281L140 279C132 278 129 276 128 272Z"
          style={{ ...line, fill: "url(#relay-stage-body)", strokeWidth: 2 }}
        />
        <path d="M290 212C326 186 364 170 413 169C463 168 504 181 546 208Z" style={{ ...line, strokeWidth: 1.5 }} />
        <path d="M424 170L434 209M150 251C262 238 478 236 678 249" style={{ ...line, strokeWidth: 1 }} />
        <path d="M646 233L674 241M134 250L160 244" style={{ ...line, stroke: "var(--muted-foreground)", strokeWidth: 3 }} />
        {[251, 566].map((cx) => (
          <g key={cx}>
            <circle cx={cx} cy="281" r="47" style={{ ...line, fill: "var(--card)", strokeWidth: 2 }} />
            <circle cx={cx} cy="281" r="31" style={{ ...line, strokeWidth: 1.25 }} />
            <path
              d={`M${String(cx)} 250V274M${String(cx - 29)} 271L${String(cx - 7)} 279M${String(cx - 18)} 306L${String(cx - 4)} 287M${String(cx + 18)} 306L${String(cx + 4)} 287M${String(cx + 29)} 271L${String(cx + 7)} 279`}
              style={{ ...line, strokeWidth: 1.25 }}
            />
            <circle cx={cx} cy="281" r="7" style={{ ...line, strokeWidth: 1.5 }} />
          </g>
        ))}
      </svg>
      <p data-slot="stage-note" className="shrink-0 text-center text-sm text-muted-foreground">
        {note}
      </p>
    </div>
  );
}

/** Space planned for the 3D scene's controls. Deliberately not buttons: nothing works yet. */
export function StageReserve() {
  return (
    <div data-slot="stage-reserve" className="grid grid-cols-2 gap-2 px-3 pb-3 text-xs text-subtle-foreground">
      {["Kamera görünümleri", "Araç kontrolleri"].map((title) => (
        <div key={title} data-slot="stage-reserve-zone" className="rounded-lg border border-dashed border-border px-3 py-2">
          <span data-slot="stage-reserve-title" className="block font-medium text-muted-foreground">
            {title}
          </span>
          3D sahneyle birlikte gelecek
        </div>
      ))}
    </div>
  );
}
