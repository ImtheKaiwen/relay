import {
  ActivityList,
  AppHeader,
  ApprovalFrame,
  Badge,
  Button,
  DashboardLayout,
  Orb,
  type OrbVisual,
  SidePanel,
  TaskList,
  type TaskView,
  type ThemePreference,
  toast,
  Toaster,
  Transcript,
  useTheme,
  VehicleStage,
  VoiceDock,
  Waveform,
} from "@relay/ui";
import { Hand, Mic, Play, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";

type Scene = "idle" | "listening" | "thinking" | "speaking" | "approval";

const STATUS: Record<Scene, string> = {
  idle: "Hazır",
  listening: "Dinliyorum",
  thinking: "İşleniyor",
  speaking: "Konuşuyor",
  approval: "İzin bekliyor",
};
const ORB: Record<Scene, OrbVisual> = {
  idle: "idle",
  listening: "listening",
  thinking: "thinking",
  speaking: "speaking",
  approval: "approval",
};

/** A synthetic level so the visuals move; no microphone is opened. */
function useDemoLevel(active: boolean) {
  const level = useRef(0);
  useEffect(() => {
    if (!active) {
      level.current = 0;
      return;
    }
    let tick = 0;
    const timer = window.setInterval(() => {
      tick += 1;
      level.current = Math.max(0, 0.35 + 0.3 * Math.sin(tick / 3) + 0.2 * Math.sin(tick / 1.3));
    }, 60);
    return () => {
      window.clearInterval(timer);
    };
  }, [active]);
  return level;
}

/**
 * The real dashboard components with scripted sample data. There is no runtime, provider, key,
 * microphone or imitation of desktop commands; the banner says so and nothing is saved.
 */
export function WebDemo() {
  const [theme, setTheme] = useState<ThemePreference>("system");
  const [scene, setScene] = useState<Scene>("idle");
  const [tasks, setTasks] = useState<TaskView[]>([{ id: "t1", title: "Sunum taslağını gözden geçir (örnek)", done: false }]);
  useTheme(theme);
  const speaking = scene === "listening" || scene === "speaking";
  const level = useDemoLevel(speaking);

  const decide = (approve: boolean) => {
    if (approve) {
      setTasks((current) => [...current, { id: `t${String(current.length + 1)}`, title: "Su içmek (örnek)", done: false }]);
      toast({ title: "Örnek görev eklendi", description: "Demo: hiçbir veri kaydedilmedi." });
    }
    setScene("idle");
  };

  return (
    <div className="demo-shell">
      <div className="demo-banner" role="note">
        DEMO: gerçek asistan değil. Veriler örnektir; mikrofon açılmaz, API anahtarı istenmez, hiçbir şey kaydedilmez.
      </div>
      <AppHeader
        model="demo-model"
        onModel={() => {
          toast({ title: "Demo", description: "Model seçimi masaüstü uygulamasındadır." });
        }}
        connection={{ tone: "neutral", label: "Demo" }}
        theme={theme}
        onTheme={setTheme}
        onSettings={() => {
          toast({ title: "Demo", description: "Ayarlar masaüstü uygulamasındadır." });
        }}
      />
      <DashboardLayout
        stage={
          <VehicleStage
            controls={
              <div data-slot="demo-scenes" role="group" aria-label="Demo durumları" className="flex flex-wrap justify-center gap-2">
                {(Object.keys(STATUS) as Scene[]).map((value) => (
                  <Button
                    key={value}
                    size="sm"
                    variant={scene === value ? "default" : "outline"}
                    aria-pressed={scene === value}
                    onClick={() => {
                      setScene(value);
                    }}
                  >
                    {STATUS[value]}
                  </Button>
                ))}
              </div>
            }
          />
        }
        dock={
          <VoiceDock
            orb={<Orb state={ORB[scene]} level={level} />}
            status={<p role="status">{STATUS[scene]}</p>}
            detail={<p>{speaking ? "Sen: Su içmeyi yapılacaklarıma ekle (örnek)" : "Demo: bir durum seçin."}</p>}
            waveform={<Waveform level={level} active={speaking} />}
            controls={
              <>
                <Button
                  onClick={() => {
                    setScene("listening");
                  }}
                >
                  <Play aria-hidden="true" />
                  Demoyu oynat
                </Button>
                <Button variant="outline" disabled>
                  <Mic aria-hidden="true" />
                  Mikrofon (demoda kapalı)
                </Button>
                <Button
                  variant="outline"
                  disabled={scene !== "speaking"}
                  onClick={() => {
                    setScene("listening");
                  }}
                >
                  <Hand aria-hidden="true" />
                  Sözünü kes
                </Button>
                <Button
                  variant="outline"
                  disabled={scene === "idle"}
                  onClick={() => {
                    setScene("idle");
                  }}
                >
                  <Square aria-hidden="true" />
                  Bitir
                </Button>
              </>
            }
          />
        }
        side={
          <SidePanel
            top={
              scene === "approval" ? (
                <ApprovalFrame role="alertdialog" aria-modal="false" aria-label="Örnek onay">
                  <strong>İzin gerekiyor: görev ekle (örnek)</strong>
                  <p>Su içmek</p>
                  <div data-slot="approval-actions" className="flex gap-2">
                    <Button
                      onClick={() => {
                        decide(true);
                      }}
                    >
                      Yalnız bu kez izin ver
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => {
                        decide(false);
                      }}
                    >
                      Reddet
                    </Button>
                  </div>
                </ApprovalFrame>
              ) : undefined
            }
            tabs={[
              { id: "tasks", label: "Görevler", count: tasks.length, content: <TaskList label="Görevler" empty="Görev yok." items={tasks} /> },
              {
                id: "activity",
                label: "Etkinlik",
                content: (
                  <ActivityList
                    label="Araç etkinliği"
                    empty="Henüz araç etkinliği yok."
                    items={[{ id: "a1", name: "tasks.list", status: "succeeded", statusText: "Tamamlandı (örnek)" }]}
                  />
                ),
              },
              {
                id: "transcript",
                label: "Transkript",
                content: (
                  <Transcript
                    label="Konuşma metni"
                    empty="Henüz konuşma yok."
                    lines={[
                      { id: 1, speaker: "user", speakerLabel: "Sen", text: "Su içmeyi yapılacaklarıma ekle.", final: true },
                      { id: 2, speaker: "assistant", speakerLabel: "Relay", text: "Onayınızı bekliyorum. (örnek)", final: true },
                    ]}
                  />
                ),
              },
            ]}
            footer={
              <div data-slot="demo-emotion" className="rounded-lg border border-border bg-card p-3 text-sm">
                <strong>Tahmini ses tonu</strong> <Badge>demo</Badge>
                <p className="text-muted-foreground">Duygu analizi web demosunda çalışmaz.</p>
              </div>
            }
          />
        }
      />
      <Toaster label="Bildirim" closeLabel="Bildirimi kapat" />
    </div>
  );
}
