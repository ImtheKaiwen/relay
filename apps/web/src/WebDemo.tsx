import { Showcase } from "@relay/ui/showcase";

/**
 * Minimal web shell (WP-05B): it only proves the shared UI runs in a plain browser. There is no
 * runtime, no provider, no API key and no imitation of desktop host commands, so nothing here
 * can report a success that did not happen. The full web demo is WP-05E.
 */
export function WebDemo() {
  return (
    <>
      <div className="demo-banner" role="note">
        DEMO: gerçek asistan değil. Sesli görüşme, görevler ve duygu analizi bu sayfada yoktur;
        API anahtarı istenmez.
      </div>
      <Showcase platformLabel="Web önizlemesi · yerel çalışma ortamı bağlı değil" />
    </>
  );
}
