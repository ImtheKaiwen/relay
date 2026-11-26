import { Transcript } from "@relay/ui";
import { tr } from "../../shared/i18n/tr";
import type { TranscriptLine } from "./sessionReducer";

/** Relay's existing transcript events in the shared conversation layout. */
export function TranscriptList({ lines }: { lines: TranscriptLine[] }) {
  return (
    <Transcript
      label="Konuşma metni"
      empty={tr.live.transcriptEmpty}
      emptyHint={tr.live.transcriptHint}
      lines={lines.map((line) => ({
        id: line.id,
        speaker: line.speaker,
        speakerLabel: line.speaker === "user" ? tr.live.you : tr.live.assistant,
        text: line.text,
        final: line.final,
      }))}
    />
  );
}
