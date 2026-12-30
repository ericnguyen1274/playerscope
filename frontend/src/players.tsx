import { ProviderData } from "./provider";
import { useEffect, useState } from "react";
import { Ball, Hero, SPORT_KEYS, SPORTS, useSport } from "./sport";
import { PlayerVideos } from "./analysis";
import { Analytics, Report } from "./insight";
import { Movement } from "./movement";
import { OnlineResults } from "./online";
import { TeamPicker } from "./picker";
import { api, Card, Field, go, Avatar, token, Loading, useData, useForm } from "./lib";


function PlayerForm({ player, onDone }: { player?: any; onDone: (id: string) => void }) {
  const [sport, setSport] = useState(player?.sport ?? (useSport().sport || "football"));
  const form = useForm(async (values) => {
    const saved = await api(player ? `/players/${player.id}` : "/players", player ? "PUT" : "POST", { ...values, sport });
    onDone(saved.id);
  });
  const e = form.errors;
  return (
    <Card>
      <h2>{player ? "Edit player" : "New player"}</h2>
      <form onSubmit={form.onSubmit}>
        <div className="fields">
          {!player && <label>Sport<select value={sport} onChange={(ev) => setSport(ev.target.value)}>
            {SPORT_KEYS.map((k) => <option key={k} value={k}>{SPORTS[k].label}</option>)}</select></label>}
          <Field label="Full name *" name="full_name" required defaultValue={player?.full_name} error={e.full_name} />
          <Field label="Date of birth" name="date_of_birth" type="date" defaultValue={player?.date_of_birth ?? ""} error={e.date_of_birth} />
          <Field label="Nationality" name="nationality" defaultValue={player?.nationality ?? ""} error={e.nationality} />
          <Field label="Height (cm)" name="height_cm" type="number" step="0.1" defaultValue={player?.height_cm ?? ""} error={e.height_cm} />
          <Field label="Weight (kg)" name="weight_kg" type="number" step="0.1" defaultValue={player?.weight_kg ?? ""} error={e.weight_kg} />
          <Field label="Position" name="position" defaultValue={player?.position ?? ""} error={e.position} />
          {sport === "football" && <Field label="Preferred foot" name="preferred_foot" defaultValue={player?.preferred_foot ?? ""}
            options={[["left", "Left"], ["right", "Right"], ["both", "Both"]]} error={e.preferred_foot} />}
        </div>
        {form.message && <span className="err">{form.message}</span>}
        <div className="row"><button disabled={form.busy}>Save player</button></div>
      </form>
    </Card>
  );
}

export function Players({ section }: { section?: "football" | "basketball" }) {
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const global = useSport();
  const sport = section ?? global.sport;
  const [sort, setSort] = useState("name");
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  useEffect(() => { const t = setTimeout(() => { setSearch(q); setPage(1); }, 600); return () => clearTimeout(t); }, [q]);
  const { data, error } = useData(`/players?q=${encodeURIComponent(search)}&sport=${sport}&sort=${sort}&page=${page}`);
  return (
    <div data-sport={sport || undefined}>
      {section && <Hero sport={section}><h2>{SPORTS[section].label}</h2><p>Open a player to upload video and get their playing-style analysis.</p></Hero>}
      <div className="head" style={{ marginTop: section ? 16 : 0 }}><h1>{section ? `${SPORTS[section].label} players` : "Player Explorer"}</h1><button onClick={() => setAdding(!adding)}>{adding ? "Close" : "+ New player"}</button></div>
      <div className="stack">
        {adding && <PlayerForm onDone={(id) => go(`/players/${id}`)} />}
        <div className="row">
          <input aria-label="Search players" placeholder="Search a player name, e.g. Messi" value={q} onChange={(e) => setQ(e.target.value)} />
          <select aria-label="Sort" value={sort} onChange={(e) => { setSort(e.target.value); setPage(1); }}>
            <option value="name">Name A to Z</option><option value="newest">Newest first</option><option value="height">Tallest first</option>
          </select>
        </div>
        {!data ? <Loading error={error} /> : data.items.length === 0 ? <Card><p className="muted">{search ? "Not in your database yet." : "Your database is empty."} Type at least 3 letters to search online, or use “New player”.</p></Card> : (
          <>
            <div className="fm-grid">
              {data.items.map((p: any, i: number) => (
                <a key={p.id} className="fm" data-sport={p.sport} style={{ "--i": i } as any} href={`#/players/${p.id}`}>
                  <span className="fm-top"><em>{p.position || "Player"}</em><Ball sport={p.sport} size={18} /></span>
                  <Avatar player={p} className="fm-photo" />
                  <strong>{p.full_name}</strong>
                  <small>{[p.team, p.nationality, p.height_cm && `${p.height_cm} cm`].filter(Boolean).join(" · ") || "No details yet"}</small>
                </a>
              ))}
            </div>
            <div className="row">
              <button className="ghost" disabled={data.page <= 1} onClick={() => setPage(data.page - 1)}>Previous</button>
              <span className="muted">Page {data.page} of {data.pages} · {data.total} players</span>
              <button className="ghost" disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)}>Next</button>
            </div>
          </>
        )}
        {(sport ? [sport] : ["football", "basketball"] as const).map((s: any) => <OnlineResults key={s} sport={s} query={search} />)}
      </div>
    </div>
  );
}

