// A foreign robot for Tally to talk to (phase 10).
//
//   node fremder-roboter.cjs --broker mqtt://127.0.0.1:1883 --hersteller Gegenstelle --seriennummer agv-1 \
//        --knoten P1 --x 25 --y 35 --karte basis-alpha [--tempo 1.2] [--protokoll datei.jsonl]
//
// Everything a robot does here is done by the open library vda-5050-lib (Siemens AG / coaty, MIT): checking
// incoming orders against its own VDA 5050 rules, driving from node to node, running "pick" and "drop",
// reporting state, visualization and connection. This file only tells the library who the robot is, where it
// stands and where the broker runs. It knows nothing about Tally.
const fs = require("node:fs");
const { AgvController, VirtualAgvAdapter } = require("vda-5050-lib");

function args() {
  const out = {};
  const list = process.argv.slice(2);
  for (let i = 0; i < list.length; i += 2) out[list[i].replace(/^--/, "")] = list[i + 1];
  return out;
}

const a = args();
const log = a.protokoll ? fs.createWriteStream(a.protokoll, { flags: "a" }) : null;
const note = (art, daten) => {
  if (log) log.write(JSON.stringify({ t: Date.now() / 1000, art, ...daten }) + "\n");
};

const controller = new AgvController(
  { manufacturer: a.hersteller || "Gegenstelle", serialNumber: a.seriennummer || "agv-1" },
  {
    interfaceName: "vda5050",
    vdaVersion: "3.0.0",
    transport: { brokerUrl: a.broker || "mqtt://127.0.0.1:1883", heartbeat: Number(a.lebenszeichen || 5) },
    topicObjectValidation: { inbound: true, outbound: true },
  },
  { agvAdapterType: VirtualAgvAdapter },
  {
    initialPosition: {
      mapId: a.karte || "basis-alpha",
      x: Number(a.x || 0),
      y: Number(a.y || 0),
      theta: 0,
      lastNodeId: a.knoten || "P1",
    },
    vehicleSpeed: Number(a.tempo || 1.2),
  },
);

controller
  .start()
  .then(() => {
    note("gestartet", { hersteller: controller.agvId.manufacturer, seriennummer: controller.agvId.serialNumber });
    console.log(`Fremder Roboter ${controller.agvId.manufacturer}/${controller.agvId.serialNumber} ist verbunden.`);
  })
  .catch((error) => {
    note("fehler", { text: String(error && error.message ? error.message : error) });
    console.error(`Fremder Roboter konnte nicht starten: ${error && error.message ? error.message : error}`);
    process.exit(1);
  });

process.on("SIGTERM", () => controller.stop().finally(() => process.exit(0)));
