export type Reminder = {
  id: number;
  chore: number;
  remind_at: string | null; // When to remind the user, may be empty
  created_at: string;
  updated_at: string;
};