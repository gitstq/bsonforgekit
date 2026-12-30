#!/usr/bin/env python3
"""BsonForgeKit - zero-dependency BSON codec (subset of common types).

Implements BSON document encoding/decoding per bsonspec.org for:
double, string, embedded document, array, binary, ObjectId, bool,
datetime, null, int32, int64, and decimal128 (raw 16-byte round-trip).
"""
import argparse
import datetime as _dt
import json
import os
import struct
import sys
import threading
import time

__version__ = "1.0.0"
__all__ = [
    "BsonError", "Int32", "Int64", "Binary", "ObjectId", "Decimal128",
    "encode", "decode", "dumps", "loads", "hexdump", "to_jsonable",
    "from_jsonable",
]


class BsonError(ValueError):
    pass


class Int32(int):
    """Explicit BSON int32 (0x10)."""
    def __new__(cls, v=0):
        v = int(v)
        if not -2**31 <= v <= 2**31 - 1:
            raise BsonError(f"int32 out of range: {v}")
        return super().__new__(cls, v)


class Int64(int):
    """Explicit BSON int64 (0x12)."""
    def __new__(cls, v=0):
        v = int(v)
        if not -2**63 <= v <= 2**63 - 1:
            raise BsonError(f"int64 out of range: {v}")
        return super().__new__(cls, v)


class Binary:
    """BSON binary data (0x05) with a subtype byte."""
    __slots__ = ("data", "subtype")

    def __init__(self, data=b"", subtype=0x00):
        if isinstance(data, (bytearray, memoryview)):
            data = bytes(data)
        if not isinstance(data, bytes):
            raise BsonError("Binary data must be bytes")
        if not 0 <= int(subtype) <= 255:
            raise BsonError("subtype must be 0..255")
        self.data, self.subtype = data, int(subtype)

    def __eq__(self, other):
        return isinstance(other, Binary) and self.data == other.data and self.subtype == other.subtype

    def __hash__(self):
        return hash((self.data, self.subtype))

    def __len__(self):
        return len(self.data)

    def __repr__(self):
        return f"Binary({self.data!r}, subtype=0x{self.subtype:02x})"


class Decimal128:
    """BSON decimal128 (0x13), stored as raw 16 bytes (little-endian BID).

    Construction from/to Decimal is intentionally out of scope; raw bytes
    round-trip losslessly, which covers inspection and forwarding use cases.
    """
    __slots__ = ("raw",)

    def __init__(self, raw):
        raw = bytes(raw)
        if len(raw) != 16:
            raise BsonError("decimal128 raw must be 16 bytes")
        self.raw = raw

    @classmethod
    def from_hex(cls, s):
        return cls(bytes.fromhex(s))

    def to_hex(self):
        return self.raw.hex()

    def __eq__(self, other):
        return isinstance(other, Decimal128) and self.raw == other.raw

    def __hash__(self):
        return hash(self.raw)

    def __repr__(self):
        return f"Decimal128.from_hex({self.to_hex()!r})"


