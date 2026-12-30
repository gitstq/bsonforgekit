# BsonForgeKit

A zero-dependency Python 3 BSON codec: encode/decode common BSON types, generate and parse ObjectIds, convert to/from Python objects, hex-dump bytes, plus a CLI.

[简体中文](README.md) · [繁體中文](README.zh-TW.md)

## Features

- **Codec**: double `0x01`, string `0x02`, embedded document `0x03`, array `0x04`, binary `0x05` (subtypes incl. legacy subtype 2), ObjectId `0x07`, bool `0x08`, datetime `0x09`, null `0x0A`, int32 `0x10`, int64 `0x12`, decimal128 `0x13` (lossless raw 16-byte round-trip).
- **Type mapping**: `int` auto-selects int32/int64, or force with `Int32`/`Int64`; `bytes` encodes as binary and decodes to `Binary`; naive datetimes are treated as UTC and decode to aware UTC datetimes; int64 decodes to `Int64` so round-trips preserve the type.
- **ObjectId**: spec-compliant generation (4-byte timestamp + 5-byte per-process random + 3-byte thread-safe counter), hex parsing, and breakdown of timestamp/random/counter.
- **Validation**: document length, terminator, string NUL termination, array key order `0..n-1`, bool byte, and trailing bytes are strictly checked; all failures raise `BsonError`.
- **Helpers**: `hexdump()` classic offset/hex/ASCII dump; `to_jsonable()`/`from_jsonable()` for `$oid`/`$date`/`$numberLong`/`$binary`/`$decimal128` extended-JSON forms.

## Quick start

```python
from bsonforgekit import encode, decode, ObjectId

raw = encode({"hello": "world", "_id": ObjectId.generate(), "tags": ["a", "b"]})
print(raw.hex())
print(decode(raw))

oid = ObjectId("507f1f77bcf86cd799439011")
print(oid.describe())   # timestamp / random / counter
```

## CLI

```bash
python3 bsonforgekit.py encode '{"hello": "world", "n": 42}' --dump
python3 bsonforgekit.py decode 160000000268656c6c6f0006000000776f726c640000
python3 bsonforgekit.py objectid                      # generate
python3 bsonforgekit.py objectid 507f1f77bcf86cd799439011   # parse
```

## Tests

```bash
python3 -m unittest -v   # 42 tests, including official bsonspec example vectors
```

## License

MIT
