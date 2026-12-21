import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { Button } from "@/ui/button";
import { Roll } from "./roll";

const VALUES = ["$984.20", "$1,284.50", "$1,291.07", "$1,300.00"];

function Changing({ instant = false }: { instant?: boolean }) {
  const [at, setAt] = useState(0);
  return (
    <div className="flex flex-wrap items-center gap-4">
      <Roll className="font-semibold text-3xl tracking-title" instant={instant} value={VALUES[at % VALUES.length] ?? ""} />
      <Button onClick={() => setAt(at + 1)} size="sm" variant="outline">
        Next value
      </Button>
    </div>
  );
}

export default {
  title: "Roll",
  group: "Figures",
  states: {
    "A figure that changes": () => <Changing />,
    "Instant, as it follows the pointer": () => <Changing instant />,
    "In a line of text": () => (
      <p className="text-sm">
        <Roll value="1,204" /> calls in <Roll value="5m 12s" />
      </p>
    ),
  },
} satisfies Demo;
