// Unified workspace shell: sidebar, status bar and one main area. It only arranges and presents what the server
// already reports; every state shown here (agent state, film stage, key present or not) is read from the API.
import { useEffect, useRef, useState } from "react";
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
  fa: { home: "خانه", studio: "استودیوی ویدیو", finance: "مالی", dating: "روابط", property: "ملک", agents: "عامل‌ها", all: "همه‌چیز", chat: "گفتگو و آواتار",
        llmOn: "مدل محلی: روشن", llmOff: "مدل محلی: خاموش", budget: "بودجه", energy: "انرژی", setup: "راه‌اندازی",
        vTitle: "ویدیوی بعدی‌ات دربارهٔ چیست؟", vSub: "یک جمله بنویس؛ فیلم کوتاه عمودی ساخته می‌شود.", make: "بساز", queued: "در صف", writing: "در حال نوشتن متن و ساخت فیلم", done: "آماده است",
        download: "دانلود MP4", silent: "صدا: غیرفعال (ویدیوی بی‌صدا قابل دانلود است)", voiceOn: "صدا: فعال", held: "ساخته نشد", notPublished: "هنوز منتشر نشده: حساب انتشاری وصل نیست.",
        last: "آخرین فیلم", open: "باز کن", within: "در بودجه", listings: "آگهی‌های تازه", noData: "هنوز داده‌ای نیست.", lastRun: "آخرین اجرا", never: "هرگز",
        need: "راه‌اندازی لازم است", needSub: "این بخش‌ها تا وقتی کلید خودت را وارد نکنی خاموش می‌مانند. بقیهٔ سیستم کار می‌کند.", get: "گرفتن کلید", paste: "کلید را اینجا بچسبان", save: "ذخیره", close: "بستن", saved: "ذخیره شد", badKey: "کلید معتبر نیست",
        offline: "ارتباط با سرور برقرار نیست؛ دوباره تلاش می‌شود." },
  en: { home: "Home", studio: "Video Studio", finance: "Finance", dating: "Dating", property: "Property", agents: "Agent Swarm", all: "Everything", chat: "Chat & avatar",
        llmOn: "Local LLM: Online", llmOff: "Local LLM: Offline", budget: "Budget", energy: "Energy", setup: "Setup",
        vTitle: "What is your video about?", vSub: "One sentence in; a short vertical film out.", make: "Make video", queued: "Queued", writing: "Writing the script and rendering", done: "Ready",
        download: "Download MP4", silent: "Voice: Disabled (Downloadable silent video available)", voiceOn: "Voice: Enabled", held: "Not made", notPublished: "Not published yet: no publishing account is connected.",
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

const STAGE_FA = { SCOUT: "جست‌وجو", BRAIN: "نوشتن", CRITIC: "منتقد", STUDIO: "استودیو", QC: "کنترل نهایی" };
const STAGE_EN = { SCOUT: "Scouting", BRAIN: "Reasoning", CRITIC: "Critic", STUDIO: "Studio", QC: "Output check" };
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
              <div style={{ marginTop: 12, color: P.muted, fontSize: 13 }}>{t.notPublished}</div>
            </>) : <div className="ws-note">{t.held}: {film.hold_code || film.status}</div>}
          </div>
        </div>)}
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
  const nav = [["home", "🏠", t.home], ["studio", "🎬", t.studio], ["finance", "💷", t.finance], ["dating", "💬", t.dating], ["property", "🏡", t.property], ["agents", "🛰️", t.agents], ["all", "🗂️", t.all]];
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
          {tab === "all" ? <FocusHome lang={lang} setLang={setLang} data={data} unreachable={unreachable} lastAction={lastAction} areas={areas} onOpenChat={onOpenChat} onOpenAgents={onOpenAgents} />
            : <div className="ws-pad" style={{ display: "grid", gap: 18 }}>
                {tab === "home" && <>{studio}<Agents t={t} fa={fa} agents={(agents || []).filter((a) => a.state === "PENDING_APPROVAL" || a.state.startsWith("BLOCKED"))} /></>}
                {tab === "studio" && studio}
                {tab === "finance" && <AreaCards t={t} fa={fa} data={data} areas={areas} ids={["finance", "banking", "plan"]} />}
                {tab === "dating" && <AreaCards t={t} fa={fa} data={data} areas={areas} ids={["dating", "life"]} />}
                {tab === "property" && <Property t={t} fa={fa} os={os} />}
                {tab === "agents" && <Agents t={t} fa={fa} agents={agents} />}
              </div>}
        </div>
      </div>
      {setup && <Setup t={t} fa={fa} keys={missing.length ? missing : KEYS} onSaved={loadKeys} onClose={() => setSetup(false)} />}
    </div>);
}
