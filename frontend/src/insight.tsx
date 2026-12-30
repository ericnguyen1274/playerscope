// Verified analytics, automatic report, comparison, review queue and settings.
import { useEffect, useState } from "react";
import { EventMap } from "./events";
import { api, Card, Loading, Toast, useData } from "./lib";
import { SPORT_KEYS, SPORTS, SportKey, useSport } from "./sport";

const nice = (key: string) => key.replace(/_/g, " ");

function Radar({ series }: { series: { name: string; scores: number[] }[]; }) {
  const n = series[0].scores.length;
  const at = (i: number, r: number) => [120 + 85 * r * Math.sin((2 * Math.PI * i) / n), 110 - 85 * r * Math.cos((2 * Math.PI * i) / n)];
  const shape = (values: number[]) => values.map((v, i) => at(i, v).join(",")).join(" ");
  return (
    <>{[0.25, 0.5, 0.75, 1].map((r) => <polygon key={r} className="ring-line" points={shape(Array(n).fill(r))} />)}
      {series.map((s, i) => <polygon key={s.name} className={`radar s${i}`} points={shape(s.scores)} />)}</>
  );
}

function RadarChart({ keys, series }: { keys: string[]; series: { name: string; scores: number[] }[] }) {
  if (keys.length < 3) return null;
  return (
    <svg className="chart" viewBox="-40 0 320 225" role="img" aria-label="Radar chart">
      <Radar series={series} />
      {keys.map((k, i) => {
        const x = 120 + 100 * Math.sin((2 * Math.PI * i) / keys.length), y = 112 - 100 * Math.cos((2 * Math.PI * i) / keys.length);
        return <text key={k} x={x} y={y} textAnchor={Math.abs(x - 120) < 8 ? "middle" : x > 120 ? "start" : "end"}>{nice(k)}</text>;
      })}
    </svg>
  );
}

function Trend({ matches, metric }: { matches: any[]; metric: string }) {
  const points = matches.filter((m) => m.values[metric] !== undefined);
  if (points.length < 2) return <p className="muted">A trend needs at least 2 verified matches with this figure.</p>;
  const values = points.map((m) => m.values[metric]);
  const low = Math.min(0, ...values), high = Math.max(1, ...values);
  const xy = values.map((v, i) => [30 + (i * 270) / (values.length - 1), 110 - ((v - low) / (high - low)) * 90]);
  return (
    <svg className="chart" viewBox="0 0 320 135" role="img" aria-label={`${nice(metric)} by match`}>
      <line className="ring-line" x1="30" y1="110" x2="300" y2="110" />
      <polyline className="trend" pathLength="1" points={xy.map((p) => p.join(",")).join(" ")} />
      {xy.map(([x, y], i) => <g key={i}><circle cx={x} cy={y} r="4"><title>{points[i].match} · {points[i].date}</title></circle>
        <text x={x} y={y - 8} textAnchor="middle">{values[i]}</text></g>)}
      <text x="30" y="128">{points[0].date}</text><text x="300" y="128" textAnchor="end">{points[points.length - 1].date}</text>
    </svg>
  );
}

