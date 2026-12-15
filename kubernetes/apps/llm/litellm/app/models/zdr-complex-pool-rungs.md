# zdr-complex-pool — pool rung graph

> ⚠️ **Auto-generated** from `kubernetes/apps/llm/litellm/app/models/zdr-complex-pool.yaml` — do not hand-edit.
> Regenerate after any change to the pool YAML:
>
> ```bash
> python3 tools/render_pool_rung_graphs.py kubernetes/apps/llm/litellm/app/models/zdr-complex-pool.yaml
> ```
>
> Rungs are tried in ascending `order` (first rung is the primary) and fall back down the ladder. A rung can hold several weighted models; `weight` divides the pool's shared burn budget (Go Plus). `MP` = max_parallel_requests.
> **This file must be regenerated whenever the pool YAML changes.** Do not hand-edit; re-run the command above and re-validate (pre-commit + flate).

## Pool: `zdr-complex-pool`  (2 rungs)

```
1 qwen3.7-plus(w1) · step-5(w2)
```

| Rung | Model | Provider/model | MaxIn | MaxOut | Wt | MP | $/1M in | $/1M out | $/1M cache-read |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `qwen3.7-plus` | `opencode_go/qwen3.7-plus` | 1M | 66K | 1 | 2 | 0.400 | 1.60 | 0.0400 |
| 1 | `step-5` | `opencode_go/step-5` | 1M | 66K | 2 | 2 | 0.1000 | 2.70 | 0.1000 |
