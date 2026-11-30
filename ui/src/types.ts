// Shapes of what the server sends. They mirror tally.dispatch.dispatcher.Dispatcher.snapshot()
// and tally.world.sitemap.SiteMap.to_dict().

export type NodeKind = "ring" | "bay" | "park" | "walk";

export interface MapNode {
  id: string;
  x: number;
  y: number;
  kind: NodeKind;
  zone: string | null;
}

export interface MapEdge {
  id: string;
  start: string;
  end: string;
  length: number;
  user: "robot" | "human";
}

export interface SiteMap {
  mapId: string;
  name: string;
  nodes: MapNode[];
  edges: MapEdge[];
  zones: Record<string, string[]>;
  zoneInfo: Record<string, string>;
}

export type RobotStatus = "frei" | "arbeitet" | "wartet" | "parkt" | "ausgefallen" | "unbekannt";

export interface Robot {
  id: string;
  name: string;
  manufacturer: string;
  capabilities: string[];
  x: number | null;
  y: number | null;
  node: string;
  status: RobotStatus;
  activity: string;
  task: string | null;
  stateOfCharge: number | null;
  loads: (string | null)[];
}

/** Where a person stands with a task: offered, on the way, carrying the crate, crate put down. */
export type AufgabePhase = "angeboten" | "unterwegs" | "traegt" | "abgestellt" | "";

export interface Human {
  id: string;
  name: string | null;
  role: string | null;
  x: number | null;
  y: number | null;
  node: string | null;
  activity: string | null;
  aufgabe: { taskId: string; phase: AufgabePhase } | null;
  loads: string[];
}

export type TaskStatus =
  | "offen"
  | "zugeteilt"
  | "erledigt"
  | "blockiert"
  | "wartet auf Erlaubnis"
  | "abgelehnt"
  | "Mensch gefragt"
  | "Mensch arbeitet";

export interface Task {
  id: string;
  kind: "transport" | "inspect";
  title: string;
  goal: string | null;
  status: TaskStatus;
  robot: string | null;
  note: string | null;
  freigabe: string | null;
  mensch: string | null;
  anleitung: string | null;
}

export type Antwort = "angenommen" | "erledigt" | "geht_nicht";

/** A guided task for a person: fetch a crate from a broken-down robot (mirrors MenschAufgabe.to_dict()). */
export interface MenschAufgabe {
  task: string;
  kiste: string;
  roboter: string;
  ort: string;
  ziel: string;
  zielZone: string;
  status: "sucht" | "gefragt" | "arbeitet" | "erledigt" | "aufgegeben";
  mensch: string | null;
  menschName: string | null;
  anleitung: string;
  abgestelltIn: string | null;
  angebote: { mensch: string; ergebnis: string; grund: string }[];
}

export interface LogEntry {
  seq: number;
  t: number;
  zeit: string;
  art: "Entscheidung" | "Beobachtung";
  kind: string;
  satz: string;
  robot: string | null;
  task: string | null;
  data: Record<string, unknown>;
}

export interface Freigabe {
  id: string;
  goal: string;
  text: string;
  grund: string;
  tasks: string[];
  status: "offen" | "erteilt" | "verweigert";
  von: string | null;
}

export interface Goal {
  id: string;
  text: string;
  tasks: string[];
  done: boolean;
}

export interface Planung {
  status: "bereit" | "arbeitet" | "fehler" | "rueckfrage";
  text: string;
  meldung: string;
}

export interface Zustand {
  t: number;
  zeit: string;
  robots: Robot[];
  humans: Human[];
  tasks: Task[];
  goals: Goal[];
  blocked: Record<string, string>;
  inventory: Record<string, string>;
  meldungen: LogEntry[];
  menschAufgaben: MenschAufgabe[];
  freigaben: Freigabe[];
  rueckfragen: LogEntry[];
  logbook: LogEntry[];
  logbookTotal: number;
  tempo: number;
  pausiert: boolean;
  planung: Planung;
  modell: string | null;
  seed: number;
  /** Who answers the tasks for people: the buttons on this screen, or the simulated people themselves. */
  menschen: "bildschirm" | "selbst";
  hinweis: string;
  modellLaden: ModellLaden;
  /** Robots that are not simulated here: they talk over a real MQTT broker (phase 10). */
  fremde: string[];
}

/** Loading the language model at start. `anteil` is an estimate from the time passed, not a measurement. */
export interface ModellLaden {
  status: "bereit" | "laedt" | "fehler";
  meldung: string;
  seit_s: number;
  erwartet_s: number;
  anteil: number;
}
