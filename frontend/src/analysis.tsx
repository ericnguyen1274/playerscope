import { useEffect, useRef, useState } from "react";
import { api, Card, go, Loading, Toast, token, useData } from "./lib";
import { Movement } from "./movement";
import { Ball, SPORT_KEYS, SPORTS, SportKey, useSport } from "./sport";

const REFERENCES: Record<string, [string, string][]> = {
  football: [["full", "Whole pitch"], ["left_box", "Left penalty area"], ["right_box", "Right penalty area"]],
  basketball: [["full", "Whole court"], ["left_key", "Left key (paint)"], ["right_key", "Right key (paint)"]],
};
const CORNERS = ["top-left", "top-right", "bottom-right", "bottom-left"];

function upload(file: File, sport: string, playerId: string | undefined, onProgress: (p: number) => void): Promise<any> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest(); // fetch cannot report upload progress
    request.open("POST", `/api/v1/analysis/videos?sport=${sport}&name=${encodeURIComponent(file.name)}${playerId ? `&player_id=${playerId}` : ""}`);
    request.setRequestHeader("Authorization", `Bearer ${token.get()}`);
    request.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((100 * e.loaded) / e.total));
    request.onload = () => {
      let body: any = {};
      try { body = JSON.parse(request.responseText); } catch { /* not JSON */ }
      request.status === 201 ? resolve(body) : reject(new Error(body.error ?? `Upload failed (${request.status})`));
    };
    request.onerror = () => reject(new Error("Upload failed. Check the connection and file size."));
    request.send(file);
  });
}

function usePolling(active: boolean, reload: () => void) {
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(reload, 3000);
    return () => clearInterval(timer);
  }, [active, reload]);
}

const busy = (status?: string) => status === "queued" || status === "processing";

function Uploader({ sport, playerId }: { sport: SportKey; playerId?: string }) {
  const [progress, setProgress] = useState<number | null>(null);
  const [message, setMessage] = useState("");

  async function choose(file?: File) {
    if (!file) return;
    setMessage(""); setProgress(0);
    try { const job = await upload(file, sport, playerId, setProgress); go(`/video/${job.id}`); }
    catch (e: any) { setMessage(e.message); setProgress(null); }
  }

  return (<>
      <Card>
        {playerId && <h2>Upload a video of this player</h2>}
        <label className="drop" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (progress === null) choose(e.dataTransfer.files[0]); }}>
          <Ball sport={sport} size={40} />
          <b>Choose or drop a {SPORTS[sport].label.toLowerCase()} video</b>
          <span>MP4 (H.264) or WebM, up to 500 MB and 15 minutes. Best results: a fixed, high camera that does not pan or zoom.</span>
          <input type="file" accept="video/*" disabled={progress !== null} onChange={(e) => choose(e.target.files?.[0])} />
        </label>
        {progress !== null && <div className="bar"><span>Uploading</span><i><u style={{ width: `${progress}%` }} /></i><b>{progress}%</b></div>}
        {message && <p className="err" role="alert">{message}</p>}
      </Card>
  </>);
}

/** Upload box and video list, placed on a player's own page. */
export function PlayerVideos({ playerId, sport }: { playerId: string; sport: SportKey }) {
  const { data, reload } = useData(`/analysis/jobs?player=${playerId}`);
  usePolling(!!data?.some((j: any) => busy(j.status)), reload);
  return (<>
    <Uploader sport={sport} playerId={playerId} />
    {data?.length > 0 && <Card><h2>Their videos</h2><div className="list">{data.map((j: any) => (
      <a key={j.id} href={`#/video/${j.id}`}><span style={{ overflowWrap: "anywhere" }}>{j.original_name}</span>
        <span className={`badge ${j.status}`}>{j.status === "processing" ? `${j.parameters.progress ?? 0}%` : j.status}</span></a>
    ))}</div></Card>}
  </>);
}

