import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { WebDemo } from "./WebDemo";
import "@relay/ui/styles.css";
import "./web.css";

const container = document.getElementById("root");
if (!container) throw new Error("root element missing");

createRoot(container).render(
  <StrictMode>
    <WebDemo />
  </StrictMode>,
);