export function Analytics({ id }: { id: string }) {
  const { data, error } = useData(`/players/${id}/analytics`);
  const [metric, setMetric] = useState("");
  if (!data) return <Loading error={error} />;
  const keys = Object.keys(data.summary.totals);
  const shown = keys.includes(metric) ? metric : keys.find((k) => k === "goals" || k === "points") ?? keys[0];
  return (
    <Card>
      <h2>Verified performance</h2>
      {data.matches.length === 0 ? <p className="muted">No verified statistics yet. Submit a report, then approve it in Scout Review.</p> : (<>
        <div className="counts" style={{ marginBottom: 14 }}>
          <span><b>{data.summary.matches}</b>Matches</span>
          {Object.entries<number>(data.summary.rates).slice(0, 6).map(([k, v]) => <span key={k}><b>{v}</b>{nice(k)} {data.sport === "football" ? "/90" : "/game"}</span>)}
          {Object.entries<number>(data.summary.percentages).map(([k, v]) => <span key={k}><b>{v}</b>{k}</span>)}
        </div>
        <div className="two">
          <div>
            <select aria-label="Trend metric" value={shown} onChange={(e) => setMetric(e.target.value)} style={{ maxWidth: 220 }}>
              {keys.map((k) => <option key={k} value={k}>{nice(k)}</option>)}
            </select>
            <Trend key={shown} matches={data.matches} metric={shown} />
          </div>
          <div>
            {data.radar.length >= 3 ? <RadarChart keys={data.radar.map((r: any) => r.key)} series={[{ name: data.name, scores: data.radar.map((r: any) => r.score) }]} />
              : <p className="muted">The radar chart needs at least 3 figures and another player with verified data.</p>}
          </div>
        </div>
      </>)}
      {data.events.length > 0 && <><h2 style={{ marginTop: 16 }}>Verified shot {data.sport === "football" ? "and passing map" : "chart"}</h2>
        <EventMap sport={data.sport} events={data.events} /></>}
    </Card>
  );
}

export function Report({ id }: { id: string }) {
  const { data, error, reload } = useData(`/players/${id}/report`);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  if (!data) return <Loading error={error} />;
  const list = (title: string, items: string[], empty: string) => (
    <div className="tag"><b>{title}</b>{items.length ? <ul>{items.map((t) => <li key={t}>{t}</li>)}</ul> : <span>{empty}</span>}</div>
  );
  return (
    <Card>
      <h2>AI playing-style analysis</h2>
      <p>{data.overview} <span className="badge">Automatic · rule-based</span></p>
      {data.roles.length > 0 && <div className="chips" style={{ marginBottom: 12 }}>{data.roles.map((r: any) => (
        <span key={r.role} className="chip big role">{r.role}<small>{r.evidence}</small></span>))}</div>}
      <div className="two">
        <div className="tags">
          {list("Movement", data.movement, "Not available")}
          {list("Strengths", data.strengths, "Not enough evidence")}
          {list("Areas to improve", data.improve, "Not enough evidence")}
        </div>
        <div className="tags">
          {list("Trend", data.trend, "Needs at least 4 verified matches")}
          {data.sport !== "basketball" && data.formations.length > 0 && list("Formations that use these roles", data.formations, "")}
          {list("Data limitations", data.limitations, "None noted")}
        </div>
      </div>
      {data.narrative && <div className="tag" style={{ marginTop: 12 }}><b>Written by {data.narrative.model}</b>
        <p style={{ whiteSpace: "pre-wrap" }}>{data.narrative.text}</p></div>}
      {data.llm_available && <button disabled={busy} style={{ marginTop: 12 }} onClick={async () => {
        setBusy(true); setMessage("");
        try { await api(`/players/${id}/report`, "POST"); reload(); } catch (e: any) { setMessage(e.message); }
        setBusy(false);
      }}>{busy ? "Writing…" : "Write AI narrative"}</button>}
      {message && <p className="err">{message}</p>}
    </Card>
  );
}

