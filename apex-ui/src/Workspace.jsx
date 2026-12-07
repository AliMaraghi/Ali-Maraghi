// Unified workspace shell: sidebar, status bar and one main area. It only arranges and presents what the server
// already reports; every state shown here (agent state, film stage, key present or not) is read from the API.
import { Component, useEffect, useRef, useState } from "react";
import FocusHome, { useRemembered } from "./FocusHome.jsx";

const P = { bg: "#070b14", panel: "#0d1422", card: "#111a2c", line: "#1d2a44", text: "#eef2f8", muted: "#8e9db8", accent: "#6ea8ff",
            ok: "#3ddc97", wait: "#f5c451", bad: "#ff6b7a", idle: "#64748b" };
const css = `
.ws{position:absolute;inset:0;display:flex;background:radial-gradient(1200px 600px at 80% -10%,#15213a 0%,${P.bg} 60%);color:${P.text};font-family:Vazirmatn,"Segoe UI",system-ui,sans-serif;font-size:15px}
.ws-side{width:216px;flex:none;background:${P.panel};border-inline-end:1px solid ${P.line};display:flex;flex-direction:column;padding:18px 12px;gap:4px}
.ws-brand{font-weight:800;letter-spacing:.14em;font-size:18px;padding:4px 10px 16px;background:linear-gradient(90deg,#8fb8ff,#b79cff);-webkit-background-clip:text;color:transparent}
.ws-nav{display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:10px;border:0;background:transparent;color:${P.muted};cursor:pointer;font:inherit;text-align:start;transition:background .15s,color .15s}
.ws-nav:hover{background:#16213a;color:${P.text}} .ws-nav.on{background:linear-gradient(90deg,#1b2b4d,#18223a);color:#fff;box-shadow:inset 3px 0 0 ${P.accent}}
.ws-main{flex:1;min-width:0;display:flex;flex-direction:column}
.ws-top{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:12px 22px;border-bottom:1px solid ${P.line};background:#0b1220cc;backdrop-filter:blur(8px)}
.ws-pill{display:inline-flex;align-items:center;gap:8px;padding:6px 12px;border-radius:999px;background:${P.card};border:1px solid ${P.line};font-size:13px;color:${P.text}}
.ws-dot{width:8px;height:8px;border-radius:50%} .ws-body{flex:1;position:relative;overflow:auto}
.ws-pad{max-width:1040px;margin:0 auto;padding:26px 22px 60px}
.ws-card{background:linear-gradient(180deg,#131d31,#0f1727);border:1px solid ${P.line};border-radius:16px;padding:20px;box-shadow:0 10px 30px #0006}
.ws-h1{font-size:24px;font-weight:800;margin:0 0 6px} .ws-sub{color:${P.muted};margin:0 0 16px}
.ws-input{flex:1;min-width:0;background:#0a1120;border:1px solid ${P.line};border-radius:12px;color:#fff;font:inherit;padding:14px 16px;outline:none} .ws-input:focus{border-color:${P.accent};box-shadow:0 0 0 3px #6ea8ff33}
.ws-btn{border:0;border-radius:12px;padding:12px 20px;font:inherit;font-weight:700;color:#06101f;background:linear-gradient(90deg,#8fb8ff,#b79cff);cursor:pointer} .ws-btn:disabled{opacity:.45;cursor:default}
.ws-ghost{border:1px solid ${P.line};background:transparent;color:${P.text};border-radius:10px;padding:8px 14px;font:inherit;cursor:pointer;text-decoration:none;display:inline-block}
.ws-bar{height:8px;border-radius:999px;background:#0a1120;overflow:hidden;position:relative;margin-top:14px}
.ws-bar i{position:absolute;inset:0;width:40%;border-radius:999px;background:linear-gradient(90deg,transparent,#8fb8ff,#b79cff,transparent);animation:wsrun 1.3s linear infinite}
@keyframes wsrun{from{transform:translateX(-100%)}to{transform:translateX(250%)}}
.ws-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px}
.ws-agent{border-radius:14px;padding:14px;background:${P.card};border:1px solid var(--c);box-shadow:0 0 0 1px #0000,0 0 22px -8px var(--c)}
.ws-note{background:#1a1608;border:1px solid #5a4a16;color:#f3dfa0;border-radius:12px;padding:10px 14px;font-size:14px}
.ws-veil{position:fixed;inset:0;background:#000a;display:flex;align-items:center;justify-content:center;z-index:50;padding:16px}
@media (max-width:760px){.ws{flex-direction:column}.ws-side{width:auto;flex-direction:row;overflow-x:auto;padding:8px;border-inline-end:0;border-bottom:1px solid ${P.line}}.ws-brand{display:none}.ws-nav{white-space:nowrap;padding:8px 10px}}
@media (prefers-reduced-motion:reduce){.ws-bar i{animation:none;width:100%;opacity:.5}}
`;

