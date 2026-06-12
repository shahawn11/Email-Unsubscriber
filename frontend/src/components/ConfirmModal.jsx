import SenderAvatar from "./SenderAvatar.jsx";
import { Spinner } from "./Icons.jsx";

export default function ConfirmModal({ open, subs, deletePast, working, onConfirm, onCancel }) {
  if (!open) return null;
  const emails = subs.reduce((a, s) => a + s.message_count, 0);
  const n = subs.length;

  return (
    <div className="modal-overlay" onClick={working ? undefined : onCancel}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>
          Unsubscribe from {n} sender{n !== 1 ? "s" : ""}?
        </h2>
        <p className="muted modal-sub">
          We'll opt you out using the best available method for each sender.
        </p>

        {deletePast && (
          <div className="modal-warn">
            <span className="mw-icon">🗑️</span>
            <div>
              <strong>Past emails will be moved to Trash.</strong>
              <div className="muted">
                ~{emails.toLocaleString()} messages seen in your scan — recoverable from Trash for
                30 days.
              </div>
            </div>
          </div>
        )}

        <ul className="modal-list">
          {subs.map((s) => (
            <li key={s.sender_email}>
              <SenderAvatar domain={s.sender_domain} name={s.sender_name} />
              <div className="ml-main">
                <div className="ml-name">{s.sender_name}</div>
                <div className="ml-email">{s.sender_email}</div>
              </div>
              <span className="ml-count">{s.message_count}</span>
            </li>
          ))}
        </ul>

        <div className="modal-actions">
          <button className="btn ghost" onClick={onCancel} disabled={working}>
            Cancel
          </button>
          <button
            className={`btn ${deletePast ? "danger-btn" : "primary"}`}
            onClick={onConfirm}
            disabled={working}
          >
            {working ? <Spinner size={16} /> : deletePast ? "Unsubscribe & Trash" : "Unsubscribe"}
          </button>
        </div>
      </div>
    </div>
  );
}
