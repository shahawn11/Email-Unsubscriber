import { useState } from "react";
import SenderAvatar from "./SenderAvatar.jsx";
import { Spinner } from "./Icons.jsx";

const META = {
  success: { cls: "ok", label: "Unsubscribed", icon: "✓" },
  manual_required: { cls: "warn", label: "Action needed", icon: "↗" },
  no_method: { cls: "muted", label: "No method", icon: "–" },
  not_found: { cls: "muted", label: "Not found", icon: "–" },
  error: { cls: "err", label: "Failed", icon: "!" },
  failed: { cls: "err", label: "Failed", icon: "!" },
};
const FAILED = ["error", "failed", "no_method", "not_found"];

export default function ResultsView({ results, onTrash, onDone }) {
  const [rows, setRows] = useState(results);
  const [busy, setBusy] = useState(new Set());

  // Successfully unsubscribed but past emails not yet trashed.
  const eligible = rows.filter((r) => r.status === "success" && r.trashed == null);

  const doTrash = async (senders) => {
    setBusy((prev) => new Set([...prev, ...senders]));
    try {
      const res = await onTrash(senders); // [{sender_email, trashed}]
      const map = Object.fromEntries(res.map((r) => [r.sender_email, r.trashed]));
      setRows((prev) =>
        prev.map((r) => (senders.includes(r.sender_email) ? { ...r, trashed: map[r.sender_email] ?? 0 } : r))
      );
    } finally {
      setBusy((prev) => {
        const n = new Set(prev);
        senders.forEach((s) => n.delete(s));
        return n;
      });
    }
  };

  const done = rows.filter((r) => r.status === "success").length;
  const manual = rows.filter((r) => r.status === "manual_required").length;
  const failed = rows.filter((r) => FAILED.includes(r.status)).length;
  const trashed = rows.reduce((a, r) => a + (r.trashed || 0), 0);
  const bulkBusy = eligible.some((r) => busy.has(r.sender_email));

  return (
    <div className="results">
      <div className="results-hero">
        <div className="rh-check">✓</div>
        <h2>All done</h2>
        <p className="muted">
          Unsubscribed from {done} of {rows.length} sender{rows.length !== 1 ? "s" : ""}
          {trashed ? ` · ${trashed.toLocaleString()} emails moved to Trash` : ""}.
        </p>
        <div className="result-chips">
          <span className="rchip ok">{done} unsubscribed</span>
          {manual > 0 && <span className="rchip warn">{manual} need a click</span>}
          {failed > 0 && <span className="rchip err">{failed} failed</span>}
        </div>
      </div>

      {eligible.length > 0 && (
        <div className="followup">
          <div>
            <strong>Their past emails are still in your inbox.</strong>
            <div className="muted">
              Unsubscribing stops future emails — clear out the {eligible.length} unsubscribed sender
              {eligible.length !== 1 ? "s'" : "'s"} existing mail too? (moved to Trash, recoverable)
            </div>
          </div>
          <button
            className="btn danger-btn"
            disabled={bulkBusy}
            onClick={() => doTrash(eligible.map((r) => r.sender_email))}
          >
            {bulkBusy ? <Spinner size={16} /> : `🗑 Trash past emails (${eligible.length})`}
          </button>
        </div>
      )}

      <ul className="result-list">
        {rows.map((r, i) => {
          const m = META[r.status] || { cls: "muted", label: r.status, icon: "–" };
          const domain = (r.sender_email || "").split("@")[1];
          const canTrash = r.status === "success" && r.trashed == null;
          const isBusy = busy.has(r.sender_email);
          return (
            <li key={i}>
              <SenderAvatar domain={domain} name={r.sender_name} />
              <div className="r-main">
                <div className="r-sender">{r.sender_name || r.sender_email}</div>
                <div className="r-email muted">{r.sender_email}</div>
                {r.detail && <div className="r-detail muted">{r.detail}</div>}
              </div>
              <div className="r-right">
                {typeof r.trashed === "number" && (
                  <span className="r-trashed">🗑 {r.trashed}</span>
                )}
                {r.status === "manual_required" ? (
                  <a className="r-link" href={r.url} target="_blank" rel="noreferrer">
                    Open link ↗
                  </a>
                ) : (
                  <span className={`r-pill ${m.cls}`}>
                    <i>{m.icon}</i>
                    {m.label}
                  </span>
                )}
                {canTrash && (
                  <button className="r-trash-btn" disabled={isBusy} onClick={() => doTrash([r.sender_email])}>
                    {isBusy ? <Spinner size={13} /> : "🗑 Trash past"}
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>

      <button className="btn" onClick={onDone}>
        ← Back to inbox
      </button>
    </div>
  );
}
