// Facts and season figures from external providers, shown apart from verified statistics.
import { useState } from "react";
import { api, useData } from "./lib";

const SEASONS = [2026, 2025, 2024, 2023, 2022];
const COLUMNS: [string, string][] = [["appearances", "Apps"], ["starts", "Starts"], ["minutes", "Min"], ["goals", "Goals"],
  ["assists", "Ast"], ["shots", "Shots"], ["shots_on", "On target"], ["key_passes", "Key passes"], ["tackles", "Tackles"],
  ["dribbles", "Dribbles"], ["yellow", "Yellow"], ["red", "Red"], ["rating", "Rating"]];

export function ProviderData({ player, onChange }: { player: any; onChange: () => void }) {
  const stats = useData(`/players/${player.id}/provider-stats`);
  const career = useData(`/players/${player.id}/provider-career`);
  const [season, setSeason] = useState(2024);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function run(path: string, body: object, done: () => void) {
    setBusy(true); setMessage("");
    try { await api(`/players/${player.id}/${path}`, "POST", body); done(); }
    catch (e: any) { setMessage(e.message); }
    setBusy(false);
  }
  const shown = stats.data?.find((s: any) => s.season === season);
  return (
    <section className="card">
      <h2>Online data</h2>
      <div className="row">
        <button type="button" className="ghost" disabled={busy}
          onClick={() => run("provider-refresh", {}, () => { setMessage("Profile updated from the provider."); onChange(); })}>
          Update profile</button>
        {player.sport === "football" && (<>
          <select aria-label="Statistics season" value={season} onChange={(e) => { setSeason(+e.target.value); setMessage(""); }}>
            {SEASONS.map((y) => <option key={y} value={y}>{y}/{String(y + 1).slice(2)}</option>)}
          </select>
          <button type="button" disabled={busy} onClick={() => run("provider-stats", { season }, stats.reload)}>Load statistics</button>
          <button type="button" disabled={busy} onClick={() => run("provider-history", {}, () => { stats.reload(); career.reload(); })}>
            {busy ? "Loading…" : "Load full history"}</button>
        </>)}
      </div>
      <p className="muted">Update profile replaces height, weight, club and similar facts with the provider's values.</p>
      {message && <p role="status">{message}</p>}
      {player.sport === "football" && (shown ? (<>
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead><tr><th>Competition</th>{COLUMNS.map(([k, label]) => <th key={k}>{label}</th>)}</tr></thead>
            <tbody>{shown.rows.map((r: any, i: number) => (
              <tr key={i}><td>{r.competition}<br /><small className="muted">{r.team}</small></td>
                {COLUMNS.map(([k]) => <td key={k}>{r[k] == null ? "–" : k === "rating" ? Number(r[k]).toFixed(2) : r[k]}</td>)}</tr>
            ))}</tbody>
          </table>
        </div>
        <p className="muted">Source: API-Football, fetched {String(shown.fetched_at).slice(0, 10)}. Not verified by your scouts.</p>
      </>) : <p className="muted">No statistics loaded for this season. The free API-Football plan covers 2022/23 to 2024/25 only.</p>)}
      {player.sport === "football" && <Career data={career.data} stats={stats.data} />}
    </section>
  );
}

const label = (y: number) => `${y}/${String(y + 1).slice(2)}`;
const sum = (rows: any[], key: string) => rows.reduce((n, r) => n + (r[key] ?? 0), 0);

function Career({ data, stats }: { data: any; stats: any }) {
  const rows = (stats ?? []).flatMap((s: any) => s.rows.map((r: any) => ({ ...r, season: s.season })));
  return (<>
    {data?.note && <p role="status">Stopped early: {data.note}</p>}
    {data?.remaining > 0 && <p className="muted">{data.remaining} more seasons to load. Press “Load full history” again after a minute.</p>}
    {data?.blocked?.length > 0 && <p className="muted">Your API-Football plan does not open {data.blocked.length} seasons
      ({data.blocked.map(label).join(", ")}).</p>}
    {rows.length > 0 && (<>
      <h3>All loaded seasons</h3>
      <div style={{ overflowX: "auto" }}><table>
        <thead><tr><th>Season</th><th>Competition</th><th>Team</th><th>Apps</th><th>Goals</th><th>Ast</th><th>Min</th></tr></thead>
        <tbody>
          {rows.map((r: any, i: number) => (<tr key={i}><td>{label(r.season)}</td><td>{r.competition}</td><td>{r.team}</td>
            <td>{r.appearances ?? "–"}</td><td>{r.goals ?? "–"}</td><td>{r.assists ?? "–"}</td><td>{r.minutes ?? "–"}</td></tr>))}
          <tr><th colSpan={3}>Total of the rows above (not a career total)</th><th>{sum(rows, "appearances")}</th>
            <th>{sum(rows, "goals")}</th><th>{sum(rows, "assists")}</th><th>{sum(rows, "minutes")}</th></tr>
        </tbody>
      </table></div>
    </>)}
    {data?.teams?.length > 0 && (<>
      <h3>Clubs and national teams</h3>
      <div className="list">{data.teams.map((t: any) => (
        <div key={t.team}><span>{t.team}</span><span className="muted">{t.seasons.map(label).join(", ")}</span></div>
      ))}</div>
    </>)}
  </>);
}
