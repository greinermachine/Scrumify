"use client";

import { useState } from "react";
import type { Reminder } from "./types";
import type { Chore } from "../chores/types";

type ReminderPopupProps = {
  reminders: Reminder[];
  chores: Chore[];
  onClose: () => void;
};

export default function ReminderPopup({
  reminders,
  chores,
  onClose,
}: ReminderPopupProps) {
  // Read the clock once when the popup opens, since render must not call Date.now
  const [openedAt] = useState(() => Date.now());
  const reminderChores = reminders
    .map((reminder) => ({
      reminder, chore: chores.find((chore) => chore.id === reminder.chore)}))
    .filter(
      (item): item is {reminder: Reminder & {remind_at: string}; chore: Chore} =>
        item.chore !== undefined &&
        item.chore.status !== "done" &&
        item.reminder.remind_at !== null &&
        new Date(item.reminder.remind_at).getTime() <= openedAt
    );

  // Nothing is due, so don't cover the page with an empty popup
  if (reminderChores.length === 0) return null;

  return (
    <div className="reminder-popup-overlay">
      <div
        className="reminder-popup"
        role="dialog"
        aria-modal="true"
        aria-labelledby="reminder-popup-title"
      >
        <div className="reminder-popup-header">
          <div>
            <h2 id="reminder-popup-title">Your reminders</h2>
            <p>
              {reminderChores.length} upcoming{" "}
              {reminderChores.length === 1
                ? "reminder"
                : "reminders"}
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close reminders"
          >
            ×
          </button>
        </div>

        <div className="reminder-popup-content">
          {reminderChores.length === 0 ? (
            <p>No upcoming reminders. You&apos;re all caught up!</p>
          ) : (
            reminderChores.map(({reminder, chore}) => (
              <div key={chore.id} className="reminder-item">
                <div className="reminder-item-icon">🔔</div>

                <div>
                  <h3>{chore.description}</h3>
                  <p>
                    Reminder:{" "}
                    {new Date(reminder.remind_at).toLocaleString([], {dateStyle: "medium", timeStyle: "short",})}
                  </p>
                  <p>
                    Chore due:{" "}
                    {new Date(`${chore.due_date}T00:00:00`).toLocaleDateString()}
                  </p>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
