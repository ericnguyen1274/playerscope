import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, Field, token, useData, useForm } from "./lib";
import { SportProvider, SportSwitch, useSport } from "./sport";
import { VideoDetail, Videos } from "./analysis";
import { Compare, Review, Settings } from "./insight";
import { Overview } from "./overview";
import { PlayerDetail, Players } from "./players";
import { Matches } from "./matches";
import { Submissions, SubmissionForm } from "./scout";

function useRoute() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const update = () => { setHash(location.hash); window.scrollTo(0, 0); };
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return hash.replace(/^#\/?/, "").split("/");
}

function Auth({ onSignedIn }: { onSignedIn: () => void }) {
  const [creating, setCreating] = useState(false);
  const form = useForm(async (values) => {
    const result = await api(`/auth/${creating ? "register" : "login"}`, "POST", values);
    token.set(result.token);
    onSignedIn();
  });
  return (
    <div className="auth">
      <svg className="pitch" viewBox="0 0 800 500" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <rect pathLength="1" x="40" y="40" width="720" height="420" />
        <line pathLength="1" x1="400" y1="40" x2="400" y2="460" />
        <circle pathLength="1" cx="400" cy="250" r="75" />
        <rect pathLength="1" x="40" y="130" width="120" height="240" />
        <rect pathLength="1" x="640" y="130" width="120" height="240" />
      </svg>
      <div className="card">
        <h1 style={{ color: "var(--green)" }}>PlayerScope</h1>
        <p className="muted">Scouting and player intelligence</p>
        <form onSubmit={form.onSubmit} key={String(creating)}>
          {creating && <Field label="Full name" name="full_name" required error={form.errors.full_name} />}
          <Field label="Email" name="email" type="email" required autoComplete="email" error={form.errors.email} />
          <Field label={creating ? "Password (10+ characters)" : "Password"} name="password" type="password" required
            autoComplete={creating ? "new-password" : "current-password"} error={form.errors.password} />
          {form.message && <span className="err">{form.message}</span>}
          <button disabled={form.busy}>{creating ? "Create account" : "Sign in"}</button>
          <button type="button" className="ghost" onClick={() => setCreating(!creating)}>
            {creating ? "I already have an account" : "Create a new account"}
          </button>
        </form>
      </div>
    </div>
  );
}

const NAV = [["", "Overview"], ["football", "Football"], ["basketball", "Basketball"], ["players", "Player Explorer"], ["compare", "Comparison"], ["matches", "Teams & Matches"], ["scout", "Scout Submission"], ["video", "Video Analysis"], ["review", "Scout Review"], ["settings", "Settings"]];

function App() {
  const [signedIn, setSignedIn] = useState(!!token.get());
  const [page = "", id, preset] = useRoute();
  const me = useData(signedIn ? "/auth/me" : null);
  const { sport, setSport } = useSport();
  useEffect(() => { if (page === "football" || page === "basketball") setSport(page); }, [page]);
  if (!signedIn) return <Auth onSignedIn={() => setSignedIn(true)} />;

  const signOut = () => { token.set(null); location.hash = ""; setSignedIn(false); };
  return (
    <div className="shell">
      <aside className="side">
        <div className="logo">PlayerScope</div>
        <SportSwitch />
        {NAV.map(([key, label]) => (
          <a key={key} href={`#/${key}`} className={page === key ? "active" : ""}>{label}</a>
        ))}
        <div className="foot">
          <div className="muted">{me.data?.full_name}</div>
          <button className="link" onClick={signOut}>Sign out</button>
        </div>
      </aside>
      <main>
        <div className="page" key={`${page}/${id}/${sport}`}>
          {page === "players" ? (id ? <PlayerDetail id={id} /> : <Players />)
            : page === "video" ? (id ? <VideoDetail id={id} /> : <Videos />)
            : page === "football" || page === "basketball" ? <Players key={page} section={page} />
            : page === "compare" ? <Compare />
            : page === "review" ? <Review />
            : page === "settings" ? <Settings />
            : page === "matches" ? <Matches />
            : page === "scout" ? (id ? <SubmissionForm id={id} preset={preset} /> : <Submissions />)
            : <Overview />}
        </div>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<SportProvider><App /></SportProvider>);
