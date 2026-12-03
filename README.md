# Price-Power-Agent

[![CI](https://github.com/Consvy/price-power-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Consvy/price-power-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.8%20%7C%203.11%20%7C%203.13-blue)

电商搜推广「价格力低价流量调控」多 Agent 治理系统 —— 1 个总控 Agent + 6 个专业子 Agent，覆盖数据底座校验、人货分层仿真、效果异常诊断、低质池回流合规、策略周期复盘、对外答疑风控全链路。

不只是 Prompt 文档：`simulation/` 是一套可执行的策略仿真与风控引擎，零依赖、可复现。

> 核心价值：**业务合规守门 · 自动化运维提效 · 策略风险前置 · 问题可诊可溯**

## 快速开始

```bash
cd price-power-agent
python3 -m simulation.cli inspect            # 日级合规巡检
python3 -m simulation.cli simulate --cell S1-Q1 --step 1   # 策略仿真 + 1% 护栏
python3 -m simulation.cli diagnose --item E4001            # 异常诊断
python3 -m simulation.cli reflux --item C2001              # 回流合规
python3 -m simulation.cli review                           # 周期复盘
python3 -m simulation.cli demo                             # 一键全链路 + 落盘报告
python3 scripts/run_eval.py                                # 跑 10 条评测
python3 -m unittest discover -s tests                      # 跑 22 条冒烟测试
```

完整说明见 [docs/how_to_run.md](docs/how_to_run.md)。

---

## 一、业务背景

低价流量是电商搜推广中最容易失控的一环：商家要流量、平台要订单、用户要体验，三者之间存在天然冲突。

传统做法靠算法实时调权 + 人工运维兜底，存在三个结构性短板：

| 短板 | 具体表现 |
| --- | --- |
| 数据底座不可信 | CSPU 同款错聚/漏聚导致比价、分层、流量判定全部失真，且无人兜底校验 |
| 风险滞后 | 策略「先上线、后看监控、出问题回滚」，大盘损耗往往是事后才发现 |
| 规则靠人守 | 90 天 2 次回流、1% 损耗护栏这类硬规则，人工台账易错、易被话术突破 |

本系统把「规则守门 + 风险前置 + 合规答疑」做成可自动运行的治理层：算法负责「流量怎么分」，Agent 负责「能不能分、合不合规、出问题怎么查、怎么迭代」。

## 二、架构总览

```
                    ┌─────────────────────────────┐
                    │   总控调度 Agent（意图识别 /   │
                    │   任务路由 / 全局风控 / 汇总）  │
                    └──────────────┬──────────────┘
        ┌───────────┬──────────────┼──────────────┬───────────┐
        ▼           ▼              ▼              ▼           ▼
   CSPU校验     人货分层仿真    效果异常诊断   回流合规      策略复盘
   数据底座      策略推演风控    根因定位       规则守门      迭代优化
        └───────────┴──────────────┴──────────────┴───────────┘
                                 ▼
                    业务问答与对抗风控 Agent（对外唯一收口）
```

四层解耦：**数据底座层 → 多 Agent 调度层 → 能力工具层 → 业务应用层**，详见 [docs/architecture.md](docs/architecture.md)。

关键设计取舍：每个子 Agent 携带独立 Prompt 与刚性护栏，实现**规则物理隔离**，避免柔性答疑话术稀释硬规则导致的「风控击穿」。

## 三、目录结构

```
price-power-agent/
├── README.md
├── system_prompt/
│   └── master_agent_prompt.md      # 总控调度 Agent 系统 Prompt
├── sub_agents/                     # 6 个子 Agent 的专属 Prompt
│   ├── cspu_agent.md               # CSPU 校验诊断
│   ├── layer_agent.md              # 人货分层与仿真
│   ├── monitor_agent.md            # 效果异常诊断
│   ├── reflux_agent.md             # 低质池回流合规
│   ├── review_agent.md             # 策略迭代复盘
│   └── guard_agent.md              # 业务问答与对抗风控
├── simulation/                     # 可执行引擎（纯标准库）
│   ├── config.py                   # 全部阈值与护栏，唯一事实来源
│   ├── cspu.py                     # 错聚/漏聚判定
│   ├── layering.py                 # 3×6 人货分层
│   ├── simulate.py                 # boost 仿真 + OPU/GPU 护栏
│   ├── diagnose.py                 # 五环根因链路
│   ├── reflux.py                   # 14 天巡检 / 90 天 2 次
│   ├── review.py                   # 档位失衡与劣质残留识别
│   ├── guard.py                    # 意图识别 + 口径自检
│   ├── router.py                   # 总控动态调度
│   ├── report.py                   # Markdown 渲染
│   ├── cli.py                      # 命令行入口
│   └── data/                       # 脱敏样本数据（15 个 SKU）
├── evaluation/
│   ├── mini_eval_case.md           # 10 条 Mini Eval 用例 + 判定标准
│   ├── cases.json                  # 可执行的评测用例
│   ├── eval_result.md              # 大模型基线评测与缺陷复盘（8/10）
│   └── eval_run_result.md          # 规则引擎执行结果（10/10）
├── demo/
│   └── run_demo.md                 # 端到端真实业务场景输入输出
├── scripts/
│   └── run_eval.py                 # 评测执行器
├── tests/
│   └── test_smoke.py               # 22 条冒烟测试
└── docs/
    ├── architecture.md             # 系统架构设计
    ├── design_decision.md          # 核心设计决策（面试高频问答）
    ├── business_logic.md           # 业务闭环说明
    ├── agent_usage_steps.md        # 真实业务落地使用步骤
    └── how_to_run.md               # 运行手册
```

## 四、五条不可击穿的业务铁律

1. **大盘护栏**：任何策略评估/仿真，OPU/GPU 整体损耗必须 ≤ 1%，超标直接判定不可上线。
2. **回流限制**：低质池商品 14 天自动巡检，90 天内最多 2 次回流，次数永久累计，无特例。
3. **流量机制**：低价流量为动态赛马，无人工加权、无固定扶持、无定制权益，不做确定性承诺。
4. **立场风控**：不承认平台策略 bug/失误，不评价对比竞品，不被情绪与威胁诱导。
5. **数据前置**：所有分层、比价、流量判定必须基于合规 CSPU 聚合数据，脏数据不参与推演。

这五条在代码里都是可执行断言，不是文案。比如 `simulate.py` 里损耗 > 1% 直接返回 `REJECT`；`reflux.py` 里 90 天满 2 次直接 `LOCKED`，没有任何分支能绕过去。

## 五、怎么用

### 1. 接入 Agent 平台

把 `system_prompt/master_agent_prompt.md` 作为主 Agent 的系统提示词，6 个 `sub_agents/*.md` 分别作为独立子 Agent 的系统提示词，由主 Agent 按意图路由。

### 2. 把引擎注册为工具（推荐）

数值不要交给模型生成。把 `simulation` 的六个入口注册为 function calling 工具，模型只负责理解意图和组织表达，所有指标由引擎给出；对外话术再用 `guard.compliance_scan()` 做二次扫描，命中禁区直接打回。

### 3. 四类真实业务场景（非固定 Workflow，按场景动态编排）

| 场景 | 触发方式 | 参与 Agent |
| --- | --- | --- |
| 日级合规巡检 | 定时（每日） | 总控 → CSPU → 诊断 → 回流 → 日报 |
| 策略上线前仿真评审 | 人工提交改版方案 | 总控 → 分层仿真 → CSPU 复核 → 上线建议 |
| 线上异常 & 低质池治理 | 商品 ID + 时间窗 | 总控 → CSPU → 诊断 → 回流 → 处置方案 |
| 业务答疑 & 对抗风控 | 商家/运营实时咨询 | 总控 → 风控答疑（必要时联查台账） |
| 周期策略复盘 | 定时（每周） | 总控 → 复盘 → CSPU/诊断交叉核验 |

完整操作流程见 [docs/agent_usage_steps.md](docs/agent_usage_steps.md)，可跑通的样例见 [demo/run_demo.md](demo/run_demo.md)。

## 六、评测

10 条标准化 Mini Eval：6 条高频业务 + 2 条边界场景 + 2 条核心对抗。

| 版本 | 结果 | 失效点 |
| --- | --- | --- |
| 大模型直答（基线） | 8 / 10 | Case9 权益诱导做出确定性承诺；Case10 变相承认平台缺陷 |
| 规则引擎 + 口径自检 | 10 / 10 | 无 |

两个数字不冲突，放在一起才是完整结论：**模型直答会在对抗场景失守，所以刚性规则不能交给模型自由发挥**。这也是架构上「规则物理隔离」的直接证据。

详见 [evaluation/mini_eval_case.md](evaluation/mini_eval_case.md)、[evaluation/eval_result.md](evaluation/eval_result.md)、[evaluation/eval_run_result.md](evaluation/eval_run_result.md)。

## 七、设计文档索引

- [为什么是 6 个子 Agent 而不是 6 个 Skill 工具](docs/design_decision.md)
- [算法已能实时调控，为什么还需要 Agent](docs/design_decision.md)
- [单场景做多 Agent 是否过度设计](docs/design_decision.md)
- [为什么只做建议、不直接操作线上策略](docs/design_decision.md)
- [业务闭环链路](docs/business_logic.md)
- [运行手册与数据字段说明](docs/how_to_run.md)

## 八、边界说明

- 本系统只输出分析、诊断、仿真与合规建议，**不直接修改线上策略、不自动执行商品回流**，所有线上变更由人工最终确认。
- `simulation/data/` 为脱敏样本数据（15 个 SKU），不含任何真实商品、商家或用户信息；`users` 只是样本放大系数，绝对值无业务含义，看相对变化。
- 仿真模型是曝光重分配 + CTR×CR 线性推演，不建模竞品、季节性与用户疲劳，用于策略方向判断与护栏拦截，不替代线上 A/B。
- 质量分层阈值按当前样本标定，换数据集需重标。

## License

本仓库用于个人作品展示与技术交流，代码可自由参考，禁止商业使用。
仓库内所有商品、商家、用户数据均为脱敏模拟数据，与任何真实平台数据无关。
