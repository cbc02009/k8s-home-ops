# reasoning-pool — pool rung graph

> ⚠️ **Auto-generated** from `kubernetes/apps/llm/litellm/app/models/reasoning-pool.yaml` — do not hand-edit.
> Regenerate after any change to the pool YAML:
>
> ```bash
> python3 tools/render_pool_rung_graphs.py kubernetes/apps/llm/litellm/app/models/reasoning-pool.yaml
> ```
>
> Rungs are tried in ascending `order` (first rung is the primary) and fall back down the ladder. A rung can hold several weighted models; `weight` divides the pool's shared burn budget (Go Plus). `MP` = max_parallel_requests.
> **This file must be regenerated whenever the pool YAML changes.** Do not hand-edit; re-run the command above and re-validate (pre-commit + flate).

## Pool: `reasoning-pool`  (7 rungs)

```
1 zai-glm-5.3-flash(w1) → 2 openrouter-mimo-v2.6-pro(w1) → 3 deepseek-paygo-flash(w1) · zai-paygo-glm-5.3(w1) → 4 openrouter-glm-5.3(w1) → 5 kimi-k3(w1) · qwen4-max(w1)
```

| Rung | Model | Provider/model | MaxIn | MaxOut | Wt | MP | $/1M in | $/1M out | $/1M cache-read |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `zai-glm-5.3-flash` | `zai/glm-5.3-flash` | 1.05M | 131K | 1 | 2 | 0.150 | 0.500 | 0.0300 |
| 2 | `openrouter-mimo-v2.6-pro` | `openrouter/xiaomi/mimo-v2.6-pro` | 1.05M | 131K | 1 | 2 | 0.387 | 0.783 | 0.0032 |
| 3 | `deepseek-paygo-flash` | `deepseek/deepseek-flash` | 1M | 131K | 1 | 2 | 0.300 | 1.20 | 0.0060 |
| 3 | `zai-paygo-glm-5.3` | `zai/glm-5.3` | 1.05M | 131K | 1 | 1 | 1.40 | 4.40 | 0.260 |
| 4 | `openrouter-glm-5.3` | `openrouter/z-ai/glm-5.3` | 1.05M | 944K | 1 | 1 | 0.0697 | 1.40 | 0.0689 |
| 5 | `kimi-k3` | `opencode_go/kimi-k3` | 1.05M | 1.05M | 1 | 1 | 3.00 | 15.00 | 0.300 |
| 5 | `qwen4-max` | `opencode_go/qwen4-max` | 1M | 262K | 1 | 1 | 1.50 | 4.50 | 0.0750 |
