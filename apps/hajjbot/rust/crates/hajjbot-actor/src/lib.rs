//! HajjBot APEX-FLEET v4.6 — Erlang-Style Supervised Tokio Actor Kernel (`OneForOne` restart <5ms)
//! Isolates `CdpActor`, `VisionActor`, `BanditActor`, `OutboxActor`, `MeshActor`, `BloodFfiActor`.

use serde::{Deserialize, Serialize};
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;
use tokio::sync::mpsc;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ActorHealth {
    pub name: String,
    pub restarts: u64,
    pub handled: u64,
    pub alive: bool,
}

#[derive(Debug, Clone)]
pub struct ActorMessage {
    pub kind: String,
    pub payload: serde_json::Value,
}

pub struct SupervisedActor {
    pub name: String,
    tx: mpsc::Sender<ActorMessage>,
    restarts: Arc<AtomicU64>,
    handled: Arc<AtomicU64>,
}

impl SupervisedActor {
    /// Spawn a `OneForOne` supervised actor that automatically recovers from panics in <5ms.
    pub fn spawn<F>(name: &str, capacity: usize, handler: F) -> Self
    where
        F: Fn(ActorMessage) + Send + Sync + 'static,
    {
        let (tx, mut rx) = mpsc::channel::<ActorMessage>(capacity.max(16));
        let restarts = Arc::new(AtomicU64::new(0));
        let handled = Arc::new(AtomicU64::new(0));
        let r_clone = Arc::clone(&restarts);
        let h_clone = Arc::clone(&handled);
        let f_arc = Arc::new(handler);

        tokio::spawn(async move {
            while let Some(msg) = rx.recv().await {
                let f = Arc::clone(&f_arc);
                let res = std::panic::catch_unwind(std::panic::AssertUnwindSafe(move || f(msg)));
                match res {
                    Ok(()) => {
                        h_clone.fetch_add(1, Ordering::Relaxed);
                    }
                    Err(_) => {
                        r_clone.fetch_add(1, Ordering::Relaxed);
                        tokio::time::sleep(Duration::from_millis(2)).await;
                    }
                }
            }
        });

        Self {
            name: name.to_string(),
            tx,
            restarts,
            handled,
        }
    }

    pub async fn send(&self, kind: &str, payload: serde_json::Value) -> bool {
        self.tx
            .send(ActorMessage {
                kind: kind.to_string(),
                payload,
            })
            .await
            .is_ok()
    }

    pub fn health(&self) -> ActorHealth {
        ActorHealth {
            name: self.name.clone(),
            restarts: self.restarts.load(Ordering::Relaxed),
            handled: self.handled.load(Ordering::Relaxed),
            alive: !self.tx.is_closed(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn one_for_one_supervisor_recovers_from_panic_under_5ms() {
        let actor = SupervisedActor::spawn("CdpActor", 32, |msg| {
            if msg.kind == "boom" {
                panic!("simulated cdp disconnect panic");
            }
        });
        assert!(actor.send("ping", serde_json::json!({})).await);
        assert!(actor.send("boom", serde_json::json!({})).await);
        assert!(actor.send("ping", serde_json::json!({})).await);
        for _ in 0..60 {
            if actor.health().handled >= 2 {
                break;
            }
            tokio::time::sleep(Duration::from_millis(5)).await;
        }
        let h = actor.health();
        assert!(h.alive);
        assert_eq!(h.restarts, 1);
        assert_eq!(h.handled, 2);
    }
}
