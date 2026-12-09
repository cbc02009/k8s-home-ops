set default-list
set quiet := true
set shell := ['bash', '-euo', 'pipefail', '-c']

[doc('Force the GPU swap: warm imgtagger now, preempting the SwarmUI worker (use when the 30m reclaim cooldown is too long)')]
force-swap:
  kubectl scale inferenceservice imgtagger -n llm --replicas=1
  kubectl wait --for=condition=Ready inferenceservice/imgtagger -n llm --timeout=10m

[doc('Release the GPU: park imgtagger immediately so the swarmui-backend worker can bind')]
tag-down:
  kubectl scale inferenceservice imgtagger -n llm --replicas=0

[doc('Warm imgtagger for tagging (same as force-swap, without waiting for readiness)')]
tag-up:
  kubectl scale inferenceservice imgtagger -n llm --replicas=1
