import { useMemo, useState } from "react";
import type { Human, MapNode, Robot, SiteMap, Zustand } from "./types";

const PAD = 10;

function initials(name: string): string {
  const digits = name.replace(/\D/g, "");
  return (name.slice(0, 1) + digits).toUpperCase();
}

function bounds(nodes: MapNode[]): { x: number; y: number; w: number; h: number } {
  const xs = nodes.map((n) => n.x);
  const ys = nodes.map((n) => n.y);
  const minX = Math.min(...xs) - PAD;
  const minY = Math.min(...ys) - PAD;
  return { x: minX, y: minY, w: Math.max(...xs) + PAD - minX, h: Math.max(...ys) + PAD - minY };
}

const BAY_W = 9;
const BAY_H = 5.2;
const IN_BAY_SHIFT = 2.6;

/** Where to draw someone: beside the label when standing in a bay, so both stay readable. */
function place(x: number, y: number, node: MapNode | undefined, side: 1 | -1): { x: number; y: number } {
  const inBay = node !== undefined && node.kind !== "ring" && node.kind !== "walk" && node.x === x && node.y === y;
  return inBay ? { x: x + side * IN_BAY_SHIFT, y: y + 0.9 } : { x, y };
}

/** What the little box shows while the mouse is over someone. */
interface Tipp {
  id: string;
  x: number;
  y: number;
  titel: string;
  zeilen: string[];
}

function robotTipp(robot: Robot, at: { x: number; y: number }): Tipp {
  const zeilen = [robot.activity];
  if (robot.loads.length > 0) zeilen.push(`trägt ${robot.loads.join(", ")}`);
  return { id: robot.id, x: at.x, y: at.y, titel: robot.name, zeilen };
}

function humanTipp(human: Human, at: { x: number; y: number }): Tipp {
  const zeilen = [human.activity ?? ""];
  if (human.loads.length > 0) zeilen.push(`trägt ${human.loads.join(", ")}`);
  return { id: human.id, x: at.x, y: at.y, titel: `${human.name ?? human.id} (Mensch)`, zeilen };
}

function RobotMark({
  robot,
  node,
  onTipp,
}: {
  robot: Robot;
  node: MapNode | undefined;
  onTipp: (tipp: Tipp | null) => void;
}) {
  if (robot.x === null || robot.y === null) return null;
  const loaded = robot.loads.length > 0;
  const at = place(robot.x, robot.y, node, 1);
  return (
    <g
      className={`robot robot-${robot.status}`}
      style={{ transform: `translate(${at.x}px, ${at.y}px)` }}
      data-testid={`robot-${robot.id}`}
      data-status={robot.status}
      data-loaded={loaded ? "ja" : "nein"}
      data-node={robot.node}
      aria-label={`${robot.name}: ${robot.activity}`}
      onMouseEnter={() => onTipp(robotTipp(robot, at))}
      onMouseLeave={() => onTipp(null)}
    >
      <circle className="griff" r={3.2} />
      <circle r={1.9} />
      {loaded && <rect className="load" x={0.9} y={-2.6} width={1.6} height={1.6} rx={0.2} />}
      <text y={0.75}>{robot.status === "ausgefallen" ? "✕" : initials(robot.name)}</text>
    </g>
  );
}

