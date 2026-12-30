# BsonForgeKit

零依賴 Python 3 BSON 編解碼工具：實作常用型別的編碼與解碼、ObjectId 生成與解析、與 Python 物件互轉、十六進位轉儲，並提供命令列工具。

[简体中文](README.md) · [English](README.en.md)

## 功能

- **編解碼**：double `0x01`、string `0x02`、embedded document `0x03`、array `0x04`、binary `0x05`（含 subtype 與舊 subtype 2）、ObjectId `0x07`、bool `0x08`、datetime `0x09`、null `0x0A`、int32 `0x10`、int64 `0x12`、decimal128 `0x13`（原始 16 位元組無損往返）。
- **型別對應**：`int` 自動選 int32/int64，也可用 `Int32`/`Int64` 明確指定；`bytes` 編為 binary，解碼為 `Binary`；naive datetime 以 UTC 處理，解碼回傳帶 UTC 時區的 datetime；int64 解碼為 `Int64` 以便往返保型。
- **ObjectId**：依規範生成（4 位元組時間戳 + 5 位元組程序隨機 + 3 位元組計數器，執行緒安全遞增），解析 hex，拆解時間戳/隨機段/計數器。
- **校驗**：文件長度、終止符、字串 NUL 結尾、陣列鍵序 `0..n-1`、bool 位元組、尾隨位元組等均嚴格校驗，異常統一拋 `BsonError`。
- **輔助**：`hexdump()` 經典偏移/十六進位/ASCII 轉儲；`to_jsonable()`/`from_jsonable()` 與 `$oid`/`$date`/`$numberLong`/`$binary`/`$decimal128` 擴充 JSON 形式互轉。

## 快速開始

```python
from bsonforgekit import encode, decode, ObjectId

raw = encode({"hello": "world", "_id": ObjectId.generate(), "tags": ["a", "b"]})
print(raw.hex())
print(decode(raw))

oid = ObjectId("507f1f77bcf86cd799439011")
print(oid.describe())   # 時間戳 / 隨機段 / 計數器
```

## 命令列

```bash
python3 bsonforgekit.py encode '{"hello": "world", "n": 42}' --dump
python3 bsonforgekit.py decode 160000000268656c6c6f0006000000776f726c640000
python3 bsonforgekit.py objectid                      # 生成
python3 bsonforgekit.py objectid 507f1f77bcf86cd799439011   # 解析
```

## 測試

```bash
python3 -m unittest -v   # 42 個測試，含 bsonspec 官方範例向量
```

## 授權

MIT