const L = {
  fa: { home: "خانه", studio: "استودیوی ویدیو", finance: "مالی", dating: "روابط", property: "ملک", agents: "عامل‌ها", money: "کارخانهٔ پول", conn: "اتصال‌ها", all: "همه‌چیز", chat: "گفتگو و آواتار",
        llmOn: "مدل محلی: روشن", llmOff: "مدل محلی: خاموش", budget: "بودجه", energy: "انرژی", setup: "راه‌اندازی",
        vTitle: "ویدیوی بعدی‌ات دربارهٔ چیست؟", vSub: "یک جمله بنویس؛ فیلم کوتاه عمودی ساخته می‌شود.", make: "بساز", queued: "در صف", writing: "در حال نوشتن متن و ساخت فیلم", done: "آماده است",
        download: "دانلود MP4", silent: "صدا: غیرفعال (ویدیوی بی‌صدا قابل دانلود است)", voiceOn: "صدا: فعال", held: "ساخته نشد", notPublished: "هنوز منتشر نشده: در «اتصال‌ها» یک حساب وصل کن.",
        last: "آخرین فیلم", open: "باز کن", within: "در بودجه", listings: "آگهی‌های تازه", noData: "هنوز داده‌ای نیست.", lastRun: "آخرین اجرا", never: "هرگز",
        need: "راه‌اندازی لازم است", needSub: "این بخش‌ها تا وقتی کلید خودت را وارد نکنی خاموش می‌مانند. بقیهٔ سیستم کار می‌کند.", get: "گرفتن کلید", paste: "کلید را اینجا بچسبان", save: "ذخیره", close: "بستن", saved: "ذخیره شد", badKey: "کلید معتبر نیست",
        offline: "ارتباط با سرور برقرار نیست؛ دوباره تلاش می‌شود." },
  en: { home: "Home", studio: "Video Studio", finance: "Finance", dating: "Dating", property: "Property", agents: "Agent Swarm", money: "Money Factory", conn: "Connections", all: "Everything", chat: "Chat & avatar",
        llmOn: "Local LLM: Online", llmOff: "Local LLM: Offline", budget: "Budget", energy: "Energy", setup: "Setup",
        vTitle: "What is your video about?", vSub: "One sentence in; a short vertical film out.", make: "Make video", queued: "Queued", writing: "Writing the script and rendering", done: "Ready",
        download: "Download MP4", silent: "Voice: Disabled (Downloadable silent video available)", voiceOn: "Voice: Enabled", held: "Not made", notPublished: "Not published yet: connect an account under Connections.",
        last: "Latest film", open: "Open", within: "within budget", listings: "Fresh listings", noData: "No data yet.", lastRun: "Last run", never: "never",
        need: "Setup required", needSub: "These parts stay off until you add your own key. Everything else keeps working.", get: "Get a key", paste: "Paste the key here", save: "Save", close: "Close", saved: "Saved", badKey: "Not a valid key",
        offline: "Cannot reach the server; retrying." },
};
const STATE = { AUTONOMOUS_SCAN: ["ok", "Active", "فعال"], WORKING: ["accent", "Working", "در حال کار"], PENDING_APPROVAL: ["wait", "Waiting for you", "منتظر تأیید تو"], BLOCKED_MISSING_INPUT: ["wait", "Waiting for input", "منتظر ورودی"],
                BLOCKED_MISSING_CREDENTIAL: ["wait", "Needs a key", "نیازمند کلید"], NEVER_RUN: ["idle", "Not run yet", "هنوز اجرا نشده"], NOT_BUILT: ["idle", "Not built", "ساخته نشده"] };
const KEYS = [
  { id: "openai", name: "OpenAI (voice)", fa: "OpenAI (صدای راوی)", get: "https://platform.openai.com/api-keys", api: "/api/settings/openai_key" },
  { id: "reed", name: "Reed (jobs)", fa: "Reed (شغل‌ها)", get: "https://www.reed.co.uk/developers/jobseeker", api: "/api/settings/reed_key" },
];

function ago(ts, fa) {
  if (!ts) return null;
  const m = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
  return m < 60 ? (fa ? `${m} دقیقه پیش` : `${m} min ago`) : m < 2880 ? (fa ? `${Math.round(m / 60)} ساعت پیش` : `${Math.round(m / 60)} h ago`) : (fa ? `${Math.round(m / 1440)} روز پیش` : `${Math.round(m / 1440)} days ago`);
}

// One broken panel must never blank the whole dashboard: the fault is contained, named and recoverable.
class Guard extends Component {
  constructor(props) { super(props); this.state = { failed: null }; }
  static getDerivedStateFromError(error) { return { failed: String((error && error.message) || error) }; }
  componentDidUpdate(prev) { if (prev.name !== this.props.name && this.state.failed) this.setState({ failed: null }); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (<div className="ws-pad"><div className="ws-note">{this.props.fa ? "این بخش باز نشد؛ بقیهٔ سیستم کار می‌کند." : "This panel could not open; the rest keeps working."}
      <div style={{ fontSize: 12, opacity: 0.8, marginTop: 6 }} dir="ltr">{this.state.failed}</div>
      <button className="ws-ghost" style={{ marginTop: 10 }} onClick={() => this.setState({ failed: null })}>{this.props.fa ? "دوباره" : "Try again"}</button></div></div>);
  }
}

