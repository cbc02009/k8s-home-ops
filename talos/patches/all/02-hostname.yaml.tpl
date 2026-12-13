---
# topf only uses nodes[].host for display and selection; without this Talos falls back to auto: stable and comes up as talos-xxx-xxx.
apiVersion: v1alpha1
kind: HostnameConfig
auto: "off"
hostname: {{ .Node.Host }}
