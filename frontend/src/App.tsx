import { useCallback, useEffect, useState } from "react";
import { api, getToken, OFFLINE, setToken, TOKENS, type Json } from "./api";
import { resetOffline } from "./offline";
import { Today } from "./screens/Today";
import { Animals, AnimalDetail } from "./screens/Animals";
import { SignalDetail } from "./screens/Signal";
import { Tasks, TaskDetail } from "./screens/Tasks";
import { Sources, ImportDetail } from "./screens/Sources";
import { Energy } from "./screens/Energy";
import { Questions } from "./screens/Questions";
import { Icon } from "./components";

function useHash(): string {
  const [hash, setHash] = useState(window.location.hash || "#/vandaag");
  useEffect(() => {
    const on = () => {
      setHash(window.location.hash || "#/vandaag");
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

export type Ctx = { me: Json; refresh: () => void };

export default function App() {
  const hash = useHash();
  const [me, setMe] = useState<Json>(null);
  const [err, setErr] = useState<string | null>(null);
  const [token, setTok] = useState(getToken());

  const load = useCallback(() => {
    api("/me").then(setMe).catch((e) => setErr(e.message));
  }, []);
  useEffect(load, [load, token]);

  const [urgent, setUrgent] = useState(0);
  useEffect(() => {
    if (!me) return;
    api("/today").then((d) => setUrgent(d.urgent.length)).catch(() => {});
  }, [me, hash]);

  const parts = hash.replace(/^#\//, "").split("/");
  const route = parts[0];
  const id = parts[1];
  const ctx: Ctx = { me, refresh: load };

  let screen;
  if (!me) screen = <p className="muted">{err ? `Fout: ${err}` : OFFLINE ? "Demo laden…" : "Laden…"}</p>;
  else if (route === "koeien") screen = <Animals />;
  else if (route === "koe") screen = <AnimalDetail id={id} ctx={ctx} />;
  else if (route === "signaal") screen = <SignalDetail id={id} ctx={ctx} />;
  else if (route === "taken") screen = <Tasks />;
  else if (route === "taak") screen = <TaskDetail id={id} ctx={ctx} />;
  else if (route === "energie") screen = <Energy />;
  else if (route === "bronnen") screen = <Sources ctx={ctx} />;
  else if (route === "import") screen = <ImportDetail id={id} />;
  else if (route === "vragen") screen = <Questions />;
  else screen = <Today ctx={ctx} />;

  const detail = ["koe", "signaal", "taak", "import", "vragen"].includes(route);
  const tab = (r: string, label: string, icon: string, also: string[] = [], pip = 0) => (
    <a href={`#/${r}`} className={route === r || also.includes(route) || (r === "vandaag" && !route) ? "active" : ""}>
      <Icon name={icon} />
      {label}
      {pip > 0 && <span className="pip" aria-label={`${pip} urgent`}>{pip}</span>}
    </a>
  );

  return (
    <div className="app">
      <header className="top">
        {detail && (
          <button className="back" aria-label="Terug" onClick={() => (history.length > 1 ? history.back() : (window.location.hash = "#/vandaag"))}>
            <Icon name="back" />
          </button>
        )}
        <a className="brand" href="#/vandaag">
          {!detail && <span className="logo"><Icon name="leaf" size={20} /></span>}
          <span>
            <strong>Boerderijbrein</strong>
            <small>{me ? String(me.farm_name ?? me.user.farm_name).split(" — ")[0] : "Laden…"}</small>
          </span>
        </a>
        <span className="who">
          <select
            aria-label="Gebruiker"
            value={token}
            onChange={(e) => {
              setToken(e.target.value);
              setTok(e.target.value);
              window.location.hash = "#/vandaag";
            }}
          >
            {TOKENS.filter((t) => !OFFLINE || t.token === "demo-eigenaar").map((t) => (
              <option key={t.token} value={t.token}>
                {t.label}
              </option>
            ))}
          </select>
        </span>
      </header>
      {me && (
        <div className="demo-strip" title="Alle dieren, aantallen en gebeurtenissen zijn verzonnen">
          <span>{OFFLINE ? "Mobiele demo — verzonnen gegevens, opgenomen antwoorden" : "Synthetische demo — verzonnen gegevens"}</span>
          <span>
            demoklok {new Date(me.now).toLocaleString("nl-NL", { timeZone: "Europe/Amsterdam", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
            {" · "}taalmodel {me.llm === "off" ? "uit" : me.llm}
            {OFFLINE && (
              <>
                {" · "}
                <button className="link" style={{ color: "inherit", margin: 0 }} onClick={() => { resetOffline(); window.location.hash = "#/vandaag"; window.location.reload(); }}>opnieuw beginnen</button>
              </>
            )}
          </span>
        </div>
      )}
      <main>{screen}</main>
      <nav className="bottom" aria-label="Hoofdmenu">
        {tab("vandaag", "Vandaag", "sun", ["signaal", "vragen"], urgent)}
        {tab("koeien", "Koeien", "cow", ["koe"])}
        {tab("taken", "Taken", "check", ["taak"])}
        {tab("energie", "Energie", "bolt")}
        {tab("bronnen", "Bronnen", "db", ["import"])}
      </nav>
    </div>
  );
}