const STAGE_FA = { SCOUT: "جست‌وجو", BRAIN: "نوشتن", CRITIC: "منتقد", STUDIO: "استودیو", QC: "کنترل نهایی", PUBLISH: "انتشار" };
const STAGE_EN = { SCOUT: "Scouting", BRAIN: "Reasoning", CRITIC: "Critic", STUDIO: "Studio", QC: "Output check", PUBLISH: "Publish" };
function AssemblyLine({ line, fa }) {
  const stages = (line && line.stages) || Object.keys(STAGE_EN).map((s) => ({ stage: s, state: "WAITING" }));
  const col = { DONE: P.ok, WORKING: P.accent, STOPPED: P.wait, WAITING: P.idle };
  return (
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 16 }}>
      {stages.map((s, i) => (
        <div key={s.stage} title={s.note || ""} style={{ flex: "1 1 120px", padding: "10px 12px", borderRadius: 12, background: "#0a1120", border: `1px solid ${col[s.state] || P.line}`,
                                                       boxShadow: s.state === "WORKING" ? `0 0 18px -4px ${P.accent}` : "none" }}>
          <div style={{ fontSize: 12, color: P.muted }}>{i + 1}</div>
          <div style={{ fontWeight: 700, color: col[s.state] }}>{fa ? STAGE_FA[s.stage] : STAGE_EN[s.stage]}</div>
          <div dir="auto" style={{ fontSize: 12, color: P.muted, minHeight: 16, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.state === "WORKING" ? "…" : s.note || ""}{s.ms != null ? ` · ${(s.ms / 1000).toFixed(1)}s` : ""}</div>
        </div>))}
    </div>);
}

function VideoStudio({ t, fa, film, hasVoice }) {
  const [text, setText] = useState(""); const [lang, setLang] = useState("en"); const [job, setJob] = useRemembered("ws.job", null); const [err, setErr] = useState(""); const [line, setLine] = useState(null);
  const busy = job && !(film && film.job_id === job) && !(line && line.task_id === job && line.state !== "RUNNING");
  const secs = line && line.received_at ? Math.max(0, Math.round((line.updated_at || 0) - line.received_at)) : 0;
  useEffect(() => { if (!job) return undefined; let stop = false;
    const tick = () => fetch("/api/factory/status?id=" + job).then((r) => (r.ok ? r.json() : null)).then((j) => { if (!stop && j) setLine(j); }).catch(() => {});
    tick(); const i = setInterval(tick, 2000); return () => { stop = true; clearInterval(i); }; }, [job]);
  const send = () => { setErr(""); setLine(null);
    fetch("/api/factory/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, language: lang }) })
      .then((r) => r.json().then((j) => { if (r.ok) { setJob(j.task_id); setText(""); } else setErr(j.detail || j.error || "error"); })).catch(() => setErr(t.offline)); };
  if (line && line.task_id === job && line.receipt) film = { ...line.receipt, generated_at: line.updated_at, pipeline: line.stages };
  const ready = film && film.status === "RENDERED";
  const src = ready ? `/api/studio/film?id=${film.job_id}` : null;
  return (
    <div className="ws-card">
      <h1 className="ws-h1">{t.vTitle}</h1><p className="ws-sub">{t.vSub}</p>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <input className="ws-input" dir="auto" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && text.trim().length >= 8 && !busy) send(); }} placeholder={t.vTitle} />
        <select className="ws-ghost" value={lang} onChange={(e) => setLang(e.target.value)}><option value="en">English</option><option value="fa">فارسی</option></select>
        <button className="ws-btn" onClick={send} disabled={text.trim().length < 8 || busy}>{t.make}</button>
      </div>
      <div style={{ marginTop: 12, color: P.muted, fontSize: 13 }}>{hasVoice ? t.voiceOn : t.silent}</div>
      <AssemblyLine line={line && line.task_id === job ? line : (film && film.pipeline ? { stages: film.pipeline } : null)} fa={fa} />
      {busy && (<div><div className="ws-bar"><i /></div><div style={{ marginTop: 8, color: P.muted, fontSize: 13 }}>{line ? t.writing : t.queued} · {secs}s · {job}</div></div>)}
      {err && <div className="ws-note" style={{ marginTop: 12 }}>{err}</div>}
      {film && (
        <div style={{ display: "flex", gap: 20, flexWrap: "wrap", marginTop: 20, alignItems: "flex-start" }}>
          {ready && <video controls playsInline preload="metadata" src={src} style={{ width: 220, borderRadius: 14, border: `1px solid ${P.line}`, background: "#000" }} />}
          <div style={{ flex: 1, minWidth: 220 }}>
            <div style={{ color: P.muted, fontSize: 13 }}>{t.last} · {ago(film.generated_at, fa)}</div>
            <div dir="auto" style={{ fontWeight: 700, margin: "6px 0" }}>{film.brief}</div>
            {ready ? (<>
              <div style={{ color: P.muted, fontSize: 13 }}>{film.file.width}×{film.file.height} · {film.file.duration}s · {film.label === "NARRATED" ? t.voiceOn : t.silent}{film.idea_to_ready_s != null ? ` · ${film.idea_to_ready_s}s` : ""}</div>
              <div style={{ marginTop: 12, display: "flex", gap: 10, flexWrap: "wrap" }}>
                <a className="ws-btn" href={src} download={`${film.job_id}.mp4`} style={{ textDecoration: "none" }}>{t.download}</a>
              </div>
              <Rate film={film} fa={fa} />
              <Sent list={film.publications} t={t} fa={fa} />
            </>) : <div className="ws-note">{t.held}: {film.hold_code || film.status}</div>}
          </div>
        </div>)}
    </div>);
}

