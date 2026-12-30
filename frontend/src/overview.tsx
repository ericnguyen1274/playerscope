import { useState } from "react";
import { Card, CountUp, Avatar, Loading, useData } from "./lib";
import { Ball, Hero, SPORT_KEYS, SPORTS, SportKey, useSport } from "./sport";

function HeroCounts({ sport, season }: { sport: SportKey; season: string }) {
  const { data } = useData(`/dashboard?sport=${sport}&season=${season}`);
  return (
    <div className="counts">
      {[["players", "Players"], ["teams", "Teams"], ["matches", "Matches"]].map(([key, label]) => (
        <span key={key}><b>{data ? <CountUp value={data.counts[key]} /> : "·"}</b>{label}</span>
      ))}
    </div>
  );
}

function Newest({ sport }: { sport: SportKey }) {
  const { data } = useData(`/players?sport=${sport}&sort=newest`);
  return (
    <Card i={6}>
      <h2>Newest {SPORTS[sport].label.toLowerCase()} players</h2>
      {data?.items.length === 0 && <p className="muted">None yet. <a href="#/players">Add a player</a>.</p>}
      <div className="list">
        {data?.items.slice(0, 5).map((p: any) => (
          <a key={p.id} href={`#/players/${p.id}`}>
            <span className="row"><Avatar player={p} className="small" />{p.full_name}</span>
            <span className="muted">{p.position}</span>
          </a>
        ))}
      </div>
    </Card>
  );
}

export function Overview() {
  const { sport, setSport } = useSport();
  const [season, setSeason] = useState("");
  const reference = useData("/reference");
  const { data, error } = useData(`/dashboard?sport=${sport}&season=${season}`);
  const tiles: [string, string][] = [["submissions", "Scout submissions"], ["pending", "Waiting for review"]];
  return (
    <>
      <div className="head">
        <h1>{sport ? `${SPORTS[sport].label} hub` : "Overview"}</h1>
        <select aria-label="Season" value={season} onChange={(e) => setSeason(e.target.value)}>
          <option value="">All seasons</option>
          {reference.data?.seasons.map((s: any) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </select>
      </div>
      <div className="stack">
        <div className="two">
          {(sport ? [sport] : SPORT_KEYS).map((key) => (
            <Hero key={key} sport={key} onClick={sport ? undefined : () => setSport(key)}>
              <h2>{SPORTS[key].label}</h2>
              <p>{SPORTS[key].tagline}</p>
              <HeroCounts sport={key} season={season} />
            </Hero>
          ))}
        </div>
        {!data ? <Loading error={error} /> : (<>
          <div className="grid">
            {tiles.map(([key, label], i) => (
              <Card key={key} i={i} className="stat hover"><b><CountUp value={data.counts[key]} /></b><span>{label}</span></Card>
            ))}
          </div>
          <div className="two">
            <Card i={5}>
              <h2>Recent submissions</h2>
              {data.recent.length === 0 && <p className="muted">Nothing yet. <a href="#/scout/new">Create a submission</a>.</p>}
              <div className="list">
                {data.recent.map((r: any) => (
                  <a key={r.id} href={`#/scout/${r.id}`} data-sport={r.sport}>
                    <span className="row"><span className="accent"><Ball sport={r.sport} /></span>{r.player}</span>
                    <span className={`badge ${r.status}`}>{r.status}</span>
                  </a>
                ))}
              </div>
            </Card>
            {sport && <Newest sport={sport} />}
          </div>
        </>)}
      </div>
    </>
  );
}
