//! Python sidecar supervisor (06 §3): one child at a time, private stdio control
//! channel, readiness handshake, bounded restart budget with backoff, graceful
//! shutdown with forced kill fallback, Job Object orphan protection.
//!
//! Secrets: the per-run WebSocket token and the API key are written only to the
//! child's inherited stdin pipe. They never appear in argv, environment, files or
//! logs, and the token is rotated on every (re)start.

use super::job::ProcessJob;
use super::protocol::{parse_runtime_line, HostMessage, RuntimeMessage, PROTOCOL};
use crate::security::new_session_token;
use serde::Serialize;
use std::collections::{HashMap, VecDeque};
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::{Arc, Mutex, MutexGuard};
use std::thread;
use std::time::{Duration, Instant};

pub const READY_TIMEOUT: Duration = Duration::from_secs(20);
pub const REQUEST_TIMEOUT: Duration = Duration::from_secs(3);
pub const SHUTDOWN_GRACE: Duration = Duration::from_secs(3);
pub const WATCHDOG_INTERVAL: Duration = Duration::from_secs(10);
pub const WATCHDOG_MAX_MISSES: u32 = 2;

#[derive(Clone, Debug)]
pub struct SidecarLaunch {
    pub program: PathBuf,
    pub args: Vec<String>,
    pub cwd: Option<PathBuf>,
    pub data_dir: PathBuf,
    pub allowed_origins: Vec<String>,
    pub allow_live: bool,
    pub emotion_dev_preview: bool,
    /// Deployment policy gate for emotion inference.
    pub emotion_allowed: bool,
    /// Directory of the local emotion model (dev: RELAY_EMOTION_MODEL_DIR; packaged: bundle
    /// resource). The runtime verifies every file against reviewed hashes before using it.
    pub emotion_model_dir: Option<PathBuf>,
    /// Interpreter for the emotion worker when the sidecar itself is a frozen executable.
    pub emotion_python: Option<PathBuf>,
}

/// Emotion settings chosen at run time (Settings screen); applied on the next sidecar start.
#[derive(Clone, Debug, Default)]
pub struct EmotionLaunch {
    pub model_dir: Option<PathBuf>,
    pub python: Option<PathBuf>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Lifecycle {
    Starting,
    Healthy,
    Restarting,
    Failed,
    Stopped,
}

#[derive(Clone, Debug, Serialize)]
pub struct StatusSnapshot {
    pub state: Lifecycle,
    pub restarts: u32,
    pub last_error_code: Option<String>,
}

/// At most `max` restarts inside a sliding `window`; exponential backoff.
#[derive(Debug)]
pub struct RestartBudget {
    max: usize,
    window: Duration,
    history: VecDeque<Instant>,
}

impl RestartBudget {
    pub fn new(max: usize, window: Duration) -> Self {
        Self {
            max,
            window,
            history: VecDeque::new(),
        }
    }

    pub fn try_consume(&mut self, now: Instant) -> bool {
        while let Some(first) = self.history.front() {
            if now.duration_since(*first) > self.window {
                self.history.pop_front();
            } else {
                break;
            }
        }
        if self.history.len() >= self.max {
            return false;
        }
        self.history.push_back(now);
        true
    }

    pub fn backoff(&self) -> Duration {
        let exponent = u32::try_from(self.history.len().saturating_sub(1))
            .unwrap_or(4)
            .min(4);
        Duration::from_millis(500 * 2u64.pow(exponent))
    }
}

struct Running {
    child: Child,
    stdin: ChildStdin,
    port: u16,
    token: String,
}

struct Inner {
    state: Lifecycle,
    running: Option<Running>,
    restarts: u32,
    last_error: Option<String>,
    budget: RestartBudget,
    pending: HashMap<u64, Sender<RuntimeMessage>>,
    next_id: u64,
    generation: u64,
    stopping: bool,
}

type CredentialSource = Box<dyn Fn() -> Option<String> + Send + Sync>;

pub struct Supervisor {
    launch: SidecarLaunch,
    inner: Mutex<Inner>,
    job: Option<ProcessJob>,
    credential_source: CredentialSource,
    emotion_launch: Mutex<Option<EmotionLaunch>>,
}

impl Supervisor {
    pub fn new(launch: SidecarLaunch, credential_source: CredentialSource) -> Arc<Self> {
        Arc::new(Self {
            launch,
            inner: Mutex::new(Inner {
                state: Lifecycle::Stopped,
                running: None,
                restarts: 0,
                last_error: None,
                budget: RestartBudget::new(3, Duration::from_secs(60)),
                pending: HashMap::new(),
                next_id: 1,
                generation: 0,
                stopping: false,
            }),
            job: ProcessJob::new().ok(),
            credential_source,
            emotion_launch: Mutex::new(None),
        })
    }

