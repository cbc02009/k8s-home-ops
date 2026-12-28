# zdr-cheap-pool — pool rung graph

> ⚠️ **Auto-generated** from `kubernetes/apps/llm/litellm/app/models/zdr-cheap-pool.yaml` — do not hand-edit.
> Regenerate after any change to the pool YAML:
>
> ```bash
> python3 tools/render_pool_rung_graphs.py kubernetes/apps/llm/litellm/app/models/zdr-cheap-pool.yaml
> ```
>
> Rungs are tried in ascending `order` (first rung is the primary) and fall back down the ladder. A rung can hold several weighted models; `weight` divides the pool's shared burn budget (Go Plus). `MP` = max_parallel_requests.
> **This file must be regenerated whenever the pool YAML changes.** Do not hand-edit; re-run the command above and re-validate (pre-commit + flate).

## Pool: `zdr-cheap-pool`  (2 rungs)

```
1 openrouter-mimo-v2.6-flash(w1) → 2 mimo-v2.6-flash(w1)
```

| Rung | Model | Provider/model | MaxIn | MaxOut | Wt | MP | $/1M in | $/1M out | $/1M cache-read |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `openrouter-mimo-v2.6-flash` | `openrouter/xiaomi/mimo-v2.6-flash` | 1.05M | 131K | 1 | 2 | 0.140 | 0.280 | 0.0028 |
| 2 | `mimo-v2.6-flash` | `opencode_go/mimo-v2.6-flash` | 1.05M | 131K | 1 | 2 | 0.140 | 0.280 | 0.0028 |
