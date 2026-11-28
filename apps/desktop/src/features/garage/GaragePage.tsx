import { Button, VehicleStage } from "@relay/ui";
import { type VehicleController, type VehicleSource, VehicleViewer } from "@relay/vehicle";
import { tr } from "../../shared/i18n/tr";
import type { SelectedModel } from "../voice/useVoiceSession";

interface Props {
  model: SelectedModel;
  onPickModel: () => void;
  /** Stable reference: a new function would reload the model. */
  vehicle: VehicleSource;
  /** The vehicle's state lives above the page. */
  vehicleControl: VehicleController;
}

/**
 * The default page. The 3D vehicle is the stage's `scene`; it draws on demand and stops while
 * `useWorkspaceActive()` is false (the page stays mounted but hidden).
 */
export function GaragePage({ model, onPickModel, vehicle, vehicleControl }: Props) {
  return (
    <div className="garage">
      <VehicleStage
        scene={<VehicleViewer source={vehicle} control={vehicleControl} />}
        overlay={
          !model ? (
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
