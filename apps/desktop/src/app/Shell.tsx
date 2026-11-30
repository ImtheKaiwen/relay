import {
  AppShell,
  Badge,
  PAGES,
  PageBody,
  type PageId,
  type StatusTone,
  TasksView,
  toast,
  Toaster,
  WorkspacePages,
} from "@relay/ui";
import { createVehicleController } from "@relay/vehicle";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { ApprovalCard } from "../features/approvals/ApprovalCard";
import { SessionConversation } from "../features/conversation/SessionConversation";
import { ApiKeySetup } from "../features/credentials/ApiKeySetup";
import { EmotionAskDialog } from "../features/emotion/EmotionAskDialog";
import { EmotionIndicator } from "../features/emotion/EmotionIndicator";
import { consentFor, type EmotionConsentValue, modeFor, setModePayload } from "../features/emotion/mode";
import { GaragePage } from "../features/garage/GaragePage";
import { LiveTestDialog } from "../features/live/LiveTestDialog";
import { ModelSelection } from "../features/models/ModelSelection";
import { Recovery } from "../features/recovery/Recovery";
import { Settings } from "../features/settings/Settings";
import { taskViews } from "../features/tasks/taskViews";
import { useVehicleCommands } from "../features/vehicle/useVehicleCommands";
import { ToolActivityList } from "../features/voice/ToolActivityList";
import { sessionAlerts } from "../features/voice/SessionAlerts";
import { SessionDock } from "../features/voice/SessionDock";
import type { ToolActivity } from "../features/voice/sessionReducer";
import { useVoiceSession } from "../features/voice/useVoiceSession";
import type { DesktopHostClient } from "../shared/api/hostClient";
import { modelLabel } from "../shared/format";
import { tr } from "../shared/i18n/tr";
import { loadLayout, type Preferences, saveLayout } from "../shared/state/preferences";
import { selectionIssue } from "../shared/state/selection";
import type { RuntimeController } from "./useRuntime";

/** A page of the sidebar, or one of the two sub-screens of Settings. */
export type ShellRoute = PageId | "apiKey" | "model";

interface Props {
  host: DesktopHostClient;
  runtime: RuntimeController;
  prefs: Preferences;
  updatePrefs: (patch: Partial<Preferences>) => void;
  route: ShellRoute;
  setRoute: (route: ShellRoute) => void;
}

const CONNECTION: Record<string, { tone: StatusTone; label: string }> = {
  open: { tone: "ok", label: "Bağlı" },
  connecting: { tone: "neutral", label: "Bağlanıyor" },
  disconnected: { tone: "neutral", label: "Bağlı değil" },
  unavailable: { tone: "error", label: "Bağlantı yok" },
  auth_failed: { tone: "error", label: "Yerel doğrulama başarısız" },
};

/** One notification per task the runtime verified as saved - never because the assistant said so. */
function useTaskSavedToast(tools: ToolActivity[], onView: () => void) {
  const announced = useRef<Set<string> | null>(null);
  const view = useRef(onView);
  useEffect(() => {
    view.current = onView;
  }, [onView]);
  useEffect(() => {
    const saved = tools.filter((t) => t.toolName === "tasks.add" && t.status === "succeeded");
    if (announced.current === null) {
      announced.current = new Set(saved.map((t) => t.callId));
      return;
    }
    for (const tool of saved) {
      if (announced.current.has(tool.callId)) continue;
      announced.current.add(tool.callId);
      const title = typeof tool.target.title === "string" ? tool.target.title : undefined;
      toast({
        title: tr.live.taskSaved,
        ...(title ? { description: title } : {}),
        action: {
          label: tr.live.viewTask,
          onSelect: () => {
            view.current();
          },
        },
      });
    }
  }, [tools]);
}

/**
 * The application frame. The voice session (one microphone capture, one playback) lives HERE,
 * above the pages, so navigating, collapsing the sidebar, opening the transcript or switching
 * theme never stops the conversation. The dock and pending approvals are on every page.
 */
