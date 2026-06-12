import { useMemo, useState } from "react";
import KindBadge from "./KindBadge.jsx";

function timeAgo(iso) {
  if (!iso) return "—";
  const d = (Date.now() - new Date(iso).getTime()) / 86400000;
  if (d < 1) return "today";
  if (d < 2) return "yesterday";
  if (d < 30) return `${Math.floor(d)}d ago`;
  return `${Math.floor(d / 30)}mo ago`;
}

export default function SubscriptionTable({ subs, selected, setSelected }) {
  const [sortKey, setSortKey] = useState("message_count");
  const [filter, setFilter] = useState("");
  const [autoOnly, setAutoOnly] = useState(false);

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
    <div>
      <div className="toolbar">
        <input
          className="search"
          placeholder="Filter by sender…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
        <select value={sortKey} onChange={(e) => setSortKey(e.target.value)}>
          <option value="message_count">Most emails</option>
          <option value="last">Most recent</option>
          <option value="name">Name (A–Z)</option>
        </select>
        <label className="chk">
          <input type="checkbox" checked={autoOnly} onChange={(e) => setAutoOnly(e.target.checked)} />
          Automatable only
        </label>
        <span className="muted">{rows.length} senders</span>
      </div>

      <table className="subs">
        <thead>
          <tr>
            <th>
              <input type="checkbox" checked={allShown} onChange={toggleAll} />
            </th>
            <th>Sender</th>
            <th>Emails</th>
            <th>Last</th>
            <th>Unsub</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.sender_email} className={selected.has(s.sender_email) ? "sel" : ""}>
              <td>
                <input
                  type="checkbox"
                  checked={selected.has(s.sender_email)}
                  onChange={() => toggle(s.sender_email)}
                />
              </td>
              <td>
                <div className="sender-name">{s.sender_name}</div>
                <div className="sender-email">{s.sender_email}</div>
              </td>
              <td className="num">{s.message_count}</td>
              <td className="muted">{timeAgo(s.last_received)}</td>
              <td>
                <KindBadge kind={s.unsub_kind} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
