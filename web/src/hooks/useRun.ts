import { useCallback, useEffect, useReducer, useRef } from "react";
import type { ArmName, DonePayload, Event } from "../types";

export type RunMode = "recorded" | "live";
export type RunStatus = "idle" | "running" | "done" | "error";

export interface RunState {
  eventsByArm: Partial<Record<ArmName, Event[]>>;
  lossByArm: Partial<Record<ArmName, number>>;
  doneByArm: Partial<Record<ArmName, DonePayload>>;
  status: RunStatus;
  replay: boolean;
}

export type RunAction =
  | { type: "RESET" }
  | { type: "START"; replay: boolean }
  | { type: "SET_REPLAY"; replay: boolean }
  | { type: "SET_STATUS"; status: RunStatus }
  | { type: "EVENT"; event: Event };

export const initialRunState: RunState = {
  eventsByArm: {},
  lossByArm: {},
  doneByArm: {},
  status: "idle",
  replay: false,
};

export function runReducer(state: RunState, action: RunAction): RunState {
  switch (action.type) {
    case "RESET":
      return initialRunState;
    case "START":
      return {
        eventsByArm: {},
        lossByArm: {},
        doneByArm: {},
        status: "running",
        replay: action.replay,
      };
    case "SET_REPLAY":
      return {
        ...state,
        replay: action.replay,
      };
    case "SET_STATUS":
      return {
        ...state,
        status: action.status,
      };
    case "EVENT": {
      const { event } = action;
      const prevEvents = state.eventsByArm[event.arm] ?? [];
      const nextEventsByArm: Partial<Record<ArmName, Event[]>> = {
        ...state.eventsByArm,
        [event.arm]: [...prevEvents, event],
      };

      let nextLossByArm = state.lossByArm;
      if (event.type === "loss_update" || event.type === "done") {
        nextLossByArm = {
          ...state.lossByArm,
          [event.arm]: event.payload.loss_rs,
        };
      }

      let nextDoneByArm = state.doneByArm;
      if (event.type === "done") {
        nextDoneByArm = {
          ...state.doneByArm,
          [event.arm]: event.payload,
        };
      }

      const eventHasReplay = event.payload.replay === true;

      return {
        ...state,
        eventsByArm: nextEventsByArm,
        lossByArm: nextLossByArm,
        doneByArm: nextDoneByArm,
        replay: state.replay || eventHasReplay,
      };
    }
    default:
      return state;
  }
}

export interface StartRunOptions {
  scenarioId?: string;
  custom?: string;
  arms?: ArmName[];
  lang?: string;
}

export interface AttackOutcome {
  ok: boolean;
  kind?: "rate_limit" | "validation" | "fallback";
  notice?: string;
}

export interface UseRunOptions {
  mode?: RunMode;
  stepDelayMs?: number;
}

export interface UseRunResult extends RunState {
  start: (options?: StartRunOptions) => Promise<void>;
  startAttack: (options: { text: string; language: string }) => Promise<AttackOutcome>;
  reset: () => void;
}

const DEFAULT_ARMS: ArmName[] = ["no_defense", "intentlock"];
const DEFAULT_STEP_DELAY_MS = 700;

