import type { Demo } from "@/gallery/demo";
import { Input } from "./input";

const stack = "flex max-w-xs flex-col gap-2";

export default {
  title: "Input",
  group: "Controls",
  states: {
    Sizes: () => (
      <div className={stack}>
        <Input aria-label="Small" placeholder="Filter by title" size="sm" />
        <Input aria-label="Default" placeholder="Search the runs" type="search" />
        <Input aria-label="Large" placeholder="Name the task" size="lg" />
      </div>
    ),
    Filled: () => (
      <div className={stack}>
        <Input aria-label="Task" defaultValue="Add rate limiting to the public API" />
      </div>
    ),
    Disabled: () => (
      <div className={stack}>
        <Input aria-label="Branch" defaultValue="fix/rate-limit" disabled />
      </div>
    ),
    Error: () => (
      <div className={stack}>
        <Input aria-describedby="input-error" aria-invalid aria-label="Branch" defaultValue="fix/rate limit" />
        <p className="text-destructive-foreground text-xs" id="input-error">
          A branch name has no spaces.
        </p>
      </div>
    ),
  },
} satisfies Demo;
