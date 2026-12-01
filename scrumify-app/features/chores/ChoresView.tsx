// Displays the signed-in user's chores, or sends signed out visitors to the login page, with editing, refreshing, and error messages
"use client";

import ChoreCard from "./ChoreCard";
import ChoreEditor from "./ChoreEditor";
import FreezePanel from "./FreezePanel";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "../auth/useAuth";
import { useChores } from "./useChores";
import { useReminders } from "../reminders/useReminders";
import ReminderPopup from "../reminders/ReminderPopup";
import RewardCatalog from "../rewards/RewardCatalog";
import { useFreeze } from "./useFreeze";
import { isFreezeActive } from "./freezeDates";
import { useToday } from "./useToday";
import type { Chore, ChoreForm } from "./types";

const COLUMNS: { key: Chore["status"]; label: string }[] = [
  { key: "todo", label: "To do" },
  { key: "in_progress", label: "In progress" },
  { key: "done", label: "Done" },
];

export default function ChoresView() {
  const router = useRouter();
  const { token, signOut } = useAuth();

  // An empty token means nobody is signed in, null means the browser hasn't checked yet
  useEffect(() => {
    if (token === "") router.replace("/login/");
  }, [token, router]);

  if (!token) return <p className="page">Checking saved login...</p>;

  // A different token creates a fresh list, clearing the previous account's chores and edits
  return <SignedInChores key={token} token={token} onSignOut={signOut} />;
}

