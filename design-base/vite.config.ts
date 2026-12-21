import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, normalizePath, type Plugin } from "vite";

const src = normalizePath(fileURLToPath(new URL("./src", import.meta.url)));

/* Tailwind tells Vite to watch globs, which Vite never matches: without this a file created while the server runs has no
   styles until the next start. Seen failing without it: a class in a new file is missing from the served tokens.css. */
const styleNewFiles: Plugin = {
  name: "style-new-files",
  hotUpdate({ type, file, modules }) {
    if (type !== "create" || !file.startsWith(`${src}/`)) return;
    const tokens = this.environment.moduleGraph.getModulesByFile(`${src}/tokens.css`) ?? [];
    return [...new Set([...modules, ...tokens])];
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss(), styleNewFiles],
  resolve: { alias: { "@": src } },
});
