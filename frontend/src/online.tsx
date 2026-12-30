// Provider search results as player cards.
import { useState } from "react";
import { api, go, initials, useData } from "./lib";
import { Ball, SPORTS, SportKey } from "./sport";

const age = (born?: string) => born ? Math.floor((Date.now() - Date.parse(born)) / 31557600000) : null;

function OnlineCard({ p, i }: { p: any; i: number }) {
  const [broken, setBroken] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function open() {
    if (p.player_id) return go(`/players/${p.player_id}`);
    setBusy(true); setMessage("");
    try { go(`/players/${(await api("/provider/import", "POST", { provider: p.provider, external_id: p.external_id })).id}`); }
    catch (e: any) { setMessage(e.message); setBusy(false); }
  }
  return (
    <button type="button" className="fm" data-sport={p.sport} style={{ "--i": Math.min(i, 12) } as any} disabled={busy} onClick={open}>
      <span className="fm-top"><em>{p.position || "Player"}</em><Ball sport={p.sport} size={18} /></span>
      {p.photo && !broken ? <img src={p.photo} alt={p.name} loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} />
        : <span className="fm-blank">{initials(p.name)}</span>}
      <strong>{p.name}</strong>
      <small>{[p.team, p.nationality, age(p.date_of_birth) && `${age(p.date_of_birth)} yrs`, p.height_cm && `${p.height_cm} cm`].filter(Boolean).join(" · ")}</small>
      <span className="fm-action">{message || (busy ? "Adding…" : p.player_id ? "Open profile" : "+ Add to PlayerScope")}</span>
    </button>
  );
}

export function OnlineResults({ sport, query }: { sport: SportKey; query: string }) {
  const ready = query.trim().length >= 3;
  const { data, error } = useData(ready ? `/provider/players?sport=${sport}&q=${encodeURIComponent(query.trim())}` : null);
  if (!ready) return null;
  return (
    <section data-sport={sport}>
      <h2>{SPORTS[sport].label} players online</h2>
      {error ? <p className="err">{error}</p> : !data ? <div className="skeleton" /> : (<>
        <p className="muted">Source: {data.source === "api-football" ? "API-Football" : "TheSportsDB (free: very few results)"}.
          {sport === "football" && data.source !== "api-football" && " Add a free API_FOOTBALL_KEY to .env to get full lists."}</p>
        {data.players.length === 0 ? <p className="muted">No player found. Try the surname.</p>
          : <div className="fm-grid">{data.players.map((p: any, i: number) => <OnlineCard key={p.external_id} p={p} i={i} />)}</div>}
      </>)}
    </section>
  );
}
