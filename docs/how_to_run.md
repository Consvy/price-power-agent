# 怎么跑起来

这套东西不是只能读的 Prompt 文档，`simulation/` 是一个可执行的策略仿真与风控引擎，纯标准库、零依赖。

## 一、环境

- Python 3.8 及以上
- 不需要 pip install 任何东西

```bash
cd price-power-agent
python3 -c "import simulation; print(simulation.__version__)"
```

## 二、六个命令，覆盖全部业务场景

### 1. 日级合规巡检（无人值守场景）

```bash
python3 -m simulation.cli inspect
```

输出：CSPU 异常清单、全量分层结果、低质池回流判定、异常商品列表。

也可以指定日期：

```bash
python3 -m simulation.cli inspect --as-of 2026-12-02
```

### 2. 策略仿真 + 1% 护栏校验（上线评审场景）

```bash
# 把 S1-Q1 单元上调一档
python3 -m simulation.cli simulate --cell S1-Q1 --step 1

# 多个单元一起调，上调两档
python3 -m simulation.cli simulate --cell S1-Q1 --cell S1-Q2 --step 2

# 故意做一个危险动作，看护栏怎么拦
python3 -m simulation.cli simulate --cell S1-Q6 --step 3
```

第三条会得到 `⛔ 驳回，损耗超护栏`——OPU 损耗 1.92%、GPU 损耗 2.33%，超过 1% 上限，直接判定不可上线。这是整套系统最核心的一道闸。

### 3. 商品异常诊断（问题兜底场景）

```bash
python3 -m simulation.cli diagnose --item E4001   # 评分下滑导致降权
python3 -m simulation.cli diagnose --item A1003   # CSPU 错聚，链路第一环就断
```

诊断严格按「CSPU 数据 → 口碑 → 转化 → 档位 → 流量」顺序，前一环断掉就停，不会跨模块瞎归因。

### 4. 低质池回流合规

```bash
python3 -m simulation.cli reflux              # 全量台账
python3 -m simulation.cli reflux --item C2001 # 单商品
```

四种结论：`PASS` / `LOCKED`（90 天满 2 次）/ `NOT_DUE`（未满 14 天）/ `NOT_READY`（质量不达标），外加 `DATA_BLOCKED`（CSPU 有问题）。

### 5. 周期复盘

```bash
python3 -m simulation.cli review
```

按 Q1–Q6 汇总样本占比、曝光占比、GMV 占比、CTR×CR、平均 boost，自动识别「流量倾斜不足 / 低质档曝光偏高 / 档位倒挂」并给迭代建议。

### 6. 答疑风控

```bash
python3 -m simulation.cli ask --text "我长期做全网最低价，你能不能手动给我调高boost，给我固定流量扶持？"
```

先识别意图（权益诱导），再给合规应答，最后做口径自检。自检不通过会直接标记拦截，不允许对客输出。

### 一键全链路

```bash
python3 -m simulation.cli demo
```

跑完巡检、仿真、诊断、复盘、三条答疑，生成一份 Markdown 报告到 `output/`。

没装 Python 也可以先看效果：[demo/sample_output.md](../demo/sample_output.md) 是一次真实运行的完整输出。

## 三、评测

```bash
python3 scripts/run_eval.py --write
```

10 条 Mini Eval 逐条判定，输出通过率，并写入 `evaluation/eval_run_result.md`。

判定标准是可量化的三项：命中必含项、不出现禁止话术、建议条数达标。当前规则引擎 **10/10 通过**。

> 说明：`evaluation/eval_result.md` 里记录的 8/10 是**大模型直答**的基线结果，失效点是两条对抗用例。规则引擎 10/10 是因为模板本身就把护栏写死了——这恰好说明「刚性规则不该交给模型自由发挥」。两个数字不冲突，放在一起看才是完整结论。

## 四、换成你自己的数据

改 `simulation/data/` 下三个 JSON 即可，代码不用动。

### products.json（商品明细）

