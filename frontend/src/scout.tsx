import { ChangeEvent, useEffect, useState } from "react";
import { EventMap } from "./events";
import { readXlsx } from "./xlsx";
import { Ball, SPORT_KEYS, SPORTS, useSport } from "./sport";
import { api, Card, Field, go, Loading, Toast, useData } from "./lib";

// Every metric key from the server appears in exactly one group.
const GROUPS: Record<string, [string, string[]][]> = {
  football: [
    ["Playing time", ["minutes"]],
    ["Attack", ["goals", "assists", "xg", "xa", "shots", "shots_on_target", "dribbles_completed"]],
    ["Passing", ["key_passes", "total_passes", "pass_accuracy"]],
    ["Defence", ["tackles", "interceptions", "clearances", "duels_won"]],
    ["Discipline", ["fouls", "yellow_cards", "red_cards"]],
    ["Physical", ["distance_km", "sprint_distance_m", "top_speed_kmh"]],
  ],
  basketball: [
    ["Playing time and impact", ["minutes", "plus_minus"]],
    ["Scoring", ["points"]],
    ["Shooting", ["fg_made", "fg_attempted", "three_made", "three_attempted", "ft_made", "ft_attempted"]],
    ["Rebounding", ["rebounds", "offensive_rebounds", "defensive_rebounds"]],
    ["Playmaking and defence", ["assists", "turnovers", "steals", "blocks"]],
  ],
};

export function Submissions() {
  const { data: all, error } = useData("/scout/submissions");
  const { sport } = useSport();
  const data = all?.filter((s: any) => !sport || s.sport === sport);
  return (
    <>
      <div className="head"><h1>Scout Submission</h1><a className="button" href="#/scout/new">+ New submission</a></div>
      {!data ? <Loading error={error} /> : data.length === 0 ? <Card><p className="muted">No submissions yet.</p></Card> : (
        <div className="grid">
          {data.map((s: any, i: number) => (
            <a key={s.id} className="card player" data-sport={s.sport} style={{ "--i": i } as any} href={`#/scout/${s.id}`}>
              <span className="row"><span className="accent"><Ball sport={s.sport} /></span><span className={`badge ${s.status}`}>{s.status}</span></span>
              <h2 style={{ margin: "8px 0 4px" }}>{s.player}</h2>
              <div>{s.match}</div>
              <div className="muted">{s.season} · by {s.scout}</div>
            </a>
          ))}
        </div>
      )}
    </>
  );
}

