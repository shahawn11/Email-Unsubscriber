const LABELS = {
  one_click: { text: "1-click", cls: "badge-green", title: "Fully automated (RFC 8058 one-click)" },
  mailto: { text: "email", cls: "badge-blue", title: "We send an unsubscribe email for you" },
  http_link: { text: "manual", cls: "badge-amber", title: "Opens a page you'll need to confirm" },
  none: { text: "none", cls: "badge-gray", title: "No unsubscribe method found" },
};

export default function KindBadge({ kind }) {
  const k = LABELS[kind] || LABELS.none;
  return (
    <span className={`badge ${k.cls}`} title={k.title}>
      {k.text}
    </span>
  );
}
