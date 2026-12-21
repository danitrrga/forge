import type { Demo } from "@/gallery/demo";
import { Textarea } from "./textarea";

const stack = "flex max-w-md flex-col gap-2";

export default {
  title: "Textarea",
  group: "Controls",
  states: {
    Sizes: () => (
      <div className={stack}>
        <Textarea aria-label="Small" placeholder="Add a note" size="sm" />
        <Textarea aria-label="Default" placeholder="Add a note, or answer in your own words" />
        <Textarea aria-label="Large" placeholder="Describe the task" size="lg" />
      </div>
    ),
    "Filled; it grows with its text": () => (
      <div className={stack}>
        <Textarea
          aria-label="Answer"
          defaultValue={"Per API key, and per client address for anonymous calls.\nPartners share one address, so a limit by address alone would block them.\nKeep the status route out of it.\nLog what was refused."}
        />
      </div>
    ),
    Disabled: () => (
      <div className={stack}>
        <Textarea aria-label="Answer" disabled placeholder="The run has ended" />
      </div>
    ),
    Error: () => (
      <div className={stack}>
        <Textarea aria-describedby="textarea-error" aria-invalid aria-label="Answer" />
        <p className="text-destructive-foreground text-xs" id="textarea-error">
          Write an answer before you send it.
        </p>
      </div>
    ),
  },
} satisfies Demo;
