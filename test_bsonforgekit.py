import datetime as dt
import math
import unittest

from bsonforgekit import (
    Binary, BsonError, Decimal128, Int32, Int64, ObjectId,
    decode, encode, from_jsonable, hexdump, to_jsonable,
)

UTC = dt.timezone.utc


class TestRoundTrip(unittest.TestCase):
    def rt(self, doc):
        return decode(encode(doc))

    def test_empty(self):
        self.assertEqual(encode({}), b"\x05\x00\x00\x00\x00")
        self.assertEqual(self.rt({}), {})

    def test_known_vector_hello(self):
        # bsonspec example: {"hello": "world"}
        raw = bytes.fromhex("160000000268656c6c6f0006000000776f726c640000")
        self.assertEqual(encode({"hello": "world"}), raw)
        self.assertEqual(decode(raw), {"hello": "world"})

    def test_known_vector_array(self):
        # bsonspec example: {"BSON": ["awesome", 5.05, 1986]}
        raw = bytes.fromhex(
            "310000000442534f4e002600000002300008000000617765736f6d6500"
            "0131003333333333331440103200c20700000000")
        self.assertEqual(decode(raw), {"BSON": ["awesome", 5.05, 1986]})
        self.assertEqual(encode({"BSON": ["awesome", 5.05, 1986]}), raw)

    def test_double(self):
        self.assertEqual(self.rt({"x": 3.5})["x"], 3.5)

    def test_double_nan_inf(self):
        out = self.rt({"a": float("inf"), "b": float("nan")})
        self.assertTrue(math.isinf(out["a"]) and math.isnan(out["b"]))

    def test_string_unicode(self):
        self.assertEqual(self.rt({"s": "你好🌍"})["s"], "你好🌍")

    def test_embedded_doc(self):
        doc = {"a": {"b": {"c": 1}}}
        self.assertEqual(self.rt(doc), doc)

    def test_array_mixed(self):
        doc = {"arr": [1, "two", 3.0, True, None, [1], {"k": "v"}]}
        self.assertEqual(self.rt(doc), doc)

    def test_tuple_as_array(self):
        self.assertEqual(self.rt({"t": (1, 2)}), {"t": [1, 2]})

    def test_bool_not_int(self):
        out = self.rt({"t": True, "f": False})
        self.assertIs(out["t"], True)
        self.assertIs(out["f"], False)

    def test_null(self):
        self.assertIsNone(self.rt({"n": None})["n"])

    def test_int32_bounds(self):
        out = self.rt({"a": 2**31 - 1, "b": -2**31})
        self.assertEqual(out, {"a": 2**31 - 1, "b": -2**31})
        self.assertNotIsInstance(out["a"], Int64)

    def test_int_auto_int64(self):
        out = self.rt({"big": 2**31})
        self.assertEqual(out["big"], 2**31)
        self.assertIsInstance(out["big"], Int64)

    def test_explicit_int64_small(self):
        raw = encode({"v": Int64(5)})
        self.assertEqual(raw[4], 0x12)
        self.assertIsInstance(decode(raw)["v"], Int64)

    def test_explicit_int32(self):
        self.assertEqual(encode({"v": Int32(5)})[4], 0x10)

    def test_int_out_of_range(self):
        with self.assertRaises(BsonError):
            encode({"v": 2**63})
        with self.assertRaises(BsonError):
            Int32(2**31)

    def test_binary_default_subtype(self):
        out = self.rt({"b": b"\x01\x02\x03"})
        self.assertEqual(out["b"], Binary(b"\x01\x02\x03", 0))

    def test_binary_subtype_uuid(self):
        b = Binary(bytes(range(16)), 0x04)
        self.assertEqual(self.rt({"b": b})["b"], b)

    def test_binary_old_subtype2(self):
        b = Binary(b"old-data", 0x02)
        self.assertEqual(self.rt({"b": b})["b"], b)

    def test_datetime(self):
        when = dt.datetime(2026, 12, 30, 14, 0, 0, tzinfo=UTC)
        self.assertEqual(self.rt({"when": when})["when"], when)

    def test_datetime_naive_as_utc(self):
        out = self.rt({"when": dt.datetime(2020, 1, 1)})
        self.assertEqual(out["when"], dt.datetime(2020, 1, 1, tzinfo=UTC))

    def test_decimal128_roundtrip(self):
        d = Decimal128.from_hex("00" * 15 + "30")
        self.assertEqual(self.rt({"d": d})["d"], d)
        with self.assertRaises(BsonError):
            Decimal128(b"\x00" * 15)

    def test_key_order_preserved(self):
        doc = {"z": 1, "a": 2, "m": 3}
        self.assertEqual(list(self.rt(doc).keys()), ["z", "a", "m"])

    def test_many_fields(self):
        doc = {f"k{i}": i for i in range(200)}
        self.assertEqual(self.rt(doc), doc)


