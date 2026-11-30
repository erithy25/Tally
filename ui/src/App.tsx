import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, api } from "./api";
import { Karte } from "./Karte";
import type { Freigabe, LogEntry, Robot, SiteMap, Task, Zustand } from "./types";

const POLL_MS = 500;
const TEMPI = [1, 5, 20] as const;

function message(error: unknown): string {
  return error instanceof ApiError ? error.message : "Unerwarteter Fehler.";
}

function useLeitstand() {
  const [karte, setKarte] = useState<SiteMap | null>(null);
  const [zustand, setZustand] = useState<Zustand | null>(null);
  const [verbindung, setVerbindung] = useState<string | null>(null);

  const laden = useCallback(async () => {
    try {
      setZustand(await api.zustand());
      setVerbindung(null);
    } catch (error) {
      setVerbindung(message(error));
    }
  }, []);

  useEffect(() => {
    let stopped = false;
    api
      .karte()
      .then((data) => {
        if (!stopped) setKarte(data);
      })
      .catch((error: unknown) => setVerbindung(message(error)));
    void laden();
    const timer = window.setInterval(() => void laden(), POLL_MS);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [laden]);

  return { karte, zustand, verbindung, laden };
}

function Kopf({ zustand, onChange }: { zustand: Zustand; onChange: () => void }) {
  const [fehler, setFehler] = useState<string | null>(null);
  const tempo = async (change: { faktor?: number; pausiert?: boolean }) => {
    try {
      await api.tempo(change);
      setFehler(null);
      onChange();
    } catch (error) {
      setFehler(message(error));
    }
  };
  return (
    <header className="kopf">
      <h1>Tally</h1>
      <span className="untertitel">Leitstand · Simulation</span>
      <span className="uhr" data-testid="uhr">
        {zustand.zeit} Uhr
      </span>
      <div className="tempo" role="group" aria-label="Tempo">
        <button
          type="button"
          className={zustand.pausiert ? "aktiv" : ""}
          onClick={() => void tempo({ pausiert: !zustand.pausiert })}
        >
          {zustand.pausiert ? "Weiter" : "Pause"}
        </button>
        {TEMPI.map((faktor) => (
          <button
            key={faktor}
            type="button"
            className={!zustand.pausiert && zustand.tempo === faktor ? "aktiv" : ""}
            onClick={() => void tempo({ faktor, pausiert: false })}
          >
            {faktor}×
          </button>
        ))}
      </div>
      {fehler && <span className="fehler">{fehler}</span>}
    </header>
  );
}

function ZielEingabe({ zustand, onChange }: { zustand: Zustand; onChange: () => void }) {
  const [text, setText] = useState("");
  const [fehler, setFehler] = useState<string | null>(null);
  const arbeitet = zustand.planung.status === "arbeitet";
  const senden = async (event: FormEvent) => {
    event.preventDefault();
    if (!text.trim() || arbeitet) return;
    try {
      await api.ziel(text);
      setText("");
      setFehler(null);
      onChange();
    } catch (error) {
      setFehler(message(error));
    }
  };
  return (
    <section className="karte-box ziel">
      <h2>Ziel eingeben</h2>
      <form onSubmit={(event) => void senden(event)}>
        <input
          type="text"
          value={text}
          maxLength={500}
          placeholder="z. B. Halle 2 bis heute Abend leer räumen"
          aria-label="Ziel in normaler Sprache"
          data-testid="ziel-eingabe"
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" disabled={!text.trim() || arbeitet} data-testid="ziel-senden">
          Übergeben
        </button>
      </form>
      <p className={`planung planung-${zustand.planung.status}`} data-testid="planung">
        {fehler ??
          (zustand.planung.status === "bereit" && !zustand.planung.meldung
            ? zustand.modell
              ? `Sprachmodell ${zustand.modell} bereit.`
              : "Kein Sprachmodell eingerichtet."
            : `${zustand.planung.text ? `„${zustand.planung.text}“: ` : ""}${zustand.planung.meldung}`)}
      </p>
    </section>
  );
}

function Erlaubnis({ freigaben, onChange }: { freigaben: Freigabe[]; onChange: () => void }) {
  const [fehler, setFehler] = useState<string | null>(null);
  const offen = freigaben.filter((freigabe) => freigabe.status === "offen");
  const antworten = async (id: string, erteilt: boolean) => {
    try {
      await api.erlaubnis(id, erteilt, "Leitstand");
      setFehler(null);
      onChange();
    } catch (error) {
      setFehler(message(error));
    }
  };
  if (offen.length === 0 && !fehler) return null;
  return (
    <section className="karte-box erlaubnis" data-testid="erlaubnis">
      <h2>Erlaubnis nötig</h2>
      {fehler && <p className="fehler">{fehler}</p>}
      {offen.map((freigabe) => (
        <div key={freigabe.id} className="anfrage" data-testid={`anfrage-${freigabe.id}`}>
          <p>
            <strong>{freigabe.text}</strong> ({freigabe.tasks.join(", ")})
          </p>
          <p className="grund">Weil {freigabe.grund}.</p>
          <div className="knoepfe">
            <button type="button" className="ja" onClick={() => void antworten(freigabe.id, true)}>
              Erlauben
            </button>
            <button type="button" className="nein" onClick={() => void antworten(freigabe.id, false)}>
              Verweigern
            </button>
          </div>
        </div>
      ))}
    </section>
  );
}

function Aufgaben({ tasks, robots }: { tasks: Task[]; robots: Robot[] }) {
  const names = useMemo(() => new Map(robots.map((robot) => [robot.id, robot.name])), [robots]);
  const done = tasks.filter((task) => task.status === "erledigt").length;
  return (
    <section className="karte-box aufgaben">
      <h2>
        Aufgaben{" "}
        <span className="zahl" data-testid="aufgaben-zahl">
          {tasks.length === 0 ? "keine" : `${done} von ${tasks.length} erledigt`}
        </span>
      </h2>
      {tasks.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Nr.</th>
              <th>Aufgabe</th>
              <th>Stand</th>
              <th>Roboter</th>
            </tr>
          </thead>
          <tbody>
            {tasks.map((task) => (
              <tr key={task.id} data-testid="aufgabe" data-status={task.status} title={task.note ?? undefined}>
                <td>{task.id}</td>
                <td>{task.title}</td>
                <td>
                  <span className={`stand stand-${task.status.replaceAll(" ", "-")}`}>{task.status}</span>
                </td>
                <td>{task.robot ? (names.get(task.robot) ?? task.robot) : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Logbuch({ entries, total }: { entries: LogEntry[]; total: number }) {
  const [nurEntscheidungen, setNurEntscheidungen] = useState(false);
  const shown = useMemo(
    () => [...entries].reverse().filter((entry) => !nurEntscheidungen || entry.art === "Entscheidung"),
    [entries, nurEntscheidungen],
  );
  return (
    <section className="karte-box logbuch">
      <h2>
        Logbuch <span className="zahl">{total} Einträge</span>
        <label className="filter">
          <input
            type="checkbox"
            checked={nurEntscheidungen}
            onChange={(event) => setNurEntscheidungen(event.target.checked)}
          />
          nur Entscheidungen
        </label>
      </h2>
      <ol data-testid="logbuch">
        {shown.map((entry) => (
          <li key={entry.seq} data-kind={entry.kind} className={`eintrag eintrag-${entry.art}`}>
            <span className="zeit">{entry.zeit}</span>
            <span className={`art art-${entry.kind}`}>{entry.kind}</span>
            <span className="satz">{entry.satz}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Flotte({ zustand, onChange }: { zustand: Zustand; onChange: () => void }) {
  const [fehler, setFehler] = useState<string | null>(null);
  const ausfall = async (robot: Robot, art: "silent" | "fatal") => {
    try {
      await api.ausfall(robot.id, art);
      setFehler(null);
      onChange();
    } catch (error) {
      setFehler(message(error));
    }
  };
  return (
    <section className="karte-box flotte">
      <h2>Roboter und Menschen</h2>
      {fehler && <p className="fehler">{fehler}</p>}
      <ul>
        {zustand.robots.map((robot) => (
          <li key={robot.id} data-testid={`zeile-${robot.id}`}>
            <span className={`punkt punkt-${robot.status}`} />
            <span className="name">{robot.name}</span>
            <span className="tun">{robot.activity}</span>
            {robot.status !== "ausgefallen" && (
              <span className="ausfall">
                <button
                  type="button"
                  title="Zum Vorführen: Der Roboter fällt stumm aus. Der Einsatzleiter erfährt davon nichts."
                  data-testid={`ausfall-${robot.id}`}
                  onClick={() => void ausfall(robot, "silent")}
                >
                  Ausfall
                </button>
              </span>
            )}
          </li>
        ))}
        {zustand.humans.map((human) => (
          <li key={human.id}>
            <span className="punkt punkt-mensch" />
            <span className="name">{human.name ?? human.id}</span>
            <span className="tun">{human.activity ?? ""}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function App() {
  const { karte, zustand, verbindung, laden } = useLeitstand();
  if (karte === null || zustand === null) {
    return <p className="laden">{verbindung ?? "Verbinde mit dem Einsatzleiter …"}</p>;
  }
  const refresh = () => void laden();
  return (
    <div className="seite">
      <Kopf zustand={zustand} onChange={refresh} />
      {verbindung && <p className="banner">{verbindung} Die Anzeige ist eingefroren.</p>}
      <main>
        <div className="links">
          <section className="karte-box">
            <Karte karte={karte} zustand={zustand} />
            <p className="legende">
              <span className="punkt punkt-arbeitet" /> arbeitet <span className="punkt punkt-wartet" /> wartet{" "}
              <span className="punkt punkt-frei" /> frei <span className="punkt punkt-parkt" /> fährt zum Parkplatz{" "}
              <span className="punkt punkt-ausgefallen" /> ausgefallen <span className="punkt punkt-mensch" /> Mensch ·
              ✕ gesperrter Knoten · Die Karte zeigt, was der Einsatzleiter aus Meldungen weiß.
            </p>
          </section>
          <Flotte zustand={zustand} onChange={refresh} />
        </div>
        <div className="rechts">
          <ZielEingabe zustand={zustand} onChange={refresh} />
          <Erlaubnis freigaben={zustand.freigaben} onChange={refresh} />
          <Aufgaben tasks={zustand.tasks} robots={zustand.robots} />
          <Logbuch entries={zustand.logbook} total={zustand.logbookTotal} />
        </div>
      </main>
    </div>
  );
}