class ObjectId:
    """12-byte BSON ObjectId: 4B timestamp (BE) + 5B random + 3B counter."""
    __slots__ = ("_bytes",)
    _random = os.urandom(5)
    _counter = int.from_bytes(os.urandom(3), "big")
    _lock = threading.Lock()

    def __init__(self, value=None):
        if value is None:
            with ObjectId._lock:
                ObjectId._counter = (ObjectId._counter + 1) & 0xFFFFFF
                counter = ObjectId._counter
            ts = int(time.time()) & 0xFFFFFFFF
            self._bytes = struct.pack(">I", ts) + ObjectId._random + counter.to_bytes(3, "big")
        elif isinstance(value, ObjectId):
            self._bytes = value._bytes
        elif isinstance(value, (bytes, bytearray)):
            if len(value) != 12:
                raise BsonError("ObjectId bytes must be 12 bytes")
            self._bytes = bytes(value)
        elif isinstance(value, str):
            if len(value) != 24:
                raise BsonError("ObjectId hex string must be 24 chars")
            try:
                self._bytes = bytes.fromhex(value)
            except ValueError as e:
                raise BsonError(f"invalid ObjectId hex: {value!r}") from e
        else:
            raise BsonError(f"unsupported ObjectId value: {type(value).__name__}")

    @classmethod
    def generate(cls):
        return cls()

    @classmethod
    def from_hex(cls, s):
        return cls(s)

    @property
    def binary(self):
        return self._bytes

    @property
    def timestamp(self):
        return struct.unpack(">I", self._bytes[:4])[0]

    @property
    def generation_time(self):
        return _dt.datetime.fromtimestamp(self.timestamp, tz=_dt.timezone.utc)

    @property
    def random_value(self):
        return self._bytes[4:9]

    @property
    def counter(self):
        return int.from_bytes(self._bytes[9:12], "big")

    def describe(self):
        return {
            "hex": str(self),
            "timestamp": self.timestamp,
            "generation_time": self.generation_time.isoformat(),
            "random": self.random_value.hex(),
            "counter": self.counter,
        }

    def __str__(self):
        return self._bytes.hex()

    def __repr__(self):
        return f"ObjectId({str(self)!r})"

    def __eq__(self, other):
        return isinstance(other, ObjectId) and self._bytes == other._bytes

    def __lt__(self, other):
        if not isinstance(other, ObjectId):
            return NotImplemented
        return self._bytes < other._bytes

    def __hash__(self):
        return hash(self._bytes)


# ---------------------------------------------------------------- encode
def _cstring(s):
    b = s.encode("utf-8")
    if b"\x00" in b:
        raise BsonError("key must not contain NUL")
    return b + b"\x00"


def _encode_value(v):
    """Return (type_byte, payload_bytes)."""
    if isinstance(v, bool):
        return 0x08, b"\x01" if v else b"\x00"
    if v is None:
        return 0x0A, b""
    if isinstance(v, Int64):
        return 0x12, struct.pack("<q", int(v))
    if isinstance(v, Int32):
        return 0x10, struct.pack("<i", int(v))
    if isinstance(v, int):
        if -2**31 <= v <= 2**31 - 1:
            return 0x10, struct.pack("<i", v)
        if -2**63 <= v <= 2**63 - 1:
            return 0x12, struct.pack("<q", v)
        raise BsonError(f"int out of int64 range: {v}")
    if isinstance(v, float):
        return 0x01, struct.pack("<d", v)
    if isinstance(v, str):
        b = v.encode("utf-8")
        return 0x02, struct.pack("<i", len(b) + 1) + b + b"\x00"
    if isinstance(v, dict):
        return 0x03, encode(v)
    if isinstance(v, (list, tuple)):
        return 0x04, encode({str(i): x for i, x in enumerate(v)})
    if isinstance(v, Binary):
        if v.subtype == 0x02:  # old binary: inner length prefix
            inner = struct.pack("<i", len(v.data)) + v.data
            return 0x05, struct.pack("<i", len(inner)) + b"\x02" + inner
        return 0x05, struct.pack("<i", len(v.data)) + bytes([v.subtype]) + v.data
    if isinstance(v, (bytes, bytearray)):
        return _encode_value(Binary(bytes(v)))
    if isinstance(v, ObjectId):
        return 0x07, v.binary
    if isinstance(v, _dt.datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=_dt.timezone.utc)
        ms = int(round(v.timestamp() * 1000))
        return 0x09, struct.pack("<q", ms)
    if isinstance(v, Decimal128):
        return 0x13, v.raw
    raise BsonError(f"unsupported type: {type(v).__name__}")


