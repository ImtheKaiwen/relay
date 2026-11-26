import {
  ActivityList,
  ApprovalCardView,
  AppShell,
  Badge,
  Button,
  ConversationView,
  type LineView,
  MicState,
  Orb,
  type OrbVisual,
  PageBody,
  PAGES,
  type PageId,
  PANEL_WIDTH,
  TasksView,
  type TaskView,
  ThemeToggle,
  type ThemePreference,
  toast,
  Toaster,
  useTheme,
  VehicleStage,
  VoiceDock,
  Waveform,
  WorkspacePages,
} from "@relay/ui";
import { localHttpSource, VehicleViewer } from "@relay/vehicle";
import { Hand, Mic, Play, Square } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

/** Served by the local dev/preview server only (vite.config.ts); a build never contains it. */
const vehicle = localHttpSource("/__vehicle");

type Scene = "idle" | "listening" | "thinking" | "speaking" | "approval";

const STATUS: Record<Scene, string> = {
  idle: "Hazır",
  listening: "Dinliyorum",
  thinking: "İşleniyor",
  speaking: "Relay konuşuyor",
  approval: "İzin bekliyor",
};
const ORB: Record<Scene, OrbVisual> = {
  idle: "idle",
  listening: "listening",
  thinking: "thinking",
  speaking: "speaking",
  approval: "approval",
};
const LINES: LineView[] = [
  { id: 1, speaker: "user", speakerLabel: "Siz", text: "Su içmeyi yapılacaklarıma ekle. (örnek)", final: true },
  { id: 2, speaker: "assistant", speakerLabel: "Relay", text: "Onayınızı bekliyorum. (örnek)", final: true },
];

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
 * The real shared frame and views with scripted sample data. There is no runtime, provider, key,
 * microphone or imitation of desktop commands; the banner says so and nothing is saved - not even
 * the layout.
 */
export function WebDemo() {
  const [theme, setTheme] = useState<ThemePreference>("system");
  const [page, setPage] = useState<PageId>("garage");
  const [scene, setScene] = useState<Scene>("idle");
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth >= 1200);
  const [panelOpen, setPanelOpen] = useState(false);
  const [panelWidth, setPanelWidth] = useState<number>(PANEL_WIDTH.default);
  const [tasks, setTasks] = useState<TaskView[]>([{ id: "t1", title: "Sunum taslağını gözden geçir (örnek)", done: false }]);
  useTheme(theme);
  const speaking = scene === "listening" || scene === "speaking";
  const level = useDemoLevel(speaking);

  const decide = (approve: boolean) => {
    if (approve) {
      setTasks((current) => [...current, { id: `t${String(current.length + 1)}`, title: "Su içmek (örnek)", done: false }]);
      toast({
        title: "Örnek görev eklendi",
        description: "Demo: kaydedilmedi",
        action: {
          label: "Görevi gör",
          onSelect: () => {
            setPage("tasks");
          },
        },
      });
    }
    setScene("idle");
  };

  const conversation = (variant: "page" | "panel") => (
    <ConversationView
      variant={variant}
      label="Konuşma metni"
      lines={LINES}
      empty="Henüz konuşma yok."
      emptyHint="Konuşma burada yazıya dökülür."
      note="Demo: örnek konuşma."
    />
  );

  const pages: Record<PageId, () => ReactNode> = {
    garage: () => (
      <div className="garage">
        <VehicleStage
          scene={<VehicleViewer source={vehicle} />}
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
      </div>
    ),
    tasks: () => <TasksView tasks={tasks} note="Demo: örnek görevler, hiçbir yere kaydedilmez." />,
    conversations: () => conversation("page"),
    activity: () => (
      <PageBody description="Demo: örnek araç etkinliği.">
        <ActivityList
          label="Araç etkinliği"
          empty="Henüz araç etkinliği yok."
          items={[
            {
              id: "a1",
              name: "tasks.list",
              title: "Görevleri listele",
              status: "succeeded",
              statusText: "Tamamlandı (örnek)",
              steps: ["Model aracı çağırdı (örnek)", "Sonuç modele iletildi (örnek)"],
            },
          ]}
        />
      </PageBody>
    ),
    settings: () => (
      <PageBody description="Demo: yalnız görünüm değiştirilebilir. Model, anahtar, ses cihazları ve duygu analizi masaüstü uygulamasındadır.">
        <div className="demo-settings">
          <span data-slot="demo-label">Görünüm</span>
          <ThemeToggle value={theme} onChange={setTheme} />
        </div>
      </PageBody>
    ),
  };

  return (
    <AppShell
      page={page}
      title={PAGES[page].title}
      onNavigate={setPage}
      sidebarOpen={sidebarOpen}
      onSidebarOpenChange={setSidebarOpen}
      counts={{ tasks: tasks.filter((task) => !task.done).length }}
      model={{ label: "Demo modeli", id: "demo-model" }}
      onModel={() => {
        toast({ title: "Demo", description: "Model seçimi masaüstündedir" });
      }}
      connection={{ tone: "neutral", label: "Demo" }}
      theme={theme}
      onTheme={setTheme}
      banner={
        <div className="demo-banner" role="note">
          DEMO: gerçek asistan değil. Veriler örnektir; mikrofon açılmaz, API anahtarı istenmez, hiçbir şey kaydedilmez.
        </div>
      }
      headerStatus={<Badge>demo</Badge>}
      notice={<Toaster label="Bildirim" closeLabel="Bildirimi kapat" />}
      panel={{
        open: panelOpen,
        onOpenChange: setPanelOpen,
        width: panelWidth,
        onWidthChange: setPanelWidth,
        content: conversation("panel"),
      }}
      approvals={
        scene === "approval" ? (
          <ApprovalCardView
            titleId="demo-approval"
            title="İşlem için izniniz gerekiyor"
            operation="Görev ekle (örnek)"
            summary="Su içmek"
            resource="Örnek görev listesi (demo)"
            secondsLeft={null}
            note="Demo: onaylasanız da hiçbir şey kaydedilmez."
            approveLabel="İzin ver"
            denyLabel="Reddet"
            onApprove={() => {
              decide(true);
            }}
            onDeny={() => {
              decide(false);
            }}
          />
        ) : undefined
      }
      dock={
        <VoiceDock
          emphasis={speaking}
          orb={<Orb state={ORB[scene]} level={level} />}
          status={<p role="status">{STATUS[scene]}</p>}
          badge={<MicState on={false} label="Mikrofon kapalı (örnek ses)" />}
          detail={<p>{speaking ? "Siz: Su içmeyi yapılacaklarıma ekle (örnek)" : "Demo: Garaj sayfasından bir durum seçin."}</p>}
          waveform={<Waveform level={level} active={speaking} />}
          controls={
            <>
              <Button
                size="lg"
                onClick={() => {
                  setScene("listening");
                }}
              >
                <Play aria-hidden="true" />
                Demoyu oynat
              </Button>
              <Button size="lg" variant="outline" disabled>
                <Mic aria-hidden="true" />
                Mikrofon (demoda kapalı)
              </Button>
              <Button
                size="lg"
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
                size="lg"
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
    >
      <WorkspacePages page={page} render={pages} />
    </AppShell>
  );
}
