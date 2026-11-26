import { Button, VehicleStage } from "@relay/ui";
import { type VehicleSource, VehicleViewer } from "@relay/vehicle";
import { tr } from "../../shared/i18n/tr";
import { LiveTestConsent } from "../live/LiveTestConsent";
import type { SelectedModel, VoiceSession } from "../voice/useVoiceSession";

interface Props {
  session: VoiceSession;
  model: SelectedModel;
  connectionOpen: boolean;
  onPickModel: () => void;
  /** Stable reference: a new function would reload the model. */
  vehicle: VehicleSource;
}

/**
 * The default page. The 3D vehicle is the stage's `scene`; it draws on demand and stops while
 * `useWorkspaceActive()` is false (the page stays mounted but hidden).
 */
export function GaragePage({ session, model, connectionOpen, onPickModel, vehicle }: Props) {
  const { busy, sessionActive, isLive, catalogEntry, start } = session;
  const consent = isLive && !sessionActive && catalogEntry && model ? { catalogEntry, model } : null;

  return (
    <div className="garage">
      <VehicleStage
        scene={<VehicleViewer source={vehicle} />}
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
