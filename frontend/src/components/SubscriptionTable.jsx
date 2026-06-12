import { useMemo, useState } from "react";
import KindBadge from "./KindBadge.jsx";
import SenderAvatar from "./SenderAvatar.jsx";

function timeAgo(iso) {
  if (!iso) return "—";
  const d = (Date.now() - new Date(iso).getTime()) / 86400000;
  if (d < 1) return "today";
  if (d < 2) return "yesterday";
  if (d < 30) return `${Math.floor(d)}d ago`;
  if (d < 365) return `${Math.floor(d / 30)}mo ago`;
  return `${Math.floor(d / 365)}y ago`;
}

export default function SubscriptionTable({ subs, selected, setSelected }) {
  const [sortKey, setSortKey] = useState("message_count");
  const [filter, setFilter] = useState("");
  const [autoOnly, setAutoOnly] = useState(false);

  const maxCount = useMemo(() => Math.max(1, ...subs.map((s) => s.message_count)), [subs]);

  const rows = useMemo(() => {
    let r = subs;
    if (filter) {
      const q = filter.toLowerCase();
      r = r.filter(
        (s) => s.sender_name.toLowerCase().includes(q) || s.sender_email.toLowerCase().includes(q)
      );
    }
    if (autoOnly) r = r.filter((s) => s.unsub_kind === "one_click" || s.unsub_kind === "mailto");
    return [...r].sort((a, b) => {
      if (sortKey === "message_count") return b.message_count - a.message_count;
      if (sortKey === "last") return (b.last_received || "").localeCompare(a.last_received || "");
      return a.sender_name.localeCompare(b.sender_name);
    });
  }, [subs, filter, autoOnly, sortKey]);

  const toggle = (email) => {
    const next = new Set(selected);
    next.has(email) ? next.delete(email) : next.add(email);
    setSelected(next);
  };
  const allShown = rows.length > 0 && rows.every((s) => selected.has(s.sender_email));
  const toggleAll = () => {
    const next = new Set(selected);
    if (allShown) rows.forEach((s) => next.delete(s.sender_email));
    else rows.forEach((s) => next.add(s.sender_email));
    setSelected(next);
  };

  return (
    <div className="list-wrap">
      <div className="toolbar">
        <div className="search-box">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
            <circle cx="11" cy="11" r="7" stroke="currentColor" strokeWidth="2" />
            <path d="M20 20l-3-3" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <input
            placeholder="Filter senders…"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>
        <select value={sortKey} onChange={(e) => setSortKey(e.target.value)}>
          <option value="message_count">Most emails</option>
          <option value="last">Most recent</option>
          <option value="name">Name (A–Z)</option>
        </select>
        <button className={`pill ${autoOnly ? "on" : ""}`} onClick={() => setAutoOnly((v) => !v)}>
          ⚡ Automatable
        </button>
        <button className="pill" onClick={toggleAll}>
          {allShown ? "Clear all" : "Select all"}
        </button>
      </div>

      <ul className="sub-list">
        {rows.map((s) => {
          const sel = selected.has(s.sender_email);
          return (
            <li
              key={s.sender_email}
              className={`sub-row ${sel ? "sel" : ""}`}
              onClick={() => toggle(s.sender_email)}
            >
              <input type="checkbox" checked={sel} readOnly tabIndex={-1} />
              <SenderAvatar domain={s.sender_domain} name={s.sender_name} />
              <div className="sub-main">
                <div className="sub-top">
                  <span className="sub-name">{s.sender_name}</span>
                  <KindBadge kind={s.unsub_kind} />
                </div>
                <div className="sub-email">{s.sender_email}</div>
              </div>
              <div className="sub-vol">
                <div className="vol-num">{s.message_count}</div>
                <div className="vol-bar">
                  <span style={{ width: `${(s.message_count / maxCount) * 100}%` }} />
                </div>
                <div className="vol-last">{timeAgo(s.last_received)}</div>
              </div>
            </li>
          );
        })}
      </ul>
      {rows.length === 0 && <div className="empty">No senders match your filter.</div>}
    </div>
  );
}