export function Karte({ karte, zustand }: { karte: SiteMap; zustand: Zustand }) {
  const [tipp, setTipp] = useState<Tipp | null>(null);
  const box = useMemo(() => bounds(karte.nodes), [karte]);
  const byId = useMemo(() => new Map(karte.nodes.map((n) => [n.id, n])), [karte]);
  const zoneLabels = useMemo(() => {
    const cx = box.x + box.w / 2;
    const cy = box.y + box.h / 2;
    return Object.entries(karte.zones)
      .filter(([name]) => name !== "Parkplatz")
      .map(([name, ids]) => {
        const nodes = ids.map((id) => byId.get(id)).filter((node): node is MapNode => node !== undefined);
        const x = nodes.reduce((sum, node) => sum + node.x, 0) / Math.max(1, nodes.length);
        const y = nodes.reduce((sum, node) => sum + node.y, 0) / Math.max(1, nodes.length);
        const dx = x - cx;
        const dy = y - cy;
        const vertical = Math.abs(dy) * box.w > Math.abs(dx) * box.h;
        // beyond the footpath, so that a person's name below their sign does not sit on the label
        return vertical ? { name, x, y: y + Math.sign(dy) * 9.4 + 0.8 } : { name, x: x + Math.sign(dx) * 2, y: y - 4.4 };
      });
  }, [karte, byId, box]);
  const cratesAt = useMemo(() => {
    const counts = new Map<string, string[]>();
    for (const [crate, where] of Object.entries(zustand.inventory)) {
      if (where.startsWith("@")) continue;
      counts.set(where, [...(counts.get(where) ?? []), crate]);
    }
    return counts;
  }, [zustand.inventory]);
  // the box follows whoever it belongs to, and shows what they are doing right now
  const live = useMemo(() => {
    if (tipp === null) return null;
    const robot = zustand.robots.find((candidate) => candidate.id === tipp.id);
    if (robot && robot.x !== null && robot.y !== null) {
      return robotTipp(robot, place(robot.x, robot.y, byId.get(robot.node), 1));
    }
    const human = zustand.humans.find((candidate) => candidate.id === tipp.id);
    if (human && human.x !== null && human.y !== null) {
      return humanTipp(human, place(human.x, human.y, human.node ? byId.get(human.node) : undefined, -1));
    }
    return tipp;
  }, [tipp, zustand.robots, zustand.humans, byId]);

  return (
    <div className="karte-rahmen">
      <svg
        className="karte"
        viewBox={`${box.x} ${box.y} ${box.w} ${box.h}`}
        role="img"
        aria-label={`Karte ${karte.name}`}
        data-testid="karte"
      >
        <g className="edges">
          {karte.edges.map((edge) => {
            const a = byId.get(edge.start);
            const b = byId.get(edge.end);
            if (!a || !b) return null;
            return <line key={edge.id} className={`edge edge-${edge.user}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} />;
          })}
        </g>
        <g className="nodes">
          {karte.nodes.map((node) => {
            const blocked = node.id in zustand.blocked;
            if (node.kind === "ring") {
              return blocked ? (
                <g key={node.id} className="blocked" transform={`translate(${node.x} ${node.y})`}>
                  <title>Gesperrte Stelle: Hier liegt ein ausgefallener Roboter.</title>
                  <path d="M-1.2 -1.2 L1.2 1.2 M-1.2 1.2 L1.2 -1.2" />
                </g>
              ) : (
                <circle key={node.id} className="ring" cx={node.x} cy={node.y} r={0.45} />
              );
            }
            if (node.kind === "walk") {
              return <circle key={node.id} className="walk" cx={node.x} cy={node.y} r={0.3} />;
            }
            const crates = cratesAt.get(node.id) ?? [];
            return (
              <g
                key={node.id}
                className={`bay bay-${node.kind}${blocked ? " bay-blocked" : ""}`}
                transform={`translate(${node.x} ${node.y})`}
              >
                <title>{`${node.kind === "park" ? "Parkplatz" : "Stellplatz"} ${node.id}${node.zone && node.kind !== "park" ? ` (${node.zone})` : ""}${crates.length ? `: ${crates.join(", ")}` : ""}`}</title>
                <rect x={-BAY_W / 2} y={-BAY_H / 2} width={BAY_W} height={BAY_H} rx={0.8} />
                <text className="bay-label" y={-0.9}>
                  {node.id}
                </text>
                {crates.length > 0 && (
                  <g className="bay-crates" data-testid={`crates-${node.id}`} data-count={crates.length}>
                    {crates.map((crate, index) => (
                      <rect
                        key={crate}
                        x={-BAY_W / 2 + 0.6 + index * 1.05}
                        y={-BAY_H / 2 - 1.25}
                        width={0.85}
                        height={0.85}
                        rx={0.12}
                      />
                    ))}
                  </g>
                )}
              </g>
            );
          })}
        </g>
        <g className="zones">
          {zoneLabels.map((zone) => (
            <text key={zone.name} x={zone.x} y={zone.y}>
              {zone.name}
            </text>
          ))}
        </g>
        <g className="humans">
          {zustand.humans.map((human) => {
            if (human.x === null || human.y === null) return null;
            const at = place(human.x, human.y, human.node ? byId.get(human.node) : undefined, -1);
            return (
              <g
                key={human.id}
                className={`human${human.aufgabe ? " human-aufgabe" : ""}`}
                style={{ transform: `translate(${at.x}px, ${at.y}px)` }}
                data-testid={`human-${human.id}`}
                aria-label={`${human.name ?? human.id}: ${human.activity ?? ""}`}
                onMouseEnter={() => setTipp(humanTipp(human, at))}
                onMouseLeave={() => setTipp(null)}
              >
                <circle className="griff" r={3.2} />
                <path d="M0 -1.6 L1.45 1.1 L-1.45 1.1 Z" />
                <text className="human-name" y={3.3} data-testid={`name-${human.id}`}>
                  {human.name ?? human.id}
                </text>
              </g>
            );
          })}
        </g>
        <g className="robots">
          {zustand.robots.map((robot) => (
            <RobotMark key={robot.id} robot={robot} node={byId.get(robot.node)} onTipp={setTipp} />
          ))}
        </g>
      </svg>
      {live && (
        <div
          className={`karten-tipp${live.y - box.y < box.h * 0.25 ? " unten" : ""}`}
          data-testid="karten-tipp"
          role="tooltip"
          style={{ left: `${((live.x - box.x) / box.w) * 100}%`, top: `${((live.y - box.y) / box.h) * 100}%` }}
        >
          <strong>{live.titel}</strong>
          {live.zeilen
            .filter((zeile) => zeile !== "")
            .map((zeile) => (
              <span key={zeile}>{zeile}</span>
            ))}
        </div>
      )}
    </div>
  );
}
