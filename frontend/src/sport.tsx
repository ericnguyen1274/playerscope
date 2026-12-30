// Everything that gives each sport its own look lives here. A new sport also needs backend and schema changes.
import { createContext, ReactNode, useContext, useEffect, useState } from "react";

export type SportKey = "football" | "basketball";
export const SPORTS: Record<SportKey, { label: string; tagline: string }> = {
  football: { label: "Football", tagline: "Pitch, goals and movement" },
  basketball: { label: "Basketball", tagline: "Court, shooting and rebounds" },
};
export const SPORT_KEYS = Object.keys(SPORTS) as SportKey[];

const Context = createContext<{ sport: SportKey | ""; setSport: (s: SportKey | "") => void }>({ sport: "", setSport: () => {} });
export const useSport = () => useContext(Context);

export function SportProvider({ children }: { children: ReactNode }) {
  const [sport, setSport] = useState<SportKey | "">(() => {
    const saved = localStorage.getItem("ps_sport");
    return saved === "football" || saved === "basketball" ? saved : "";
  });
  useEffect(() => {
    localStorage.setItem("ps_sport", sport);
    document.documentElement.dataset.sport = sport;
  }, [sport]);
  return <Context.Provider value={{ sport, setSport }}>{children}</Context.Provider>;
}

export function Ball({ sport, size = 20 }: { sport: SportKey; size?: number }) {
  return (
    <svg className="ball" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <circle cx="12" cy="12" r="10" />
      {sport === "basketball"
        ? <path d="M12 2v20M2 12h20M5 5c4 4 4 10 0 14M19 5c-4 4-4 10 0 14" />
        : <path d="M12 7.5l4.3 3.1-1.6 5H9.3l-1.6-5zM12 7.5V2M16.3 10.6l5.2-1.8M14.7 15.6l3 4.4M9.3 15.6l-3 4.4M7.7 10.6L2.5 8.8" />}
    </svg>
  );
}

/** Top-down pitch or court, drawn line by line. */
export function Arena({ sport, exact }: { sport: SportKey; exact?: boolean }) {
  return (
    <svg key={sport} className="arena" viewBox={exact ? "10 10 380 220" : "0 0 400 240"} preserveAspectRatio={exact ? "none" : "xMidYMid slice"} aria-hidden="true">
      <rect pathLength="1" x="10" y="10" width="380" height="220" />
      <line pathLength="1" x1="200" y1="10" x2="200" y2="230" />
      {sport === "football" ? (<>
        <circle pathLength="1" cx="200" cy="120" r="38" />
        <path pathLength="1" d="M10 60h58v120H10M390 60h-58v120h58" />
        <path pathLength="1" d="M10 92h22v56H10M390 92h-22v56h22" />
        <path pathLength="1" d="M68 96a30 30 0 0 1 0 48M332 96a30 30 0 0 0 0 48" />
      </>) : (<>
        <circle pathLength="1" cx="200" cy="120" r="28" />
        <path pathLength="1" d="M10 88h78v64H10M390 88h-78v64h78" />
        <path pathLength="1" d="M88 88a32 32 0 0 1 0 64M312 88a32 32 0 0 0 0 64" />
        <path pathLength="1" d="M10 28h40a98 98 0 0 1 0 184H10M390 28h-40a98 98 0 0 0 0 184h40" />
        <circle pathLength="1" cx="30" cy="120" r="7" />
        <circle pathLength="1" cx="370" cy="120" r="7" />
      </>)}
    </svg>
  );
}

export function Hero({ sport, children, href, onClick }: { sport: SportKey; children: ReactNode; href?: string; onClick?: () => void }) {
  const body = (<>
    <Arena sport={sport} />
    <span className="flying"><Ball sport={sport} size={34} /></span>
    <div className="hero-body">{children}</div>
  </>);
  return onClick
    ? <button type="button" className="hero clickable" data-sport={sport} onClick={onClick}>{body}</button>
    : <div className="hero" data-sport={sport} data-href={href}>{body}</div>;
}

export function SportSwitch() {
  const { sport, setSport } = useSport();
  const options: (SportKey | "")[] = ["", ...SPORT_KEYS];
  return (
    <div className="switch" role="group" aria-label="Sport" style={{ "--at": options.indexOf(sport) } as any}>
      <span className="pill" />
      {options.map((key) => (
        <button key={key} type="button" aria-pressed={sport === key} onClick={() => {
          setSport(key);
          // A record page belongs to one sport; go back to its list when the sport changes.
          const [, page, id] = location.hash.split("/");
          if (page === "football" || page === "basketball") location.hash = key ? `/${key}` : "/players";
          else if (id && id !== "new") location.hash = `/${page}`;
        }}>
          {key ? <><Ball sport={key} size={16} />{SPORTS[key].label}</> : "All"}
        </button>
      ))}
    </div>
  );
}
