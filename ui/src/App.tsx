import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, api } from "./api";
import { Karte } from "./Karte";
import type { Antwort, Freigabe, Human, LogEntry, MenschAufgabe, Robot, SiteMap, Task, Zustand } from "./types";

const POLL_MS = 500;
const TEMPI = [1, 5, 20] as const;

/** Everyday words for the kinds of logbook entries (the stored logbook keeps its own names). */
const ART_WORT: Record<string, string> = {
  Ziel: "Ziel",
  Zuteilung: "Aufgabe vergeben",
  Neuvergabe: "Neu vergeben",
  Ausfall: "Ausfall",
  Sperrung: "Stelle gesperrt",
  Umleitung: "Anderer Weg",
  Parken: "Parken",
  Meldung: "Hilfe nötig",
  "Aufgabe an Mensch": "Aufgabe für Mensch",
  Rückzug: "Zurückgezogen",
  Anfrage: "Erlaubnis gefragt",
  Rückfrage: "Rückfrage",
  Erlaubnis: "Erlaubnis",
  Antwort: "Antwort",
  Erledigt: "Erledigt",
  Beobachtung: "Hinweis",
};

/** What a stranger needs first. Closed spots, other ways and parking are under "Alles". */
const WICHTIG = new Set([
  "Ziel",
  "Zuteilung",
  "Neuvergabe",
  "Ausfall",
  "Meldung",
  "Aufgabe an Mensch",
  "Rückzug",
  "Anfrage",
  "Rückfrage",
  "Erlaubnis",
  "Antwort",
  "Erledigt",
]);

function wichtig(entry: LogEntry): boolean {
  return WICHTIG.has(entry.kind) || (entry.kind === "Beobachtung" && "goal" in entry.data);
}

/** Everyday words for the state of a task. */
const STAND_WORT: Record<string, string> = {
  offen: "wartet",
  zugeteilt: "in Arbeit",
  erledigt: "erledigt",
  blockiert: "braucht Hilfe",
  "wartet auf Erlaubnis": "wartet auf Erlaubnis",
  abgelehnt: "nicht erlaubt",
  "Mensch gefragt": "Mensch gefragt",
  "Mensch arbeitet": "Mensch arbeitet",
};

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
      <span className="untertitel">
        Übersicht für Roboter und Menschen ·{" "}
        {zustand.fremde.length > 0 ? "fremder Roboter über MQTT, echte Zeit" : "Simulation"}
      </span>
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
  const laden = zustand.modellLaden;
  const arbeitet = zustand.planung.status === "arbeitet" || laden.status !== "bereit";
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
          disabled={laden.status !== "bereit"}
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" disabled={!text.trim() || arbeitet} data-testid="ziel-senden">
          Übergeben
        </button>
      </form>
      {laden.status === "laedt" && (
        <div className="modell-laden" data-testid="modell-laden">
          <p>
            Das Sprachmodell wird geladen: {Math.round(laden.seit_s)} s von etwa {Math.round(laden.erwartet_s)} s
            (geschätzt). Danach kannst du ein Ziel eingeben.
          </p>
          <div
            className="balken"
            role="progressbar"
            aria-label="Sprachmodell wird geladen (geschätzt)"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(laden.anteil * 100)}
          >
            <span style={{ width: `${Math.round(laden.anteil * 100)}%` }} />
          </div>
          {laden.meldung && <p className="fehler">{laden.meldung}</p>}
        </div>
      )}
      {laden.status === "fehler" && (
        <p className="fehler" data-testid="modell-fehler">
          {laden.meldung}
        </p>
      )}
      <p className={`planung planung-${zustand.planung.status}`} data-testid="planung" hidden={laden.status !== "bereit"}>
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

