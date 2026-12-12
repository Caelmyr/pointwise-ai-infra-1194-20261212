# TrackProof · 卷材双目定位与裁切班台

## 本机运行

需要 Python 3.11，不需要安装第三方包。从项目根目录执行。

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test_*.py' -v
PYTHONPATH=src python3 -m trackproof demo
PYTHONPATH=src python3 -m trackproof handover
PYTHONPATH=src python3 -m trackproof --db :memory: acceptance
PYTHONPATH=src python3 -m trackproof bench --pieces 400 --batch 128
PYTHONPATH=src python3 -m trackproof fault-replay --rounds 12 --seed 17
```

命令行把子命令后的 JSON 请求保存到 SQLite。`-` 从标准输入读取，`@文件` 从文件读取。

```bash
PYTHONPATH=src python3 -m trackproof --db /tmp/trackproof.db program \
  '{"id":"webbing","material":"coated-strip","datum":"bench-datum","minimum":4,"limits":{"port":3,"starboard":3,"center":"3/2"},"coordinate_limit":1000000000}'
PYTHONPATH=src python3 -m trackproof --db /tmp/trackproof.db stage \
  '{"program":"webbing","revision":1,"label":"field-1","material":"coated-strip","datum":"bench-datum","readings":[]}'
PYTHONPATH=src python3 -m trackproof --db /tmp/trackproof.db seal \
  '{"program_id":"webbing","revision":1}'
PYTHONPATH=src python3 -m trackproof --db /tmp/trackproof.db diagnose \
  '{"program":"webbing"}'
```

`open-shift` 创建绑定当期诊断的班次计划，`refresh` 在改正后的冻结面板上推进计划，`queue`、`claim` 和 `receipt` 分别登记工单、签发实物票据和冷读原票据。完整命令见 [接口说明](docs/SPEC.md)。

联合诊断只采用两路在同一参考边、同一逻辑件上的有效配对。改正后的面板若不再成立联合基准，`refresh` 会把剩余班次切成单机复核（策略一）：合格单机继续可领票，未领的组合任务移交人工，已签票据按原请求冷读不变。`handover` 复跑这一交割，`acceptance` 分别复跑诊断资格与交割后果。策略与口径见 [联合资格与班次交割](docs/HANDOVER.md)。

## HTTP

```bash
PYTHONPATH=src python3 -m trackproof --db /tmp/trackproof.db serve --port 24333
curl -fsS http://127.0.0.1:24333/healthz
curl -fsS http://127.0.0.1:24333/routes
```

HTTP 与命令行共用同一组业务命令和同一个 SQLite 档案。

## 可选容器

```bash
docker compose up -d --build
docker compose down
```

数据保存在命名卷中，桌面端口为 24333。
