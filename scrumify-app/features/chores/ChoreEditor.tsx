// Form for adding or editing a chore
"use client";

import { useState, type FormEvent } from "react";
import type { Chore, ChoreForm } from "./types";

type ChoreEditorProps = {
  chore?: Chore;
  saving: boolean;
  onSave: (form: ChoreForm) => Promise<void>;
  onCancel: () => void;
};

export default function ChoreEditor({ chore, saving, onSave, onCancel }: ChoreEditorProps) {
  // Keep edits separate from the saved chore until DJANGO confirms the update
  const [form, setForm] = useState<ChoreForm>({
    description: chore?.description ?? "",
    due_date: chore?.due_date ?? "",
    due_time: chore?.due_time?.slice(0, 5) ?? "12:00",
    points: chore?.points ?? 0,
    reminder: null,
  });

  const [hasReminder, setHasReminder] = useState(!!chore?.reminder);

  const [remindAt, setRemindAt] = useState(() => {
    if (!chore?.reminder?.remind_at) return "";

    const date = new Date(chore.reminder.remind_at);
    const offset = date.getTimezoneOffset() * 60000;

    return new Date(date.getTime() - offset).toISOString().slice(0, 16);
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!saving) {
      void onSave({
        ...form,
        reminder: hasReminder
          ? { remind_at: new Date(remindAt).toISOString() }
          : null,
      });
    }
  }

  return (
    <form className="editor" onSubmit={submit}>
      <fieldset disabled={saving} className="editor">
        <legend>{chore ? "Edit chore" : "Add chore"}</legend>
        <label>
          Description
          <input required maxLength={255} value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })} />
        </label>
        <label>
          Due time
          <input type="time" required value={form.due_time}
            onChange={(event) => setForm({ ...form, due_time: event.target.value })} />
        </label>
        <label>
          Due date
          <input type="date" required value={form.due_date}
            onChange={(event) => setForm({ ...form, due_date: event.target.value })} />
        </label>
        <label>
          Points
          <input type="number" required value={form.points}
            onChange={(event) => setForm({ ...form, points: Number(event.target.value) })} />
        </label>
        <label>
          <input
            type="checkbox"
            checked={hasReminder}
            onChange={(event) => setHasReminder(event.target.checked)}
          />
          Add reminder
        </label>
        {hasReminder && (
          <label>
            Reminder date and time
            <input
              type="datetime-local"
              required
              value={remindAt}
              onChange={(event) => setRemindAt(event.target.value)}
            />
          </label>
        )}
        <div className="row">
          <button type="submit">{saving ? "Saving" : "Save"}</button>
          <button className="cancel" type="button" onClick={onCancel}>Cancel</button>
        </div>
      </fieldset>
    </form>
  );
}
