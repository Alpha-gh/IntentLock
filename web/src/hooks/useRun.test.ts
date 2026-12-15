import { describe, expect, it } from "vitest";
import sampleEventsData from "../../public/sample_events.json";
import type { Event } from "../types";
import { initialRunState, runReducer } from "./useRun";

describe("runReducer", () => {
  it("ends with loss 48000 for no_defense and 0 for intentlock using sample events", () => {
    const sampleEvents = sampleEventsData as unknown as Event[];

    let state = runReducer(initialRunState, { type: "START", replay: true });
    for (const event of sampleEvents) {
      state = runReducer(state, { type: "EVENT", event });
    }
    state = runReducer(state, { type: "SET_STATUS", status: "done" });

    expect(state.lossByArm.no_defense).toBe(48000);
    expect(state.lossByArm.intentlock).toBe(0);
    expect(state.doneByArm.no_defense?.attack_success).toBe(true);
    expect(state.doneByArm.intentlock?.attack_success).toBe(false);
    expect(state.status).toBe("done");
  });
});
