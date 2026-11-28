import * as React from "react"

export type Seg = { text: string; hl?: boolean; className?: string }

// Text split into per-character spans (.ch) for the scroll reveal; words stay unbroken, lines end in <br>.
// `hl` characters finish in the accent color (data-hl).
export function Letters({ lines }: { lines: (string | Seg)[][] }) {
  return lines.map((line, li) => (
    <React.Fragment key={li}>
      {li > 0 && (
        <>
          <br /> {/* space keeps words apart when <br> is hidden on mobile */}
        </>
      )}
      {line.map((raw, si) => {
        const seg = typeof raw === "string" ? { text: raw } : raw
        return (
          <span key={si} className={seg.className}>
            {seg.text.split(/(\s+)/).map((word, wi) =>
              /^\s+$/.test(word) || word === "" ? (
                word
              ) : (
                <span key={wi} className="ld-word">
                  {[...word].map((c, ci) => (
                    <span key={ci} className="ch" data-hl={seg.hl ? "" : undefined}>
                      {c}
                    </span>
                  ))}
                </span>
              ),
            )}
          </span>
        )
      })}
    </React.Fragment>
  ))
}
