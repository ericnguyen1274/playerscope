import { History } from "./history";
import { useState } from "react";
import { api, Card, Field, initials, Loading, Toast, useData, useForm } from "./lib";
import { countriesFor, leaguesFor, Reference, seasonsFor, teamsFor } from "./picker";
import { Ball, SPORT_KEYS, SPORTS, SportKey, useSport } from "./sport";

function Quick({ label, path, body, onDone, placeholder }: any) {
  const form = useForm(async (values) => { await api(path, "POST", { ...body, ...values }); onDone(); });
  return (
    <form className="quick" onSubmit={form.onSubmit} aria-label={label}>
      <input name="name" aria-label={label} placeholder={placeholder} required />
      <button className="ghost" disabled={form.busy}>{label}</button>
      {(form.errors.name || form.message) && <span className="err">{form.errors.name || form.message}</span>}
    </form>
  );
}

export function Matches() {
  const { data, error, reload } = useData<Reference>("/reference");
  const global = useSport();
  const sport: SportKey = global.sport || "football";
  const [country, setCountry] = useState("");
  const [league, setLeague] = useState("");
  const [picked, setPicked] = useState("");
  const [home, setHome] = useState("");
  const [away, setAway] = useState("");
  const [saved, setSaved] = useState(false);

  const countries = countriesFor(data, sport);
  const inCountry = countries.includes(country) ? country : "";
  const leagues = leaguesFor(data, sport, inCountry);
  const competition = leagues.find((c) => c.id === league);
  const seasons = seasonsFor(data, competition?.calendar);
  const season = seasons.list.some((s) => s.id === picked) ? picked : seasons.current;
  const { teams, exact } = teamsFor(data, sport, inCountry, competition?.id ?? "", season);
  const name = (id: string) => teams.find((t) => t.id === id)?.name;
  const reset = () => { setHome(""); setAway(""); };
  const choose = (id: string) => {
    if (home === id) setHome("");
    else if (away === id) setAway("");
    else if (!home) setHome(id);
    else setAway(id);
  };

  const match = useForm(async (values) => {
    await api("/matches", "POST", { ...values, sport, competition_id: league, season_id: season, home_team_id: home, away_team_id: away });
    reset(); setSaved(true); setTimeout(() => setSaved(false), 2200); reload();
  });

  if (!data) return <Loading error={error} />;
  const matches = data.matches.filter((m) => m.sport === sport);
  return (
    <div className="stack" data-sport={sport}>
      <div className="head">
        <h1>{SPORTS[sport].label} teams &amp; matches</h1>
        {!global.sport && (
          <div className="chips">{SPORT_KEYS.map((k) => (
            <button key={k} type="button" className="chip" aria-pressed={k === sport} onClick={() => { global.setSport(k); }}>
              <Ball sport={k} size={16} />{SPORTS[k].label}</button>
          ))}</div>
        )}
      </div>

      <Card i={0}>
        <h2><span className="num">1</span>Country</h2>
        <div className="chips" role="group" aria-label="Country">
          {countries.map((c) => (
            <button key={c} type="button" className="chip" aria-pressed={c === inCountry}
              onClick={() => { setCountry(c); setLeague(""); reset(); }}>{c}</button>
          ))}
        </div>
      </Card>

      {inCountry && (
        <Card i={1} key={inCountry}>
          <h2><span className="num">2</span>League</h2>
          <div className="chips" role="group" aria-label="League">
            {leagues.map((c) => (
              <button key={c.id} type="button" className="chip big" aria-pressed={c.id === league}
                onClick={() => { setLeague(c.id); reset(); }}>
                {c.name}<small>{c.tier ? `Tier ${c.tier}` : "Added by you"}</small>
              </button>
            ))}
          </div>
          <details>
            <summary>League not listed?</summary>
            <Quick label="Add league" placeholder="League name" path="/competitions" onDone={reload}
              body={{ sport, country: inCountry }} />
          </details>
        </Card>
      )}

      {competition && (
        <Card i={2} key={competition.id}>
          <div className="head tight">
            <h2><span className="num">3</span>Teams and match</h2>
            <select aria-label="Season" value={season} onChange={(e) => { setPicked(e.target.value); reset(); }}>
              {seasons.list.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
            </select>
          </div>
          {!exact && <p className="muted">No squad list for this season, so all {inCountry} teams are shown.</p>}
          <p className="muted">Tap the home team, then the away team. {teams.length} teams.</p>
          <div className="teams" role="group" aria-label="Teams">
            {teams.map((t, i) => (
              <button key={t.id} type="button" className="team" style={{ "--i": Math.min(i, 24) } as any}
                aria-pressed={t.id === home || t.id === away} onClick={() => choose(t.id)}>
                <span className="avatar small">{initials(t.name)}</span><span>{t.name}</span>
                {t.id === home && <b>HOME</b>}{t.id === away && <b>AWAY</b>}
              </button>
            ))}
          </div>
          <details>
            <summary>Team not listed?</summary>
            <Quick label="Add team" placeholder="Team name" path="/teams" onDone={reload}
              body={{ sport, country: inCountry, competition_id: competition.id, season_id: season }} />
          </details>
          <form className="versus" onSubmit={match.onSubmit} aria-label="Match">
            <div className="sides">
              <span>{name(home) ?? "Home team"}</span><em>vs</em><span>{name(away) ?? "Away team"}</span>
            </div>
            <Field label="Kick-off" name="kickoff_at" type="datetime-local" required error={match.errors.kickoff_at} />
            <button disabled={match.busy || !home || !away}>Add match</button>
            {match.message && <span className="err">{match.message}</span>}
          </form>
        </Card>
      )}

      <Card i={3}>
        <h2>Matches</h2>
        {matches.length === 0 && <p className="muted">No matches yet.</p>}
        <div className="list">{matches.map((m) => (
          <div key={m.id}><span>{m.name}</span><span className="muted">{m.competition} · {m.kickoff_at.slice(0, 10)}</span></div>
        ))}</div>
      </Card>
      {sport === "football" && <History />}
      {saved && <Toast text="Match added" />}
    </div>
  );
}