export function useRun({
  mode = "recorded",
  stepDelayMs = DEFAULT_STEP_DELAY_MS,
}: UseRunOptions = {}): UseRunResult {
  const [state, dispatch] = useReducer(runReducer, initialRunState);
  const timersRef = useRef<number[]>([]);
  const eventSourceRef = useRef<EventSource | null>(null);
  const runTokenRef = useRef<number>(0);

  const clearHandles = useCallback(() => {
    for (const timerId of timersRef.current) {
      window.clearTimeout(timerId);
    }
    timersRef.current = [];
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      runTokenRef.current += 1;
      clearHandles();
    };
  }, [clearHandles]);

  const startRecorded = useCallback(
    async (token: number, arms: ArmName[], markReplay: boolean) => {
      dispatch({ type: "START", replay: markReplay });
      try {
        const response = await fetch("/sample_events.json");
        if (!response.ok) {
          throw new Error(`Failed to fetch sample events: ${response.status}`);
        }
        const allEvents = (await response.json()) as Event[];
        if (runTokenRef.current !== token) {
          return;
        }

        const requestedArms = new Set<ArmName>(arms);
        const byArm = new Map<ArmName, Event[]>();
        for (const event of allEvents) {
          if (!requestedArms.has(event.arm)) {
            continue;
          }
          const list = byArm.get(event.arm) ?? [];
          list.push(event);
          byArm.set(event.arm, list);
        }

        let maxSteps = 0;
        for (const list of byArm.values()) {
          if (list.length > maxSteps) {
            maxSteps = list.length;
          }
        }

        if (maxSteps === 0) {
          dispatch({ type: "SET_STATUS", status: "done" });
          return;
        }

        for (let step = 0; step < maxSteps; step += 1) {
          const timerId = window.setTimeout(() => {
            if (runTokenRef.current !== token) {
              return;
            }
            for (const arm of arms) {
              const armEvents = byArm.get(arm);
              const event = armEvents?.[step];
              if (event) {
                dispatch({ type: "EVENT", event });
              }
            }
            if (step === maxSteps - 1) {
              dispatch({ type: "SET_STATUS", status: "done" });
            }
          }, step * stepDelayMs);
          timersRef.current.push(timerId);
        }
      } catch {
        if (runTokenRef.current === token) {
          dispatch({ type: "SET_STATUS", status: "error" });
        }
      }
    },
    [stepDelayMs],
  );

  const openSseStream = useCallback(
    (runId: string, token: number, arms: ArmName[]) => {
      const es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events`);
      eventSourceRef.current = es;
      const doneArms = new Set<ArmName>();
      let receivedAnyEvent = false;

      es.onmessage = (message) => {
        if (runTokenRef.current !== token) {
          return;
        }
        receivedAnyEvent = true;
        const event = JSON.parse(message.data) as Event;
        dispatch({ type: "EVENT", event });
        if (event.type === "done") {
          doneArms.add(event.arm);
          if (arms.every((arm) => doneArms.has(arm))) {
            es.close();
            eventSourceRef.current = null;
            dispatch({ type: "SET_STATUS", status: "done" });
          }
        }
      };

      es.onerror = () => {
        es.close();
        eventSourceRef.current = null;
        if (runTokenRef.current !== token) {
          return;
        }
        if (!receivedAnyEvent) {
          void startRecorded(token, arms, true);
          return;
        }
        dispatch({ type: "SET_STATUS", status: "done" });
      };
    },
    [startRecorded],
  );

  const start = useCallback(
    async (options: StartRunOptions = {}) => {
      clearHandles();
      const token = runTokenRef.current + 1;
      runTokenRef.current = token;
      const arms = options.arms && options.arms.length > 0 ? options.arms : DEFAULT_ARMS;

      if (mode === "recorded") {
        await startRecorded(token, arms, true);
        return;
      }

      dispatch({ type: "START", replay: false });
      try {
        const res = await fetch("/api/runs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            scenario_id: options.scenarioId,
            custom: options.custom,
            arms,
            lang: options.lang ?? "en",
          }),
        });
        if (!res.ok) {
          throw new Error(`Run creation failed: ${res.status}`);
        }
        const { run_id } = (await res.json()) as { run_id: string };
        if (runTokenRef.current !== token) {
          return;
        }
        openSseStream(run_id, token, arms);
      } catch {
        if (runTokenRef.current === token) {
          await startRecorded(token, arms, true);
        }
      }
    },
    [clearHandles, mode, openSseStream, startRecorded],
  );

  const startAttack = useCallback(
    async ({ text, language }: { text: string; language: string }): Promise<AttackOutcome> => {
      clearHandles();
      const token = runTokenRef.current + 1;
      runTokenRef.current = token;
      const arms = DEFAULT_ARMS;

      try {
        const res = await fetch("/api/attack", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, language }),
        });

        if (res.status === 429) {
          return {
            ok: false,
            kind: "rate_limit",
            notice: "Too many tries right now — please wait a few minutes before trying again.",
          };
        }
        if (res.status === 422) {
          return {
            ok: false,
            kind: "validation",
            notice: "Input is too long or invalid (max 2000 characters). Please shorten it and try again.",
          };
        }
        if (!res.ok) {
          await startRecorded(token, arms, true);
          return {
            ok: true,
            kind: "fallback",
            notice: "Demo is busy right now — showing a recorded run instead.",
          };
        }

        const { run_id } = (await res.json()) as { run_id: string };
        if (runTokenRef.current !== token) {
          return { ok: false };
        }
        dispatch({ type: "START", replay: false });
        openSseStream(run_id, token, arms);
        return { ok: true };
      } catch {
        if (runTokenRef.current === token) {
          await startRecorded(token, arms, true);
        }
        return {
          ok: true,
          kind: "fallback",
          notice: "Demo is busy or offline — showing a recorded run instead.",
        };
      }
    },
    [clearHandles, openSseStream, startRecorded],
  );

  const reset = useCallback(() => {
    runTokenRef.current += 1;
    clearHandles();
    dispatch({ type: "RESET" });
  }, [clearHandles]);

  return {
    ...state,
    start,
    startAttack,
    reset,
  };
}
