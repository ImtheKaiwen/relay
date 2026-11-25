import type { CatalogProvider } from "../api/contracts";

export interface ModelChoice {
  providerId: string;
  modelId: string;
}

/**
 * Why the saved model choice cannot be used right now (null = usable or unknown yet).
 * `catalogReady` is false until the runtime connection delivered a snapshot, so a slow start never
 * produces a false "model gone" alarm.
 */
export function selectionIssue(
  choice: ModelChoice | null,
  catalog: CatalogProvider[],
  catalogReady: boolean,
): string | null {
  if (!choice || !catalogReady) return null;
  const provider = catalog.find((p) => p.provider_id === choice.providerId);
  if (!provider) return "SELECTION_PROVIDER_GONE";
  if (!provider.models.includes(choice.modelId)) return "SELECTION_MODEL_GONE";
  if (!provider.selectable) return provider.unavailable_reason ?? "PROVIDER_UNAVAILABLE";
  return null;
}
