/* How identifiers and times are written for people. The raw values stay available as tooltips. */

export function modelLabel(modelId: string): string {
  if (modelId.startsWith("fake")) return "Test modeli";
  const live = /^gpt-live-(.+)$/.exec(modelId);
  if (live) return `GPT-Live ${live[1] ?? ""}`;
  const realtime = /^gpt-realtime(.*)$/.exec(modelId);
  if (realtime) return `GPT-Realtime${(realtime[1] ?? "").replaceAll("-", " ")}`;
  return modelId;
}

/** ISO instants become "26 Kas 14:32"; anything else (a date, free text) is shown as stored. */
export function formatWhen(value: string | null | undefined): string | null {
  if (!value) return null;
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (dateOnly) {
    const day = new Date(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]));
    return day.toLocaleDateString("tr-TR", { day: "numeric", month: "short" });
  }
  const time = /^\d{4}-\d{2}-\d{2}T/.test(value) ? Date.parse(value) : Number.NaN;
  if (Number.isNaN(time)) return value;
  return new Date(time).toLocaleString("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
