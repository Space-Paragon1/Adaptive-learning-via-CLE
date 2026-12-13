import type { EventName, EventPayloads } from "../lib/eventSchema";

export type TelemetryEvent = { ts_ms: number; name: EventName; payload: EventPayloads[EventName] };

export class Telemetry {
  sessionId: string;
  buffer: TelemetryEvent[] = [];
  flushEveryMs = 1500;
  maxBatch = 50;
  timer: ReturnType<typeof setInterval> | null = null;

  constructor(sessionId: string) {
    this.sessionId = sessionId;
  }

  start(flushFn: (batch: TelemetryEvent[]) => Promise<void>) {
    this.timer = setInterval(async () => {
      if (this.buffer.length === 0) return;
      const batch = this.buffer.splice(0, this.maxBatch);
      try {
        await flushFn(batch);
      } catch {
        // If offline/error, requeue (simple)
        this.buffer.unshift(...batch);
      }
    }, this.flushEveryMs);
  }

  stop() {
    if (this.timer) clearInterval(this.timer);
  }

  log<N extends EventName>(name: N, payload: EventPayloads[N]) {
    this.buffer.push({ ts_ms: Date.now(), name, payload });
  }
}