export function PlayerDetail({ id }: { id: string }) {
  const { data: p, error, reload } = useData(`/players/${id}`);
  const reference = useData("/reference");
  const movement = useData(`/players/${id}/movement`);
  const [editing, setEditing] = useState(false);
  const roster = useForm(async (values) => { await api(`/players/${id}/roster`, "POST", values); reload(); });
  if (!p) return <Loading error={error} />;
  const facts: [string, any][] = [["Team", p.team], ["Shirt number", p.shirt_number], ["Position", p.position],
    ["Nationality", p.nationality], ["Born", p.date_of_birth], ["Height", p.height_cm && `${p.height_cm} cm`],
    ["Weight", p.weight_kg && `${p.weight_kg} kg`], ...(p.sport === "football" ? [["Preferred foot", p.preferred_foot] as [string, any]] : [])];
  return (
    <div className="stack" data-sport={p.sport}>
      <Hero sport={p.sport}>
        <div className="row">
          <Avatar player={p} className="big" />
          <div>
            <h1>{p.full_name}</h1>
            <p>{[p.position, p.team, p.shirt_number != null && `#${p.shirt_number}`].filter(Boolean).join(" · ") || SPORTS[p.sport as "football"].label}</p>
          </div>
        </div>
      </Hero>
      <div className="head">
        <span className="badge accent">{p.sport}</span>
        <div className="row">
          <label className="filebtn">{p.photo_media_id ? "Change photo" : "Add photo"}
            <input type="file" accept="image/jpeg,image/png,image/webp" aria-label="Player photo" onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              const r = await fetch(`/api/v1/players/${id}/photo`, { method: "POST", headers: { Authorization: `Bearer ${token.get()}` }, body: file }).catch(() => null);
              if (r?.ok) reload(); else alert((await r?.json().catch(() => null))?.error ?? "Upload failed");
            }} /></label>
          <button className="ghost" onClick={() => setEditing(!editing)}>{editing ? "Close" : "Edit"}</button>
          <a className="button" href={`#/scout/new/${p.id}`}>Scout this player</a>
        </div>
      </div>
      {editing && <PlayerForm player={p} onDone={() => { setEditing(false); reload(); }} />}
      <div className="grid">
        {facts.map(([label, value], i) => (
          <Card key={label} i={i} className="stat"><span>{label}</span><h2>{value ?? "Not available"}</h2></Card>
        ))}
      </div>
      <ProviderData player={p} onChange={reload} />
      <Report id={p.id} />
      <Analytics id={p.id} />
      <PlayerVideos playerId={p.id} sport={p.sport} />
      {movement.data?.length > 0 ? movement.data.map((m: any) => (
        <Movement key={m.job_id} sport={p.sport} data={m} title={`Playing style · ${m.video}`} />
      )) : (
        <Card><h2>Playing style</h2><p className="muted">No video analysis yet. Upload a video above, then tap this player in it.</p></Card>
      )}
      <Card i={4}>
        <h2>Season history</h2>
        <div className="list">{p.history.map((h: any) => (
          <div key={h.season + h.team}><span>{h.season} · {h.team}</span><span>{h.shirt_number != null ? `#${h.shirt_number}` : ""}</span></div>
        ))}</div>
        <form onSubmit={roster.onSubmit} style={{ marginTop: 12 }}>
          <div className="fields">
            <TeamPicker reference={reference.data} sport={p.sport} error={roster.errors.team_id} />
            <Field label="Shirt number" name="shirt_number" type="number" min="0" max="99" error={roster.errors.shirt_number} />
          </div>
          {roster.message && <span className="err">{roster.message}</span>}
          <div className="row"><button disabled={roster.busy}>Add to squad</button><a href="#/matches">Missing a team or season?</a></div>
        </form>
      </Card>
    </div>
  );
}