/** What the person is doing about the task right now, in one line. */
function standDerAufgabe(aufgabe: MenschAufgabe, mensch: Human | undefined): string {
  const name = aufgabe.menschName ?? "jemand";
  if (aufgabe.status === "sucht") return "Es wird ein freier Mensch gesucht.";
  if (aufgabe.status === "gefragt") return `Wartet auf die Antwort von ${name}.`;
  const phase = mensch?.aufgabe?.taskId === aufgabe.task ? mensch.aufgabe.phase : "";
  if (phase === "abgestellt") return `${name} hat ${aufgabe.kiste} abgestellt. Bitte „Erledigt“ bestätigen.`;
  return mensch?.activity ? `${name} ${mensch.activity}.` : `${name} ist unterwegs.`;
}

function MenschenAufgaben({ zustand, onChange }: { zustand: Zustand; onChange: () => void }) {
  const [fehler, setFehler] = useState<string | null>(null);
  const offen = zustand.menschAufgaben.filter(
    (aufgabe) => aufgabe.status === "sucht" || aufgabe.status === "gefragt" || aufgabe.status === "arbeitet",
  );
  const antworten = async (aufgabe: MenschAufgabe, antwort: Antwort) => {
    if (aufgabe.mensch === null) return;
    try {
      await api.aufgabe(aufgabe.task, aufgabe.mensch, antwort);
      setFehler(null);
      onChange();
    } catch (error) {
      setFehler(message(error));
    }
  };
  if (offen.length === 0 && !fehler) return null;
  const amBildschirm = zustand.menschen === "bildschirm";
  return (
    <section className="karte-box menschen-aufgaben" data-testid="menschen-aufgaben">
      <h2>Aufgaben für Menschen</h2>
      {zustand.hinweis && <p className="hinweis">{zustand.hinweis}</p>}
      {fehler && <p className="fehler">{fehler}</p>}
      {offen.map((aufgabe) => {
        const mensch = zustand.humans.find((human) => human.id === aufgabe.mensch);
        const phase = mensch?.aufgabe?.taskId === aufgabe.task ? mensch.aufgabe.phase : "";
        return (
          <div
            key={aufgabe.task}
            className="anfrage"
            data-testid={`mensch-aufgabe-${aufgabe.task}`}
            data-status={aufgabe.status}
            data-mensch={aufgabe.mensch ?? ""}
            data-phase={phase}
          >
            <p className="anleitung">
              <strong>{aufgabe.anleitung || `${aufgabe.kiste} muss von einem Menschen geholt werden.`}</strong>
            </p>
            <p className="grund" data-testid={`mensch-stand-${aufgabe.task}`}>
              {standDerAufgabe(aufgabe, mensch)}
            </p>
            {amBildschirm && aufgabe.status === "gefragt" && (
              <div className="knoepfe">
                <button type="button" className="ja" onClick={() => void antworten(aufgabe, "angenommen")}>
                  Angenommen
                </button>
                <button type="button" className="nein" onClick={() => void antworten(aufgabe, "geht_nicht")}>
                  Geht nicht
                </button>
              </div>
            )}
            {amBildschirm && aufgabe.status === "arbeitet" && (
              <div className="knoepfe">
                <button
                  type="button"
                  className="ja"
                  disabled={phase !== "abgestellt"}
                  title={phase !== "abgestellt" ? "Geht erst, wenn die Kiste abgestellt ist." : undefined}
                  onClick={() => void antworten(aufgabe, "erledigt")}
                >
                  Erledigt
                </button>
                <button
                  type="button"
                  className="nein"
                  disabled={phase === "traegt" || phase === "abgestellt"}
                  title={
                    phase === "traegt" || phase === "abgestellt"
                      ? "Die Kiste ist schon in der Hand: bitte abstellen und „Erledigt“ melden."
                      : undefined
                  }
                  onClick={() => void antworten(aufgabe, "geht_nicht")}
                >
                  Geht nicht
                </button>
              </div>
            )}
            {!amBildschirm && <p className="grund">Die simulierten Menschen antworten selbst.</p>}
          </div>
        );
      })}
    </section>
  );
}

