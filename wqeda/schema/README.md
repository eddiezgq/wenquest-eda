# 格式文件（1.0）

一种格式一个文件，写法是 JSON Schema（2020-12）。这里管**结构**：有哪些字段、什么类型、哪些必填。位号对不对得上、网络在不在电路里这类跨字段的核对在 `wqeda/schema/` 的代码里（`design.py` 等）。定法见 ADR-0006。

| 文件 | 管什么 | 例子 |
| --- | --- | --- |
| `design.schema.json` | 设计描述：一块板子的四层 | `designs/drv-joint/design.yaml` |
| `variant.schema.json` | 变体：在一份设计描述上的改动清单 | `designs/drv-joint-b/variant.yaml` |
| `part.schema.json` | 元器件：引脚、参数、包络，每个数带出处 | `parts/BSC040N08NS5.yaml` |
| `block.schema.json` | 功能块说明：端口、参数、必接关系、有哪几样 | `wqeda/blocks/half_bridge.yaml` |
| `capability.schema.json` | 工厂工艺能力表 | `examples/factories/example-smt.yaml` |

规矩：

- 查不到依据的字段不写，不写估计值。只有两处用 `null` 表示“知道有这一项、还没定”：设计描述 L1 规格里没定的字段，工艺能力表里工厂没填的项。
- 只加可选字段升小版本（1.1）；改含义、删字段、加必填字段升大版本，并带转换程序。
- 改这里的文件单独成一个 PR，不和实现代码混在一起。
