// referent: ski043/marshal-factory-v2 apps/web/src/components/jobs/{status-pill.tsx,jobs-nav.ts} @641b310ada40535c1968960d925a7ab44d2f217a,
// what a list row and a board card share: their status pill, and a link that a plain click opens in place
import type { LucideIcon } from "lucide-react";
import type { MouseEvent } from "react";
import type { Hue, Tone } from "@/lib/tones";
import type { ListItemProps } from "@/lib/use-list-keys";
import { Badge } from "@/ui/badge";

export interface ItemStatus {
  label: string;
  tone?: Tone;
  /** Work is running: a spinner takes the place of the dot. */
  loading?: boolean;
}

/** `getItemProps(id)` of `useListKeys` spreads onto an item and makes it the keyboard's place. */
export interface ItemProps extends Partial<ListItemProps> {
  /** A short name such as an issue key, unique in its list or board. */
  code: string;
  title: string;
  status?: ItemStatus;
  /** Who works on it. */
  agent?: string;
  /** Ready to print, as in `5m`. */
  age?: string;
  href: string;
  /** Called on a plain click. A click with a modifier follows `href`, as any link does. */
  onOpen?: () => void;
  selected?: boolean;
  className?: string;
}

/** The icon of a list row, a group or a column, in a tone or in a hue that only tells kinds apart. */
export interface ItemIcon {
  icon: LucideIcon;
  tone?: Tone | Hue;
}

export function StatusBadge({ status, className }: { status: ItemStatus; className?: string }) {
  return (
    <Badge aria-live={status.loading ? "polite" : undefined} className={className} dot loading={status.loading} title={status.label} tone={status.tone ?? "neutral"} variant="outline">
      {status.label}
    </Badge>
  );
}

export function openOnPlainClick(onOpen: (() => void) | undefined) {
  if (!onOpen) return undefined;
  return (event: MouseEvent) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onOpen();
  };
}
