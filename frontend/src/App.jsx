import { useEffect, useState } from "react";
import { api, loginUrl, loginUrlMicrosoft } from "./api.js";
import SubscriptionTable from "./components/SubscriptionTable.jsx";
import ResultsView from "./components/ResultsView.jsx";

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

  useEffect(() => {
    api
      .me()
      .then(setAccount)
      .catch(() => setAccount(null))
      .finally(() => setBooting(false));
  }, []);

  const scan = async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.subscriptions();
      setSubs(data.subscriptions);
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

  const runUnsubscribe = async () => {
    const senders = [...selected];
    const verb = deletePast ? `unsubscribe from ${senders.length} sender(s) and move their past emails to Trash` : `unsubscribe from ${senders.length} sender(s)`;
    if (!window.confirm(`Confirm: ${verb}?`)) return;
    setWorking(true);
    setError("");
    try {
      const data = await api.unsubscribe(senders, deletePast);
      setResults(data.results);
      setSelected(new Set());
    } catch (e) {
      setError(e.message);
    } finally {
      setWorking(false);
    }
  };

  if (booting) return <div className="center muted">Loading…</div>;

  if (!account)
    return (
      <div className="center">
        <div className="hero">
          <h1>Unsubscriber</h1>
          <p className="muted">
            Connect your inbox, see every subscription, opt out in bulk, and clean out past
            emails — all in one place.
          </p>
          <div className="connect-row">
            <a className="btn primary" href={loginUrl}>
              Connect Gmail
            </a>
            <a className="btn" href={loginUrlMicrosoft}>
              Connect Outlook
            </a>
          </div>
          <p className="fine">We never store your password or email contents.</p>
        </div>
      </div>
    );

  return (
    <div className="app">
      <header className="topbar">
        <strong>Unsubscriber</strong>
        <span className="muted">{account.email}</span>
        <button className="link" onClick={() => api.logout().then(() => setAccount(null))}>
          Disconnect
        </button>
      </header>

      {error && <div className="banner err">{error}</div>}

      {results ? (
        <ResultsView results={results} onDone={() => { setResults(null); scan(); }} />
      ) : loading ? (
        <div className="center muted">Scanning your inbox…</div>
      ) : subs ? (
        <>
          <div className="actionbar">
            <button className="link" onClick={scan}>
              ↻ Rescan
            </button>
            <label className="chk danger">
              <input
                type="checkbox"
                checked={deletePast}
                onChange={(e) => setDeletePast(e.target.checked)}
              />
              Also move past emails to Trash
            </label>
            <button
              className="btn primary"
              disabled={selected.size === 0 || working}
              onClick={runUnsubscribe}
            >
              {working ? "Working…" : `Unsubscribe (${selected.size})`}
            </button>
          </div>
          <SubscriptionTable subs={subs} selected={selected} setSelected={setSelected} />
        </>
      ) : null}
    </div>
  );
}
