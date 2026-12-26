"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

const REVIEWERS = ["Alex", "Sam", "Jo"];
const NOTE_LIMIT = 300; // LinkedIn connection note
const STATUS = { approve: "Approved", send_back: "Sent back", rewrite: "Rewritten" };
const SCORE_SENTENCE =
  "An open role we place scores highest and a hiring surge next; both lose points as the signal ages, and extra qualifying roles add a few.";

const day = (value) =>
  new Date(`${value}T12:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const moment = (value) =>
  new Date(value).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" });

export default function Review({ agency, week, accounts }) {
  const [reviewer, setReviewer] = useState("Alex");
  useEffect(() => {
    const saved = window.localStorage.getItem("reviewer");
    if (saved) setReviewer(saved);
  }, []);
  const chooseReviewer = (name) => {
    setReviewer(name);
    window.localStorage.setItem("reviewer", name);
  };

  const counts = { approve: 0, send_back: 0, rewrite: 0, waiting: 0 };
  for (const account of accounts) {
    const latest = account.decisions[0];
    // A decision made on an earlier wording no longer counts: the account is waiting again.
    counts[latest && latest.message_hash === account.message_hash ? latest.action : "waiting"] += 1;
  }

  return (
    <main>
      <header>
        <p className="eyebrow">{agency}</p>
        <h1>Week of {day(week)}</h1>
        <p className="summary">
          {accounts.length} accounts · {counts.approve} approved · {counts.rewrite} rewritten · {counts.send_back} sent back ·{" "}
          {counts.waiting} waiting
        </p>
        <label className="reviewer">
          Reviewing as
          <select value={REVIEWERS.includes(reviewer) ? reviewer : "Other"} onChange={(e) => chooseReviewer(e.target.value === "Other" ? "" : e.target.value)}>
            {REVIEWERS.map((name) => <option key={name}>{name}</option>)}
            <option>Other</option>
          </select>
          {!REVIEWERS.includes(reviewer) && (
            <input value={reviewer} onChange={(e) => chooseReviewer(e.target.value)} placeholder="Your name" aria-label="Your name" />
          )}
        </label>
        <p className="how">How accounts are ranked: {SCORE_SENTENCE}</p>
      </header>
      {accounts.map((account) => <Account key={account.id} account={account} reviewer={reviewer} />)}
    </main>
  );
}

function Account({ account, reviewer }) {
  const router = useRouter();
  const [mode, setMode] = useState(null); // null | "send_back" | "rewrite"
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const latest = account.decisions[0];
  const changed = latest && latest.message_hash !== account.message_hash;

  const open = (next) => {
    setError("");
    setMode(next);
    setText(next === "rewrite" ? (latest?.action === "rewrite" && !changed ? latest.rewrite : account.message) : "");
  };

  const decide = async (action) => {
    setBusy(true);
    setError("");
    const response = await fetch("/api/decisions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        accountId: account.id, action, decidedBy: reviewer,
        comment: action === "send_back" ? text : "", rewrite: action === "rewrite" ? text : "",
      }),
    }).catch(() => null);
    const result = response ? await response.json().catch(() => ({})) : {};
    setBusy(false);
    if (!response?.ok) return setError(result.error || "That did not save. Check the connection and try again.");
    setMode(null);
    router.refresh(); // read the saved decision back from the database
  };

  return (
    <article className={latest && !changed ? `card ${latest.action}` : "card"}>
      <div className="top">
        <h2><span className="rank">{account.rank}</span> {account.company.name}</h2>
        <span className={`chip ${latest && !changed ? latest.action : "waiting"}`}>
          {latest ? (changed ? "Needs another look" : STATUS[latest.action]) : "Waiting"}
        </span>
      </div>

      <p className="signal">
        <strong>{account.list === "open_role" ? "Open role" : "Hiring surge"}:</strong> {account.signal}
      </p>
      <p className="meta">
        Signal date {day(account.signal_date)} · <a href={account.source_url} target="_blank" rel="noreferrer">Source</a> · Score{" "}
        {Math.round(account.score)} <span className="quiet">({account.score_reason})</span>
      </p>

      <p className="contact">
        <strong>Contact:</strong> {[account.contact_name, account.contact_title].filter(Boolean).join(", ")}
        <span className="quiet"> — {account.contact_reason}</span>
      </p>
      {account.check_first && <p className="check"><strong>Check first:</strong> {account.check_first}</p>}

      <h3>First message</h3>
      <p className="message">{account.message}</p>

      {latest && (
        <div className="decision">
          {changed && (
            <p className="warn">
              The message has changed since {latest.decided_by} {STATUS[latest.action].toLowerCase()} it on {moment(latest.decided_at)}.
              That decision was for the earlier wording.
            </p>
          )}
          <p>
            <strong>{STATUS[latest.action]}</strong> by {latest.decided_by}, {moment(latest.decided_at)}
          </p>
          {latest.action === "send_back" && <p className="quote">{latest.comment}</p>}
          {latest.action === "rewrite" && (<><h3>{latest.decided_by}'s version</h3><p className="message own">{latest.rewrite}</p></>)}
        </div>
      )}

      {mode ? (
        <div className="editor">
          <label>
            {mode === "send_back" ? "What should change?" : "Your version"}
            <textarea rows={mode === "rewrite" ? 7 : 3} value={text} onChange={(e) => setText(e.target.value)} autoFocus />
          </label>
          {mode === "rewrite" && (
            <p className={text.length > NOTE_LIMIT ? "count over" : "count"}>
              {text.length} of {NOTE_LIMIT} characters for a LinkedIn connection note
            </p>
          )}
          <div className="actions">
            <button className="primary" disabled={busy || !text.trim()} onClick={() => decide(mode)}>
              {busy ? "Saving…" : mode === "send_back" ? "Send back" : "Save my version"}
            </button>
            <button disabled={busy} onClick={() => setMode(null)}>Cancel</button>
          </div>
        </div>
      ) : (
        <div className="actions">
          <button className="primary" disabled={busy} onClick={() => decide("approve")}>{busy ? "Saving…" : "Approve"}</button>
          <button disabled={busy} onClick={() => open("send_back")}>Send back</button>
          <button disabled={busy} onClick={() => open("rewrite")}>Write my own</button>
        </div>
      )}
      {error && <p className="error">{error}</p>}

      {account.decisions.length > 1 && (
        <details>
          <summary>History ({account.decisions.length} decisions)</summary>
          <ul>
            {account.decisions.map((d) => (
              <li key={d.id}>
                {STATUS[d.action]} by {d.decided_by}, {moment(d.decided_at)}
                {d.comment ? `: ${d.comment}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
    </article>
  );
}
