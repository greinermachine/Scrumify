// Data we expect to receive for each chore from the server (DJANGO)
export type ChoreReminder = {
  id: number;
  chore: number;
  remind_at: string;
  created_at: string;
  updated_at: string;
};

export type Chore = {
  id: number;
  description: string;
  due_date: string;
  due_time?: string;
  status: "todo" | "in_progress" | "done";
  points: number;
  reminder?: ChoreReminder | null;
};

// Editing sends the editable fields, while DJANGO keeps the existing ID
export type ChoreForm = Omit<Chore, "id" | "reminder"> & {
  reminder: { remind_at: string } | null;
};

// The user's routine freeze, both dates use YYYY-MM-DD and include the end date
export type Freeze = {
  start_date: string;
  end_date: string;
  days: number; // How many days due dates were pushed back
  shifted_count: number; // How many chores were pushed back
};

// The dates of one freeze, past or current
export type FreezeWindow = Pick<Freeze, "start_date" | "end_date">;
