"""A small MQTT 3.1.1 client, standard library only.

MQTT is the transport VDA 5050 prescribes: programs hand messages to a *broker* under a topic, and the broker
delivers them to everyone who subscribed to that topic. Tally needs little of the protocol: connect (with a
last will), subscribe, publish (quality of service 0 and 1, optionally retained), answer what the broker
sends, and a sign of life. That fits in one file, so Tally keeps its two run-time dependencies.

The packet functions are pure (bytes in, bytes out) and tested without a socket. :class:`MqttClient` adds the
socket and two threads: one reads what the broker sends, one sends the sign of life.

Not implemented: quality of service 2, persistent sessions, encryption (TLS), user name and password,
automatic reconnection. See docs/phasen/phase-10-ergebnis.md for what that means.
"""

from __future__ import annotations

import contextlib
import socket
import threading
from collections.abc import Callable
from dataclasses import dataclass

CONNECT, CONNACK, PUBLISH, PUBACK, SUBSCRIBE, SUBACK, PINGREQ, PINGRESP, DISCONNECT = (
    1,
    2,
    3,
    4,
    8,
    9,
    12,
    13,
    14,
)
_CONNACK_REASON = {
    1: "Protokoll-Version wird nicht unterstützt",
    2: "Kennung des Clients abgelehnt",
    3: "Vermittler nicht verfügbar",
    4: "Benutzername oder Passwort falsch",
    5: "nicht berechtigt",
}


class MqttFehler(RuntimeError):
    """The broker could not be reached, refused the connection, or the connection broke."""


@dataclass(frozen=True)
class Wille:
    """The last will: what the broker publishes on the client's behalf if the client disappears."""

    topic: str
    payload: bytes
    qos: int = 1
    retain: bool = True


# --------------------------------------------------------------------------------------------- packets
def remaining_length(length: int) -> bytes:
    """MQTT's variable-length number: seven bits per byte, the top bit says "more follows"."""
    if not 0 <= length <= 268_435_455:
        raise MqttFehler(f"packet of {length} bytes is too large for MQTT")
    out = bytearray()
    while True:
        length, digit = divmod(length, 128)
        out.append(digit | (0x80 if length else 0))
        if not length:
            return bytes(out)


def _text(value: str) -> bytes:
    raw = value.encode("utf-8")
    if len(raw) > 65_535:
        raise MqttFehler("a text field in an MQTT packet is limited to 65535 bytes")
    return len(raw).to_bytes(2, "big") + raw


def _packet(kind: int, flags: int, body: bytes) -> bytes:
    return bytes([(kind << 4) | flags]) + remaining_length(len(body)) + body


def connect_packet(client_id: str, keep_alive_s: int, wille: Wille | None = None) -> bytes:
    """CONNECT with a clean session; ``wille`` registers the last will."""
    flags = 0x02  # clean session
    payload = _text(client_id)
    if wille is not None:
        flags |= 0x04 | (wille.qos << 3) | (0x20 if wille.retain else 0)
        payload += _text(wille.topic) + len(wille.payload).to_bytes(2, "big") + wille.payload
    body = _text("MQTT") + bytes([4, flags]) + keep_alive_s.to_bytes(2, "big") + payload
    return _packet(CONNECT, 0, body)


def publish_packet(
    topic: str, payload: bytes, *, qos: int = 0, retain: bool = False, packet_id: int | None = None
) -> bytes:
    if qos not in (0, 1):
        raise MqttFehler("only quality of service 0 and 1 are supported")
    if "+" in topic or "#" in topic:
        raise MqttFehler(f"a topic to publish on must not contain wildcards: {topic!r}")
    body = _text(topic)
    if qos:
        if packet_id is None:
            raise MqttFehler("quality of service 1 needs a packet id")
        body += packet_id.to_bytes(2, "big")
    return _packet(PUBLISH, (qos << 1) | (1 if retain else 0), body + payload)


def subscribe_packet(packet_id: int, topic_filter: str, qos: int = 0) -> bytes:
    return _packet(SUBSCRIBE, 0x02, packet_id.to_bytes(2, "big") + _text(topic_filter) + bytes([qos]))


