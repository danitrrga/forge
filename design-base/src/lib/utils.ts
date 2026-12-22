import { createCn } from "cn/config";

/** Joins class names, the last of two that conflict winning. It must know the names of src/tokens.css: an unknown step conflicts with nothing. */
export const cn = createCn({
  extend: {
    theme: {
      text: ["3xs", "2xs", "row"],
      radius: ["3xs", "2xs", "pill", "circle"],
      leading: ["text"],
      tracking: ["title", "body", "figure"],
      shadow: ["raised", "floating", "overlay", "edge"],
      "inset-shadow": ["shine", "dent"],
      blur: ["scrim"],
      animate: ["skeleton"],
    },
    classGroups: {
      duration: [{ duration: ["fast", "base", "slow"] }],
      delay: [{ delay: ["slow"] }],
      "ring-w": [{ ring: ["hairline"] }],
    },
  },
});
