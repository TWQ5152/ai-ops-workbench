# ai-ops-workbench

**单均监控工作台** —— 把每天从多张 Excel 导出到「看清哪些站掉队、折成钱、生成播报」的过程，压缩成一条命令的本地优先运营工具。

> 这是一个**脱敏演示版**：仓库内所有站点、商务、金额均由脚本生成（640 个示例站），不含任何真实业务数据或密钥。真实内部版只做私有备份。

![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&logoColor=white)
![Frontend](https://img.shields.io/badge/frontend-vanilla%20JS%20%C2%B7%20no%20build-f7df1e?logo=javascript&logoColor=black)
![Backend](https://img.shields.io/badge/backend-none%20%C2%B7%20local--first-0f7a46)
![License](https://img.shields.io/badge/license-MIT-blue)

![演示面板截图](docs/assets/screenshot-dashboard.png)

## 这是什么

运营每天要回答四个问题：**哪些站单均掉队了？是价差变了还是经营问题？缺口折成钱是多少？今天找谁谈、谈多少？**

这个工具把答案做成了一个双击就能打开的纯静态面板：

- **一条命令更新**：扫描导出目录 → 自动认出最新的毛利表、销量表、价差表 → 合并进事实表 → 算出预期与分级 → 生成数据包
- **统一口径**：`pipeline/rules.py` 一个地方定义全部公式，面板、播报、趋势共用，不再每人一套 Excel
- **面向动作**：红 / 黄 / 蓝（观察）/ 达标四级；每站给出月影响、责任缺口、价差需提与可行性
- **本地优先**：无后端、无数据库、数据不出本机；页面用 `file://` 直接能开
- **一键播报**：按商务生成播报文案，复制即可发群 / 私聊

## 效果（来自内部真实版的运行数据）

| 指标 | 之前 | 之后 |
|---|---|---|
| 每日数据更新 | 3 张 Excel 手工 VLOOKUP、拼表，约 **1 小时** | 一键运行，**秒级**完成合并与出包 |
| 覆盖范围 | 手工挑站，口径因人而异 | **600+ 站**全量纳入、统一分级 |
| 重复导入 | 容易重复计数 / 互相覆盖 | 按 `日期+油站+渠道` 只填空不覆盖，**幂等** |
| 播报分发 | 逐个私聊、截图 | 按商务生成文案，一键复制 |
| 数据安全 | 散落在多份本地表 | 真实数据与密钥不进 Git，仅本机持有 |

## 架构

![系统架构](docs/assets/architecture.svg)

```
系统导出 xlsx / csv
      │  ① 按文件名关键词 + 修改时间取最新一份
      ▼
pipeline/run_daily.py
      │  ② 合并事实表：只填空不覆盖（幂等）
      ▼
data/fact_daily.csv + data/spread_daily.csv
      │  ③ rules.py：单均 → 预期 → 偏差率 → 分级 → 缺口 / 价差需提
      ▼
demo/data/mock-data.js  (window.DJ_DEMO = {...})
      │  ④ <script> 加载，file:// 直接可用
      ▼
demo/index.html   纯静态面板 · 无构建 · 无依赖
```

更详细的设计取舍见 [`docs/architecture.md`](docs/architecture.md)。

## 技术选型与理由

| 选择 | 为什么不是别的 |
|---|---|
| **纯本地、无后端** | 数据是内部敏感资产，不能上云；使用者的电脑也不适合装数据库/服务 |
| **Python 做数据管道** | 读 xlsx、做聚合、写文件最顺手；`openpyxl` 足够，无需 pandas |
| **数据包写成 `.js` 而不是 `fetch(json)`** | `file://` 下浏览器禁止跨域读取本地 JSON；`<script src>` 没这个限制，双击 html 即可用 |
| **原生 JS 前端（无框架、无构建）** | 零安装、零构建、任何一台办公电脑双击就能开；演示页面 30KB 级 |
| **事实表用 CSV，只填空不覆盖** | 人能直接看、能 diff；两张表分两次导不会互相冲掉，重复跑结果一致 |
| **VBS 一键入口** | Windows 办公环境里双击即用，不要求开终端 |
| **Git 只跟踪代码 / 模板 / mock** | 真实数据、密钥、导出文件全部 `.gitignore`；备份走私有库，展示走公开库 |

## 快速开始

```bash
# 1. 安装依赖（只有一个）
pip install -r requirements.txt

# 2. 跑每日管道：读取 mock/sample_downloads 里的样例导出，生成面板数据包
python pipeline/run_daily.py

# 3. 打开面板（直接双击文件即可，无需起服务）
#    demo/index.html
```

想重新生成样例数据（固定随机种子，结果可复现）：

```bash
python mock/make_mock.py
python pipeline/run_daily.py
```

跑测试：

```bash
python -m unittest discover -s tests -v
```

Windows 上可双击 `scripts/daily-update.vbs` 作为每日入口（等价于执行 `python pipeline/run_daily.py`）。

### 预期输出

```
== 识别到的文件 ==
  profit  油品汇总情况 (1).xlsx
  liters  油站销量数据 (1).xlsx
  spread  高德日价差留存-示例.csv
  baseline 上月基线-快照.csv
== 事实表合并（只填空不覆盖）==
  毛利表: 新增 35840 行 / 填值 71680 / 保留原值 0
  销量表: 新增 0 行 / 填值 35840 / 保留原值 0
== 价差表 ==
  有效 92#+高德 17354 行，过滤掉 95#/其他来源 3769 行
== 面板数据包 ==
  截止 2026-12-28 · 640 站 · 待处理 115（红 47 / 黄 68）· 缺口 -83,077 元
```

再跑一次结果相同（幂等）：销量表会显示「填值 0 / 保留原值 35840」。

## 演示页面

| 站点明细 | 商务播报 |
|---|---|
| ![桌面面板](docs/assets/screenshot-dashboard.png) | ![商务播报](docs/assets/screenshot-owners.png) |

窄屏 / 手机宽度下自动改为卡片 + 可横向滚动的表格：

<img src="docs/assets/screenshot-mobile.png" width="360" alt="窄屏效果">

- 分级筛选（全部 / 红 / 黄 / 蓝 / 达标）+ 搜索 + 按商务筛选 + 排序
- 点任意站点：看近 14 日单均走势（虚线 = 预期单均）、偏差拆解、月影响、责任缺口、价差需提与可行性
- 「商务播报」视图：每个商务一张卡，列出前 3 个待办站与生成好的播报文案，一键复制
- 页面内「口径与公式」可展开，公式与 `rules.py` 一一对应

在线演示（在仓库 `Settings → Pages → Source` 选择 **GitHub Actions**，推送后自动发布）：

<https://twq5152.github.io/ai-ops-workbench/>

## 口径速查

| 指标 | 公式 / 规则 |
|---|---|
| 单均 | `毛利 ÷ 订单数`（元/单） |
| 预期单均 | `上月单均 + b × (本月价差 − 上月价差)`，`b = 3.0` |
| 偏差率 | `(本月单均 − 预期单均) ÷ 预期单均` → `≤ -15%` 红，`≤ -8%` 黄，`< 0` 蓝（观察），`≥ 0` 达标 |
| 月影响（钱） | `全月预估毛利 − 上月毛利`；`全月预估毛利 = 本月已实现 + 日均毛利 × 剩余天数` |
| 责任缺口 | `min(0, (本月单均 − 预期单均) × 全月预估订单)`，只算负向、不与超额站相抵 |
| 价差需提 | `(预期单均 − 本月单均) × (1 − 30%) ÷ b`；`≤ 0.10` 容易、`≤ 0.20` 可行、`> 0.20` 偏难 |
| 价差口径 | 只认 `92# + 高德`；本月与上月同为「期间日均」；`|Δ价差| < 0.05` 视为持平，不计算达标率 |

两个容易混的点，在实现里是分开的：

- **月影响 ≠ 责任缺口**：前者是"钱"（价差行情导致的自然变化也算），后者只算站点头上的负向缺口；
- **偏差率 ≠ 达标率 ρ**：前者是所有站统一看"实际 vs 预期"；后者只在价差明显扩大（`Δ > 0.05`）时计算，`ρ = 实际提升 ÷ (b × Δ价差)`，带分母护栏，避免算出 300%、1000%。

## 目录结构

```
ai-ops-workbench/
├── demo/                       # 静态演示页（GitHub Pages 部署目录）
│   ├── index.html
│   ├── demo.css
│   ├── demo.js
│   └── data/mock-data.js       # 由 pipeline 生成（已提交，Pages 可直接托管）
├── pipeline/
│   ├── run_daily.py            # 每日管道：识别 → 合并 → 计算 → 出包
│   └── rules.py                # 口径公式（纯函数，可单测）
├── mock/
│   ├── make_mock.py            # 生成 640 个示例站的假数据
│   └── sample_downloads/       # 生成好的样例导出（直接可跑）
├── scripts/
│   └── daily-update.vbs        # Windows 每日一键入口
├── tests/
│   └── test_rules.py           # 口径单测
├── docs/
│   ├── architecture.md
│   └── assets/                 # 架构图 + 截图
├── requirements.txt
└── LICENSE
```

## 脱敏说明

- 站点名（`示例站-001`…）、区域（`示例一区`…）、商务（`商务A`…）、金额全部由 `mock/make_mock.py` 以固定种子伪随机生成；
- 仓库内不包含任何真实的公司名、人名、站点名、门店编号、金额、Webhook、Token、密码或内网地址；
- 截图由本仓库的 demo 页面用 Edge headless 直接渲染，不是真实面板的截图；
- 真实内部版的数据、密钥与本仓库完全隔离：私有库只跟踪代码与模板，`data/`、`*.local.json`、`deploy.json` 等全部忽略。

## Roadmap

- [ ] 阈值移到 `config.json`，面板内可调并持久化
- [ ] 数据体检报告（缺失日期、价差天数不足、单均跳变告警）
- [ ] 钉钉机器人推送（Webhook 走本机环境变量）
- [ ] demo 冒烟测试（Playwright）
- [ ] 按商务拆分手机页（一人一页，仅含自己的站）

## License

[MIT](LICENSE)
