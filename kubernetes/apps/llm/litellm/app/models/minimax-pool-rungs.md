# minimax-pool — pool rung graph

> ⚠️ **Auto-generated** from `kubernetes/apps/llm/litellm/app/models/minimax-pool.yaml` — do not hand-edit.
> Regenerate after any change to the pool YAML:
>
> ```bash
> python3 tools/render_pool_rung_graphs.py kubernetes/apps/llm/litellm/app/models/minimax-pool.yaml
> ```
>
> Rungs are tried in ascending `order` (first rung is the primary) and fall back down the ladder. A rung can hold several weighted models; `weight` divides the pool's shared burn budget (Go Plus). `MP` = max_parallel_requests.
> **This file must be regenerated whenever the pool YAML changes.** Do not hand-edit; re-run the command above and re-validate (pre-commit + flate).

## Pool: `minimax-pool`  (2 rungs)

```
1 minimax-m4(w1) → 2 minimax-m3.1-flash(w1)
```

| Rung | Model | Provider/model | MaxIn | MaxOut | Wt | MP | $/1M in | $/1M out | $/1M cache-read |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `minimax-m4` | `openai/MiniMax-M4` | 1M | 262K | 1 | 2 | 0.800 | 3.10 | 0.0500 |
| 2 | `minimax-m3.1-flash` | `openai/MiniMax-M3.1-Flash` | 1M | 512K | 1 | 2 | 0.150 | 0.600 | 0.0150 |
