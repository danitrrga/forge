import type { Demo } from "@/gallery/demo";
import { ScrollArea } from "./scroll-area";

const LINES = [
  "Read the brief",
  "Listed the routes behind the auth middleware",
  "Wrote a test for the rate limit",
  "Ran the test and saw it fail",
  "Added the limiter after authenticate",
  "Ran the test again",
  "Checked the status route without a key",
  "Updated the changelog",
  "Ran the type check",
  "Opened the pull request",
];

const Lines = () => (
  <ul className="flex flex-col p-1">
    {LINES.map((line) => (
      <li className="px-2 py-1.5 text-row" key={line}>
        {line}
      </li>
    ))}
  </ul>
);

export default {
  title: "Scroll area",
  group: "Layout",
  states: {
    "Vertical; it takes focus and scrolls with the arrows": () => (
      <div className="h-40 max-w-sm rounded-lg border bg-card">
        <ScrollArea overscrollContain>
          <Lines />
        </ScrollArea>
      </div>
    ),
    "With a fade and a gutter": () => (
      <div className="h-40 max-w-sm rounded-lg border bg-card">
        <ScrollArea scrollbarGutter scrollFade>
          <Lines />
        </ScrollArea>
      </div>
    ),
    Horizontal: () => (
      <div className="max-w-sm rounded-lg border bg-card">
        <ScrollArea scrollFade>
          <pre className="w-max p-3 text-xs">GET /v1/orders?limit=50&amp;after=ord_81 200 in 42 ms, 50 rows, from the cache of the read replica</pre>
        </ScrollArea>
      </div>
    ),
    "Nothing to scroll": () => (
      <div className="h-24 max-w-sm rounded-lg border bg-card">
        <ScrollArea scrollFade>
          <p className="p-3 text-row">One line, no scrollbar.</p>
        </ScrollArea>
      </div>
    ),
  },
} satisfies Demo;
