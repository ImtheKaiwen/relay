import { Button, ConversationView } from "@relay/ui";
import { tr } from "../../shared/i18n/tr";
import type { VoiceSession } from "../voice/useVoiceSession";

/**
 * The existing transcript events, as a page or in the side panel (only one of the two is ever
 * mounted, so the single `textRef` input is unambiguous). Nothing new is transcribed or stored.
 */
export function SessionConversation({ session, variant }: { session: VoiceSession; variant: "page" | "panel" }) {
  const { state, textInput, textRef, sessionActive, sendText } = session;
  return (
    <ConversationView
      variant={variant}
      label="Konuşma metni"
      empty={tr.live.transcriptEmpty}
      emptyHint={tr.live.transcriptHint}
      note={tr.live.transcriptNote}
      lines={state.transcript.map((line) => ({
        id: line.id,
        speaker: line.speaker,
        speakerLabel: line.speaker === "user" ? tr.live.you : tr.live.assistant,
        text: line.text,
        final: line.final,
      }))}
      composer={
        textInput ? (
          <form className="composer" onSubmit={(e) => void sendText(e)} aria-label={tr.live.testInput}>
            <input
              ref={textRef}
              className="input"
              placeholder={tr.live.testHint}
              aria-label={tr.live.testInput}
              maxLength={500}
              disabled={!sessionActive}
            />
            <Button type="submit" size="lg" variant="outline" disabled={!sessionActive}>
              {tr.live.send}
            </Button>
          </form>
        ) : undefined
      }
    />
  );
}
