import SenderAvatar from "./SenderAvatar.jsx";

const META = {
  success: { cls: "ok", label: "Unsubscribed", icon: "✓" },
  manual_required: { cls: "warn", label: "Action needed", icon: "↗" },
  no_method: { cls: "muted", label: "No method", icon: "–" },
  not_found: { cls: "muted", label: "Not found", icon: "–" },
  error: { cls: "err", label: "Failed", icon: "!" },
  failed: { cls: "err", label: "Failed", icon: "!" },
};
const FAILED = ["error", "failed", "no_method", "not_found"];

export default function ResultsView({ results, onDone }) {
  const done = results.filter((r) => r.status === "success").length;
  const manual = results.filter((r) => r.status === "manual_required").length;
  const failed = results.filter((r) => FAILED.includes(r.status)).length;
  const trashed = results.reduce((a, r) => a + (r.trashed || 0), 0);

  return (
    <div className="results">
      <div className="results-hero">
        <div className="rh-check">✓</div>
        <h2>All done</h2>
        <p className="muted">
          Unsubscribed from {done} of {results.length} sender{results.length !== 1 ? "s" : ""}
          {trashed ? ` · ${trashed.toLocaleString()} emails moved to Trash` : ""}.
        </p>
        <div className="result-chips">
          <span className="rchip ok">{done} unsubscribed</span>
          {manual > 0 && <span className="rchip warn">{manual} need a click</span>}
          {failed > 0 && <span className="rchip err">{failed} failed</span>}
        </div>
      </div>

      <ul className="result-list">
        {results.map((r, i) => {
          const m = META[r.status] || { cls: "muted", label: r.status, icon: "–" };
          const domain = (r.sender_email || "").split("@")[1];
          return (
            <li key={i}>
              <SenderAvatar domain={domain} name={r.sender_name} />
              <div className="r-main">
                <div className="r-sender">{r.sender_name || r.sender_email}</div>
                <div className="r-email muted">{r.sender_email}</div>
                {r.detail && <div className="r-detail muted">{r.detail}</div>}
              </div>
              <div className="r-right">
                {typeof r.trashed === "number" && r.trashed > 0 && (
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
