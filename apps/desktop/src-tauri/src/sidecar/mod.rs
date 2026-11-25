//! Python sidecar: control protocol, supervisor and OS process-tree protection.

pub mod job;
pub mod protocol;
pub mod supervisor;

pub use supervisor::{EmotionLaunch, SidecarLaunch, StatusSnapshot, Supervisor};
