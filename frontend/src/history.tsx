// Past league seasons: table and results from openfootball (public domain).
import { useState } from "react";
import { Card, useData } from "./lib";

export function History() {
  const options = useData("/history/leagues");
  const [league, setLeague] = useState("en.1");
  const [season, setSeason] = useState("2025-26");
  const [team, setTeam] = useState("");
  const { data, error } = useData(`/history/results?league=${league}&season=${season}`);
  const teams: string[] = (data?.standings ?? []).map((r: any) => r.team).sort();
  const matches = (data?.matches ?? []).filter((m: any) => !team || m.home === team || m.away === team);
  return (
    <Card i={4}>
      <h2>Past seasons</h2>
      <div className="row">
        <select aria-label="History league" value={league} onChange={(e) => { setLeague(e.target.value); setTeam(""); }}>
          {options.data?.leagues.map((l: any) => <option key={l.code} value={l.code}>{l.country} · {l.name}</option>)}
        </select>
        <select aria-label="History season" value={season} onChange={(e) => { setSeason(e.target.value); setTeam(""); }}>
          {options.data?.seasons.map((s: string) => <option key={s} value={s}>{s.replace("-", "/")}</option>)}
        </select>
        <select aria-label="History team" value={team} onChange={(e) => setTeam(e.target.value)}>
          <option value="">All teams</option>
          {teams.map((t) => <option key={t}>{t}</option>)}
        </select>
      </div>
      {error && <p className="err">{error}</p>}
      {!data && !error && <p className="muted">Loading…</p>}
      {data && (<>
        {data.note && <p role="status">{data.note}</p>}
        {data.standings.length > 0 && (
          <div style={{ overflowX: "auto" }}><table>
            <thead><tr>{["#", "Team", "P", "W", "D", "L", "GF", "GA", "Pts"].map((h) => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>{data.standings.map((r: any, i: number) => (!team || r.team === team) && (
              <tr key={r.team}><td>{i + 1}</td><td>{r.team}</td><td>{r.played}</td><td>{r.won}</td><td>{r.drawn}</td>
                <td>{r.lost}</td><td>{r.gf}</td><td>{r.ga}</td><td>{r.points}</td></tr>
            ))}</tbody>
          </table></div>
        )}
        <h3>Matches ({matches.length})</h3>
        <div className="list" style={{ maxHeight: 420, overflowY: "auto" }}>{matches.map((m: any, i: number) => (
          <div key={i}><span>{m.home} {m.home_goals == null ? "v" : `${m.home_goals}–${m.away_goals}`} {m.away}</span>
            <span className="muted">{m.date}</span></div>
        ))}</div>
        <p className="muted">Source: openfootball (public domain). The table is computed from the results; point deductions
          and league tie-break rules are not applied, and recent results may be missing.</p>
      </>)}
    </Card>
  );
}
