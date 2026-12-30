// Shot and passing maps: placed by the scout, verified with the submission.
import { useState } from "react";
import { Arena, SportKey } from "./sport";

const OUTCOMES: Record<SportKey, [string, string, string][]> = {
  football: [["shot", "goal", "Goal"], ["shot", "saved", "Shot saved"], ["shot", "missed", "Shot missed"], ["shot", "blocked", "Shot blocked"],
    ["pass", "completed", "Pass completed"], ["pass", "failed", "Pass failed"]],
  basketball: [["shot", "made", "Shot made"], ["shot", "missed", "Shot missed"]],
};
const good = (e: any) => ["goal", "made", "completed"].includes(e.outcome);

export function EventMap({ sport, events, onChange }: { sport: SportKey; events: any[]; onChange?: (e: any[]) => void }) {
  const [mode, setMode] = useState(0);
  const [start, setStart] = useState<number[] | null>(null);
  const [type, outcome] = OUTCOMES[sport][mode] ?? OUTCOMES[sport][0];
  const [w, h] = sport === "football" ? [105, 68] : [28, 15];
  const r = w / 90;

  function click(e: React.MouseEvent<SVGSVGElement>) {
    if (!onChange) return;
    const box = e.currentTarget.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (e.clientX - box.left) / box.width));
    const y = Math.min(1, Math.max(0, (e.clientY - box.top) / box.height));
    if (type === "pass" && !start) { setStart([x, y]); return; }
    onChange([...events, type === "pass" ? { type, outcome, x: start![0], y: start![1], end_x: x, end_y: y } : { type, outcome, x, y }]);
    setStart(null);
  }

  return (
    <div>
      {onChange && (
        <div className="chips" style={{ marginBottom: 10 }}>{OUTCOMES[sport].map(([t, o, label], i) => (
          <button key={t + o} type="button" className="chip" aria-pressed={i === mode} onClick={() => { setMode(i); setStart(null); }}>{label}</button>
        ))}</div>
      )}
      <div className="field" style={{ aspectRatio: `${w} / ${h}`, maxWidth: 640 }}>
        <Arena sport={sport} exact />
        <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label="Shot and pass map" onClick={click}
          style={{ cursor: onChange ? "crosshair" : "default" }}>
          {events.map((e, i) => (
            <g key={i} className="heat" style={{ "--i": i % 14 } as any}>
              {e.type === "pass" && <line x1={e.x * w} y1={e.y * h} x2={e.end_x * w} y2={e.end_y * h} stroke={good(e) ? "#27b3df" : "#ff6b6b"} strokeWidth={r / 3} />}
              <circle cx={(e.type === "pass" ? e.end_x : e.x) * w} cy={(e.type === "pass" ? e.end_y : e.y) * h} r={e.type === "pass" ? r / 2 : r}
                fill={good(e) ? (e.type === "pass" ? "#27b3df" : "#ffe14d") : "none"} stroke={good(e) ? "#000" : "#ff6b6b"} strokeWidth={r / 4} />
            </g>
          ))}
          {start && <circle cx={start[0] * w} cy={start[1] * h} r={r / 2} fill="#fff" />}
        </svg>
      </div>
      <p className="muted">
        Attacking to the right. {events.filter((e) => e.type === "shot").length} shot(s), {events.filter((e) => e.type === "pass").length} pass(es).
        {onChange && (type === "pass" ? (start ? " Now click where the pass went." : " Click where the pass started.") : " Click where the shot was taken.")}
      </p>
      {onChange && events.length > 0 && <button type="button" className="ghost" onClick={() => { onChange(events.slice(0, -1)); setStart(null); }}>Undo last</button>}
    </div>
  );
}
