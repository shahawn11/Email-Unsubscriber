import { useState } from "react";

function hashHue(str) {
  let h = 0;
  for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) % 360;
  return h;
}

export default function SenderAvatar({ domain, name }) {
  const [bad, setBad] = useState(false);
  const initial = (name || domain || "?").trim().charAt(0).toUpperCase();

  if (bad || !domain) {
    const h = hashHue(domain || name || "x");
    return (
      <span
        className="avatar avatar-fallback"
        style={{ background: `linear-gradient(135deg, hsl(${h} 62% 48%), hsl(${(h + 38) % 360} 62% 38%))` }}
      >
        {initial}
      </span>
    );
  }

  return (
    <img
      className="avatar avatar-img"
      alt=""
      src={`https://www.google.com/s2/favicons?domain=${domain}&sz=64`}
      loading="lazy"
      onError={() => setBad(true)}
      // Google returns a 16px default globe when no real favicon exists.
      onLoad={(e) => {
        if (e.currentTarget.naturalWidth <= 16) setBad(true);
      }}
    />
  );
}
