> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 家电维修服务公告匹配

售后技师通过维修工单核对候选。型号序列窗、正负症状、修订公告替换。

## 开始验证

```sh
docker compose up -d --build
docker compose exec -T app pytest -q
docker compose exec -T app python -m bulletinmatch.cli search primary
```

本地端口为 `18200`。查询接口为 `POST /api/v1/search`，接口清单位于 `/docs`。通过接口或 CLI 使用。

```sh
docker compose exec -T app python -m bulletinmatch.cli cases
docker compose exec -T app python -m bulletinmatch.cli search exception
docker compose exec -T app python -m bulletinmatch.cli evaluate --cutoff 5
```

## 输入和复核

- 使用 `GET /api/v1/cases` 获取完整查询样例。将 `request` 对象发送到搜索接口，可修改业务条件进行复盘。
- 若需使用新台账，将文件挂载到容器并执行 `python -m bulletinmatch.cli inspect 请求.json --ledger 台账.json`。
- `results` 是放行且位于截位内的候选。`alternatives` 保留同一排序中的截位外项。`rejections` 带裁决理由和证据。
- [字段及计算](docs/SPEC.md) · [模块与边界测试](docs/DEPTH.md)

| 业务模块 | 查询入口 |
|---|---|
| `workorder_intent` | `/api/v1/workorder_intent` |
| `bulletin_revision` | `/api/v1/bulletin_revision` |
| `fault_signature` | `/api/v1/fault_signature` |
| `serial_coverage` | `/api/v1/serial_coverage` |
| `remedy_priority` | `/api/v1/remedy_priority` |
| `service_review` | `/api/v1/service_review` |