function SignedInChores({ token, onSignOut }: { token: string; onSignOut: () => void }) {
  // The useChores hook handles the data and requests, this component handles the visible part
  const { chores, pointsBalance, penalty, missedChoreIds, loading, error, refreshChores, addChore, saveChore, deleteChore, completeChore, completingId, saving, saveError, clearSaveError } = useChores(token, onSignOut);

  function refreshRewards() {
    setRefreshVersion((version) => version + 1);
    refreshChores();
  }

  const { reminders, loading: remindersLoading } = useReminders(token, onSignOut);
  const [showReminderPopup, setShowReminderPopup] = useState(true);
  const [showRewards, setShowRewards] = useState(false);
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const { freeze, freezeSaving, freezeError, startFreeze, endFreeze } = useFreeze(token, onSignOut, refreshChores);
  const today = useToday();
  const frozen = isFreezeActive(freeze, today);

  // filters out the completed chores, and sorts them by date chronologically
  const incompleteChores = chores
    .filter((chore) => chore.status !== "done")
    .sort((a, b) => new Date(a.due_date).getTime() - new Date(b.due_date).getTime());

  async function saveEdits(choreId: number, form: ChoreForm) {
    if (await saveChore(choreId, form)) setEditingId(null);
  }

  return (
    <div className={frozen ? "page frozen" : "page"}>
      {!loading && !remindersLoading && showReminderPopup && (
        <ReminderPopup
          reminders={reminders}
          chores={chores}
          onClose={() => setShowReminderPopup(false)}
        />
      )}
      <header className="topbar">
        <div>
          <h1>Scrumify {frozen && <span className="frozen-pill">Frozen</span>}</h1>
          <p>Lifestyle management</p>
        </div>
        <div className="topbar-buttons">
          <button type="button" onClick={refreshChores} disabled={saving}>
            Refresh
          </button>
          <button type="button" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </header>

      <nav className="sheet dashboard-nav" aria-label="Dashboard">
        <button type="button" aria-pressed={!showRewards} onClick={() => setShowRewards(false)}>
          Chores
        </button>
        <button type="button" aria-pressed={showRewards} onClick={() => setShowRewards(true)}>
          Rewards
        </button>
      </nav>

      <main className="sheet" hidden={showRewards}>
        <FreezePanel freeze={freeze} active={frozen} today={today} saving={freezeSaving}
          error={freezeError} onStart={startFreeze} onEnd={endFreeze} />

        <div className="dashboard-heading">
          <h2>Chores</h2>
          <button type="button" className="add-btn" disabled={saving || adding}
            onClick={() => { setAdding(true); setEditingId(null); clearSaveError(); }}>
            Add chore
          </button>
        </div>
        {adding && (
          <div className="chore-form">
            <ChoreEditor saving={saving}
              onSave={async (form) => { if (await addChore(form)) setAdding(false); }}
              onCancel={() => { setAdding(false); clearSaveError(); }} />
          </div>
        )}
        {/* The && operator displays the message only when the condition before it is true */}
        {loading && <p>Loading chores...</p>}
        {error && <p className="note" role="alert">{error}</p>}
        {saveError && <p className="note" role="alert">{saveError}</p>}
        {!error && pointsBalance !== null && (
          <div className="score" role="status">
            <p>Points balance: {pointsBalance}</p>
            {penalty > 0 && (
              <p className="score-detail late">
                -{penalty} for {missedChoreIds.length} missed {missedChoreIds.length === 1 ? "chore" : "chores"}
              </p>
            )}
            {frozen && <p className="score-detail paused-label">Missed chores don&apos;t cost points during the freeze</p>}
          </div>
        )}

        {!loading && !error && chores.length === 0 && <p>No chores saved yet. Add one to get started.</p>}

        {!loading && !error && chores.length > 0 && (
          <>
            <section className="upcoming">
              <h2>Upcoming chores</h2>
              {incompleteChores.length === 0 ? (
                <p className="empty">No upcoming or incomplete responsibilities!</p>
              ) : (
                <ul aria-label="Responsibilities list">
                  {incompleteChores.map((chore) => (
                    <li key={chore.id}>
                      <span className="upcoming-name">{chore.description}</span>
                      <span className="tag">{chore.due_date}</span>
                      <span className="tag">{(chore.due_time || "12:00").slice(0, 5)}</span>
                      <span className="tag">{chore.points} pts</span>
                      {frozen && chore.due_date < today && <span className="tag paused-label">Paused</span>}
                      <span className={chore.status === "in_progress" ? "status in_progress" : "status"}>
                        {chore.status === "in_progress" ? "In progress" : "To do"}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* One column per status, each chore goes in the column that matches its status */}
            <div className="board" aria-label="Current chores">
              {COLUMNS.map((column) => {
                const columnChores = chores.filter((chore) => chore.status === column.key).sort((a, b) => {
                  const dateComparison = a.due_date.localeCompare(b.due_date);
                  if (dateComparison !== 0) return dateComparison;

                  return (a.due_time || "12:00").localeCompare(b.due_time || "12:00");
                });
                return (
                  <section key={column.key} className={"col " + column.key}>
                    <h2>
                      {column.label}
                      <span className="count">{columnChores.length}</span>
                    </h2>
                    {columnChores.length === 0 && <p className="empty">Nothing here</p>}
                    <ul>
                      {/* The map function creates a card for each chore, key lets React identify each card by its ID */}
                      {columnChores.map((chore) => (
                        editingId === chore.id ? (
                          <li key={chore.id} className="chore">
                            <ChoreEditor
                              chore={chore}
                              saving={saving}
                              onSave={(form) => saveEdits(chore.id, form)}
                              onCancel={() => { setEditingId(null); clearSaveError(); }}
                            />
                          </li>
                        ) : (
                          <ChoreCard key={chore.id} chore={chore} saving={saving}
                            today={today} frozen={frozen}
                            penalized={missedChoreIds.includes(chore.id)} completingId={completingId} onComplete={completeChore}
                            onEdit={() => { setAdding(false); setEditingId(chore.id); clearSaveError(); }}
                            onDelete={() => {
                              if (window.confirm(`Delete "${chore.description}"?`)) void deleteChore(chore.id);
                            }} />
                        )
                      ))}
                    </ul>
                  </section>
                );
              })}
            </div>
          </>
        )}
      </main>
      <main className="sheet" hidden={!showRewards}>
        <RewardCatalog token={token} active={showRewards} onUnauthorized={onSignOut}
          refresh={refreshRewards} refreshVersion={refreshVersion} />
      </main>
    </div>
  );
}