def puback_packet(packet_id: int) -> bytes:
    return _packet(PUBACK, 0, packet_id.to_bytes(2, "big"))


PINGREQ_PACKET = _packet(PINGREQ, 0, b"")
DISCONNECT_PACKET = _packet(DISCONNECT, 0, b"")


@dataclass(frozen=True)
class Nachricht:
    """One PUBLISH as received."""

    topic: str
    payload: bytes
    qos: int
    retain: bool
    packet_id: int | None


def parse_publish(flags: int, body: bytes) -> Nachricht:
    length = int.from_bytes(body[:2], "big")
    topic = body[2 : 2 + length].decode("utf-8")
    rest = body[2 + length :]
    qos = (flags >> 1) & 0x03
    packet_id = None
    if qos:
        packet_id = int.from_bytes(rest[:2], "big")
        rest = rest[2:]
    return Nachricht(topic, bytes(rest), qos, bool(flags & 0x01), packet_id)


class Leser:
    """Cuts the byte stream from the broker into packets: ``(kind, flags, body)``."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[tuple[int, int, bytes]]:
        self._buffer += data
        packets: list[tuple[int, int, bytes]] = []
        while True:
            parsed = self._next()
            if parsed is None:
                return packets
            packets.append(parsed)

    def _next(self) -> tuple[int, int, bytes] | None:
        buffer = self._buffer
        if len(buffer) < 2:
            return None
        length, shift, index = 0, 0, 1
        while True:
            if index >= len(buffer):
                return None  # the length itself is not complete yet
            digit = buffer[index]
            length |= (digit & 0x7F) << shift
            index += 1
            if not digit & 0x80:
                break
            shift += 7
            if shift > 21:
                raise MqttFehler("the broker sent a packet with an invalid length")
        if len(buffer) < index + length:
            return None
        first = buffer[0]
        body = bytes(buffer[index : index + length])
        del buffer[: index + length]
        return first >> 4, first & 0x0F, body


# --------------------------------------------------------------------------------------------- client
class MqttClient:
    """One connection to a broker. ``on_message(topic, payload)`` is called from the reading thread."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 1883,
        *,
        client_id: str = "tally",
        keep_alive_s: int = 15,
        wille: Wille | None = None,
        on_message: Callable[[str, bytes], None] | None = None,
        on_lost: Callable[[str], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.client_id = client_id
        self.keep_alive_s = keep_alive_s
        self.wille = wille
        self.on_message = on_message
        self.on_lost = on_lost
        self.connected = False
        self.gesendet = 0
        self.empfangen = 0
        self._socket: socket.socket | None = None
        self._send_lock = threading.Lock()
        self._packet_id = 0
        self._acks: dict[int, threading.Event] = {}
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def connect(self, timeout_s: float = 5.0) -> None:
        """Open the connection and wait for the broker's answer. Raises :class:`MqttFehler`."""
        try:
            connection = socket.create_connection((self.host, self.port), timeout=timeout_s)
        except OSError as exc:
            raise MqttFehler(
                f"MQTT-Vermittler unter {self.host}:{self.port} ist nicht erreichbar: {exc}"
            ) from exc
        try:
            connection.sendall(connect_packet(self.client_id, self.keep_alive_s, self.wille))
            leser = Leser()
            packets: list[tuple[int, int, bytes]] = []
            while not packets:
                data = connection.recv(4096)
                if not data:
                    raise MqttFehler("der MQTT-Vermittler hat die Verbindung sofort geschlossen")
                packets = leser.feed(data)
        except OSError as exc:
            connection.close()
            raise MqttFehler(
                f"keine Antwort vom MQTT-Vermittler unter {self.host}:{self.port}: {exc}"
            ) from exc
        kind, _, body = packets[0]
        if kind != CONNACK or len(body) < 2 or body[1] != 0:
            connection.close()
            code = body[1] if len(body) > 1 else -1
            grund = _CONNACK_REASON.get(code, f"Code {code}")
            raise MqttFehler(f"der MQTT-Vermittler hat die Verbindung abgelehnt: {grund}")
        connection.settimeout(None)
        self._socket = connection
        self.connected = True
        self._stop.clear()
        reader = threading.Thread(
            target=self._read, args=(leser, packets[1:]), name="tally-mqtt-lesen", daemon=True
        )
        pinger = threading.Thread(target=self._ping, name="tally-mqtt-lebenszeichen", daemon=True)
        self._threads = [reader, pinger]
        reader.start()
        pinger.start()

    def _next_id(self) -> int:
        self._packet_id = self._packet_id % 65_535 + 1
        return self._packet_id

    def _send(self, packet: bytes) -> None:
        connection = self._socket
        if connection is None or not self.connected:
            raise MqttFehler("keine Verbindung zum MQTT-Vermittler")
        try:
            with self._send_lock:
                connection.sendall(packet)
        except OSError as exc:
            self._lost(f"Senden fehlgeschlagen: {exc}")
            raise MqttFehler(f"die Verbindung zum MQTT-Vermittler ist abgebrochen: {exc}") from exc

    def subscribe(self, topic_filter: str, *, qos: int = 0, timeout_s: float = 5.0) -> None:
        """Subscribe and wait for the broker to confirm. ``+`` and ``#`` are MQTT's wildcards."""
        packet_id = self._next_id()
        done = self._acks[packet_id] = threading.Event()
        self._send(subscribe_packet(packet_id, topic_filter, qos))
        if not done.wait(timeout_s):
            raise MqttFehler(f"der MQTT-Vermittler hat das Abonnement von {topic_filter!r} nicht bestätigt")

    def publish(self, topic: str, payload: bytes | str, *, qos: int = 0, retain: bool = False) -> None:
        raw = payload.encode("utf-8") if isinstance(payload, str) else payload
        packet_id = self._next_id() if qos else None
        self._send(publish_packet(topic, raw, qos=qos, retain=retain, packet_id=packet_id))
        self.gesendet += 1

    def close(self) -> None:
        """Say goodbye properly (the broker then does not publish the last will) and stop the threads."""
        if self.connected:
            with contextlib.suppress(MqttFehler):
                self._send(DISCONNECT_PACKET)
        self.connected = False
        self._stop.set()
        connection, self._socket = self._socket, None
        if connection is not None:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
            connection.close()
        for thread in self._threads:
            if thread is not threading.current_thread():
                thread.join(timeout=2.0)

    def _lost(self, grund: str) -> None:
        if not self.connected:
            return
        self.connected = False
        self._stop.set()
        if self.on_lost is not None:
            self.on_lost(grund)

    def _read(self, leser: Leser, pending: list[tuple[int, int, bytes]]) -> None:
        connection = self._socket
        assert connection is not None
        packets = pending
        while not self._stop.is_set():
            for kind, flags, body in packets:
                self._handle(kind, flags, body)
            try:
                data = connection.recv(65_536)
            except OSError as exc:
                if not self._stop.is_set():
                    self._lost(f"Lesen fehlgeschlagen: {exc}")
                return
            if not data:
                if not self._stop.is_set():
                    self._lost("der Vermittler hat die Verbindung geschlossen")
                return
            try:
                packets = leser.feed(data)
            except MqttFehler as exc:
                self._lost(str(exc))
                return

    def _handle(self, kind: int, flags: int, body: bytes) -> None:
        if kind == PUBLISH:
            nachricht = parse_publish(flags, body)
            if nachricht.qos == 1 and nachricht.packet_id is not None:
                with contextlib.suppress(MqttFehler):
                    self._send(puback_packet(nachricht.packet_id))
            self.empfangen += 1
            if self.on_message is not None:
                self.on_message(nachricht.topic, nachricht.payload)
        elif kind in (SUBACK, PUBACK) and len(body) >= 2:
            done = self._acks.pop(int.from_bytes(body[:2], "big"), None)
            if done is not None:
                done.set()
        # PINGRESP needs no reaction: it only shows that the broker is alive

    def _ping(self) -> None:
        interval = max(1.0, self.keep_alive_s / 2.0)
        while not self._stop.wait(interval):
            try:
                self._send(PINGREQ_PACKET)
            except MqttFehler:
                return