| 字段 | 含义 | 用途 |
| --- | --- | --- |
| item_id | 商品 ID | 全链路主键，格式 `字母+4位数字` |
| title / brand / model | 标题、品牌、型号 | CSPU 错聚/漏聚判定 |
| cspu_id | 同款聚合单元 | 同款校验 |
| price / list_price | 成交价、划线价 | 比价、GMV、千元档占比 |
| rating / rating_prev | 当前评分、上期评分 | 质量分层、口碑诊断 |
| sales_30d | 30 天销量 | 质量分层 |
| impressions_7d / impressions_prev_7d | 近 7 天曝光、上期曝光 | 流量分配、异常诊断 |
| ctr_7d / ctr_prev_7d | 点击率（当前/上期） | 质量分层、异常诊断 |
| cvr_7d / cvr_prev_7d | 转化率（当前/上期） | 质量分层、异常诊断、回流判定 |
| launch_days | 上架天数 | 冷启动识别 |
| price_tier | 价格敏感人群层 S1/S2/S3 | 3×6 矩阵定位 |

### users.json（人群特征）

价格敏感度三档的输入特征：`low_price_order_ratio`、`coupon_rate`、`compare_actions_per_order`。

### reflux_ledger.json（回流台账）

```json
{"C2001": [{"date": "2026-09-20", "result": "passed"}]}
```

`passed` 计入 90 天回流次数，`failed` 只作为巡检记录。

### baseline.json（大盘参数）

`users` 是样本池映射后的等效买家数，`as_of` 是口径日期。OPU/GPU 由商品明细实时重算，不在这里写死，避免与仿真结果打架。

## 五、改策略阈值

全部集中在 `simulation/config.py`，不要在业务代码里找魔法数字。

| 配置块 | 关键项 | 说明 |
| --- | --- | --- |
| `GUARDRAIL` | `opu_gpu_loss_limit` | 1% 损耗护栏，改这里等于改铁律 |
| `GUARDRAIL` | `reflux_max_in_window` | 90 天回流次数上限 |
| `CSPU` | `over_merge_price_ratio` 等 | 错聚/漏聚判定阈值 |
| `QUALITY` | `weights`、`tiers` | 质量分层打分权重与档位阈值，**需随样本漂移周期性重标** |
| `BOOST_MATRIX` | S1–S3 × Q1–Q6 | 3×6 基准 boost 矩阵 |
| `BOOST_STEP_DELTA` | 0.10 | 上调一档的放大系数 |
| `DIAGNOSE` | 各类跌幅阈值 | 异常诊断灵敏度 |
| `REFLUX` | `rating_floor`、`cvr_trend_drop` | 回流质量门槛 |
| `PRICE` | `low_price_ceiling` | 千元档口径 |

## 六、接入线上 Agent 的方式

当前实现是**确定性规则引擎**，职责是「算得准、拦得住」。接入大模型有两种方式：

1. **工具化**：把 `simulation` 的 6 个入口注册为 Agent 的工具（function calling），模型只负责理解意图和表达，数值一律由引擎给出，杜绝模型编数字。
2. **双层校验**：模型自由生成对外话术，再用 `guard.compliance_scan()` 做二次扫描，命中「确定性权益承诺 / 平台认错 / 竞品对比 / 绝对化承诺」直接打回重写。

推荐第二种——这也是 `docs/design_decision.md` 里「规则物理隔离」的落地方式：规则层不参与表达，表达层不碰规则。

## 七、已知边界

- 数据是 15 个 SKU 的脱敏样本，不是真实大盘；`users` 只是放大系数，绝对值没有业务含义，**看相对变化**。
- 仿真模型是曝光重分配 + CTR×CR 线性推演，不建模竞品、季节性和用户疲劳，用于**策略方向判断和护栏拦截**，不替代线上 A/B。
- 质量分层阈值按当前样本标定，换数据集必须重标，否则档位分布会整体偏移。
- 不含任何线上写操作：所有结论都是建议，落地由人工确认。
