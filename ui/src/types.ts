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

export interface Human {
  id: string;
  name: string | null;
  role: string | null;
  x: number | null;
  y: number | null;
  node: string | null;
  activity: string | null;
}

export type TaskStatus =
  | "offen"
  | "zugeteilt"
  | "erledigt"
  | "blockiert"
  | "wartet auf Erlaubnis"
  | "abgelehnt";

export interface Task {
  id: string;
  kind: "transport" | "inspect";
  title: string;
  goal: string | null;
  status: TaskStatus;
  robot: string | null;
  note: string | null;
  freigabe: string | null;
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
  freigaben: Freigabe[];
  rueckfragen: LogEntry[];
  logbook: LogEntry[];
  logbookTotal: number;
  tempo: number;
  pausiert: boolean;
  planung: Planung;
  modell: string | null;
  seed: number;
}