const PUB = { PUBLISHED_PUBLIC: ["ok", "Published", "منتشر شد"], PRIVATE_ONLY: ["wait", "Posted privately", "خصوصی منتشر شد"], PROCESSING: ["accent", "Processing", "در حال پردازش"], ACCEPTED: ["accent", "Accepted", "پذیرفته شد"],
              SUBMITTING: ["accent", "Sending", "در حال ارسال"], SKIPPED: ["idle", "Standby", "آماده‌به‌کار"], AUTH_REQUIRED: ["wait", "Sign in again", "دوباره وارد شو"], OUTCOME_UNKNOWN: ["wait", "Checking", "در حال بررسی"],
              RATE_LIMITED: ["wait", "Limit reached", "به سقف رسید"], POLICY_HOLD: ["wait", "Held by platform", "پلتفرم نگه داشت"], FAILED_RETRYABLE: ["wait", "Not sent", "ارسال نشد"], FAILED_FINAL: ["wait", "Rejected", "رد شد"] };
function Sent({ list, t, fa }) {
  if (!list || !list.length) return <div style={{ marginTop: 12, color: P.muted, fontSize: 13 }}>{t.notPublished}</div>;
  return (
    <div style={{ marginTop: 12, display: "grid", gap: 6 }}>
      {list.map((p) => { const s = PUB[p.state] || ["idle", p.state, p.state];
        return <div key={p.platform} style={{ fontSize: 13, color: P.muted }}><span className="ws-dot" style={{ display: "inline-block", background: P[s[0]], marginInlineEnd: 8 }} />
          <b style={{ color: P.text, textTransform: "capitalize" }}>{p.platform}</b> · {fa ? s[2] : s[1]}{p.visibility ? ` · ${p.visibility}` : ""}{p.views != null ? ` · ${p.views} views` : ""}
          {p.url && <> · <a href={p.url} target="_blank" rel="noopener noreferrer" style={{ color: P.accent }}>{t.open} ↗</a></>}{p.detail ? <span dir="auto"> · {p.detail}</span> : null}</div>; })}
    </div>);
}

function Rate({ film, fa }) {
  const [given, setGiven] = useState(0);
  const send = (n) => fetch("/api/rate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ stars: n, kind: "film", text: film.job_id + " " + (film.brief || ""),
    ref: { agent: "A-11", trace: film.job_id, prompt_version: (film.genome || {}).id || "none", model: "gemma3:4b" } }) }).then((r) => { if (r.ok) setGiven(n); }).catch(() => {});
  return (
    <div style={{ marginTop: 12, fontSize: 13, color: P.muted }}>{fa ? "امتیاز تو (سیستم از همین یاد می‌گیرد): " : "Your rating (this is what the system learns from): "}
      {[1, 2, 3, 4, 5].map((n) => <button key={n} onClick={() => send(n)} aria-label={`${n}`} style={{ background: "transparent", border: 0, cursor: "pointer", fontSize: 20, color: n <= given ? P.wait : "#33415f" }}>★</button>)}</div>);
}

const PLAT = { youtube: ["YouTube", "▶️"], instagram: ["Instagram", "📸"], tiktok: ["TikTok", "🎵"] };
const CONN = { STANDBY: ["idle", "Standby", "آماده‌به‌کار"], READY_TO_CONNECT: ["accent", "Ready to connect", "آمادهٔ اتصال"], CONNECTED: ["ok", "✅ Connected", "✅ وصل است"],
               AUTH_REQUIRED: ["wait", "Sign in again", "دوباره وارد شو"], NEEDS_ACCOUNT: ["wait", "One more step", "یک قدم مانده"] };
