# imgtagger-pool — pool rung graph

> ⚠️ **Auto-generated** from `kubernetes/apps/llm/litellm/app/models/imgtagger-pool.yaml` — do not hand-edit.
> Regenerate after any change to the pool YAML:
>
> ```bash
> python3 tools/render_pool_rung_graphs.py kubernetes/apps/llm/litellm/app/models/imgtagger-pool.yaml
> ```
>
> Rungs are tried in ascending `order` (first rung is the primary) and fall back down the ladder. A rung can hold several weighted models; `weight` divides the pool's shared burn budget (Go Plus). `MP` = max_parallel_requests.
> **This file must be regenerated whenever the pool YAML changes.** Do not hand-edit; re-run the command above and re-validate (pre-commit + flate).

## Pool: `imgtagger-pool`  (2 rungs)

```
1 imgtagger-pool → 2 cpu
```

| Rung | Model | Provider/model | MaxIn | MaxOut | Wt | MP | $/1M in | $/1M out | $/1M cache-read |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `imgtagger-pool` | `openai/imgtagger` | 8K | 2K | - | 4 | 0.00 | 0.00 | 0.00 |
| 2 | `cpu` | `openai/imgtagger` | 8K | 2K | - | 2 | 0.00 | 0.00 | 0.00 |
