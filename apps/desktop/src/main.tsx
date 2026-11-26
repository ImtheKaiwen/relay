import { initStyleNonce, StyleNonceContext } from "@relay/ui";
import { type ReactNode, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/App";
import { ErrorBoundary } from "./app/ErrorBoundary";
import "@relay/ui/styles.css";
import "./app/styles.css";

const container = document.getElementById("root");
if (!container) throw new Error("root element missing");

// Must run before any dialog or list mounts: runtime <style> elements need the CSP nonce.
const styleNonce = initStyleNonce();
const root = createRoot(container);

function render(screen: ReactNode): void {
  root.render(
    <StrictMode>
      <ErrorBoundary>
        <StyleNonceContext.Provider value={styleNonce}>{screen}</StyleNonceContext.Provider>
      </ErrorBoundary>
    </StrictMode>,
  );
}

// `VITE_UI_LAB=1` builds the shared-component probe used to verify the packaged CSP. It is a
// static condition, so normal builds contain neither the screen nor its dependencies.
if (import.meta.env.VITE_UI_LAB === "1") {
  void import("@relay/ui/showcase").then(({ Showcase }) => {
    render(<Showcase platformLabel="Tauri paket denemesi (arayüz laboratuvarı)" showCspCounter />);
  });
} else {
  render(<App />);
}