function Connections({ t, fa }) {
  const [info, setInfo] = useState(null); const [app, setApp] = useState({}); const [note, setNote] = useState("");
  const load = () => fetch("/api/connections").then((r) => r.json()).then(setInfo).catch(() => setNote(t.offline));
  const post = (body) => fetch("/api/connections", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    .then((r) => r.json().then((j) => { if (r.ok) { setInfo(j); setNote(""); } else setNote(j.detail || j.error); })).catch(() => setNote(t.offline));
  useEffect(() => { load(); const q = new URLSearchParams(window.location.search); const n = q.get("connect_note");
    if (n) setNote(decodeURIComponent(n)); if (n || q.get("connected")) window.history.replaceState(null, "", window.location.pathname + window.location.hash); }, []);
  if (!info) return <div className="ws-card">{note || "…"}</div>;
  return (
    <div style={{ display: "grid", gap: 16 }}>
      {note && <div className="ws-note" dir="auto">{note}</div>}
      <div className="ws-grid" style={{ gridTemplateColumns: "repeat(auto-fill,minmax(280px,1fr))" }}>
        {info.connections.map((c) => { const s = CONN[c.state] || ["idle", c.state, c.state]; const on = c.state === "CONNECTED";
          return (
            <div key={c.platform} className="ws-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div style={{ fontSize: 20, fontWeight: 800 }}>{PLAT[c.platform][1]} {PLAT[c.platform][0]}</div>
                <span className="ws-pill" style={{ fontSize: 12 }}><span className="ws-dot" style={{ background: P[s[0]] }} />{fa ? s[2] : s[1]}</span>
              </div>
              <div dir="auto" style={{ color: P.muted, fontSize: 13, minHeight: 40, margin: "10px 0" }}>{c.account || c.detail || ""}</div>
              {c.app_registered
                ? <a className="ws-btn" href={`/api/auth/${c.platform}/connect`} style={{ display: "block", textAlign: "center", textDecoration: "none" }}>{on ? (fa ? "اتصال دوباره" : "Reconnect") : (fa ? `اتصال ${PLAT[c.platform][0]}` : `Connect ${PLAT[c.platform][0]}`)}</a>
                : <div style={{ display: "grid", gap: 8 }}>
                    <input className="ws-input" style={{ padding: "10px 12px" }} placeholder={fa ? "شناسهٔ برنامه (App ID / Client key)" : "App ID / Client key"} value={(app[c.platform] || {}).id || ""} onChange={(e) => setApp((a) => ({ ...a, [c.platform]: { ...(a[c.platform] || {}), id: e.target.value } }))} />
                    <input className="ws-input" style={{ padding: "10px 12px" }} type="password" autoComplete="off" placeholder={fa ? "رمز برنامه (App secret)" : "App secret"} value={(app[c.platform] || {}).secret || ""} onChange={(e) => setApp((a) => ({ ...a, [c.platform]: { ...(a[c.platform] || {}), secret: e.target.value } }))} />
                    <button className="ws-btn" disabled={!((app[c.platform] || {}).id && (app[c.platform] || {}).secret)} onClick={() => post({ platform: c.platform, client_id: app[c.platform].id, client_secret: app[c.platform].secret })}>{fa ? "ذخیره، سپس اتصال" : "Save, then connect"}</button>
                  </div>}
              <label style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 14, fontSize: 14, cursor: "pointer" }}>
                <input type="checkbox" checked={c.auto_publish} onChange={(e) => post({ platform: c.platform, auto_publish: e.target.checked })} style={{ width: 18, height: 18 }} />
                {fa ? "انتشار خودکار پس از ساخت" : "Auto-publish after render"}
              </label>
              {on && <button className="ws-ghost" style={{ marginTop: 10, fontSize: 12 }} onClick={() => post({ platform: c.platform, disconnect: true })}>{fa ? "قطع اتصال" : "Disconnect"}</button>}
            </div>); })}
      </div>
      <div className="ws-card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div><b>{fa ? "کارخانهٔ خودکار" : "Autonomous factory"}</b><div style={{ color: P.muted, fontSize: 13 }}>{fa ? `هر ۶ ساعت یک فیلم؛ حداکثر ${info.daily_cap} پست در روز برای هر پلتفرم.` : `One film every 6 hours; at most ${info.daily_cap} posts a day per platform.`}</div></div>
        <button className="ws-ghost" onClick={() => post({ paused: !info.paused })}>{info.paused ? (fa ? "▶ ادامه بده" : "▶ Resume") : (fa ? "⏸ متوقف کن" : "⏸ Pause")}</button>
      </div>
    </div>);
}