    /// Remember the emotion model/interpreter choice; it takes effect on the next sidecar start.
    pub fn set_emotion_launch(&self, choice: EmotionLaunch) {
        if let Ok(mut guard) = self.emotion_launch.lock() {
            *guard = Some(choice);
        }
    }

    fn lock(&self) -> MutexGuard<'_, Inner> {
        self.inner
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    pub fn status(&self) -> StatusSnapshot {
        let inner = self.lock();
        StatusSnapshot {
            state: inner.state,
            restarts: inner.restarts,
            last_error_code: inner.last_error.clone(),
        }
    }

    /// Loopback port + per-run token, only while healthy.
    pub fn connection(&self) -> Option<(u16, String)> {
        let inner = self.lock();
        match (&inner.state, &inner.running) {
            (Lifecycle::Healthy, Some(running)) => Some((running.port, running.token.clone())),
            _ => None,
        }
    }

    pub fn start(self: &Arc<Self>) -> Result<(), String> {
        {
            let mut inner = self.lock();
            if inner.running.is_some() {
                return Ok(());
            }
            inner.stopping = false;
            inner.state = Lifecycle::Starting;
        }
        match self.spawn_and_handshake() {
            Ok(()) => {
                self.forward_credential();
                self.spawn_watchdog();
                Ok(())
            }
            Err(code) => {
                let mut inner = self.lock();
                inner.state = Lifecycle::Failed;
                inner.last_error = Some(code.clone());
                Err(code)
            }
        }
    }

