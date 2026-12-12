# 标定与裁切班接口

## 业务对象

程序记录材料、基准、最少独立件数、单机预算和联合中心预算。每个面板版本先通过 `stage` 接收一个或多个现场分片，再用 `seal` 固定内容。同一逻辑件、同一测点的一致重送只计一次，冲突重送拒绝整个新分片。

每条读数包含 `piece`、`channel`、`fixture`、`status`、`reference` 和 `measured`。只有 `verified` 的行可参与诊断。`port` 和 `starboard` 的单机报告使用各自边际观测；`center` 的联合报告仅采用两机在同一基准、同一件上的有效配对。同件两路指向不同参考边时判为证据内部不相容，明确不可用。

## 命令

| 命令 | 作用 |
| --- | --- |
| `program` | 登记不可变的程序和预算版本 |
| `programs` | 按材料或基准查看程序 |
| `program-show` | 读取一个程序 |
| `stage` | 接收面板分片，幂等合并同一件 |
| `seal` | 冻结当前面板修订 |
| `diagnose` | 生成绑定程序、修订和封条的证据报告 |
| `compare` | 比较两个已封面板的单机与联合变化 |
| `verify` | 按证据标识读取历史报告 |
| `open-shift` | 以联合或单机布局开启班次 |
| `refresh` | 将班次切到更新的合格面板 |
| `shift` | 读取当前计划、证据和工单统计 |
| `journal` | 分页读取班次事件 |
| `queue` | 登记裁切或单机复核工单 |
| `jobs` | 列出班次工单与既有票据 |
| `claim` | 用请求标识签发一份实物票据 |
| `receipt` | 按班次和工单读取原票据 |
| `request-receipt` | 按原始请求读取票据 |
| `storage-check` | 检查 SQLite 完整性和结构 |
| `inventory` | 读取本地档案计数 |
| `acceptance` | 复跑联合资格与班次交割两项验收 |

命令行子命令后的 JSON 使用对应 HTTP 路由同样的字段。`serve` 提供：

```text
GET  /healthz
GET  /routes
POST /programs/put       POST /programs/list      POST /programs/show
POST /panels/stage       POST /panels/seal        POST /panels/diagnose
POST /panels/compare     POST /panels/verify      POST /shifts/open
POST /shifts/refresh     POST /shifts/show        POST /shifts/journal
POST /jobs/queue         POST /jobs/list          POST /jobs/claim
POST /jobs/receipt       POST /jobs/request-receipt
POST /storage/check      POST /inventory           POST /acceptance/verify
```

## 结果与拒绝

诊断返回单机边际功率、联合配对功率、准用结论、证据标识、修订和封条。联合结果带 `support`、`pairs`、`loose`、`incompatible` 和 `usable`；低于最少独立件数、证据内部不相容或超过预算时保留明确不可用状态。班次计划固定在开启时的合格证据上，刷新失败不改变原计划。

带 `layout=joint` 的班次在改正面板上刷新时可能进入 `mode=single_review`：计划只保留合格单机，组合工单状态变为 `handed_to_manual_review`；该班之后不能再恢复联合交付，新合格联合面板需开下一班。若新封面板已使联合证据失效但班次尚未刷新，组合工单显示为 `suspended` 且拒绝签出（`review_pending`）。票据包含实际中间值、所用证据、签发代次和计划模式。同一请求重送返回原票据；请求标识被另一工单或测点组合使用时拒绝。班次结束、计划已更换或证据已不可用时，未领工单必须按当前计划给出可读状态。
