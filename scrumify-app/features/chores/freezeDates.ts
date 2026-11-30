// Helpers for working out whether a freeze is active and when tracking resumes
import type { FreezeWindow } from "./types";

// How long the "freeze ended" notice keeps showing if the user doesn't dismiss it
export const END_NOTICE_DAYS = 7;

// Both dates use YYYY-MM-DD, so comparing the strings compares calendar dates
export function isFreezeActive(freeze: FreezeWindow | null, today: string) {
  if (!freeze || !today) return false;
  return freeze.start_date <= today && today <= freeze.end_date;
}

// Moves a YYYY-MM-DD date by a number of days
export function addDays(iso: string, days: number) {
  const [year, month, day] = iso.split("-").map(Number);
  // Using local dates avoids time zone shifts, and Date rolls over to the next month or year
  const next = new Date(year, month - 1, day + days);
  return [
    next.getFullYear(),
    String(next.getMonth() + 1).padStart(2, "0"),
    String(next.getDate()).padStart(2, "0"),
  ].join("-");
}

// Tracking resumes the day after the freeze ends
export function dayAfter(iso: string) {
  return addDays(iso, 1);
}

// True for a few days after a freeze finishes, so the app can say that tracking resumed
export function recentlyEnded(freeze: FreezeWindow | null, today: string) {
  if (!freeze || !today) return false;
  return freeze.end_date < today && today <= addDays(freeze.end_date, END_NOTICE_DAYS);
}
