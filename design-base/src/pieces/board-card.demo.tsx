import { useState } from "react";
import type { Demo } from "@/gallery/demo";
import { Button } from "@/ui/button";
import { BoardCard } from "./board-card";

const JOB = { code: "d-rm2diuhn", title: "Add CSV export to the orders dashboard", agent: "Builder · Large", age: "5m", href: "#d-rm2diuhn" };

const column = "flex max-w-xs flex-col gap-1.5";

function Arrived() {
  const [times, setTimes] = useState(1);
  return (
    <div className="flex flex-col items-start gap-3">
      <ul className={`${column} w-full`}>
        <BoardCard {...JOB} arrived key={times} status={{ label: "Working", loading: true }} />
      </ul>
      <Button onClick={() => setTimes(times + 1)} size="sm" variant="outline">
        Show it again
      </Button>
    </div>
  );
}

export default {
  title: "Board card",
  group: "Collections",
  states: {
    "Everything it can say": () => (
      <ul className={column}>
        <BoardCard
          {...JOB}
          checks={{ count: "3/4", label: "3 of 4 checks passed", tone: "warning" }}
          meta="$0.39 total"
          pullRequest={{ label: "#865", href: "#pull-865" }}
          status={{ label: "CI running", loading: true }}
        />
      </ul>
    ),
    "The least it can say": () => (
      <ul className={column}>
        <BoardCard code="d-p6qxktdz" href="#d-p6qxktdz" title="Remove unused imports" />
      </ul>
    ),
    Selected: () => (
      <ul className={column}>
        <BoardCard {...JOB} selected status={{ label: "Question", tone: "primary" }} />
      </ul>
    ),
    "Just arrived": Arrived,
    "Long texts": () => (
      <ul className={column}>
        <BoardCard
          {...JOB}
          agent="A reviewer with a very long name · Large"
          checks={{ count: "12/12", label: "12 of 12 checks passed", tone: "success" }}
          meta="$12.40 in 3 attempts"
          status={{ label: "Waiting for the integration tests to finish", tone: "warning" }}
          title="Move every scheduled report to the new queue, keep the old one running for a week and compare the two outputs line by line"
        />
      </ul>
    ),
  },
} satisfies Demo;
