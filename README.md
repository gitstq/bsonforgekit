# BsonForgeKit

零依赖 Python 3 BSON 编解码工具：实现常用类型的编码与解码、ObjectId 生成与解析、与 Python 对象互转、十六进制转储，并提供命令行工具。

[繁體中文](README.zh-TW.md) · [English](README.en.md)

## 功能

- **编解码**：double `0x01`、string `0x02`、embedded document `0x03`、array `0x04`、binary `0x05`（含 subtype 与旧 subtype 2）、ObjectId `0x07`、bool `0x08`、datetime `0x09`、null `0x0A`、int32 `0x10`、int64 `0x12`、decimal128 `0x13`（原始 16 字节无损往返）。
- **类型映射**：`int` 自动选 int32/int64，也可用 `Int32`/`Int64` 显式指定；`bytes` 编为 binary，解码为 `Binary`；naive datetime 按 UTC 处理，解码返回带 UTC 时区的 datetime；int64 解码为 `Int64` 以便往返保型。
- **ObjectId**：按规范生成（4 字节时间戳 + 5 字节进程随机 + 3 字节计数器，线程安全自增），解析 hex，拆解时间戳/随机段/计数器。
- **校验**：文档长度、终止符、字符串 NUL 结尾、数组键序 `0..n-1`、bool 字节、尾随字节等均严格校验，异常统一抛 `BsonError`。
- **辅助**：`hexdump()` 经典偏移/十六进制/ASCII 转储；`to_jsonable()`/`from_jsonable()` 与 `$oid`/`$date`/`$numberLong`/`$binary`/`$decimal128` 扩展 JSON 形式互转。

## 快速开始

```python
from bsonforgekit import encode, decode, ObjectId

raw = encode({"hello": "world", "_id": ObjectId.generate(), "tags": ["a", "b"]})
print(raw.hex())
print(decode(raw))

oid = ObjectId("507f1f77bcf86cd799439011")
print(oid.describe())   # 时间戳 / 随机段 / 计数器
```

## 命令行

```bash
python3 bsonforgekit.py encode '{"hello": "world", "n": 42}' --dump
python3 bsonforgekit.py decode 160000000268656c6c6f0006000000776f726c640000
python3 bsonforgekit.py objectid                      # 生成
python3 bsonforgekit.py objectid 507f1f77bcf86cd799439011   # 解析
```

## 测试

```bash
python3 -m unittest -v   # 42 个测试，含 bsonspec 官方示例向量
```

## 许可

MIT
