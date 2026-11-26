/**
 * Style nonce for the strict release CSP (`style-src 'self'`, no 'unsafe-inline').
 *
 * Tauri adds a per-load nonce to `<style>` elements found in the bundled HTML and to the CSP
 * header. `index.html` carries one empty `<style data-csp-nonce>` for that purpose; the value is
 * read once and handed to the libraries that create `<style>` elements at runtime (Radix
 * viewports through their `nonce` prop, the dialog scroll lock through `get-nonce`).
 * In a plain browser (dev server, web demo) there is no nonce and nothing changes.
 */
import { setNonce } from "get-nonce";
import { createContext } from "react";

export function readStyleNonce(doc: Document = document): string | undefined {
  const element = doc.querySelector<HTMLStyleElement>("style[data-csp-nonce]");
  // The `nonce` IDL property keeps the value that the attribute no longer exposes.
  return element?.nonce || undefined;
}

export function initStyleNonce(doc: Document = document): string | undefined {
  const nonce = readStyleNonce(doc);
  if (nonce) setNonce(nonce);
  return nonce;
}

export const StyleNonceContext = createContext<string | undefined>(undefined);
