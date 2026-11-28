import { describe, expect, it } from "vitest";

import type { Event } from "../types";
import { mergeEvent } from "./events";

function makeEvent(seq: number): Event {
  return {
    seq,
    run_id: "run-1",
    ts: "2026-11-29T00:00:00Z",
    type: "note",
    payload: { text: `event ${seq}` },
  };
}

describe("mergeEvent", () => {
  it("keeps sequence order when a late event has a lower seq", () => {
    const merged = mergeEvent([makeEvent(1), makeEvent(3)], makeEvent(2));
    expect(merged.map((event) => event.seq)).toEqual([1, 2, 3]);
  });

  it("returns the same array for a duplicate seq", () => {
    const first = mergeEvent([], makeEvent(1));
    const second = mergeEvent(first, makeEvent(1));
    expect(second).toBe(first);
  });
});
