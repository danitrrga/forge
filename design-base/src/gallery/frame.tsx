import { shownPieces } from "./pieces";
import type { View } from "./view";

/** The pieces alone, in one theme. It runs in an iframe, so `sm:` and the theme class see what a real page sees. */
export function Frame({ view }: { view: View }) {
  const pieces = shownPieces(view.piece);
  return (
    <main className="flex flex-col gap-12 p-4 sm:p-8">
      {pieces.length === 0 ? <p className="text-muted-foreground">No piece is called {view.piece}.</p> : null}
      {pieces.map((piece) => (
        <section aria-label={piece.title} className="flex min-w-0 flex-col gap-6" key={piece.id}>
          <h2 className="font-semibold text-lg tracking-tight">{piece.title}</h2>
          {Object.entries(piece.states).map(([name, State]) => (
            <div className="flex min-w-0 flex-col gap-2.5" key={name}>
              <h3 className="text-muted-foreground text-xs">{name}</h3>
              <State />
            </div>
          ))}
        </section>
      ))}
    </main>
  );
}
