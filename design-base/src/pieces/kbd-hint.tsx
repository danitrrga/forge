// copied-from: ski043/marshal-factory-v2 apps/web/src/components/kit/kbd-hint.tsx @641b310ada40535c1968960d925a7ab44d2f217a, with: the key names
// of the reader's own platform, and the keys spoken by name
import { keyLabel, type Platform, platformOf, type Shortcut, spokenKeys } from "@/lib/shortcuts";
import { cn } from "@/lib/utils";
import { Kbd, KbdGroup } from "@/ui/kbd";

export interface KbdHintProps {
  /** One of `KEYS` in `src/lib/shortcuts.ts`. */
  shortcut: Shortcut;
  label?: string;
  platform?: Platform;
  className?: string;
}

/** A footer hint such as `J K move`: a shortcut's keys, then its hint word. */
export function KbdHint({ shortcut, label = shortcut.hint ?? shortcut.label, platform = platformOf(navigator.userAgent), className }: KbdHintProps) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap text-muted-foreground text-xs", className)} data-slot="kbd-hint">
      <KbdGroup aria-hidden>
        {shortcut.keys.map((key) => (
          <Kbd key={key}>{keyLabel(key, platform)}</Kbd>
        ))}
      </KbdGroup>
      <span className="sr-only">{spokenKeys(shortcut.keys, platform)}</span>
      {label ? <span data-slot="kbd-hint-label">{label}</span> : null}
    </span>
  );
}
