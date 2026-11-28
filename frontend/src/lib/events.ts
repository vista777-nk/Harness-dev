import type { Event } from "../types";

export function mergeEvent(events: Event[], event: Event): Event[] {
  if (events.some((item) => item.seq === event.seq)) {
    return events;
  }
  return [...events, event].sort((left, right) => left.seq - right.seq);
}
