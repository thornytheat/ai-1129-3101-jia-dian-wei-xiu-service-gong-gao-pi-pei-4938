# 业务模块与边界测试

领域 `AI/ML` · 子方向 `搜索与推荐`。

## 功能模块

| 编号 | 业务子包 | 职责 | 核心文件 | 测试 |
|---|---|---|---|---|
| M1 | workorder_intent | 维修工单约束与归一化 | `src/bulletinmatch/workorder_intent/parsing.py` | `tests/test_workorder_intent.py` |
| M2 | bulletin_revision | 按查询时间重建版本与隔离脏行 | `src/bulletinmatch/bulletin_revision/mapping.py` | `tests/test_bulletin_revision.py` |
| M3 | fault_signature | 关键词和业务结构多路检索 | `src/bulletinmatch/fault_signature/matching.py` | `tests/test_fault_signature.py` |
| M4 | serial_coverage | 业务硬约束与裁决理由 | `src/bulletinmatch/serial_coverage/rules.py` | `tests/test_serial_coverage.py` |
| M5 | remedy_priority | 业务价值重排和结果摘要 | `src/bulletinmatch/remedy_priority/scoring.py` | `tests/test_remedy_priority.py` |
| M6 | service_review | 批内守恒、基线对比与结果复核 | `src/bulletinmatch/service_review/metrics.py` | `tests/test_service_review.py` |
| M7 | parts_issuance | 核验公告备件包、紧急裁决与库存签发 | `src/bulletinmatch/parts_issuance/service.py` | `tests/test_parts_issuance.py`、`tests/test_parts_api.py`、`tests/test_parts_cli.py` |

## 风险与验证

| 编号 | 业务风险 | 处理位置 | 测试 |
|---|---|---|---|
| TRAP-45 | 全角、组合字符使查询证据偏移 | `src/bulletinmatch/workorder_intent/parsing.py` | `tests/test_workorder_intent.py::test_original_offsets` |
| TRAP-42 | 未来版本污染索引 | `src/bulletinmatch/fault_signature/matching.py` | `tests/test_fault_signature.py::test_session_uses_historical_index` |
| TRAP-25 | 同一版本冲突时任取一条 | `src/bulletinmatch/bulletin_revision/mapping.py` | `tests/test_bulletin_revision.py::test_conflicting_revisions_are_isolated` |
| TRAP-23 | 生效窗口端点双算 | `src/bulletinmatch/bulletin_revision/mapping.py` | `tests/test_bulletin_revision.py::test_exact_effective_end_belongs_to_next_window` |
| TRAP-50 | 把关键词与业务原始得分直接相加 | `src/bulletinmatch/fault_signature/matching.py` | `tests/test_fault_signature.py::test_rank_fusion_is_scale_invariant` |
| TRAP-43 | 无正例单据评估除零 | `src/bulletinmatch/service_review/metrics.py` | `tests/test_service_review.py::test_empty_truth_kept_as_separate_slice` |
| TRAP-53 | 回放顺序改变单据得分 | `src/bulletinmatch/service_review/metrics.py` | `tests/test_service_review.py::test_batch_does_not_change_short_request` |
| TRAP-61 | 未核验公告被当作领件依据 | `src/bulletinmatch/parts_issuance/verification.py` | `tests/test_parts_issuance.py::test_only_verified_bulletins_are_issued` |
| TRAP-62 | 并发签发超扣、库存为负 | `src/bulletinmatch/parts_issuance/ledger.py` | `tests/test_parts_issuance.py::test_concurrent_issuance_never_oversells` |
| TRAP-63 | 失败重试重复扣库存 | `src/bulletinmatch/parts_issuance/service.py` | `tests/test_parts_issuance.py::test_retry_does_not_deduct_inventory_twice` |
| TRAP-64 | 缺件时部分扣减留下半套备件 | `src/bulletinmatch/parts_issuance/ledger.py` | `tests/test_parts_issuance.py::test_shortage_order_records_every_candidate_and_no_deduction` |
