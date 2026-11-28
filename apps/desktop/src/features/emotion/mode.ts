import type { EmotionModeName } from "../../shared/api/contracts";

/** v2: sharing became real. A choice made under v1 text does not cover it. */
export const EMOTION_CONSENT_VERSION = "emotion-consent-v2";

export interface EmotionConsentValue {
  localAnalysis: boolean;
  /** Send a fixed speaking-style note to OpenAI. Only meaningful with local analysis. */
  share: boolean;
}

export function modeFor(consent: EmotionConsentValue): EmotionModeName {
  if (!consent.localAnalysis) return "off";
  return consent.share ? "adaptive" : "visual_only";
}

export function consentFor(mode: EmotionModeName): EmotionConsentValue {
  return { localAnalysis: mode !== "off", share: mode === "adaptive" };
}

export function setModePayload(mode: EmotionModeName) {
  return {
    mode,
    consent_version: EMOTION_CONSENT_VERSION,
    local_analysis_consent: mode !== "off",
    share_with_provider_consent: mode === "adaptive",
  };
}