export function Videos() {
  const global = useSport();
  const sport: SportKey = global.sport || "football";
  const { data, error, reload } = useData("/analysis/jobs");
  usePolling(!!data?.some((j: any) => busy(j.status)), reload);
  const list = data?.filter((j: any) => !global.sport || j.parameters.sport === global.sport);
  return (
    <div className="stack" data-sport={sport}>
      <div className="head">
        <h1>Video Analysis</h1>
        <div className="chips" role="group" aria-label="Video sport">{SPORT_KEYS.map((k) => (
          <button key={k} type="button" className="chip" aria-pressed={k === sport} onClick={() => global.setSport(k)}>
            <Ball sport={k} size={16} />{SPORTS[k].label}</button>
        ))}</div>
      </div>
      <Uploader sport={sport} />
      {!list ? <Loading error={error} /> : (
        <div className="grid">{list.map((j: any, i: number) => (
          <a key={j.id} className="card player" data-sport={j.parameters.sport} style={{ "--i": i } as any} href={`#/video/${j.id}`}>
            <span className="row"><span className="accent"><Ball sport={j.parameters.sport} /></span><span className={`badge ${j.status}`}>{j.status}</span></span>
            <h3 style={{ marginTop: 8, overflowWrap: "anywhere" }}>{j.original_name}</h3>
            <div className="muted">{j.created_at.slice(0, 10)}</div>
          </a>
        ))}</div>
      )}
    </div>
  );
}

