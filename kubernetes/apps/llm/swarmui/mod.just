set default-list
set quiet := true
set shell := ['bash', '-euo', 'pipefail', '-c']

[doc('Warm imgtagger now, preempting the worker; no-op when already warm')]
force-swap:
  kubectl scale inferenceservice imgtagger -n llm --replicas=1
  kubectl wait --for=condition=Ready inferenceservice/imgtagger -n llm --timeout=10m

[doc('Park imgtagger so the worker can bind: write replicas 0 + the pool drained mark in one patch. A bare kubectl scale to 0 is reverted by the pool, which reads an unmarked zeroed resident as broken and warms it back')]
tag-down:
  kubectl patch inferenceservice imgtagger -n llm --type=merge -p '{"metadata":{"annotations":{"inference.llmkube.dev/modelpool-drained":"true"}},"spec":{"replicas":0}}'

[doc('Warm imgtagger (the pool clears the drained mark), then wait for Ready')]
tag-up:
  kubectl scale inferenceservice imgtagger -n llm --replicas=1
  kubectl wait --for=condition=Ready inferenceservice/imgtagger -n llm --timeout=10m
