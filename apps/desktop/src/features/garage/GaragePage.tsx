import { Button, VehicleStage } from "@relay/ui";
import { tr } from "../../shared/i18n/tr";
import { LiveTestConsent } from "../live/LiveTestConsent";
import type { SelectedModel, VoiceSession } from "../voice/useVoiceSession";

interface Props {
  session: VoiceSession;
  model: SelectedModel;
  connectionOpen: boolean;
  onPickModel: () => void;
}

/**
 * The default page. WP-05D mounts the 3D vehicle as the stage's `scene`; that scene must stop its
 * render loop while `useWorkspaceActive()` is false (the page stays mounted but hidden).
 */
export function GaragePage({ session, model, connectionOpen, onPickModel }: Props) {
  const { busy, sessionActive, isLive, catalogEntry, start } = session;
  const consent = isLive && !sessionActive && catalogEntry && model ? { catalogEntry, model } : null;

  return (
    <div className="garage">
      <VehicleStage
        overlay={
          consent ? (
            <LiveTestConsent
              provider={consent.catalogEntry}
              modelId={consent.model.modelId}
              disabled={busy || !connectionOpen}
              onStart={(value) => void start(value)}
            />
          ) : !model ? (
            <section className="card stack garage-empty" aria-label={tr.models.title}>
              <p>{tr.live.pickModel}</p>
              <Button size="lg" onClick={onPickModel}>
                {tr.models.title}
              </Button>
            </section>
          ) : undefined
        }
      />
    </div>
  );
}