export function VideoDetail({ id }: { id: string }) {
  const { data: job, error, reload } = useData(`/analysis/jobs/${id}`);
  const sport: SportKey = job?.parameters.sport ?? "football";
  const players = useData(job ? `/players?sport=${sport}&sort=name&q=` : null);
  const [search, setSearch] = useState("");
  const found = useData(job && search ? `/players?sport=${sport}&q=${encodeURIComponent(search)}` : null);
  const [src, setSrc] = useState("");
  const [time, setTime] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);
  const [points, setPoints] = useState<number[][] | null>(null);
  const [reference, setReference] = useState("full");
  const [direction, setDirection] = useState("right");
  const [player, setPlayer] = useState("");
  const [result, setResult] = useState<any>(null);
  const [version, setVersion] = useState(0);
  const [message, setMessage] = useState("");
  const [saved, setSaved] = useState("");
  const video = useRef<HTMLVideoElement>(null);
  usePolling(busy(job?.status), reload);

  // The video needs the sign-in header, so it is fetched and played from memory.
  useEffect(() => {
    let url = "", live = true;
    fetch(`/api/v1/analysis/jobs/${id}/video`, { headers: { Authorization: `Bearer ${token.get()}` } })
      .then((r) => (r.ok ? r.blob() : Promise.reject()))
      .then((blob) => { if (live) { url = URL.createObjectURL(blob); setSrc(url); } })
      .catch(() => live && setMessage("The video file could not be loaded"));
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [id]);

  useEffect(() => {
    let frame = 0;
    const tick = () => { if (video.current) setTime(video.current.currentTime); frame = requestAnimationFrame(tick); };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, []);

  useEffect(() => {
    const c = job?.parameters.calibration;
    if (c) { setReference(c.reference); setDirection(c.direction); }
  }, [job?.parameters.calibration]);

  const mapped: [string, string][] = [...new Map<string, string>((job?.tracks ?? []).filter((t: any) => t.player_id).map((t: any) => [t.player_id, t.player])).entries()];
  const active = mapped.some(([p]) => p === player) ? player : mapped[0]?.[0] ?? "";
  useEffect(() => {
    if (!active) { setResult(null); return; }
    let live = true;
    api(`/analysis/jobs/${id}/players/${active}`).then((r) => live && setResult(r), (e) => live && setMessage(e.message));
    return () => { live = false; };
  }, [id, active, version]);

  if (!job) return <Loading error={error} />;

  async function run(action: () => Promise<unknown>, done: string) {
    setMessage("");
    try { await action(); setSaved(done); setTimeout(() => setSaved(""), 2000); setVersion((v) => v + 1); reload(); }
    catch (e: any) { setMessage(e.message); }
  }
  const assign = (track: number, playerId: string) =>
    run(() => api(`/analysis/jobs/${id}/tracks/${track}/player`, "PUT", { player_id: playerId }), "Track updated");

  const boxes = job.tracks.flatMap((t: any) => {
    const p = t.trajectory.find((s: number[]) => Math.abs(s[0] - time) <= 0.12);
    return p ? [{ ...t, x: p[1] - p[3] / 2, y: p[2] - p[4], w: p[3], h: p[4] }] : [];
  });
  const options = (search ? found.data : players.data)?.items ?? [];
  const calibration = job.parameters.calibration;
  if (job.target && !options.some((p: any) => p.id === job.target.id)) options.unshift({ id: job.target.id, full_name: job.target.name });

  return (
    <div className="stack" data-sport={sport}>
      <div className="head">
        <div><h1 style={{ overflowWrap: "anywhere" }}>{job.original_name}</h1><span className={`badge ${job.status}`}>{job.status}</span></div>
        <div className="row">
          <a href="#/video">All videos</a>
          <button className="ghost" onClick={async () => { if (confirm("Delete this video and its analysis?")) { try { await api(`/analysis/jobs/${id}`, "DELETE"); go("/video"); } catch (e: any) { setMessage(e.message); } } }}>Delete</button>
        </div>
      </div>
      {busy(job.status) && (
        <Card>
          <div className="bar"><span>{job.status === "queued" ? "Waiting for the AI worker" : "YOLO is tracking players"}</span>
            <i><u style={{ width: `${job.parameters.progress ?? 3}%` }} /></i><b>{job.parameters.progress ?? 0}%</b></div>
          {job.status === "queued" && <p className="muted">If this stays here, the “ai” service is not running.</p>}
        </Card>
      )}
      {job.status === "failed" && <Card><p className="err">{job.error}</p><button onClick={() => run(() => api(`/analysis/jobs/${id}/retry`, "POST"), "Queued again")}>Try again</button></Card>}
      {message && <p className="err" role="alert">{message}</p>}
      {job.target && job.status === "completed" && (
        <p className="tag"><b>Tap {job.target.name} in the video</b><span>Play, pause, then click the box around the player. YOLO cannot know names, so this one tap tells it who to measure. <a href={`#/players/${job.target.id}`}>Back to profile</a></span></p>
      )}

      <Card>
        <div className="stage">
          {src && <video ref={video} src={src} controls muted playsInline />}
          <svg viewBox="0 0 1 1" preserveAspectRatio="none" className={points ? "picking" : ""} style={{ pointerEvents: points ? "auto" : "none" }}
            aria-label="Tracked players" onClick={(e) => {
              if (!points || points.length >= 4) return;
              const r = e.currentTarget.getBoundingClientRect();
              setPoints([...points, [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]]);
            }}>
            {!points && boxes.map((b: any) => (
              <rect key={b.track_id} x={b.x} y={b.y} width={b.w} height={b.h} vectorEffect="non-scaling-stroke"
                className={`box ${b.player_id ? "known" : ""} ${b.track_id === selected ? "picked" : ""}`}
                onClick={() => { setSelected(b.track_id); if (job.target) assign(b.track_id, job.target.id); }}><title>{b.player ?? `Track ${b.track_id}`}</title></rect>
            ))}
            {points && points.length > 1 && <polygon className="area" points={points.map((p) => p.join(",")).join(" ")} vectorEffect="non-scaling-stroke" />}
          </svg>
          {!points && boxes.map((b: any) => (
            <span key={b.track_id} className="label" style={{ left: `${b.x * 100}%`, top: `${b.y * 100}%` }}>{b.player ?? b.track_id}</span>
          ))}
          {points?.map((p, i) => <span key={i} className="dot-mark" style={{ left: `${p[0] * 100}%`, top: `${p[1] * 100}%` }}>{i + 1}</span>)}
        </div>
      </Card>

      {job.status === "completed" && (<>
        <Card i={1}>
          <h2><span className="num">1</span>Who is who?</h2>
          <p className="muted">YOLO numbers each person it follows, but cannot know their name. Play the video, find your player's number and assign it. One player can have several numbers.</p>
          {job.tracks.length === 0 ? <p>No people were tracked in this video.</p> : (<>
            <input aria-label="Search players" placeholder="Search a player by name" value={search} onChange={(e) => setSearch(e.target.value)} style={{ maxWidth: 320 }} />
            <div className="tracks">{job.tracks.map((t: any) => (
              <div key={t.track_id} className={t.track_id === selected ? "track picked" : "track"}>
                <button type="button" className="ghost" onClick={() => { setSelected(t.track_id); if (video.current) video.current.currentTime = t.trajectory[0][0]; }}>#{t.track_id}</button>
                <span className="muted">{Math.round(t.trajectory.length / (job.parameters.sample_fps || 10))} s</span>
                <select aria-label={`Player for track ${t.track_id}`} value={t.player_id ?? ""} onChange={(e) => assign(t.track_id, e.target.value)}>
                  <option value="">Unassigned</option>
                  {t.player_id && !options.some((p: any) => p.id === t.player_id) && <option value={t.player_id}>{t.player}</option>}
                  {options.map((p: any) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
                </select>
              </div>
            ))}</div>
          </>)}
        </Card>

        <Card i={2}>
          <h2><span className="num">2</span>Set up the {sport === "football" ? "pitch" : "court"}</h2>
          <p className="muted">Needed for real positions, distance and playing style. Pause on a clear frame and click the four corners of the area you choose. The camera must stay still for the whole video.</p>
          <div className="fields">
            <label>Visible area<select aria-label="Visible area" value={reference} onChange={(e) => setReference(e.target.value)}>
              {REFERENCES[sport].map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>
            <label>Player's team attacks<select aria-label="Attacking direction" value={direction} onChange={(e) => setDirection(e.target.value)}>
              <option value="right">To the right</option><option value="left">To the left</option></select></label>
          </div>
          <div className="row" style={{ marginTop: 12 }}>
            {!points ? <button onClick={() => { video.current?.pause(); setPoints([]); video.current?.scrollIntoView({ behavior: "smooth", block: "center" }); }}>{calibration ? "Click corners again" : "Click 4 corners"}</button> : (<>
              <span role="status">{points.length < 4 ? `Click the ${CORNERS[points.length]} corner` : "Four corners set"}</span>
              <button disabled={points.length < 4} onClick={() => run(async () => { await api(`/analysis/jobs/${id}/calibration`, "PUT", { points, reference, direction }); setPoints(null); }, "Calibration saved")}>Save</button>
              <button className="ghost" onClick={() => setPoints(null)}>Cancel</button>
            </>)}
            {calibration && !points && <>
              <span className="badge approved">Calibrated</span>
              <button className="ghost" onClick={() => run(() => api(`/analysis/jobs/${id}/calibration`, "PUT", { points: calibration.points, reference, direction }), "Settings saved")}>Save settings</button>
            </>}
          </div>
        </Card>

        {mapped.length === 0 ? <Card i={3}><p className="muted">Assign at least one track to a player to see their heatmap and playing style.</p></Card> : (<>
          <div className="chips" role="group" aria-label="Show player">{mapped.map(([p, name]) => (
            <button key={p} type="button" className="chip" aria-pressed={p === active} onClick={() => setPlayer(p)}>{name}</button>
          ))}</div>
          {result && <Movement sport={sport} data={result} title="Playing style" />}
        </>)}
      </>)}
      {saved && <Toast text={saved} />}
    </div>
  );
}
