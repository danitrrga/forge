import { createCn } from "cn/config";

const DURATIONS = ["fast", "base", "slow", "arrival"];

/** Joins class names, the last of two that conflict winning. It must know the names of src/tokens.css: an unknown step conflicts with nothing. */
export const cn = createCn({
  extend: {
    theme: {
      text: ["3xs", "2xs", "row"],
      radius: ["3xs", "2xs"],
      shadow: ["raised", "floating", "overlay", "edge"],
      "inset-shadow": ["shine", "dent"],
      blur: ["scrim"],
      animate: ["skeleton"],
    },
    classGroups: {
      duration: [{ duration: DURATIONS }],
      delay: [{ delay: DURATIONS }],
      "ring-w": [{ ring: ["hairline"] }],
    },
  },
});
