/*
 * Manual controls for the simulated vehicle. It shows only what the loaded model can do, sends the
 * same commands the assistant will later send, and says which features this model lacks.
 */

import { Button, Slider, Switch } from "@relay/ui";
import { RotateCcw } from "lucide-react";
import { useId, useSyncExternalStore } from "react";
import { LIGHT_IDS, type LightId, type OpeningState, type VehicleCapabilities, type VehicleController } from "./control";
import { OPENING_IDS, type OpeningId } from "./manifest";

const LIGHT_LABELS: Record<LightId, string> = {
  "headlights.low": "Farlar",
  "headlights.high": "Uzun far",
  "indicator.left": "Sol sinyal",
  "indicator.right": "Sağ sinyal",
  hazard: "Dörtlüler",
  interior: "İç aydınlatma",
};

function openingLabel(id: OpeningId, driverSide: VehicleCapabilities["driverSide"]): string {
  if (id === `door.front_${driverSide}`) return "Sürücü kapısı";
  if (id === "door.front_left" || id === "door.front_right") return "Yolcu kapısı";
  const labels: Record<Exclude<OpeningId, "door.front_left" | "door.front_right">, string> = {
    "door.rear_left": "Sol arka kapı",
    "door.rear_right": "Sağ arka kapı",
    "window.front_left": "Sol ön cam",
    "window.front_right": "Sağ ön cam",
    "window.rear_left": "Sol arka cam",
    "window.rear_right": "Sağ arka cam",
    hood: "Ön kapak",
    trunk: "Bagaj",
    "mirror.left": "Sol ayna (katla)",
    "mirror.right": "Sağ ayna (katla)",
    roof: "Açılır tavan",
  };
  return labels[id];
}

/** Features of the contract that this model has no part for. */
function missingFeatures({ openings, lights, steering }: VehicleCapabilities): string[] {
  const none = (prefix: string) => !openings.some((id) => id.startsWith(prefix));
  const missing: string[] = [];
  if (!openings.includes("door.rear_left") && !openings.includes("door.rear_right")) missing.push("arka kapılar");
  if (none("window.")) missing.push("camlar");
  if (!openings.includes("trunk")) missing.push("bagaj");
  if (!lights.includes("headlights.high")) missing.push("uzun far");
  if (!lights.includes("interior")) missing.push("iç aydınlatma");
  if (none("mirror.")) missing.push("katlanır ayna");
  if (!openings.includes("roof")) missing.push("açılır tavan");
  if (!steering) missing.push("hareketli direksiyon ve tekerlek");
  return missing;
}

/** Where the part is, and where it is going while it moves. */
function describe({ current, target }: OpeningState): string {
  const now = Math.round(current);
  const goal = Math.round(target);
  if (now !== goal) return `%${String(now)} → %${String(goal)}`;
  return goal === 0 ? "Kapalı" : `%${String(goal)} açık`;
}

function Opening({ id, label, state, control }: { id: OpeningId; label: string; state: OpeningState; control: VehicleController }) {
  const open = (percent: number) => {
    control.execute({ type: "set_opening", target: id, percent });
  };
  const closed = state.target === 0;
  return (
    <div data-slot="vehicle-opening" data-part={id} className="flex flex-col gap-1.5">
      <div className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{label}</span>
        <Button
          size="sm"
          variant="outline"
          className="h-7 w-16 px-0"
          aria-label={`${label}: ${closed ? "aç" : "kapat"}`}
          onClick={() => {
            open(closed ? 100 : 0);
          }}
        >
          {closed ? "Aç" : "Kapat"}
        </Button>
      </div>
      <div className="flex items-center gap-2">
        <Slider
          className="min-w-0 flex-1"
          thumbLabel={`${label} açıklığı`}
          valueText={`yüzde ${String(Math.round(state.target))}`}
          min={0}
          max={100}
          step={5}
          value={[state.target]}
          onValueChange={([value]) => {
            if (value !== undefined) open(value);
          }}
        />
        <span data-slot="vehicle-opening-value" className="w-20 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
          {describe(state)}
        </span>
      </div>
    </div>
  );
}

function Light({ id, on, control }: { id: LightId; on: boolean; control: VehicleController }) {
  const label = useId();
  return (
    <div data-slot="vehicle-light" data-light={id} className="flex items-center justify-between gap-2">
      <span id={label} className="min-w-0 truncate text-sm">
        {LIGHT_LABELS[id]}
      </span>
      <Switch
        aria-labelledby={label}
        checked={on}
        onCheckedChange={(checked) => {
          control.execute({ type: "set_light", light: id, on: checked });
        }}
      />
    </div>
  );
}

export function ControlPanel({ id, control }: { id: string; control: VehicleController }) {
  const state = useSyncExternalStore(control.subscribe, control.getState);
  const { capabilities } = state;
  const openings = OPENING_IDS.filter((part) => capabilities.openings.includes(part));
  const doors = openings.filter((part) => part.startsWith("door."));
  const missing = missingFeatures(capabilities);
  const allDoors = (percent: number) => {
    control.execute({ type: "set_opening", target: "door.all", percent });
  };

  return (
    <section
      id={id}
      data-slot="vehicle-controls"
      aria-label="Araç kontrolleri"
      className="flex max-h-[55%] shrink-0 flex-col gap-3 overflow-y-auto border-t border-border p-3 @[34rem]:max-h-none @[34rem]:w-64 @[34rem]:border-t-0 @[34rem]:border-l"
    >
      {openings.map((part) => {
        const value = state.openings[part];
        return value ? (
          <Opening key={part} id={part} label={openingLabel(part, capabilities.driverSide)} state={value} control={control} />
        ) : null;
      })}
      {doors.length > 1 && (
        <div role="group" aria-label="Tüm kapılar" className="flex items-center gap-2">
          <span className="min-w-0 flex-1 truncate text-sm font-medium">Tüm kapılar</span>
          <Button size="sm" variant="outline" className="h-7 w-14 px-0" aria-label="Tüm kapıları aç" onClick={() => { allDoors(100); }}>
            Aç
          </Button>
          <Button size="sm" variant="outline" className="h-7 w-14 px-0" aria-label="Tüm kapıları kapat" onClick={() => { allDoors(0); }}>
            Kapat
          </Button>
        </div>
      )}
      {capabilities.lights.length > 0 && (
        <div role="group" aria-label="Işıklar" className="flex flex-col gap-2 border-t border-border pt-3">
          {LIGHT_IDS.filter((light) => capabilities.lights.includes(light)).map((light) => (
            <Light key={light} id={light} on={state.lights[light] === true} control={control} />
          ))}
        </div>
      )}
      <Button
        size="sm"
        variant="secondary"
        className="shrink-0"
        onClick={() => {
          control.execute({ type: "reset" });
        }}
      >
        <RotateCcw aria-hidden="true" />
        Başlangıca döndür
      </Button>
      {missing.length > 0 && (
        <p data-slot="vehicle-unsupported" className="text-xs text-subtle-foreground">
          Bu modelde yok: {missing.join(", ")}.
        </p>
      )}
    </section>
  );
}