export function Compare() {
  const global = useSport();
  const sport: SportKey = global.sport || "football";
  const players = useData(`/players?sport=${sport}&sort=name&q=`);
  const [search, setSearch] = useState("");
  const found = useData(search ? `/players?sport=${sport}&q=${encodeURIComponent(search)}` : null);
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [names, setNames] = useState<Record<string, string>>({});
  const result = useData(a && b && a !== b ? `/compare?a=${a}&b=${b}` : null);
  const options = (search ? found.data : players.data)?.items ?? [];
  const pick = (label: string, value: string, set: (v: string) => void) => (
    <label>{label}<select aria-label={label} value={value} onChange={(e) => {
      set(e.target.value); setNames((n) => ({ ...n, [e.target.value]: e.target.selectedOptions[0].text }));
    }}>
      <option value="">Select…</option>
      {value && !options.some((p: any) => p.id === value) && <option value={value}>{names[value]}</option>}
      {options.map((p: any) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
    </select></label>
  );
  const [one, two] = result.data ?? [];
  const keys = one ? Object.keys(one.summary.rates).filter((k) => k in two.summary.rates) : [];
  const best = (k: string) => Math.max(one.summary.rates[k], two.summary.rates[k], 0.0001);
  return (
    <div className="stack" data-sport={sport}>
      <div className="head"><h1>{SPORTS[sport].label} comparison</h1>
        <div className="chips">{SPORT_KEYS.map((k) => <button key={k} type="button" className="chip" aria-pressed={k === sport}
          onClick={() => { global.setSport(k); setA(""); setB(""); }}>{SPORTS[k].label}</button>)}</div></div>
      <Card>
        <div className="fields">
          <label>Search<input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Player name" /></label>
          {pick("First player", a, setA)}{pick("Second player", b, setB)}
        </div>
      </Card>
      {result.error && <p className="err">{result.error}</p>}
      {one && (
        <Card>
          <h2><span style={{ color: "var(--green)" }}>{one.name}</span> vs <span style={{ color: "var(--cyan)" }}>{two.name}</span></h2>
          {keys.length === 0 ? <p className="muted">These players share no verified statistics yet ({one.summary.matches} and {two.summary.matches} matches).</p> : (<>
            <RadarChart keys={keys.slice(0, 8)} series={[one, two].map((p) => ({ name: p.name, scores: keys.slice(0, 8).map((k) => Math.max(0, p.summary.rates[k]) / best(k)) }))} />
            {keys.map((k) => (
              <div key={k} className="duel"><b>{one.summary.rates[k]}</b><i className="l"><u style={{ width: `${(one.summary.rates[k] / best(k)) * 100}%` }} /></i>
                <span>{nice(k)}</span><i><u style={{ width: `${(two.summary.rates[k] / best(k)) * 100}%` }} /></i><b>{two.summary.rates[k]}</b></div>
            ))}
          </>)}
        </Card>
      )}
    </div>
  );
}

function ReviewDetail({ id, onDone }: { id: string; onDone: (text: string) => void }) {
  const { data: s, error } = useData(`/scout/submissions/${id}`);
  const [values, setValues] = useState<Record<string, string>>({});
  const [comment, setComment] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (s) setValues(Object.fromEntries(Object.entries(s.statistics).map(([k, v]) => [k, String(v)]))); }, [s]);
  if (!s) return <Loading error={error} />;
  async function decide(action: "approve" | "reject") {
    setBusy(true); setMessage("");
    try {
      await api(`/scout/reviews/${id}/${action}`, "POST", action === "approve" ? { statistics: values, comment } : { comment });
      onDone(action === "approve" ? "Approved: statistics are now verified" : "Rejected");
    } catch (e: any) { setMessage(e.fields && Object.entries(e.fields).map(([k, v]) => `${nice(k)}: ${v}`).join(". ") || e.message); setBusy(false); }
  }
  return (
    <Card>
      <h2>{s.player}</h2>
      <p className="muted">{s.match} · {s.season} · by {s.scout} · <a href={`#/players/${s.player_id}`}>profile and video analysis</a></p>
      {s.notes && <p>{s.notes}</p>}
      {s.events.length > 0 && <EventMap sport={s.sport} events={s.events} />}
      <div className="fields">{Object.keys(values).map((k) => (
        <label key={k}>{nice(k)}<input aria-label={`Review ${nice(k)}`} type="number" step="any" value={values[k]} onChange={(e) => setValues({ ...values, [k]: e.target.value })} /></label>
      ))}</div>
      <label style={{ marginTop: 12 }}>Comment (required to reject)<textarea aria-label="Review comment" rows={2} value={comment} onChange={(e) => setComment(e.target.value)} /></label>
      {message && <p className="err" role="alert">{message}</p>}
      <div className="row" style={{ marginTop: 12 }}>
        <button disabled={busy} onClick={() => decide("approve")}>Approve</button>
        <button className="ghost" disabled={busy} onClick={() => decide("reject")}>Reject</button>
      </div>
    </Card>
  );
}

