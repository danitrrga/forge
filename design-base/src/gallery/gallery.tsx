import type { MouseEvent, ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Button } from "@/ui/button";
import { GROUPS, PIECES } from "./pieces";
import { ALL, go, THEMES, type View, viewHref, WIDTHS } from "./view";

function Choice<T extends string>({ label, options, value, onChange }: { label: string; options: readonly T[]; value: T; onChange: (value: T) => void }) {
  return (
    <div aria-label={label} className="flex gap-1" role="group">
      {options.map((option) => (
        <Button aria-pressed={option === value} key={option} onClick={() => onChange(option)} size="sm" variant={option === value ? "secondary" : "ghost"}>
          {option}
        </Button>
      ))}
    </div>
  );
}

function PieceLink({ view, id, children }: { view: View; id: string; children: ReactNode }) {
  const target = { ...view, piece: id };
  const open = (event: MouseEvent) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    go(target);
  };
  const current = view.piece === id;
  return (
    <a
      aria-current={current ? "page" : undefined}
      className={cn("focus-ring shrink-0 rounded-md px-2.5 py-1.5 text-muted-foreground text-row transition-colors hover:bg-accent", current && "bg-accent font-medium text-foreground")}
      href={viewHref(target)}
      onClick={open}
    >
      {children}
    </a>
  );
}

export function Gallery({ view }: { view: View }) {
  const themes = view.theme === "both" ? (["light", "dark"] as const) : [view.theme];
  return (
    <div className="flex h-dvh flex-col sm:flex-row">
      <nav aria-label="Pieces" className="flex shrink-0 gap-1 overflow-auto border-b p-2 sm:w-52 sm:flex-col sm:border-e sm:border-b-0 sm:p-3">
        <PieceLink id={ALL} view={view}>
          All pieces
        </PieceLink>
        {GROUPS.map((group) => (
          <div className="contents" key={group}>
            <h2 className="hidden px-2.5 pt-4 pb-1 text-faint-foreground text-xs sm:block">{group}</h2>
            {PIECES.filter((piece) => piece.group === group).map((piece) => (
              <PieceLink id={piece.id} key={piece.id} view={view}>
                {piece.title}
              </PieceLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b px-3 py-2">
          <h1 className="me-auto font-medium">Design base</h1>
          <Choice label="Theme" onChange={(theme) => go({ ...view, theme })} options={THEMES} value={view.theme} />
          <Choice label="Width" onChange={(width) => go({ ...view, width })} options={WIDTHS} value={view.width} />
        </header>
        <div className={cn("flex min-h-0 flex-1 overflow-x-auto", view.width === "full" ? "flex-col lg:flex-row" : "justify-center gap-6 bg-muted p-4")}>
          {themes.map((theme) => (
            <iframe
              className={cn("min-h-0 shrink-0 bg-background", view.width === "full" ? "flex-1" : "rounded-lg border")}
              key={theme}
              src={viewHref({ ...view, theme, frame: true })}
              style={view.width === "full" ? undefined : { boxSizing: "content-box", width: Number(view.width) }}
              title={`${theme}, ${view.width}`}
            />
          ))}
        </div>
      </div>
    </div>
  );
}
