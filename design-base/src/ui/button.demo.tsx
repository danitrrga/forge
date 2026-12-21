import { ArrowRightIcon, PlusIcon, SendIcon, SettingsIcon, SquareIcon, TrashIcon, XIcon } from "lucide-react";
import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { TONES } from "@/lib/tones";
import { Button } from "./button";

const VARIANTS = ["default", "secondary", "outline", "ghost", "link"] as const;
const row = "flex flex-wrap items-center gap-2";

function Saving() {
  const [loading, setLoading] = useState(false);
  const save = () => {
    setLoading(true);
    setTimeout(() => setLoading(false), 2000);
  };
  return (
    <div className={row}>
      <Button loading={loading} onClick={save}>
        Save changes
      </Button>
      <Button loading variant="outline">
        Loading
      </Button>
      <Button loading tone="destructive" variant="secondary">
        Deleting
      </Button>
      <Button aria-label="Send" loading size="icon" variant="ghost">
        <SendIcon />
      </Button>
    </div>
  );
}

export default {
  title: "Button",
  group: "Controls",
  states: {
    Variants: () => (
      <div className={row}>
        {VARIANTS.map((variant) => (
          <Button key={variant} variant={variant}>
            {variant}
          </Button>
        ))}
      </div>
    ),
    Tones: () => (
      <div className="flex flex-col gap-2">
        {VARIANTS.map((variant) => (
          <div className={row} key={variant}>
            {TONES.map((tone) => (
              <Button key={tone} size="sm" tone={tone} variant={variant}>
                {tone}
              </Button>
            ))}
          </div>
        ))}
      </div>
    ),
    "Sizes and icons": () => (
      <div className={row}>
        <Button size="sm">
          <PlusIcon />
          New job
        </Button>
        <Button>
          <SendIcon />
          Send answer
        </Button>
        <Button size="lg" variant="outline">
          Continue
          <ArrowRightIcon />
        </Button>
        <Button aria-label="Close" size="icon-xs" variant="ghost">
          <XIcon />
        </Button>
        <Button aria-label="Stop" size="icon-sm" variant="outline">
          <SquareIcon />
        </Button>
        <Button aria-label="Settings" size="icon" variant="outline">
          <SettingsIcon />
        </Button>
        <Button aria-label="Delete" size="icon-lg" tone="destructive" variant="outline">
          <TrashIcon />
        </Button>
      </div>
    ),
    Disabled: () => (
      <div className={row}>
        {VARIANTS.map((variant) => (
          <Button disabled key={variant} variant={variant}>
            {variant}
          </Button>
        ))}
        <Button disabled render={<a href="#disabled">A link</a>} variant="outline" />
      </div>
    ),
    Loading: Saving,
    Pressed: () => (
      <div className={row}>
        <Button aria-pressed data-pressed="">
          default
        </Button>
        <Button aria-pressed data-pressed="" variant="outline">
          outline
        </Button>
        <Button aria-pressed data-pressed="" variant="ghost">
          ghost
        </Button>
      </div>
    ),
    "As a link": () => (
      <div className={row}>
        <Button render={<a href="#open" />} variant="outline">
          Open the run
          <ArrowRightIcon />
        </Button>
      </div>
    ),
  },
} satisfies Demo;
