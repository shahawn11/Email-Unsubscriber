const STATUS = {
  success: { cls: "ok", label: "Unsubscribed" },
  manual_required: { cls: "warn", label: "Click to finish" },
  no_method: { cls: "muted", label: "No method" },
  not_found: { cls: "muted", label: "Not found" },
  error: { cls: "err", label: "Failed" },
  failed: { cls: "err", label: "Failed" },
};

export default function ResultsView({ results, onDone }) {
  return (
    <div className="results">
      <h2>Results</h2>
      <ul>
        {results.map((r, i) => {
          const st = STATUS[r.status] || { cls: "muted", label: r.status };
          return (
            <li key={i}>
              <span className={`dot ${st.cls}`} />
              <span className="r-sender">{r.sender_name || r.sender_email}</span>
              <span className={`r-status ${st.cls}`}>{st.label}</span>
              {r.status === "manual_required" && (
                <a href={r.url} target="_blank" rel="noreferrer">
                  open link →
                </a>
              )}
              {typeof r.trashed === "number" && <span className="muted">· {r.trashed} trashed</span>}
              {r.detail && <span className="muted">· {r.detail}</span>}
            </li>
          );
        })}
      </ul>
      <button className="btn" onClick={onDone}>
        Back to list
      </button>
    </div>
  );
}
