// Country -> league -> team, used wherever a team is chosen.
import { useState } from "react";
import { Field } from "./lib";

export type Reference = { teams: any[]; competitions: any[]; seasons: any[]; memberships: any[]; matches: any[] };

export const countriesFor = (ref: Reference | undefined, sport: string): string[] =>
  [...new Set((ref?.competitions ?? []).filter((c) => c.sport === sport && c.country).map((c) => c.country))].sort() as string[];

export const leaguesFor = (ref: Reference | undefined, sport: string, country: string) =>
  (ref?.competitions ?? []).filter((c) => c.sport === sport && c.country === country);

/** Seasons in the league's naming style, and the one running today. */
export function seasonsFor(ref: Reference | undefined, calendar = "split") {
  const list = (ref?.seasons ?? []).filter((s) => /^\d{4}(\/\d{2})?$/.test(s.label) && s.label.includes("/") === (calendar === "split"));
  const today = new Date().toISOString().slice(0, 10);
  return { list, current: list.find((s) => s.starts_on <= today && today <= s.ends_on)?.id ?? list[0]?.id ?? "" };
}

/** Teams registered in the league that season; all of the country's teams when that is unknown. */
export function teamsFor(ref: Reference | undefined, sport: string, country: string, league: string, season: string) {
  const ids = new Set((ref?.memberships ?? []).filter((m) => m.competition_id === league && m.season_id === season).map((m) => m.team_id));
  const inCountry = (ref?.teams ?? []).filter((t) => t.sport === sport && t.country === country);
  return { exact: ids.size > 0, teams: ids.size ? inCountry.filter((t) => ids.has(t.id)) : inCountry };
}

export function TeamPicker({ reference, sport, error }: { reference?: Reference; sport: string; error?: string }) {
  const [country, setCountry] = useState("");
  const [league, setLeague] = useState("");
  const [picked, setPicked] = useState("");
  const competition = reference?.competitions.find((c) => c.id === league);
  const seasons = seasonsFor(reference, competition?.calendar);
  const season = seasons.list.some((s) => s.id === picked) ? picked : seasons.current;
  const { teams } = teamsFor(reference, sport, country, league, season);
  return (<>
    <Field label="Country" value={country} onChange={(e: any) => { setCountry(e.target.value); setLeague(""); }}
      options={countriesFor(reference, sport).map((c) => [c, c])} />
    <Field label="League" value={league} disabled={!country} onChange={(e: any) => setLeague(e.target.value)}
      options={leaguesFor(reference, sport, country).map((c) => [c.id, c.name])} />
    <Field label="Team" name="team_id" required disabled={!league} key={league} error={error} options={teams.map((t) => [t.id, t.name])} />
    <Field label="Season" name="season_id" required value={season} onChange={(e: any) => setPicked(e.target.value)}
      options={seasons.list.map((s) => [s.id, s.label])} />
  </>);
}