function Money({ t, fa, os }) {
  const w = os.wealth, g = os.genetics, pubs = os.publications || [];
  const views = pubs.filter((p) => p.views != null).reduce((a, p) => a + p.views, 0); const haveViews = pubs.some((p) => p.views != null);
  const gens = g ? [...g.history.map((h) => ({ n: h.generation, mean: h.mean_stars })), { n: g.generation, mean: g.mean_stars_this_generation, current: true }] : [];
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div className="ws-card">
        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}><h1 className="ws-h1">{fa ? "پنج ترند برتر جهان" : "Top 5 global trends"}</h1>
          <span style={{ color: P.muted, fontSize: 13 }}>{w ? `${w.status} · ${ago(w.generated_at, fa)} · ${w.markets_ok}/${w.markets} ${fa ? "بازار" : "markets"}` : t.noData}</span></div>
        {w && (w.top || []).map((c, i) => (
          <div key={i} style={{ display: "flex", gap: 12, alignItems: "center", padding: "10px 0", borderTop: `1px solid ${P.line}`, flexWrap: "wrap" }}>
            <b style={{ width: 22, color: P.muted }}>{i + 1}</b><div dir="auto" style={{ flex: 1, minWidth: 160 }}>{c.label}<div style={{ color: P.muted, fontSize: 12 }}>{c.languages.join(" · ")} — {c.markets.join(" ")}</div></div>
            <span className="ws-pill" style={{ fontSize: 12 }}>{fa ? "امتیاز" : "Score"} {c.virality_score}</span>
            <span className="ws-pill" style={{ fontSize: 12, borderColor: c.cpm_tier === "high" ? P.ok : P.line }}>{c.niche} · {c.cpm_tier === "high" ? (fa ? "تبلیغ‌پذیر" : "advertiser niche") : (fa ? "کم‌ارزش" : "low value")}</span>
          </div>))}
        {w && w.selected && <div style={{ marginTop: 12, fontSize: 14 }}>{fa ? "انتخاب این دور: " : "Picked this run: "}<b dir="auto">{w.selected.label}</b> → {w.job_id} ({w.status}{w.hold_code ? `: ${w.hold_code}` : ""})</div>}
        {w && !w.selected && w.detail && <div className="ws-note" style={{ marginTop: 12 }}>{w.detail}</div>}
        <div style={{ color: P.muted, fontSize: 12, marginTop: 10 }}>{fa ? "امتیاز فقط برای مرتب‌کردن است؛ پیش‌بینی بازدید یا درآمد نیست." : "The score only orders the list; it is not a forecast of views or income."}</div>
      </div>
      <div className="ws-card">
        <h1 className="ws-h1">{fa ? "تکامل پرامپت" : "Prompt evolution"}</h1>
        {g ? (<>
          <p className="ws-sub">{fa ? `نسل ${g.generation} · ${g.rated_this_generation} از ${g.needed} امتیاز لازم برای نسل بعد` : `Generation ${g.generation} · ${g.rated_this_generation} of ${g.needed} ratings needed for the next generation`}</p>
          <div className="ws-bar" style={{ marginTop: 0 }}><span style={{ position: "absolute", inset: 0, width: `${Math.min(100, (100 * g.rated_this_generation) / g.needed)}%`, background: "linear-gradient(90deg,#8fb8ff,#b79cff)", borderRadius: 999 }} /></div>
          <svg viewBox={`0 0 ${Math.max(gens.length, 4) * 60} 120`} style={{ width: "100%", maxWidth: 520, marginTop: 16 }} role="img" aria-label="mean stars per generation">
            {[1, 2, 3, 4, 5].map((v) => <line key={v} x1="0" x2="100%" y1={110 - v * 20} y2={110 - v * 20} stroke={P.line} strokeWidth="1" />)}
            {gens.map((x, i) => x.mean != null
              ? <g key={i}><rect x={i * 60 + 14} y={110 - x.mean * 20} width="32" height={x.mean * 20} rx="6" fill={x.current ? P.accent : P.ok} /><text x={i * 60 + 30} y={104 - x.mean * 20} fill={P.text} fontSize="11" textAnchor="middle">{x.mean}★</text><text x={i * 60 + 30} y="120" fill={P.muted} fontSize="10" textAnchor="middle">G{x.n}</text></g>
              : <g key={i}><rect x={i * 60 + 14} y="106" width="32" height="4" rx="2" fill={P.idle} /><text x={i * 60 + 30} y="120" fill={P.muted} fontSize="10" textAnchor="middle">G{x.n}</text></g>)}
          </svg>
          <div className="ws-grid" style={{ marginTop: 12 }}>{g.genomes.map((x) => <div key={x.id} style={{ border: `1px solid ${P.line}`, borderRadius: 10, padding: 10, fontSize: 12 }}>
            <b>{x.id}</b><div style={{ color: P.muted }}>{Object.values(x.genes).join(" · ")}</div><div>{x.films} {fa ? "فیلم" : "films"} · {x.mean_stars != null ? `${x.mean_stars}★ (${x.ratings})` : (fa ? "بدون امتیاز" : "unrated")}</div></div>)}</div>
        </>) : <p className="ws-sub">{t.noData}</p>}
      </div>
      <div className="ws-card">
        <h1 className="ws-h1">{fa ? "بازدید و درآمد" : "Views and earnings"}</h1>
        <div style={{ display: "flex", gap: 28, flexWrap: "wrap" }}>
          <div><div style={{ color: P.muted, fontSize: 13 }}>{fa ? "فیلم‌های فرستاده‌شده" : "Films sent"}</div><div style={{ fontSize: 26, fontWeight: 800 }}>{pubs.filter((p) => ["PUBLISHED_PUBLIC", "PRIVATE_ONLY", "PROCESSING", "ACCEPTED"].includes(p.state)).length}</div></div>
          <div><div style={{ color: P.muted, fontSize: 13 }}>{fa ? "بازدید (یوتیوب)" : "Views (YouTube)"}</div><div style={{ fontSize: 26, fontWeight: 800 }}>{haveViews ? views : "—"}</div></div>
          <div><div style={{ color: P.muted, fontSize: 13 }}>{fa ? "درآمد تخمینی" : "Estimated earnings"}</div><div style={{ fontSize: 26, fontWeight: 800 }}>—</div></div>
        </div>
        <div style={{ color: P.muted, fontSize: 13, marginTop: 10 }}>{fa ? "تا وقتی فیلمی منتشر نشده و بازدید واقعی نداریم، هیچ عددی برای درآمد نشان داده نمی‌شود." : "No earnings figure is shown until films are published and real view counts exist."}</div>
        <Sent list={pubs.slice(0, 6).map((p) => ({ ...p, detail: `${p.job_id}${p.detail ? " · " + p.detail : ""}` }))} t={t} fa={fa} />
      </div>
    </div>);
}

