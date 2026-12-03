import { useCallback, useEffect, useState } from "react";
import { api, getToken, setToken, TOKENS, type Json } from "./api";
import { Today } from "./screens/Today";
import { Animals, AnimalDetail } from "./screens/Animals";
import { SignalDetail } from "./screens/Signal";
import { Tasks, TaskDetail } from "./screens/Tasks";
import { Sources, ImportDetail } from "./screens/Sources";
import { Questions } from "./screens/Questions";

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

  const parts = hash.replace(/^#\//, "").split("/");
  const route = parts[0];
  const id = parts[1];
  const ctx: Ctx = { me, refresh: load };

  let screen;
  if (!me) screen = <p className="muted">{err ? `Fout: ${err}` : "Laden…"}</p>;
  else if (route === "koeien") screen = <Animals />;
  else if (route === "koe") screen = <AnimalDetail id={id} ctx={ctx} />;
  else if (route === "signaal") screen = <SignalDetail id={id} ctx={ctx} />;
  else if (route === "taken") screen = <Tasks />;
  else if (route === "taak") screen = <TaskDetail id={id} ctx={ctx} />;
  else if (route === "bronnen") screen = <Sources ctx={ctx} />;
  else if (route === "import") screen = <ImportDetail id={id} />;
  else if (route === "vragen") screen = <Questions />;
  else screen = <Today ctx={ctx} />;

  const tab = (r: string, label: string, also: string[] = []) => (
    <a href={`#/${r}`} className={route === r || also.includes(route) || (r === "vandaag" && !route) ? "active" : ""}>
      {label}
    </a>
  );

  return (
    <div className="app">
      <header className="top">
        <div>
          <strong>Boerderijbrein</strong>
          <span className="badge demo" title="Alle dieren, aantallen en gebeurtenissen zijn verzonnen">SYNTHETISCHE DEMO</span>
        </div>
        <select
          aria-label="Gebruiker"
          value={token}
          onChange={(e) => {
            setToken(e.target.value);
            setTok(e.target.value);
            window.location.hash = "#/vandaag";
          }}
        >
          {TOKENS.map((t) => (
            <option key={t.token} value={t.token}>
              {t.label}
            </option>
          ))}
        </select>
      </header>
      {me && (
        <div className="subbar">
          {me.farm_name ?? me.user.farm_name} · {me.user.name} · demoklok {new Date(me.now).toLocaleString("nl-NL", { timeZone: "Europe/Amsterdam" })}
          {" · "}taalmodel: {me.llm === "off" ? "uit" : me.llm}
        </div>
      )}
      <main>{screen}</main>
      <nav className="bottom">
        {tab("vandaag", "Vandaag", ["signaal", "vragen"])}
        {tab("koeien", "Koeien", ["koe"])}
        {tab("taken", "Taken", ["taak"])}
        {tab("bronnen", "Gegevensbronnen", ["import"])}
      </nav>
    </div>
  );
}