def encode(doc):
    """Encode a dict as a BSON document (bytes)."""
    if not isinstance(doc, dict):
        raise BsonError("top-level document must be a dict")
    body = bytearray()
    for key, value in doc.items():
        if not isinstance(key, str):
            raise BsonError("document keys must be strings")
        t, payload = _encode_value(value)
        body += bytes([t]) + _cstring(key) + payload
    total = 4 + len(body) + 1
    return struct.pack("<i", total) + bytes(body) + b"\x00"


dumps = encode


# ---------------------------------------------------------------- decode
class _Reader:
    def __init__(self, data, pos=0, end=None):
        self.data, self.pos = data, pos
        self.end = len(data) if end is None else end

    def take(self, n):
        if n < 0 or self.pos + n > self.end:
            raise BsonError("unexpected end of BSON data")
        chunk = self.data[self.pos:self.pos + n]
        self.pos += n
        return chunk

    def i32(self):
        return struct.unpack("<i", self.take(4))[0]

    def i64(self):
        return struct.unpack("<q", self.take(8))[0]

    def cstring(self):
        start = self.pos
        idx = self.data.find(b"\x00", start, self.end)
        if idx < 0:
            raise BsonError("unterminated cstring")
        self.pos = idx + 1
        try:
            return self.data[start:idx].decode("utf-8")
        except UnicodeDecodeError as e:
            raise BsonError("invalid UTF-8 in key") from e


def _decode_value(t, r):
    if t == 0x01:
        return struct.unpack("<d", r.take(8))[0]
    if t == 0x02:
        n = r.i32()
        if n < 1:
            raise BsonError("invalid string length")
        raw = r.take(n)
        if raw[-1:] != b"\x00":
            raise BsonError("string not NUL-terminated")
        try:
            return raw[:-1].decode("utf-8")
        except UnicodeDecodeError as e:
            raise BsonError("invalid UTF-8 in string") from e
    if t == 0x03:
        return _decode_doc(r)
    if t == 0x04:
        doc = _decode_doc(r)
        keys = list(doc.keys())
        if keys != [str(i) for i in range(len(keys))]:
            raise BsonError(f"array keys must be 0..n-1, got {keys}")
        return [doc[str(i)] for i in range(len(keys))]
    if t == 0x05:
        n = r.i32()
        if n < 0:
            raise BsonError("invalid binary length")
        subtype = r.take(1)[0]
        raw = r.take(n)
        if subtype == 0x02:
            if n < 4 or struct.unpack("<i", raw[:4])[0] != n - 4:
                raise BsonError("invalid old-binary inner length")
            raw = raw[4:]
        return Binary(raw, subtype)
    if t == 0x07:
        return ObjectId(r.take(12))
    if t == 0x08:
        b = r.take(1)[0]
        if b not in (0, 1):
            raise BsonError(f"invalid bool byte: {b}")
        return b == 1
    if t == 0x09:
        ms = r.i64()
        return _dt.datetime.fromtimestamp(ms / 1000, tz=_dt.timezone.utc)
    if t == 0x0A:
        return None
    if t == 0x10:
        return r.i32()
    if t == 0x12:
        return Int64(r.i64())
    if t == 0x13:
        return Decimal128(r.take(16))
    raise BsonError(f"unsupported BSON type byte: 0x{t:02x}")


def _decode_doc(r):
    start = r.pos
    length = r.i32()
    if length < 5:
        raise BsonError(f"invalid document length: {length}")
    doc_end = start + length
    if doc_end > r.end:
        raise BsonError("document length exceeds available data")
    sub = _Reader(r.data, r.pos, doc_end)
    out = {}
    while True:
        if sub.pos >= doc_end:
            raise BsonError("document missing terminator")
        t = sub.take(1)[0]
        if t == 0x00:
            break
        key = sub.cstring()
        out[key] = _decode_value(t, sub)
    if sub.pos != doc_end:
        raise BsonError("document length mismatch / trailing bytes inside document")
    r.pos = doc_end
    return out


