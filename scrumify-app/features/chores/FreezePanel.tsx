// Shows whether the routine is frozen, with controls to start a freeze or end it early
// After a freeze ends, a notice says that normal tracking has resumed until the user dismisses it
"use client";

import { useState, type FormEvent } from "react";
import { dayAfter, recentlyEnded } from "./freezeDates";
import { formatDate } from "./formatDate";
import type { Freeze } from "./types";

type FreezePanelProps = {
  freeze: Freeze | null;
  active: boolean;
  today: string;
  saving: boolean;
  error: string;
  onStart: (startDate: string, endDate: string) => Promise<boolean>;
  onEnd: (today: string) => Promise<boolean>;
};

// Remembers which freeze's ended notice was dismissed, so it stays hidden after a reload
const DISMISSED_KEY = "dismissedFreezeNotice";

function readDismissed() {
  // Storage can be unavailable, for example in a private window, so treat that as nothing dismissed
  try {
    return localStorage.getItem(DISMISSED_KEY) ?? "";
  } catch {
    return "";
  }
}

export default function FreezePanel({ freeze, active, today, saving, error, onStart, onEnd }: FreezePanelProps) {
  const [choosing, setChoosing] = useState(false);
  const [endDate, setEndDate] = useState("");
  // True right after the user ends a freeze early, before the freeze reloads from DJANGO
  const [endedEarly, setEndedEarly] = useState(false);
  const [dismissed, setDismissed] = useState(readDismissed);

  // Each freeze is identified by its dates
  const freezeKey = freeze ? `${freeze.start_date}_${freeze.end_date}` : "";
  const showEndedNotice = !active
    && (endedEarly || (recentlyEnded(freeze, today) && dismissed !== freezeKey));

  function dismissNotice() {
    setEndedEarly(false);
    setDismissed(freezeKey);
    try {
      localStorage.setItem(DISMISSED_KEY, freezeKey);
    } catch {
      // The notice still hides for now, it just may come back after a reload
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // The freeze starts today and runs through the chosen end date
    if (!saving && await onStart(today, endDate)) {
      setChoosing(false);
      setEndDate("");
      setEndedEarly(false);
    }
  }

  async function endEarly() {
    if (!window.confirm("End the freeze now? Pushed back due dates move forward by the days you didn't use, and late chores will be marked late again.")) return;
    if (await onEnd(today)) setEndedEarly(true);
  }

  if (active && freeze) {
    return (
      // role="status" lets screen readers announce the freeze
      <section className="freeze-banner" role="status" aria-label="Routine freeze">
        <div>
          <h2>Routine frozen</h2>
          <p>
            Frozen {formatDate(freeze.start_date, today)} through {formatDate(freeze.end_date, today)}.{" "}
            {freeze.shifted_count > 0
              ? `Due dates for ${freeze.shifted_count} unfinished ${freeze.shifted_count === 1 ? "chore was" : "chores were"} pushed back ${freeze.days} ${freeze.days === 1 ? "day" : "days"}.`
              : "No upcoming chores needed new due dates."}{" "}
            Chores that were already late are paused, and missed chores don&apos;t cost points.
          </p>
          <p className="freeze-resume">Normal tracking resumes {formatDate(dayAfter(freeze.end_date), today)}.</p>
        </div>
        <button type="button" className="freeze-end-btn" disabled={saving}
          onClick={() => void endEarly()}>
          {saving ? "Saving" : "End freeze"}
        </button>
        {error && <p className="note" role="alert">{error}</p>}
      </section>
    );
  }

  return (
    <section className="freeze-setup" aria-label="Routine freeze">
      {showEndedNotice && (
        <div className="freeze-ended" role="status">
          <p>
            <strong>
              {endedEarly || !freeze ? "You ended your freeze." : `Your freeze ended ${formatDate(freeze.end_date, today)}.`}
            </strong>{" "}
            Normal tracking has resumed, so late chores are marked late and missed chores cost points again.
          </p>
          <button type="button" className="freeze-dismiss" onClick={dismissNotice} aria-label="Dismiss freeze ended notice">
            Dismiss
          </button>
        </div>
      )}
      {!choosing ? (
        <button type="button" className="freeze-btn" disabled={saving || !today}
          onClick={() => setChoosing(true)}>
          Freeze routine
        </button>
      ) : (
        <form className="freeze-form" onSubmit={submit}>
          <label>
            Freeze through
            <input type="date" required min={today} value={endDate}
              onChange={(event) => setEndDate(event.target.value)} />
          </label>
          <button type="submit" disabled={saving}>{saving ? "Saving" : "Start freeze"}</button>
          <button type="button" className="cancel" onClick={() => { setChoosing(false); setEndDate(""); }}>Cancel</button>
          <p className="freeze-hint">Unfinished chores get their due dates pushed back by the length of the freeze, chores that are already late are paused, and missed chores don&apos;t cost points until it ends.</p>
        </form>
      )}
      {error && <p className="note" role="alert">{error}</p>}
    </section>
  );
}