export function SubmissionForm({ id, preset }: { id: string; preset?: string }) {
  const isNew = id === "new";
  const metrics = useData("/metrics");
  const reference = useData("/reference");
  const me = useData("/auth/me");
  const existing = useData(isNew ? null : `/scout/submissions/${id}`);
  const global = useSport();
  const [sport, setSport] = useState<"football" | "basketball">(global.sport || "football");
  const [playerId, setPlayerId] = useState("");
  const [matchId, setMatchId] = useState("");
  const [q, setQ] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState("");
  const [origin, setOrigin] = useState("manual");
  const [events, setEvents] = useState<any[]>([]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const players = useData(isNew ? `/players?sport=${sport}&q=${encodeURIComponent(q)}` : null);
  const s = existing.data;
  const chosen = useData(isNew && preset ? `/players/${preset}` : null);

  useEffect(() => {
    const p = chosen.data;
    if (p) { setSport(p.sport); setQ(p.full_name); setPlayerId(p.id); }
  }, [chosen.data]);

  useEffect(() => {
    if (!s) return;
    setSport(s.sport); setNotes(s.notes ?? ""); setOrigin(s.origin); setEvents(s.events);
    setValues(Object.fromEntries(Object.entries(s.statistics).map(([k, v]) => [k, String(v)])));
  }, [s]);

  if (!metrics.data || (!isNew && !s)) return <Loading error={existing.error ?? metrics.error} />;
  const list = metrics.data[sport];
  const editable = isNew || (s.user_id === me.data?.id && ["draft", "submitted"].includes(s.status));

  async function importCsv(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    let rows: string[][];
    try {
      rows = /\.xlsx$/i.test(file.name) ? await readXlsx(file)
        : (await file.text()).replace(/^\uFEFF/, "").trim().split(/\r?\n/).map((r) => r.split(",").map((c) => c.trim()));
    } catch (e: any) { setMessage(e.message); return; }
    if (rows.length !== 2) { setMessage("The file needs one header row and one row of values"); return; }
    const known = new Set(list.map((m: any) => m.key));
    const unknown = rows[0].filter((k) => !known.has(k));
    if (unknown.length) { setMessage(`Unknown columns: ${unknown.join(", ")}`); return; }
    setValues(Object.fromEntries(rows[0].map((k, i) => [k, rows[1][i] ?? ""])));
    setOrigin("file_import"); setMessage("");
  }

  async function save(submit: boolean) {
    setErrors({}); setMessage(""); setDone("");
    if (submit && !Object.values(values).some((v) => v !== "")) { setMessage("Add at least one statistic before submitting"); return; }
    setBusy(true);
    const body = { player_id: playerId, match_id: matchId, statistics: values, notes, origin, events };
    try {
      const saved = await api(isNew ? "/scout/submissions" : `/scout/submissions/${id}`, isNew ? "POST" : "PUT", body);
      if (submit) {
        try { await api(`/scout/submissions/${saved.id}/submit`, "POST"); }
        catch (e) { if (isNew) go(`/scout/${saved.id}`); throw e; }
      }
      setDone(submit ? "Submitted for review" : "Saved");
      if (isNew) go(`/scout/${saved.id}`); else existing.reload();
    } catch (e: any) { setErrors(e.fields ?? {}); setMessage(e.message); }
    finally { setBusy(false); }
  }

  return (
    <div className="stack" data-sport={sport}>
      <div className="head">
        <h1>{isNew ? "New submission" : s.player}</h1>
        {!isNew && <span className={`badge ${s.status}`}>{s.status}</span>}
      </div>
      <Card>
        <h2>1. Player and match</h2>
        {isNew ? (
          <>
          <div className="picker" role="group" aria-label="Submission sport">
            {SPORT_KEYS.map((k) => (
              <button key={k} type="button" data-sport={k} aria-pressed={sport === k}
                onClick={() => { if (k !== sport) { setSport(k); setPlayerId(""); setMatchId(""); setQ(""); setValues({}); setErrors({}); setMessage(""); setEvents([]); } }}>
                <Ball sport={k} size={30} />{SPORTS[k].label}
              </button>
            ))}
          </div>
          <div className="fields">
            <label>Find player<input value={q} onChange={(e) => { setQ(e.target.value); setPlayerId(""); }} placeholder="Type a name" /></label>
            <Field label="Player" value={playerId} error={errors.player_id} onChange={(e: any) => setPlayerId(e.target.value)}
              options={players.data?.items.map((p: any) => [p.id, p.full_name]) ?? []} />
            <Field label="Match" value={matchId} error={errors.match_id} onChange={(e: any) => setMatchId(e.target.value)}
              options={reference.data?.matches.filter((m: any) => m.sport === sport).map((m: any) => [m.id, `${m.name} (${m.kickoff_at.slice(0, 10)})`]) ?? []} />
          </div>
          </>
        ) : <p>{s.match} · {s.season} · by {s.scout}</p>}
        {isNew && <p className="muted">Not listed? <a href="#/players">Add a player</a> or <a href="#/matches">add a match</a>.</p>}
      </Card>
      <Card i={1}>
        <h2>2. Match statistics</h2>
        <p className="muted">Leave a field empty if the figure is not available. Manual entries are not treated as verified.</p>
        {editable && <label>Import from CSV or Excel (header = {list[0].key},{list[1].key},…)<input type="file" accept=".csv,.xlsx,text/csv" onChange={importCsv} /></label>}
        <div key={sport} className="groups">
          {GROUPS[sport].map(([title, keys], g) => (
            <fieldset key={title} style={{ "--i": g } as any}>
              <legend>{title}</legend>
              <div className="fields">
                {keys.map((key) => {
                  const m = list.find((x: any) => x.key === key);
                  return <Field key={key} label={m.label} type="number" step={m.integer ? 1 : "any"} inputMode={m.min < 0 ? "text" : "decimal"}
                    disabled={!editable} value={values[key] ?? ""} error={errors[key]}
                    onChange={(e: any) => { setValues({ ...values, [key]: e.target.value }); setOrigin("manual"); }} />;
                })}
              </div>
            </fieldset>
          ))}
        </div>
        {s && Object.keys(s.derived).length > 0 && (
          <div className="grid" style={{ marginTop: 14 }}>
            {Object.entries(s.derived).map(([k, v]) => <div key={k} className="stat card"><b>{String(v)}</b><span>{k} (calculated)</span></div>)}
          </div>
        )}
      </Card>
      <Card i={2}>
        <h2>3. {sport === "football" ? "Shot and passing map" : "Shot chart"}</h2>
        <EventMap key={sport} sport={sport} events={events} onChange={editable ? setEvents : undefined} />
      </Card>
      <Card i={3}>
        <h2>4. Scouting notes</h2>
        <textarea aria-label="Scouting notes" rows={4} maxLength={4000} disabled={!editable} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Card>
      {message && <p className="err" role="alert">{message}</p>}
      {editable && (
        <div className="row">
          {(isNew || s.status === "draft") ? (<>
            <button className="ghost" disabled={busy} onClick={() => save(false)}>Save draft</button>
            <button disabled={busy} onClick={() => save(true)}>Submit for review</button>
          </>) : <button disabled={busy} onClick={() => save(false)}>Save changes</button>}
        </div>
      )}
      {done && <Toast text={done} />}
    </div>
  );
}