export function Shell({ host, runtime, prefs, updatePrefs, route, setRoute }: Props) {
  const session = useVoiceSession(runtime, prefs.model);
  const { refreshCatalog } = runtime;
  const catalogReady = runtime.state.connection === "open" && runtime.state.catalog.length > 0;
  const issue = selectionIssue(prefs.model, runtime.state.catalog, catalogReady);
  const { applyOutputDevice, state } = session;
  const vehicle = useCallback(() => host.vehicleModel(), [host]);
  // The simulated car, above the pages: the same `execute` will later serve voice commands.
  const [vehicleControl] = useState(createVehicleController);
  useVehicleCommands(runtime, vehicleControl);
  // The paid-session consent opens in its own window, not inside the vehicle stage.
  const [consentOpen, setConsentOpen] = useState(false);
  const [layout, setLayout] = useState(() => loadLayout(window.innerWidth));
  const page: PageId = route === "apiKey" || route === "model" ? "settings" : route;
  const override = route === "apiKey" || route === "model" ? route : null;

  // Entering the model or settings screen asks for a fresh catalog (the key may have changed).
  // A speaker chosen in Settings applies to the running session when the user leaves it.
  useEffect(() => {
    if (route === "model" || route === "settings") refreshCatalog();
    if (route !== "settings") applyOutputDevice();
  }, [route, refreshCatalog, applyOutputDevice]);

  const updateLayout = useCallback((patch: Partial<ReturnType<typeof loadLayout>>) => {
    setLayout((current) => {
      const next = { ...current, ...patch };
      saveLayout(next);
      return next;
    });
  }, []);

  useTaskSavedToast(state.tools, () => {
    setRoute("tasks");
  });

  const restartRuntime = () => {
    void host.restartRuntime().catch(() => undefined);
    runtime.reconnect();
  };
  const runtimeDown = runtime.state.connection === "unavailable" || runtime.state.connection === "auth_failed";
  const connectionOpen = runtime.state.connection === "open";
  const modelId = session.activeModel?.modelId ?? null;
  const emotionOn = state.emotionStatus !== null && state.emotionStatus.mode !== "off";
  const requestEmotion = async (...modes: ("off" | "visual_only" | "adaptive")[]) => {
    const client = runtime.getClient();
    for (const mode of modes) await client?.request("emotion.set_mode", setModePayload(mode)).catch(() => null);
  };
  const answerEmotion = (value: EmotionConsentValue) => {
    updatePrefs({ emotionAsked: true, emotionMode: modeFor(value) });
    void requestEmotion(modeFor(value));
  };
  // Selecting the current mode again makes the runtime load a failed model once more.
  const retryEmotion = () => void requestEmotion(state.emotionStatus?.mode ?? "off");

  const recovery: ReactNode = runtimeDown && route !== "settings" && (
    <div className="recovery-slot">
      <Recovery
        authFailed={runtime.state.connection === "auth_failed"}
        lastErrorCode={runtime.runtimeStatus?.last_error_code ?? null}
        onRetry={restartRuntime}
      />
    </div>
  );

  const pages: Record<PageId, () => ReactNode> = {
    garage: () => (
      <GaragePage
        model={prefs.model}
        vehicle={vehicle}
        vehicleControl={vehicleControl}
        onPickModel={() => {
          setRoute("model");
        }}
      />
    ),
    tasks: () => <TasksView tasks={taskViews(state.tasks)} note={tr.live.tasksNote} />,
    conversations: () => <SessionConversation session={session} variant="page" />,
    activity: () => (
      <PageBody description={tr.live.activityNote}>
        <ToolActivityList tools={state.tools} />
      </PageBody>
    ),
    settings: () => (
      <Settings
        host={host}
        runtime={runtime}
        theme={prefs.theme}
        onTheme={(theme) => {
          updatePrefs({ theme });
        }}
        onChangeModel={() => {
          setRoute("model");
        }}
        model={prefs.model}
        modelIssue={issue}
        onRestartRuntime={restartRuntime}
        onEmotionMode={(mode) => {
          updatePrefs({ emotionMode: mode });
        }}
        liveMicrophone={session.micOn}
      />
    ),
  };

  const sub =
    override === "apiKey" ? (
      <PageBody>
        <ApiKeySetup
          host={host}
          runtimeActive={connectionOpen ? runtime.state.apiKeyConfigured : null}
          onRestartRuntime={restartRuntime}
          onDone={(status) => {
            refreshCatalog();
            // A failed runtime hand-over stays on this screen so the user sees why.
            if (status.runtime !== "failed") setRoute("model");
          }}
          onSkip={() => {
            setRoute("model");
          }}
        />
      </PageBody>
    ) : override === "model" ? (
      <PageBody>
        <ModelSelection
          providers={runtime.state.catalog}
          selected={prefs.model}
          runtimeAvailable={connectionOpen}
          issue={issue}
          onAddKey={
            host.kind === "web"
              ? undefined
              : () => {
                  setRoute("apiKey");
                }
          }
          onRefresh={refreshCatalog}
          onSelect={(choice) => {
            updatePrefs({ model: choice, onboardingCompleted: true });
            setRoute("garage");
          }}
        />
      </PageBody>
    ) : undefined;

  return (
    <AppShell
      page={page}
      title={override === "apiKey" ? tr.apiKey.title : override === "model" ? tr.models.title : PAGES[page].title}
      onNavigate={setRoute}
      sidebarOpen={layout.sidebarOpen}
      onSidebarOpenChange={(sidebarOpen) => {
        updateLayout({ sidebarOpen });
      }}
      counts={{ tasks: state.tasks.filter((task) => task.status !== "done").length }}
      model={modelId ? { label: modelLabel(modelId), id: modelId } : null}
      onModel={() => {
        setRoute("model");
      }}
      connection={CONNECTION[runtime.state.connection] ?? { tone: "neutral", label: runtime.state.connection }}
      theme={prefs.theme}
      onTheme={(theme) => {
        updatePrefs({ theme });
      }}
      banner={
        host.kind === "mock" ? (
          <div className="banner" role="note">
            {tr.mock.banner}
          </div>
        ) : undefined
      }
      headerStatus={
        session.isFake ? (
          <Badge tone="warning" title={tr.live.fakeBadge}>
            <span className="badge-long">{tr.live.fakeBadge}</span>
            <span className="badge-short" aria-hidden="true">
              TEST
            </span>
          </Badge>
        ) : undefined
      }
      notice={
        <>
          <Toaster label="Bildirim" closeLabel="Bildirimi kapat" />
          {session.isLive && !session.sessionActive && session.catalogEntry && prefs.model && (
            <LiveTestDialog
              open={consentOpen}
              onOpenChange={setConsentOpen}
              provider={session.catalogEntry}
              modelId={prefs.model.modelId}
              disabled={session.busy || !connectionOpen}
              daily={host.kind === "web"}
              onStart={(value) => void session.start(value)}
            />
          )}
        </>
      }
      panel={{
        open: layout.panelOpen,
        onOpenChange: (panelOpen) => {
          updateLayout({ panelOpen });
        },
        width: layout.panelWidth,
        onWidthChange: (panelWidth) => {
          updateLayout({ panelWidth });
        },
        content: <SessionConversation session={session} variant="panel" />,
      }}
      approvals={
        state.approvals.length > 0
          ? state.approvals.map((approval) => <ApprovalCard key={approval.approval_id} approval={approval} onDecide={session.decide} />)
          : undefined
      }
      alerts={sessionAlerts(session)}
      dock={
        <SessionDock
          session={session}
          model={prefs.model}
          connectionOpen={connectionOpen}
          onPrepareLive={() => {
            setRoute("garage");
            setConsentOpen(true);
          }}
          extra={
            emotionOn ? (
              <EmotionIndicator
                compact
                status={state.emotionStatus}
                observation={state.emotionObservation}
                guidance={state.emotionGuidance}
                listening={state.sessionId !== null}
                onRetry={retryEmotion}
                onOpenSettings={() => {
                  setRoute("settings");
                }}
              />
            ) : undefined
          }
        />
      }
    >
      {recovery}
      {prefs.onboardingCompleted && !prefs.emotionAsked && connectionOpen && state.emotionStatus?.adaptive_available && (
        <EmotionAskDialog initial={consentFor(prefs.emotionMode)} onAnswer={answerEmotion} />
      )}
      <WorkspacePages page={page} render={pages} override={sub} />
    </AppShell>
  );
}
