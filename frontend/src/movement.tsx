// Heatmap on a pitch or court, with the movement-based playing style.
import { Card, CountUp } from "./lib";
import { Arena } from "./sport";

const LABELS: Record<string, [string, string]> = {
  distance_m: ["Distance", "m"], metres_per_minute: ["Work rate", "m/min"], top_speed_kmh: ["Top speed", "km/h"],
  tracked_seconds: ["Tracked", "s"],
};
const BARS: [string, string][] = [["defensive_third", "Defensive third"], ["middle_third", "Middle third"],
  ["attacking_third", "Attacking third"], ["frontcourt", "Frontcourt"], ["paint_share", "Paint (of frontcourt)"],
  ["perimeter_share", "Beyond the arc (of frontcourt)"], ["left", "Left side"], ["centre", "Centre"], ["right", "Right side"]];

export function Heatmap({ sport, data }: { sport: "football" | "basketball"; data: any }) {
  const rows = data.heatmap.length, cols = data.heatmap[0].length;
  const peak = Math.max(...data.heatmap.flat(), 0.0001);
  const [w, h] = data.field ?? [16, 9];
  return (
    <div className={data.calibrated ? "field" : "field screen"} style={{ aspectRatio: `${w} / ${h}` }}>
      {data.calibrated && <Arena sport={sport} exact />}
      <svg viewBox={`0 0 ${cols} ${rows}`} preserveAspectRatio="none" role="img" aria-label="Movement heatmap">
        <defs><filter id="blur"><feGaussianBlur stdDeviation="0.45" /></filter></defs>
        <g filter="url(#blur)">
          {data.heatmap.map((row: number[], y: number) => row.map((v, x) => v > 0 && (
            <rect key={`${x}-${y}`} className="heat" x={x} y={y} width="1" height="1" style={{ "--i": (x + y) % 14 } as any}
              fill={`hsl(${55 - 55 * (v / peak)} 95% 55%)`} opacity={0.25 + 0.7 * (v / peak)} />
          )))}
        </g>
      </svg>
    </div>
  );
}

export function Movement({ sport, data, title }: { sport: "football" | "basketball"; data: any; title: string }) {
  const m = data.metrics;
  return (
    <Card>
      <h2>{title}</h2>
      <p><span className="badge submitted">Estimate · not verified</span></p>
      <div className="two">
        <div>
          <Heatmap sport={sport} data={data} />
          <p className="muted">{data.note}</p>
        </div>
        <div>
          {data.style.length > 0 && (
            <div className="tags">{data.style.map((s: any, i: number) => (
              <div key={s.label} className="tag" style={{ "--i": i } as any}><b>{s.label}</b><span>{s.evidence}</span></div>
            ))}</div>
          )}
          {data.calibrated && m && data.style.length === 0 && <p className="muted">No clear movement pattern to report.</p>}
          {m && (<>
            <div className="counts" style={{ margin: "14px 0" }}>
              {Object.entries(LABELS).map(([key, [label, unit]]) => (
                <span key={key}><b><CountUp value={Math.round(m[key])} /></b>{label} ({unit})</span>
              ))}
            </div>
            {BARS.filter(([key]) => m[key] !== undefined).map(([key, label]) => (
              <div key={key} className="bar"><span>{label}</span><i><u style={{ width: `${m[key] * 100}%` }} /></i><b>{Math.round(m[key] * 100)}%</b></div>
            ))}
          </>)}
        </div>
      </div>
    </Card>
  );
}
