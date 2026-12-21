import "../tokens.css";
import { StrictMode, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import { Frame } from "./frame";
import { Gallery } from "./gallery";
import { useView } from "./view";

function App() {
  const view = useView();
  // On <html>, never on a box: popups render in <body>, and tokens derived in :root keep the light values inside a nested .dark.
  useLayoutEffect(() => {
    document.documentElement.classList.toggle("dark", view.theme === "dark");
  }, [view.theme]);
  return view.frame ? <Frame view={view} /> : <Gallery view={view} />;
}

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
