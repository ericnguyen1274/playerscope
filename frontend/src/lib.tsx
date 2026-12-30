import { createPortal } from "react-dom";
import { FormEvent, ReactNode, useCallback, useEffect, useState } from "react";

export class ApiError extends Error {
  constructor(message: string, public fields: Record<string, string> = {}) { super(message); }
}

export const token = {
  get: () => sessionStorage.getItem("ps_token"),
  set: (value: string | null) => (value ? sessionStorage.setItem("ps_token", value) : sessionStorage.removeItem("ps_token")),
};

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers: { "Content-Type": "application/json", ...(token.get() ? { Authorization: `Bearer ${token.get()}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => { throw new ApiError("Cannot reach the server"); });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && token.get()) { token.set(null); location.reload(); }
  if (!response.ok) throw new ApiError(data.error ?? `Error ${response.status}`, data.fields ?? {});
  return data as T;
}

export function useData<T = any>(path: string | null) {
  const [state, setState] = useState<{ data?: T; error?: string; path?: string }>({});
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then(
      (data) => live && setState({ data, path }),
      (e) => live && setState({ error: e.message, path }),
    );
    return () => { live = false; };
  }, [path, version]);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const current = state.path === path;
  return { data: current ? state.data : undefined, error: current ? state.error : undefined, reload };
}

export function useForm(submit: (values: Record<string, string>) => Promise<void>) {
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form)) as Record<string, string>;
    setBusy(true); setErrors({}); setMessage("");
    try { await submit(values); form.reset(); }
    catch (e: any) { setErrors(e.fields ?? {}); setMessage(e.message); }
    finally { setBusy(false); }
  }
  return { onSubmit, errors, message, busy };
}

export function Field({ label, name, error, options, ...rest }: any) {
  return (
    <label>
      {label}
      {options ? (
        <select name={name} aria-label={label} aria-invalid={!!error} {...rest}>
          <option value="">Select…</option>
          {options.map(([value, text]: [string, string]) => <option key={value} value={value}>{text}</option>)}
        </select>
      ) : (
        <input name={name} aria-label={label} aria-invalid={!!error} {...rest} />
      )}
      {error && <span className="err">{error}</span>}
    </label>
  );
}

export function CountUp({ value }: { value: number }) {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { setShown(value); return; }
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / 900);
      setShown(Math.round(value * (1 - (1 - t) ** 3)));
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <>{shown}</>;
}

export function Loading({ error }: { error?: string }) {
  if (error) return <p className="card err">{error}</p>;
  return <div className="grid">{[0, 1, 2].map((i) => <div key={i} className="skeleton" />)}</div>;
}

export function Card({ children, i = 0, className = "", ...rest }: { children: ReactNode; i?: number; className?: string; [key: string]: any }) {
  return <div className={`card ${className}`} style={{ "--i": i, ...rest.style } as any}>{children}</div>;
}

export const Toast = ({ text }: { text: string }) => createPortal(<div className="toast" role="status">{text}</div>, document.body);
export const initials = (name: string) => name.split(/\s+/).map((p) => p[0]).slice(0, 2).join("").toUpperCase();
export const go = (to: string) => { location.hash = to; };

/** Player photo when there is one, otherwise initials. Fetched with the sign-in header. */
export function Avatar({ player, className = "" }: { player: any; className?: string }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let url = "", live = true;
    setSrc("");
    if (player.photo_media_id) {
      fetch(`/api/v1/players/${player.id}/photo`, { headers: { Authorization: `Bearer ${token.get()}` } })
        .then((r) => (r.ok ? r.blob() : Promise.reject()))
        .then((b) => { if (live) { url = URL.createObjectURL(b); setSrc(url); } }, () => {});
    }
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [player.id, player.photo_media_id]);
  return src ? <img className={`avatar ${className}`} src={src} alt={player.full_name} />
    : <span className={`avatar ${className}`}>{initials(player.full_name)}</span>;
}