function Agents({ t, fa, agents }) {
  if (!agents || !agents.length) return <div className="ws-card">{t.noData}</div>;
  return (
    <div className="ws-grid">
      {agents.map((a) => { const s = STATE[a.state] || ["bad", a.state, a.state]; const c = P[s[0]];
        return (
          <div key={a.agent_id} className="ws-agent" style={{ "--c": c }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <b>{a.agent_id}</b><span className="ws-pill" style={{ padding: "3px 10px", fontSize: 12 }}><span className="ws-dot" style={{ background: c, boxShadow: `0 0 8px ${c}` }} />{fa ? s[2] : s[1]}</span>
            </div>
            <div style={{ fontWeight: 700, margin: "8px 0 6px" }}>{a.name}</div>
            <div dir="auto" style={{ color: P.muted, fontSize: 13, minHeight: 36 }}>{a.reason}</div>
            <div style={{ color: P.muted, fontSize: 12, marginTop: 8 }}>{t.lastRun}: {ago(a.last_run_at, fa) || t.never}</div>
          </div>); })}
    </div>);
}

function Setup({ t, fa, keys, onSaved, onClose }) {
  const [val, setVal] = useState({}); const [msg, setMsg] = useState({});
  const save = (k) => fetch(k.api, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: val[k.id] || "" }) })
    .then((r) => { setMsg((m) => ({ ...m, [k.id]: r.ok ? t.saved : t.badKey })); if (r.ok) onSaved(); }).catch(() => setMsg((m) => ({ ...m, [k.id]: t.offline })));
  return (
    <div className="ws-veil" onClick={onClose}>
      <div className="ws-card" style={{ maxWidth: 520, width: "100%" }} onClick={(e) => e.stopPropagation()}>
        <h1 className="ws-h1">{t.need}</h1><p className="ws-sub">{t.needSub}</p>
        {keys.map((k) => (
          <div key={k.id} style={{ borderTop: `1px solid ${P.line}`, padding: "14px 0" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <b>{fa ? k.fa : k.name}</b><a className="ws-ghost" href={k.get} target="_blank" rel="noopener noreferrer">{t.get} ↗</a>
            </div>
            <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
              <input className="ws-input" type="password" autoComplete="off" placeholder={t.paste} value={val[k.id] || ""} onChange={(e) => setVal((v) => ({ ...v, [k.id]: e.target.value }))} style={{ padding: "10px 12px" }} />
              <button className="ws-btn" onClick={() => save(k)} disabled={(val[k.id] || "").length < 8}>{t.save}</button>
            </div>
            {msg[k.id] && <div style={{ color: P.muted, fontSize: 13, marginTop: 6 }}>{msg[k.id]}</div>}
          </div>))}
        <div style={{ textAlign: "end", marginTop: 8 }}><button className="ws-ghost" onClick={onClose}>{t.close}</button></div>
      </div>
    </div>);
}

function AreaCards({ t, fa, data, areas, ids }) {
  return (
    <div className="ws-grid">
      {areas.filter((a) => ids.includes(a.id)).map((a) => (
        <div key={a.id} className="ws-card">
          <div style={{ fontSize: 26 }}>{a.icon}</div>
          <div style={{ fontWeight: 700, margin: "8px 0 4px" }}>{a.label}</div>
          <div dir="auto" style={{ color: P.muted, fontSize: 13, minHeight: 36 }}>{a.status || (data && data[a.id] && (fa ? data[a.id].action_fa : data[a.id].action_en)) || ""}</div>
          <button className="ws-ghost" style={{ marginTop: 12 }} onClick={a.onOpen}>{t.open}</button>
        </div>))}
    </div>);
}

function Property({ t, fa, os }) {
  const p = os.property, l = os.listings;
  if (!p && !l) return <div className="ws-card">{t.noData}</div>;
  return (
    <div style={{ display: "grid", gap: 16 }}>
      {p && <div className="ws-card"><div style={{ color: P.muted, fontSize: 13 }}>{p.source} · {p.month} · {ago(p.generated_at, fa)}</div>
        <div className="ws-grid" style={{ marginTop: 12 }}>{(p.rows || []).map((r, i) => <div key={i} style={{ padding: 10, border: `1px solid ${P.line}`, borderRadius: 10 }}>
          <b>{r.borough}</b>{r.terraced_within_budget && <span style={{ color: P.ok, fontSize: 12 }}> · {t.within}</span>}</div>)}</div></div>}
      {l && (l.links || []).length > 0 && <div className="ws-card"><b>{t.listings}</b> <span style={{ color: P.muted, fontSize: 13 }}>{ago(l.generated_at, fa)}</span>
        {(l.links || []).map((x, i) => <div key={i} style={{ marginTop: 8 }}><a href={x.url} target="_blank" rel="noopener noreferrer" style={{ color: P.accent }}>{x.title}</a> <span style={{ color: P.muted, fontSize: 13 }}>{x.borough} · {x.site}</span></div>)}</div>}
    </div>);
}

export default function Workspace({ lang, setLang, data, unreachable, lastAction, areas, onOpenChat, onOpenAgents }) {
  const fa = lang === "fa"; const t = L[lang] || L.en;
  const [tab, setTab] = useRemembered("ws.tab", "home");
  useEffect(() => { if (window.location.hash === "#connections") setTab("connections"); }, []);
  const [llm, setLlm] = useState(null); const [energy, setEnergy] = useState(null); const [have, setHave] = useState({}); const [setup, setSetup] = useState(false);
  const asked = useRef(false);
  const loadKeys = () => KEYS.forEach((k) => fetch(k.api).then((r) => r.json()).then((j) => setHave((h) => ({ ...h, [k.id]: !!j.set }))).catch(() => {}));
  useEffect(() => {
    const tick = () => fetch("/api/system_health").then((r) => r.json()).then((j) => setLlm(!!(j.checks && j.checks.local_ai && j.checks.local_ai.ok))).catch(() => setLlm(false));
    tick(); loadKeys(); fetch("/api/settings/energy").then((r) => r.json()).then((j) => setEnergy(j.level)).catch(() => {});
    const i = setInterval(tick, 60000); return () => clearInterval(i);
  }, []);
  const missing = KEYS.filter((k) => have[k.id] === false);
  useEffect(() => { if (!asked.current && missing.length && Object.keys(have).length === KEYS.length) { asked.current = true; try { if (!window.sessionStorage.getItem("apex.setupSeen")) { window.sessionStorage.setItem("apex.setupSeen", "1"); setSetup(true); } } catch { /* private mode */ } } }, [have, missing.length]);
  const setLevel = (n) => fetch("/api/settings/energy", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ level: n }) }).then((r) => r.json()).then((j) => setEnergy(j.level)).catch(() => {});
  const os = (data && data.os) || {}; const b = data && data.budget;
  const agents = os.cycle && os.cycle.agents;
  const nav = [["home", "🏠", t.home], ["studio", "🎬", t.studio], ["finance", "💷", t.finance], ["dating", "💬", t.dating], ["property", "🏡", t.property], ["agents", "🛰️", t.agents], ["money", "💰", t.money], ["connections", "🔌", t.conn], ["all", "🗂️", t.all]];
  const studio = <VideoStudio t={t} fa={fa} film={os.studio} hasVoice={!!have.openai} />;
  return (
    <div className="ws" dir={fa ? "rtl" : "ltr"}>
      <style>{css}</style>
      <aside className="ws-side">
        <div className="ws-brand">APEX</div>
        {nav.map(([id, icon, label]) => <button key={id} className={"ws-nav" + (tab === id ? " on" : "")} onClick={() => setTab(id)}><span>{icon}</span>{label}</button>)}
        <div style={{ flex: 1 }} />
        <button className="ws-nav" onClick={onOpenChat}><span>🎙️</span>{t.chat}</button>
        <button className="ws-nav" onClick={() => setLang(fa ? "en" : "fa")}><span>🌐</span>{fa ? "English" : "فارسی"}</button>
      </aside>
      <div className="ws-main">
        <header className="ws-top">
          <span className="ws-pill"><span className="ws-dot" style={{ background: llm ? P.ok : llm === null ? P.idle : P.wait }} />{llm === false ? t.llmOff : t.llmOn}</span>
          {b && <span className="ws-pill">{t.budget}: £{(b.spent_pence / 100).toFixed(2)} / £{(b.cap_pence / 100).toFixed(0)}</span>}
          <span className="ws-pill">{t.energy}: {[1, 2, 3, 4, 5].map((n) => <button key={n} onClick={() => setLevel(n)} aria-label={`${t.energy} ${n}`} style={{ width: 22, height: 22, borderRadius: 6, border: 0, cursor: "pointer", fontSize: 12, fontWeight: 700,
            background: energy === n ? P.accent : "#1a2540", color: energy === n ? "#06101f" : P.muted }}>{n}</button>)}</span>
          <span style={{ flex: 1 }} />
          {missing.length > 0 && <button className="ws-pill" style={{ cursor: "pointer", borderColor: "#5a4a16", color: "#f3dfa0" }} onClick={() => setSetup(true)}>{t.setup}: {missing.length}</button>}
        </header>
        <div className="ws-body">
          {unreachable && <div className="ws-pad" style={{ paddingBottom: 0 }}><div className="ws-note">{t.offline}</div></div>}
          <Guard name={tab} fa={fa}>
          {tab === "all" ? <FocusHome lang={lang} setLang={setLang} data={data} unreachable={unreachable} lastAction={lastAction} areas={areas} onOpenChat={onOpenChat} onOpenAgents={onOpenAgents} />
            : <div className="ws-pad" style={{ display: "grid", gap: 18 }}>
                {tab === "home" && <>{studio}<Agents t={t} fa={fa} agents={(agents || []).filter((a) => a.state === "PENDING_APPROVAL" || a.state.startsWith("BLOCKED"))} /></>}
                {tab === "studio" && studio}
                {tab === "finance" && <AreaCards t={t} fa={fa} data={data} areas={areas} ids={["finance", "banking", "plan"]} />}
                {tab === "dating" && <AreaCards t={t} fa={fa} data={data} areas={areas} ids={["dating", "life"]} />}
                {tab === "property" && <Property t={t} fa={fa} os={os} />}
                {tab === "agents" && <Agents t={t} fa={fa} agents={agents} />}
                {tab === "money" && <Money t={t} fa={fa} os={os} />}
                {tab === "connections" && <Connections t={t} fa={fa} />}
              </div>}
          </Guard>
        </div>
      </div>
      {setup && <Setup t={t} fa={fa} keys={missing.length ? missing : KEYS} onSaved={loadKeys} onClose={() => setSetup(false)} />}
    </div>);
}