def decode(data):
    """Decode BSON document bytes into a dict."""
    if isinstance(data, (bytearray, memoryview)):
        data = bytes(data)
    if not isinstance(data, bytes):
        raise BsonError("decode expects bytes")
    r = _Reader(data)
    doc = _decode_doc(r)
    if r.pos != len(data):
        raise BsonError("trailing bytes after document")
    return doc


loads = decode


# ---------------------------------------------------------------- helpers
def hexdump(data, width=16):
    """Classic offset/hex/ASCII dump."""
    if width < 1:
        raise BsonError("width must be >= 1")
    lines = []
    for off in range(0, len(data), width):
        chunk = data[off:off + width]
        hexpart = " ".join(f"{b:02x}" for b in chunk).ljust(width * 3 - 1)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{off:08x}  {hexpart}  |{asc}|")
    return "\n".join(lines)


def to_jsonable(v):
    """Convert decoded BSON values to JSON-friendly structures."""
    if isinstance(v, dict):
        return {k: to_jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [to_jsonable(x) for x in v]
    if isinstance(v, ObjectId):
        return {"$oid": str(v)}
    if isinstance(v, Binary):
        return {"$binary": {"base64": __import__("base64").b64encode(v.data).decode(),
                            "subType": f"{v.subtype:02x}"}}
    if isinstance(v, _dt.datetime):
        return {"$date": v.astimezone(_dt.timezone.utc).isoformat()}
    if isinstance(v, Decimal128):
        return {"$decimal128": v.to_hex()}
    if isinstance(v, Int64):
        return {"$numberLong": str(int(v))}
    return v


def from_jsonable(v):
    """Inverse of to_jsonable for the $oid/$date/$numberLong/$binary forms."""
    if isinstance(v, dict):
        if set(v) == {"$oid"}:
            return ObjectId(v["$oid"])
        if set(v) == {"$date"}:
            return _dt.datetime.fromisoformat(str(v["$date"]).replace("Z", "+00:00"))
        if set(v) == {"$numberLong"}:
            return Int64(int(v["$numberLong"]))
        if set(v) == {"$decimal128"}:
            return Decimal128.from_hex(v["$decimal128"])
        if set(v) == {"$binary"}:
            import base64
            b = v["$binary"]
            return Binary(base64.b64decode(b["base64"]), int(b.get("subType", "00"), 16))
        return {k: from_jsonable(x) for k, x in v.items()}
    if isinstance(v, list):
        return [from_jsonable(x) for x in v]
    return v


# ---------------------------------------------------------------- CLI
def main(argv=None):
    p = argparse.ArgumentParser(prog="bsonforgekit", description="BSON 编解码工具")
    sub = p.add_subparsers(dest="cmd", required=True)
    pe = sub.add_parser("encode", help="JSON 对象 -> BSON 十六进制")
    pe.add_argument("json", help='如 {"a": 1}')
    pe.add_argument("--dump", action="store_true", help="同时打印 hexdump")
    pd = sub.add_parser("decode", help="BSON 十六进制 -> JSON")
    pd.add_argument("hex")
    po = sub.add_parser("objectid", help="生成或解析 ObjectId")
    po.add_argument("hex", nargs="?", help="省略则生成一个新的")
    args = p.parse_args(argv)
    try:
        if args.cmd == "encode":
            doc = from_jsonable(json.loads(args.json))
            if not isinstance(doc, dict):
                raise BsonError("top-level JSON must be an object")
            raw = encode(doc)
            print(raw.hex())
            if args.dump:
                print(hexdump(raw))
        elif args.cmd == "decode":
            raw = bytes.fromhex(args.hex.strip())
            print(json.dumps(to_jsonable(decode(raw)), ensure_ascii=False, indent=2))
        elif args.cmd == "objectid":
            oid = ObjectId(args.hex) if args.hex else ObjectId.generate()
            print(json.dumps(oid.describe(), ensure_ascii=False, indent=2))
    except (BsonError, ValueError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