class TestObjectId(unittest.TestCase):
    def test_generate_unique(self):
        ids = {ObjectId.generate() for _ in range(200)}
        self.assertEqual(len(ids), 200)

    def test_hex_roundtrip(self):
        oid = ObjectId("507f1f77bcf86cd799439011")
        self.assertEqual(str(oid), "507f1f77bcf86cd799439011")
        self.assertEqual(len(oid.binary), 12)

    def test_parse_parts(self):
        oid = ObjectId("507f1f77bcf86cd799439011")
        self.assertEqual(oid.timestamp, 0x507F1F77)
        self.assertEqual(oid.random_value.hex(), "bcf86cd799")
        self.assertEqual(oid.counter, 0x439011)
        self.assertEqual(oid.generation_time.year, 2012)

    def test_counter_increments(self):
        a, b = ObjectId.generate(), ObjectId.generate()
        self.assertEqual((b.counter - a.counter) & 0xFFFFFF, 1)
        self.assertEqual(a.random_value, b.random_value)

    def test_in_document(self):
        oid = ObjectId.generate()
        self.assertEqual(decode(encode({"_id": oid}))["_id"], oid)

    def test_invalid(self):
        for bad in ["xyz", "507f1f77", "zz" * 12, 123]:
            with self.assertRaises(BsonError):
                ObjectId(bad)

    def test_describe(self):
        d = ObjectId("507f1f77bcf86cd799439011").describe()
        self.assertEqual(d["counter"], 0x439011)
        self.assertIn("generation_time", d)

    def test_ordering(self):
        self.assertLess(ObjectId("00" * 12), ObjectId("ff" * 12))


class TestErrorsAndHelpers(unittest.TestCase):
    def test_truncated(self):
        with self.assertRaises(BsonError):
            decode(encode({"a": 1})[:-2])

    def test_trailing_bytes(self):
        with self.assertRaises(BsonError):
            decode(encode({"a": 1}) + b"\x00")

    def test_bad_length(self):
        with self.assertRaises(BsonError):
            decode(b"\x03\x00\x00\x00\x00")

    def test_unknown_type(self):
        raw = bytearray(encode({"a": 1}))
        raw[4] = 0x7F
        with self.assertRaises(BsonError):
            decode(bytes(raw))

    def test_bad_bool(self):
        raw = bytearray(encode({"a": True}))
        raw[-2] = 0x05
        with self.assertRaises(BsonError):
            decode(bytes(raw))

    def test_non_dict_top(self):
        with self.assertRaises(BsonError):
            encode([1, 2])
        with self.assertRaises(BsonError):
            encode({1: "x"})

    def test_key_with_nul(self):
        with self.assertRaises(BsonError):
            encode({"a\x00b": 1})

    def test_unsupported_value(self):
        with self.assertRaises(BsonError):
            encode({"a": object()})

    def test_hexdump(self):
        out = hexdump(b"hello world, bson!")
        self.assertIn("00000000", out)
        self.assertIn("|hello world, bso|", out)
        self.assertEqual(hexdump(b""), "")

    def test_jsonable_roundtrip(self):
        doc = {"_id": ObjectId("507f1f77bcf86cd799439011"),
               "when": dt.datetime(2026, 1, 1, tzinfo=UTC),
               "big": Int64(2**40), "bin": Binary(b"\x01", 0x04), "n": 1}
        back = from_jsonable(to_jsonable(doc))
        self.assertEqual(back, doc)


if __name__ == "__main__":
    unittest.main()
