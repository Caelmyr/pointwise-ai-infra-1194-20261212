# 联合资格与班次交割（策略一：单机复核）

本说明记录 TrackProof 当前采用的业务策略、判定口径和可复跑验收方式。
只使用 Python 3.11 标准库，全程离线。

## 采用哪种策略

同一改正面板支持两种合规策略，本项目**实际实现策略一 `single_review`**：

- 第一次自动裁切出库后，若改正后的冻结面板不再成立联合基准，剩余班次
  只交付单机复核；
- 已合格的 `port`、`starboard` 单机仍可正常领票；
- 未领的 `center` 组合任务移交人工（`handed_to_manual_review`），保留原
  工单标识、工位与交付点，不产生第二份自动票据；
- 之后即使补到合格的联合面板，也不能让本班恢复联合交付，只能通过
  `open-shift` 开下一班。

策略二（保留联合计划并暂停）没有实现，也没有策略开关。

## A. 诊断口径

`diagnose` 对当前冻结面板逐站给出支持数、偏差功率、预算和准用结果，并
绑定程序版本、面板修订和封条。计算口径：

| 站 | 样本 |
| --- | --- |
| `port` | 本路 `verified` 读数的 `measured - reference` |
| `starboard` | 同上 |
| `center` | 只取同一 `reference`、同一 `piece` 上两路都 `verified` 的配对，残差取两路残差的平均 |

因此：

- 输入顺序、分包边界、重复投递（同件同值只计一次）和任意大公共参考平移
  都不改变结论；
- 某件只有一路读数时记为 `loose`，不补足联合支持；
- 同件两路却指向不同参考边时记为 `incompatible`，判定
  `evidence_incompatible`，明确不可用；
- 两机边际各自合格，不代表联合也合格。把两台独立读数错误拼接会得到
  `5/4` 并误判自动裁切可用；正确的同标配对在无配对时给出
  `support_missing`，样本足够但偏差超预算时给出 `over_budget`；
- 只有已封面板进入证据，未封的后续草稿不会被混入。

历史封条与报告可按 `verify` 的 `evidence_id` 冷读。

## B. 班次交割

班次计划来自诊断结论（`open-shift` 或 `refresh`），并明确携带
`mode`（`joint` 或 `single_review`）和 `stations`。消费者每次领票、每次
读取队列都会重新读取当前计划：

| 状态 | 含义 |
| --- | --- |
| `issued` | 已签发，永远按原请求读到原件 |
| `queued` | 属于当前计划且可领取 |
| `handed_to_manual_review` | 联合证据不成立后的组合任务，移交人工 |
| `suspended` | 工位不在当前发布范围内，或已封的新面板尚未刷新，等待复核 |

未领的自动工单遇到联合证据不成立时，`claim` 返回 409
`manual_review_hold`，不会按旧面板签出。若新封面板已使联合证据失效但班次
尚未 `refresh`，组合工单先转为 `suspended`，`claim` 返回 409
`review_pending`。这两种情况都不签发自动票据。已签票据按 `receipt` 和
`request-receipt` 读回时与签发时逐字一致，不会被新计划追改。同一班次只有
一份计划，`journal` 记录 `published`、`refreshed`、`review_only` 等事件。

## 复跑

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_*.py' -v
PYTHONPATH=src python3 -m trackproof demo
PYTHONPATH=src python3 -m trackproof handover
PYTHONPATH=src python3 -m trackproof --db :memory: acceptance
```

- `tests/test_joint_evidence.py` 覆盖 A：同标配对、独立读数拼接（错误估计
  为 `5/4`）、参考不一致、平移/顺序/分包/重复、尾部与草稿隔离、历史冷读；
- `tests/test_handover.py` 覆盖 B：改正面板刷新、单机复核继续交付、组合
  任务移交、原件不被追改、联合恢复只能开下一班、关闭数据库再打开的冷读，
  以及“忽略模式与陈旧修订的消费者会被观察到失败”；
- `tests/test_acceptance.py` 直接复跑两项独立验收；
- `handover` 与 `acceptance` 走与 CLI/HTTP 相同的命令入口。

## 样本

| 文件 | 用途 |
| --- | --- |
| `samples/webbing-program.json` | 程序与预算（联合 3/2） |
| `samples/evening-first-panel.json` | 首班面板：两机镜像，联合功率 0，自动裁切合格 |
| `samples/evening-corrected-panel.json` | 改正配对归属：两机边际仍 5/2，联合功率 5/2，超出预算 |
| `samples/evening-requalified-panel.json` | 平移 417 的新联合合格面板，只能用于下一班 |