function Aufgaben({ tasks, robots, humans }: { tasks: Task[]; robots: Robot[]; humans: Human[] }) {
  const names = useMemo(
    () =>
      new Map([
        ...robots.map((robot): [string, string] => [robot.id, robot.name]),
        ...humans.map((human): [string, string] => [human.id, human.name ?? human.id]),
      ]),
    [robots, humans],
  );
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
              <th>Wer</th>
            </tr>
          </thead>
          <tbody>
            {tasks.map((task) => (
              <tr
                key={task.id}
                data-testid="aufgabe"
                data-id={task.id}
                data-status={task.status}
                title={task.note ?? undefined}
              >
                <td>{task.id}</td>
                <td>{task.title}</td>
                <td>
                  <span className={`stand stand-${task.status.replaceAll(" ", "-")}`}>
                    {STAND_WORT[task.status] ?? task.status}
                  </span>
                </td>
                <td>{(task.robot ?? task.mensch) ? (names.get(task.robot ?? task.mensch ?? "") ?? "–") : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Logbuch({ entries, total }: { entries: LogEntry[]; total: number }) {
  const [alles, setAlles] = useState(false);
  const shown = useMemo(
    () => [...entries].reverse().filter((entry) => alles || wichtig(entry)),
    [entries, alles],
  );
  return (
    <section className="karte-box logbuch">
      <h2>
        Logbuch{" "}
        <span className="zahl">
          {alles ? `${total} Einträge` : `${shown.length} von ${total} Einträgen`} · jede Entscheidung mit Grund
        </span>
        <span className="filter" role="group" aria-label="Ansicht des Logbuchs">
          <button type="button" className={alles ? "" : "aktiv"} onClick={() => setAlles(false)}>
            Das Wichtigste
          </button>
          <button type="button" className={alles ? "aktiv" : ""} data-testid="logbuch-alles" onClick={() => setAlles(true)}>
            Alles
          </button>
        </span>
      </h2>
      <ol data-testid="logbuch" data-ansicht={alles ? "alles" : "wichtig"}>
        {shown.map((entry) => (
          <li key={entry.seq} data-kind={entry.kind} className={`eintrag eintrag-${entry.art}`}>
            <span className="zeit">{entry.zeit}</span>
            <span className={`art art-${entry.kind.replaceAll(" ", "-")}`}>{ART_WORT[entry.kind] ?? entry.kind}</span>
            <span className="satz">{entry.satz}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** One line of the legend: the sign as it looks on the map, and what it means in plain words. */
function Zeichen({ art, children }: { art: string; children: string }) {
  return (
    <li data-eintrag={art}>
      <svg className={`zeichen zeichen-${art}`} viewBox="-3 -3 6 6" aria-hidden="true">
        {art === "mensch" && <path d="M0 -2.2 L2 1.6 L-2 1.6 Z" />}
        {art === "kiste" && <rect x={-1.5} y={-1.5} width={3} height={3} rx={0.4} />}
        {art === "gesperrt" && <path d="M-1.8 -1.8 L1.8 1.8 M-1.8 1.8 L1.8 -1.8" />}
        {(art === "stellplatz" || art === "parkplatz") && <rect x={-2.7} y={-1.6} width={5.4} height={3.2} rx={0.5} />}
        {(art === "fahrweg" || art === "fussweg") && <path d="M-2.8 0 L2.8 0" />}
        {["arbeitet", "wartet", "frei", "parkt", "ausgefallen"].includes(art) && <circle r={2.1} />}
        {art === "ausgefallen" && <path className="kreuz" d="M-0.9 -0.9 L0.9 0.9 M-0.9 0.9 L0.9 -0.9" />}
      </svg>
      <span>{children}</span>
    </li>
  );
}

function Legende() {
  return (
    <section className="karte-box legende" data-testid="legende">
      <h2>Was die Zeichen bedeuten</h2>
      <ul>
        <Zeichen art="arbeitet">Roboter arbeitet</Zeichen>
        <Zeichen art="wartet">Roboter wartet (Weg belegt)</Zeichen>
        <Zeichen art="frei">Roboter ist frei</Zeichen>
        <Zeichen art="parkt">Roboter fährt zum Parkplatz</Zeichen>
        <Zeichen art="ausgefallen">Roboter ist ausgefallen</Zeichen>
        <Zeichen art="mensch">Mensch, mit Namen</Zeichen>
        <Zeichen art="kiste">Kiste</Zeichen>
        <Zeichen art="gesperrt">Gesperrte Stelle</Zeichen>
        <Zeichen art="stellplatz">Stellplatz, z. B. H2-A</Zeichen>
        <Zeichen art="parkplatz">Parkplatz für Roboter</Zeichen>
        <Zeichen art="fahrweg">Fahrweg der Roboter</Zeichen>
        <Zeichen art="fussweg">Fußweg der Menschen</Zeichen>
      </ul>
      <p>
        Im Kreis steht das Kürzel des Roboters (A1 = Atlas 1). Mit der Maus darüberfahren zeigt den vollen Namen
        und was er gerade tut. An einer gesperrten Stelle liegt ein ausgefallener Roboter.
      </p>
    </section>
  );
}

function Einfuehrung() {
  const [offen, setOffen] = useState(true);
  if (!offen) return null;
  return (
    <section className="karte-box einfuehrung" data-testid="einfuehrung">
      <h2>So liest du diesen Bildschirm</h2>
      <ol>
        <li>
          <strong>Links die Karte:</strong> Kreise sind Roboter, Dreiecke sind Menschen, gelbe Quadrate sind Kisten.
        </li>
        <li>
          <strong>Rechts oben das Ziel:</strong> Du schreibst in normaler Sprache, was geschehen soll. Tally macht
          daraus Aufgaben und verteilt sie.
        </li>
        <li>
          <strong>Rechts unten das Logbuch:</strong> jede Entscheidung von Tally als Satz, mit dem Grund nach „weil“.
        </li>
      </ol>
      <button type="button" onClick={() => setOffen(false)}>
        Verstanden
      </button>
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
            <span className="tun">
              {robot.activity}
              {robot.loads.length > 0 && <span className="traegt"> · trägt {robot.loads.join(", ")}</span>}
            </span>
            {robot.status !== "ausgefallen" && !zustand.fremde.includes(robot.id) && (
              <span className="ausfall">
                <button
                  type="button"
                  title="Zum Vorführen: Der Roboter fällt aus, ohne sich zu melden. Tally muss es selbst merken."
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
            <span className="tun">
              {human.activity ?? ""}
              {human.loads.length > 0 && <span className="traegt"> · trägt {human.loads.join(", ")}</span>}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function App() {
  const { karte, zustand, verbindung, laden } = useLeitstand();
  if (karte === null || zustand === null) {
    return <p className="laden">{verbindung ?? "Verbinde mit Tally …"}</p>;
  }
  const refresh = () => void laden();
  return (
    <div className="seite">
      <Kopf zustand={zustand} onChange={refresh} />
      {verbindung && <p className="banner">{verbindung} Die Anzeige ist eingefroren.</p>}
      <main>
        <div className="links">
          <Einfuehrung />
          <section className="karte-box">
            <Karte karte={karte} zustand={zustand} />
          </section>
          <Legende />
          <Flotte zustand={zustand} onChange={refresh} />
        </div>
        <div className="rechts">
          <ZielEingabe zustand={zustand} onChange={refresh} />
          <MenschenAufgaben zustand={zustand} onChange={refresh} />
          <Erlaubnis freigaben={zustand.freigaben} onChange={refresh} />
          <Aufgaben tasks={zustand.tasks} robots={zustand.robots} humans={zustand.humans} />
          <Logbuch entries={zustand.logbook} total={zustand.logbookTotal} />
        </div>
      </main>
    </div>
  );
}
