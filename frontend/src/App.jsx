import { useEffect, useMemo, useState } from "react";
import { api, loginUrl, loginUrlMicrosoft } from "./api.js";
import SubscriptionTable from "./components/SubscriptionTable.jsx";
import ResultsView from "./components/ResultsView.jsx";
import ConfirmModal from "./components/ConfirmModal.jsx";
import { GmailIcon, OutlookIcon, MailMark, Spinner } from "./components/Icons.jsx";

export default function App() {
  const [account, setAccount] = useState(null);
  const [booting, setBooting] = useState(true);
  const [subs, setSubs] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(new Set());
  const [deletePast, setDeletePast] = useState(false);
  const [results, setResults] = useState(null);
  const [working, setWorking] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [meta, setMeta] = useState({ cached: false, age: 0 });

  useEffect(() => {
    api.me().then(setAccount).catch(() => setAccount(null)).finally(() => setBooting(false));
  }, []);

  const scan = async (force = false) => {
    setLoading(true);
    setError("");
    try {
      const data = await api.subscriptions(force);
      setSubs(data.subscriptions);
      setMeta({ cached: data.cached, age: data.age_seconds });
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (account && subs === null) scan();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [account]);

  const totals = useMemo(() => {
    if (!subs) return { senders: 0, emails: 0 };
    return { senders: subs.length, emails: subs.reduce((a, s) => a + s.message_count, 0) };
  }, [subs]);

  const selectedSubs = useMemo(
    () => (subs || []).filter((s) => selected.has(s.sender_email)),
    [subs, selected]
  );

  const doUnsubscribe = async () => {
    setWorking(true);
    setError("");
    try {
      const data = await api.unsubscribe([...selected], deletePast);
      setResults(data.results);
      setSelected(new Set());
      setConfirmOpen(false);
    } catch (e) {
      setError(e.message);
    } finally {
      setWorking(false);
    }
  };

  if (booting)
    return (
      <div className="center">
        <Spinner size={28} />
      </div>
    );

  if (!account)
    return (
      <div className="landing">
        <div className="orb orb-a" />
        <div className="orb orb-b" />
        <div className="glass">
          <MailMark size={48} />
          <h1>Unsubscriber</h1>
          <p className="sub">
            Connect your inbox, see every subscription in one place, and opt out in bulk —
            then clean out the clutter they left behind.
          </p>
          <div className="connect-row">
            <a className="btn-provider" href={loginUrl}>
              <GmailIcon /> Continue with Gmail
            </a>
            <a className="btn-provider" href={loginUrlMicrosoft}>
              <OutlookIcon /> Continue with Outlook
            </a>
          </div>
          <p className="fine">🔒 We never store your password or email contents.</p>
        </div>
      </div>
    );

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <MailMark size={26} />
          <strong>Unsubscriber</strong>
        </div>
        <div className="acct">
          <span className="provider-chip">
            {account.provider === "microsoft" ? <OutlookIcon size={16} /> : <GmailIcon size={16} />}
            {account.email}
          </span>
          <button className="link" onClick={() => api.logout().then(() => setAccount(null))}>
            Disconnect
          </button>
        </div>
      </header>

      {error && <div className="banner err">{error}</div>}

      {results ? (
        <ResultsView
          results={results}
          onTrash={async (senders) => (await api.deletePast(senders)).results}
          onDone={() => { setResults(null); scan(true); }}
        />
      ) : loading ? (
        <div className="center col">
          <Spinner size={28} />
          <p className="muted">Scanning your inbox…</p>
        </div>
      ) : subs ? (
        <>
          <div className="stats">
            <div className="stat">
              <div className="stat-num">{totals.senders}</div>
              <div className="stat-label">subscriptions</div>
            </div>
            <div className="stat">
              <div className="stat-num">{totals.emails.toLocaleString()}</div>
              <div className="stat-label">emails from them</div>
            </div>
            <div className="stat">
              <div className="stat-num accent">{selected.size}</div>
              <div className="stat-label">selected</div>
            </div>
            <div className="cache-note">
              {meta.cached && (
                <span className="muted" title="Served from cache; click Rescan to refresh from Gmail">
                  cached · {meta.age < 60 ? `${meta.age}s` : `${Math.floor(meta.age / 60)}m`} ago
                </span>
              )}
              <button className="link" onClick={() => scan(true)}>↻ Rescan</button>
            </div>
          </div>

          <SubscriptionTable subs={subs} selected={selected} setSelected={setSelected} />

          <div className={`actionbar ${selected.size ? "show" : ""}`}>
            <label className="chk danger">
              <input
                type="checkbox"
                checked={deletePast}
                onChange={(e) => setDeletePast(e.target.checked)}
              />
              Also move past emails to Trash
            </label>
            <button className="btn primary" disabled={selected.size === 0} onClick={() => setConfirmOpen(true)}>
              {`Unsubscribe from ${selected.size}`}
            </button>
          </div>
        </>
      ) : null}

      <ConfirmModal
        open={confirmOpen}
        subs={selectedSubs}
        deletePast={deletePast}
        working={working}
        onConfirm={doUnsubscribe}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