export function Review() {
  const me = useData("/auth/me");
  const all = useData("/scout/submissions");
  const { sport } = useSport();
  const [status, setStatus] = useState("submitted");
  const [open, setOpen] = useState("");
  const [toast, setToast] = useState("");
  const reviewer = ["admin", "reviewer"].includes(me.data?.role);
  const list = all.data?.filter((s: any) => s.status === status && (!sport || s.sport === sport));
  return (
    <div className="stack">
      <div className="head"><h1>Scout Review</h1>
        <div className="chips">{["submitted", "approved", "rejected"].map((s) => <button key={s} type="button" className="chip" aria-pressed={s === status}
          onClick={() => { setStatus(s); setOpen(""); }}>{s === "submitted" ? "Waiting" : s}</button>)}</div></div>
      {me.data && !reviewer ? <Card><p>Only reviewers and admins can approve. Ask an admin to change your role in Settings.</p></Card>
        : !list ? <Loading error={all.error} /> : (
          <div className="two">
            <div className="stack">
              {list.length === 0 && <Card><p className="muted">Nothing here.</p></Card>}
              {list.map((s: any) => (
                <button key={s.id} type="button" className="team" data-sport={s.sport} aria-pressed={s.id === open} onClick={() => setOpen(s.id)}>
                  <span><strong>{s.player}</strong><br /><span className="muted">{s.match} · {s.scout}</span></span>
                  <span className={`badge ${s.status}`}>{s.status}</span>
                </button>
              ))}
            </div>
            {open && (status === "submitted"
              ? <ReviewDetail key={open} id={open} onDone={(t) => { setOpen(""); setToast(t); setTimeout(() => setToast(""), 2500); all.reload(); }} />
              : <History key={open} id={open} />)}
          </div>
        )}
      {toast && <Toast text={toast} />}
    </div>
  );
}

function History({ id }: { id: string }) {
  const { data, error } = useData(`/scout/submissions/${id}/history`);
  if (!data) return <Loading error={error} />;
  return <Card><h2>History</h2>{data.map((h: any) => (
    <p key={h.created_at}><span className={`badge ${h.decision}`}>{h.decision}</span> {h.reviewer} · {h.created_at.slice(0, 10)}<br />{h.comment}</p>))}</Card>;
}

export function Settings() {
  const me = useData("/auth/me");
  const sources = useData("/data-sources");
  const users = useData(me.data?.role === "admin" ? "/users" : null);
  const [message, setMessage] = useState("");
  return (
    <div className="stack">
      <div className="head"><h1>Settings</h1></div>
      <Card><h2>Your account</h2><p>{me.data?.full_name} · {me.data?.email} · <span className="badge">{me.data?.role}</span></p></Card>
      <Card i={1}><h2>Data sources</h2><div className="list">{sources.data?.map((s: any) => <div key={s.name}><span>{s.name}</span><span className="muted">{s.status}</span></div>)}</div></Card>
      {users.data && <Card i={2}><h2>Users and roles</h2><div className="list">{users.data.map((u: any) => (
        <div key={u.id}><span>{u.full_name} <span className="muted">{u.email}</span></span>
          <select aria-label={`Role of ${u.email}`} style={{ width: "auto" }} value={u.role} disabled={u.id === me.data.id}
            onChange={async (e) => { try { await api(`/users/${u.id}/role`, "PUT", { role: e.target.value }); setMessage(""); users.reload(); } catch (x: any) { setMessage(x.message); } }}>
            {["admin", "reviewer", "scout", "analyst"].map((r) => <option key={r}>{r}</option>)}
          </select></div>
      ))}</div>{message && <p className="err">{message}</p>}</Card>}
    </div>
  );
}