    fn spawn_and_handshake(self: &Arc<Self>) -> Result<(), String> {
        let token = new_session_token().map_err(|_| "TOKEN_GENERATION_FAILED".to_owned())?;
        let mut command = Command::new(&self.launch.program);
        command
            .args(&self.launch.args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        if let Some(cwd) = &self.launch.cwd {
            command.current_dir(cwd);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            command.creation_flags(CREATE_NO_WINDOW);
        }
        let mut child = command
            .spawn()
            .map_err(|_| "SIDECAR_START_FAILED".to_owned())?;
        if let Some(job) = &self.job {
            // Best effort: the stdin-EOF rule still stops the runtime if this fails.
            let _ = job.assign(&child);
        }
        let mut stdin = child.stdin.take().ok_or("SIDECAR_START_FAILED")?;
        let stdout = child.stdout.take().ok_or("SIDECAR_START_FAILED")?;
        let stderr = child.stderr.take().ok_or("SIDECAR_START_FAILED")?;

        let data_dir = self.launch.data_dir.to_string_lossy().into_owned();
        let chosen = self.emotion_launch.lock().ok().and_then(|g| g.clone());
        let model_path = chosen
            .as_ref()
            .map_or(self.launch.emotion_model_dir.as_ref(), |c| {
                c.model_dir.as_ref()
            });
        let python_path = chosen
            .as_ref()
            .map_or(self.launch.emotion_python.as_ref(), |c| c.python.as_ref());
        let emotion_model_dir = model_path.map(|p| p.to_string_lossy().into_owned());
        let emotion_python = python_path.map(|p| p.to_string_lossy().into_owned());
        let bootstrap = HostMessage::Bootstrap {
            protocol: PROTOCOL,
            ws_token: &token,
            data_dir: &data_dir,
            allowed_origins: &self.launch.allowed_origins,
            allow_live: self.launch.allow_live,
            emotion_dev_preview: self.launch.emotion_dev_preview,
            emotion_allowed: self.launch.emotion_allowed,
            emotion_model_dir: emotion_model_dir.as_deref(),
            emotion_python: emotion_python.as_deref(),
        };
        if stdin.write_all(bootstrap.to_line().as_bytes()).is_err() || stdin.flush().is_err() {
            let _ = child.kill();
            let _ = child.wait();
            return Err("SIDECAR_START_FAILED".to_owned());
        }

        let generation = {
            let mut inner = self.lock();
            inner.generation += 1;
            inner.generation
        };
        let (ready_tx, ready_rx) = mpsc::channel::<RuntimeMessage>();
        self.spawn_reader(stdout, ready_tx, generation);
        spawn_stderr_drain(stderr);

        match ready_rx.recv_timeout(READY_TIMEOUT) {
            Ok(RuntimeMessage::Ready { port, .. }) => {
                let mut inner = self.lock();
                inner.running = Some(Running {
                    child,
                    stdin,
                    port,
                    token,
                });
                inner.state = Lifecycle::Healthy;
                inner.last_error = None;
                Ok(())
            }
            Ok(RuntimeMessage::Fatal { code }) => {
                kill(&mut child);
                Err(if code == "SIDECAR_START_FAILED" {
                    code
                } else {
                    "SIDECAR_BOOTSTRAP_REJECTED".to_owned()
                })
            }
            _ => {
                kill(&mut child);
                Err("SIDECAR_READY_TIMEOUT".to_owned())
            }
        }
    }

    fn spawn_reader(
        self: &Arc<Self>,
        stdout: std::process::ChildStdout,
        ready: Sender<RuntimeMessage>,
        generation: u64,
    ) {
        let this = Arc::clone(self);
        thread::Builder::new()
            .name("relay-sidecar-stdout".into())
            .spawn(move || {
                let mut reader = BufReader::new(stdout);
                let mut ready = Some(ready);
                let mut line = String::new();
                loop {
                    line.clear();
                    match reader.read_line(&mut line) {
                        Ok(0) | Err(_) => break,
                        Ok(_) => {}
                    }
                    let Ok(message) = parse_runtime_line(&line) else {
                        continue; // protocol violation: ignore the line, never echo it
                    };
                    match message {
                        RuntimeMessage::Ready { .. } | RuntimeMessage::Fatal { .. } => {
                            if let Some(tx) = ready.take() {
                                let _ = tx.send(message);
                            }
                        }
                        RuntimeMessage::HealthResult { id, .. }
                        | RuntimeMessage::Ack { id: Some(id), .. } => {
                            let sender = this.lock().pending.remove(&id);
                            if let Some(sender) = sender {
                                let _ = sender.send(message);
                            }
                        }
                        RuntimeMessage::Ack { id: None, .. } => {}
                    }
                }
                this.on_exit(generation);
            })
            .expect("spawn stdout reader");
    }

    fn on_exit(self: &Arc<Self>, generation: u64) {
        let restart_after = {
            let mut inner = self.lock();
            if inner.generation != generation || inner.stopping {
                return;
            }
            if let Some(mut running) = inner.running.take() {
                let _ = running.child.wait();
            }
            inner.pending.clear();
            inner.last_error = Some("SIDECAR_EXITED".to_owned());
            if inner.budget.try_consume(Instant::now()) {
                inner.state = Lifecycle::Restarting;
                inner.restarts += 1;
                Some(inner.budget.backoff())
            } else {
                inner.state = Lifecycle::Failed;
                None
            }
        };
        if let Some(delay) = restart_after {
            let this = Arc::clone(self);
            thread::spawn(move || {
                thread::sleep(delay);
                if this.lock().stopping {
                    return;
                }
                let _ = this.start();
            });
        }
    }

    /// Heartbeat: a runtime that stops answering health checks is treated as hung
    /// and killed; the normal exit path then applies the bounded restart budget.
    fn spawn_watchdog(self: &Arc<Self>) {
        let generation = self.lock().generation;
        let this = Arc::clone(self);
        let _ = thread::Builder::new()
            .name("relay-sidecar-watchdog".into())
            .spawn(move || {
                let mut misses = 0;
                loop {
                    thread::sleep(WATCHDOG_INTERVAL);
                    {
                        let inner = this.lock();
                        if inner.stopping
                            || inner.generation != generation
                            || inner.running.is_none()
                        {
                            return;
                        }
                    }
                    if this.health().is_ok() {
                        misses = 0;
                        continue;
                    }
                    misses += 1;
                    if misses >= WATCHDOG_MAX_MISSES {
                        let mut inner = this.lock();
                        if inner.generation == generation {
                            if let Some(running) = inner.running.as_mut() {
                                let _ = running.child.kill();
                            }
                        }
                        return;
                    }
                }
            });
    }

    fn forward_credential(&self) {
        if let Some(secret) = (self.credential_source)() {
            let _ = self.set_credential(&secret);
        }
    }

    fn request<F>(&self, build: F) -> Result<RuntimeMessage, String>
    where
        F: FnOnce(u64) -> String,
    {
        let receiver: Receiver<RuntimeMessage>;
        {
            let mut inner = self.lock();
            let id = inner.next_id;
            inner.next_id += 1;
            let line = build(id);
            let (tx, rx) = mpsc::channel();
            receiver = rx;
            inner.pending.insert(id, tx);
            let Some(running) = inner.running.as_mut() else {
                inner.pending.remove(&id);
                return Err("RUNTIME_UNAVAILABLE".to_owned());
            };
            if running.stdin.write_all(line.as_bytes()).is_err() || running.stdin.flush().is_err() {
                inner.pending.remove(&id);
                return Err("RUNTIME_UNAVAILABLE".to_owned());
            }
        }
        receiver
            .recv_timeout(REQUEST_TIMEOUT)
            .map_err(|_| "RUNTIME_TIMEOUT".to_owned())
    }

    pub fn health(&self) -> Result<serde_json::Value, String> {
        match self.request(|id| HostMessage::Health { id }.to_line())? {
            RuntimeMessage::HealthResult { health, .. } => Ok(health),
            _ => Err("RUNTIME_PROTOCOL".to_owned()),
        }
    }

    pub fn set_credential(&self, secret: &str) -> Result<(), String> {
        let reply = self.request(|id| {
            HostMessage::CredentialSet {
                id,
                provider: "openai",
                secret,
            }
            .to_line()
        })?;
        ack(reply)
    }

    pub fn clear_credential(&self) -> Result<(), String> {
        ack(self.request(|id| HostMessage::CredentialClear { id }.to_line())?)
    }

    /// Graceful shutdown, then forced kill after the grace period. Idempotent.
    pub fn stop(&self) {
        let running = {
            let mut inner = self.lock();
            inner.stopping = true;
            inner.pending.clear();
            inner.state = Lifecycle::Stopped;
            inner.running.take()
        };
        let Some(mut running) = running else {
            return;
        };
        let _ = running
            .stdin
            .write_all(HostMessage::Shutdown { id: 0 }.to_line().as_bytes());
        let _ = running.stdin.flush();
        drop(running.stdin); // EOF also triggers shutdown on the runtime side
        let deadline = Instant::now() + SHUTDOWN_GRACE;
        while Instant::now() < deadline {
            if let Ok(Some(_)) = running.child.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        kill(&mut running.child);
    }

    pub fn restart(self: &Arc<Self>) -> Result<(), String> {
        self.stop();
        {
            let mut inner = self.lock();
            inner.budget = RestartBudget::new(3, Duration::from_secs(60));
            inner.last_error = None;
        }
        self.start()
    }

    #[cfg(test)]
    pub fn kill_child_for_test(&self) {
        if let Some(running) = self.lock().running.as_mut() {
            let _ = running.child.kill();
        }
    }
}

impl Drop for Supervisor {
    fn drop(&mut self) {
        self.stop();
    }
}

fn ack(reply: RuntimeMessage) -> Result<(), String> {
    match reply {
        RuntimeMessage::Ack { ok: true, .. } => Ok(()),
        RuntimeMessage::Ack { error, .. } => {
            Err(error.unwrap_or_else(|| "RUNTIME_REJECTED".to_owned()))
        }
        _ => Err("RUNTIME_PROTOCOL".to_owned()),
    }
}

fn kill(child: &mut Child) {
    let _ = child.kill();
    let _ = child.wait();
}

fn spawn_stderr_drain(stderr: std::process::ChildStderr) {
    // The runtime redacts its own logs; the host only forwards them in debug builds.
    let _ = thread::Builder::new()
        .name("relay-sidecar-stderr".into())
        .spawn(move || {
            let reader = BufReader::new(stderr);
            for line in reader.lines() {
                let Ok(line) = line else { break };
                if cfg!(debug_assertions) {
                    eprintln!("[relay-runtime] {line}");
                }
            }
        });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn restart_budget_is_bounded_and_backs_off() {
        let mut budget = RestartBudget::new(3, Duration::from_secs(60));
        let now = Instant::now();
        assert!(budget.try_consume(now));
        assert_eq!(budget.backoff(), Duration::from_millis(500));
        assert!(budget.try_consume(now));
        assert_eq!(budget.backoff(), Duration::from_millis(1000));
        assert!(budget.try_consume(now));
        assert!(
            !budget.try_consume(now),
            "fourth restart inside the window is refused"
        );
        assert!(
            budget.try_consume(now + Duration::from_secs(61)),
            "window slides"
        );
    }

    fn python_launch(data_dir: PathBuf) -> Option<SidecarLaunch> {
        let python = std::env::var_os("RELAY_RUNTIME_PYTHON")?;
        let runtime_dir =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../../services/relay-runtime");
        Some(SidecarLaunch {
            program: PathBuf::from(python),
            args: vec!["-m".into(), "relay_runtime".into()],
            cwd: Some(runtime_dir),
            data_dir,
            allowed_origins: vec!["http://tauri.localhost".into()],
            allow_live: false,
            emotion_dev_preview: false,
            emotion_allowed: false,
            emotion_model_dir: None,
            emotion_python: None,
        })
    }

    fn temp_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("relay-sup-{name}-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        dir
    }

    /// Requires `RELAY_RUNTIME_PYTHON` (CI python job / local dev). Run with
    /// `cargo test -- --include-ignored`.
    #[test]
    #[ignore = "needs RELAY_RUNTIME_PYTHON"]
    fn real_sidecar_lifecycle_restart_and_stop() {
        let launch = python_launch(temp_dir("life")).expect("RELAY_RUNTIME_PYTHON must be set");
        let canary = "sk-relaycanaryrust-0000000000000000".to_owned();
        let source = canary.clone();
        let supervisor = Supervisor::new(launch, Box::new(move || Some(source.clone())));
        let started = Instant::now();
        supervisor.start().expect("start");
        eprintln!(
            "sidecar readiness via Rust supervisor: {:?}",
            started.elapsed()
        );
        assert_eq!(supervisor.status().state, Lifecycle::Healthy);
        let (port, token) = supervisor.connection().expect("connection");
        assert!(port > 0 && token.len() == 64);

        let health = supervisor.health().expect("health");
        assert_eq!(health["status"], "healthy");
        assert_eq!(
            health["api_key_configured"], true,
            "credential forwarded after start"
        );
        assert!(!health.to_string().contains(&canary));

        // Crash -> bounded automatic restart with a rotated token.
        supervisor.kill_child_for_test();
        let deadline = Instant::now() + Duration::from_secs(30);
        loop {
            let status = supervisor.status();
            if status.state == Lifecycle::Healthy && status.restarts == 1 {
                break;
            }
            assert!(
                Instant::now() < deadline,
                "restart did not complete: {status:?}"
            );
            thread::sleep(Duration::from_millis(100));
        }
        let (_, token2) = supervisor.connection().expect("connection after restart");
        assert_ne!(token, token2, "token rotates on restart");

        supervisor.stop();
        assert_eq!(supervisor.status().state, Lifecycle::Stopped);
        assert!(supervisor.connection().is_none());
        assert!(supervisor.health().is_err());
    }

    #[test]
    fn missing_program_fails_closed() {
        let supervisor = Supervisor::new(
            SidecarLaunch {
                program: PathBuf::from("relay-runtime-does-not-exist-xyz"),
                args: vec![],
                cwd: None,
                data_dir: temp_dir("missing"),
                allowed_origins: vec!["http://tauri.localhost".into()],
                allow_live: false,
                emotion_dev_preview: false,
                emotion_allowed: false,
                emotion_model_dir: None,
                emotion_python: None,
            },
            Box::new(|| None),
        );
        assert_eq!(supervisor.start(), Err("SIDECAR_START_FAILED".to_owned()));
        let status = supervisor.status();
        assert_eq!(status.state, Lifecycle::Failed);
        assert!(supervisor.connection().is_none());
    }
}
