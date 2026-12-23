set quiet := true
set shell := ['bash', '-euo', 'pipefail', '-c']

kubernetes_dir := justfile_dir() + '/kubernetes'
talos_dir := justfile_dir() + '/talos'

controller := `talosctl config info --output json | jq --raw-output '.endpoints[]' | shuf -n 1`
nodes := `talosctl config info -o yaml | yq -e '.nodes | join (",")'`

[private]
default:
  just -l talos

[doc('Render Talos machine configs for all nodes (topf -> output/<node>.yaml)')]
render *args:
  just log info "Rendering Talos machine configs" "output" "{{ talos_dir }}/output";
  topf render {{ args }}

[doc('Apply Talos config to a single node via topf (no intermediary file)')]
apply-node node *args:
  just log info "Applying Talos machineconfig" "node" "{{ node }}";
  topf apply --confirm=false --nodes-filter "{{ node }}" {{ args }}

[doc('Apply Talos config to all nodes via topf')]
apply-all *args:
  just log info "Applying Talos machineconfig to all nodes";
  topf apply {{ args }}

[doc('Reboot a node')]
reboot-node node:
  gum confirm "Reboot node {{ node }}?" && \
    talosctl -n {{ node }} reboot -m powercycle || exit 0

[confirm('Reset node ' + node + ' [y|N] ?')]
[doc('Reset a node')]
reset-node node *args:
    talosctl -n "{{ node }}" reset --system-labels-to-wipe STATE --system-labels-to-wipe EPHEMERAL --system-labels-to-wipe u-local-hostpath --graceful=false {{ args }}

[doc('Reset all nodes in the cluster')]
reset-cluster mode="reboot":
  just talos reset-node {{ nodes }} --{{ mode }};\

[confirm('Upgrade Kubernetes to ' + version + ' [y|N] ?')]
[doc('Upgrade Kubernetes version on the cluster')]
upgrade-k8s version:
    talosctl -n "$(talosctl config info -o yaml | yq -r -e '.endpoints[0]')" upgrade-k8s --to {{ version }}

[confirm('Upgrade node ' + node + ' [y|N] ?')]
[doc('Upgrade Talos version on a node')]
upgrade-node node *args:
    talosctl -n "{{ node }}" upgrade -i "$(just talos machine-image "{{ node }}")" -m powercycle --timeout=10m {{ args }}

[doc('Download Talos machine image')]
download-image version node="":
    schematic_file="{{ talos_dir }}/schematics/control-plane.yaml"; \
    if [ -n "{{ node }}" ]; then \
      case "{{ node }}" in \
        mayne) schematic_file="{{ talos_dir }}/schematics/mayne.yaml" ;; \
      esac; \
    fi; \
    schematic_id="$(curl -fsSX POST --data-binary "@${schematic_file}" https://factory.talos.dev/schematics | jq -er '.id')"; \
    curl -fL --remove-on-error --retry 5 --retry-delay 5 --retry-all-errors --progress-bar \
        -o "{{ source_directory() }}/talos-{{ version }}-${schematic_id:0:8}.iso" \
        "https://factory.talos.dev/image/${schematic_id}/{{ version }}/metal-amd64.iso"; \
    just log info "Downloaded Talos" version "{{ version }}" schematic "${schematic_id}"

[doc('Get the machine image for a given node')]
[private]
machine-image node:
  talosctl --nodes {{ node }} get machineconfig --output=jsonpath='{.spec}' | yq -e 'select(.machine) | .machine.install.image'
