# cheap-pool — pool rung graph

> ⚠️ **Auto-generated** from `kubernetes/apps/llm/litellm/app/models/cheap-pool.yaml` — do not hand-edit.
> Regenerate after any change to the pool YAML:
>
> ```bash
> python3 tools/render_pool_rung_graphs.py kubernetes/apps/llm/litellm/app/models/cheap-pool.yaml
> ```
>
> Rungs are tried in ascending `order` (first rung is the primary) and fall back down the ladder. A rung can hold several weighted models; `weight` divides the pool's shared burn budget (Go Plus). `MP` = max_parallel_requests.
> **This file must be regenerated whenever the pool YAML changes.** Do not hand-edit; re-run the command above and re-validate (pre-commit + flate).

## Pool: `cheap-pool`  (8 rungs)

```
1 beam-contributor(w10) · deepseek-paygo-flash(w30) · mimo-v2.6-flash(w20) · muse-spark-1.3-contributor(w20) · zai-glm-5.3-flash(w30) · zai-paygo-glm-5.3-flash(w8) → 2 deepseek-v4.1-flash(w1) · hy4-flash(w1)
```

| Rung | Model | Provider/model | MaxIn | MaxOut | Wt | MP | $/1M in | $/1M out | $/1M cache-read |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `beam-contributor` | `opencode_go/beam-contributor` | 1.05M | 131K | 10 | 2 | 0.00 | 0.00 | 0.00 |
| 1 | `deepseek-paygo-flash` | `deepseek/deepseek-flash` | 1M | 131K | 30 | 2 | 0.300 | 1.20 | 0.0060 |
| 1 | `mimo-v2.6-flash` | `opencode_go/mimo-v2.6-flash` | 1.05M | 131K | 20 | 2 | 0.140 | 0.280 | 0.0028 |
| 1 | `muse-spark-1.3-contributor` | `opencode_go/muse-spark-1.3-contributor` | 1.05M | 131K | 20 | 2 | 0.1000 | 0.200 | 0.0020 |
| 1 | `zai-glm-5.3-flash` | `zai/glm-5.3-flash` | 1.05M | 131K | 30 | 4 | 0.150 | 0.500 | 0.0300 |
| 1 | `zai-paygo-glm-5.3-flash` | `zai/glm-5.3-flash` | 1.05M | 131K | 8 | 2 | 0.150 | 0.500 | 0.0300 |
| 2 | `deepseek-v4.1-flash` | `opencode_go/deepseek-v4.1-flash` | 1M | 131K | 1 | 2 | 0.300 | 1.20 | 0.0600 |
| 2 | `hy4-flash` | `opencode_go/hy4-flash` | 983K | 66K | 1 | 2 | 0.0701 | 0.281 | 0.00 |
