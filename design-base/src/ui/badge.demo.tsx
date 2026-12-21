import { CheckIcon, GitPullRequestIcon, TriangleAlertIcon } from "lucide-react";
import type { Demo } from "@/gallery/demo";
import { TONES } from "@/lib/tones";
import { Badge } from "./badge";

const row = "flex flex-wrap items-center gap-2";

export default {
  title: "Badge",
  group: "Status",
  states: {
    "Outline with a dot, the status pill": () => (
      <div className={row}>
        <Badge dot tone="primary" variant="outline">
          Question
        </Badge>
        <Badge dot tone="destructive" variant="outline">
          Agent gave up
        </Badge>
        <Badge dot variant="outline">
          Waiting for a slot
        </Badge>
        <Badge loading variant="outline">
          Working
        </Badge>
        <Badge dot tone="success" variant="outline">
          Ready to merge
        </Badge>
        <Badge dot tone="warning" variant="outline">
          Checks are slow
        </Badge>
        <Badge dot tone="info" variant="outline">
          Taken over
        </Badge>
      </div>
    ),
    Tones: () => (
      <div className="flex flex-col gap-2">
        {(["default", "secondary", "outline"] as const).map((variant) => (
          <div className={row} key={variant}>
            {TONES.map((tone) => (
              <Badge key={tone} tone={tone} variant={variant}>
                {tone}
              </Badge>
            ))}
          </div>
        ))}
      </div>
    ),
    "Sizes, icons and loading": () => (
      <div className={row}>
        <Badge size="sm" variant="secondary">
          3
        </Badge>
        <Badge icon={CheckIcon} tone="success" variant="secondary">
          Passed
        </Badge>
        <Badge icon={GitPullRequestIcon} size="lg" variant="outline">
          Draft
        </Badge>
        <Badge loading tone="info" variant="secondary">
          Building
        </Badge>
        <Badge loading>Building</Badge>
        <Badge icon={TriangleAlertIcon} tone="destructive" variant="secondary">
          Failed
        </Badge>
      </div>
    ),
    "As a button or a link": () => (
      <div className={row}>
        <Badge render={<button type="button" />} tone="primary" variant="secondary">
          Filter
        </Badge>
        <Badge render={<a href="#open" />} variant="outline">
          Open
        </Badge>
        <Badge render={<button disabled type="button" />} variant="outline">
          Disabled
        </Badge>
      </div>
    ),
    "A long label in a narrow place": () => (
      <div className="max-w-40">
        <Badge dot tone="warning" variant="outline">
          Waiting for the integration tests to finish
        </Badge>
      </div>
    ),
  },
} satisfies Demo;
