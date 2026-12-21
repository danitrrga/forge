export type Tone = "neutral" | "primary" | "info" | "success" | "warning" | "destructive";

export const TONES: readonly Tone[] = ["neutral", "primary", "info", "success", "warning", "destructive"];

/** The one map from a tone to its classes. `solid` is a fill with text on it, `tint` the soft fill, `text` text. */
export const TONE: Readonly<Record<Tone, { dot: string; text: string; tint: string; solid: string }>> = {
  neutral: {
    dot: "bg-muted-foreground/48",
    text: "text-muted-foreground",
    tint: "bg-secondary text-secondary-foreground",
    solid: "bg-foreground text-background",
  },
  primary: {
    dot: "bg-primary",
    text: "text-primary-text",
    tint: "bg-primary/8 text-primary-text dark:bg-primary/16",
    solid: "bg-primary text-primary-foreground",
  },
  info: {
    dot: "bg-info",
    text: "text-info-foreground",
    tint: "bg-info/8 text-info-foreground dark:bg-info/16",
    solid: "bg-info-foreground text-background",
  },
  success: {
    dot: "bg-success",
    text: "text-success-foreground",
    tint: "bg-success/8 text-success-foreground dark:bg-success/16",
    solid: "bg-success-foreground text-background",
  },
  warning: {
    dot: "bg-warning",
    text: "text-warning-foreground",
    tint: "bg-warning/8 text-warning-foreground dark:bg-warning/16",
    solid: "bg-warning-foreground text-background",
  },
  destructive: {
    dot: "bg-destructive",
    text: "text-destructive-foreground",
    tint: "bg-destructive/8 text-destructive-foreground dark:bg-destructive/16",
    solid: "bg-destructive-foreground text-background",
  },
};

/** Hues that tell kinds apart and carry no meaning, for a category's icon. */
export type Hue = "chart-1" | "chart-2" | "chart-3" | "chart-4" | "chart-5";

/** An icon alone: a tone at the strength of its dot, since it needs less contrast than text, or a hue. */
export const ICON_TONE: Readonly<Record<Tone | Hue, string>> = {
  neutral: "text-muted-foreground",
  primary: "text-primary",
  info: "text-info",
  success: "text-success",
  warning: "text-warning",
  destructive: "text-destructive",
  "chart-1": "text-chart-1",
  "chart-2": "text-chart-2",
  "chart-3": "text-chart-3",
  "chart-4": "text-chart-4",
  "chart-5": "text-chart-5",
};
