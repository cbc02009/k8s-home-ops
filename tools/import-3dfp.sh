#!/usr/bin/env bash
# import-3dfp.sh — import a filament from 3dfilamentprofiles.com into Spoolman
set -euo pipefail

URL="${1:?usage: $0 <3dfilamentprofiles details url> [spoolman-url]}"
SPOOLMAN="${2:-${SPOOLMAN_URL:-https://spoolman.ctec.run}}"
SPOOLMAN="${SPOOLMAN%/}"

HTML=$(curl -fsSL "$URL")

grep1() {
  printf '%s' "$HTML" | python3 -c 'import sys, re, html; t=sys.stdin.read(); m=re.search(sys.argv[1], t, re.I|re.S); print(m.group(1).strip() if m else "")' "$1"
}

TITLE=$(printf '%s' "$HTML" | python3 -c 'import sys, re, html; t=sys.stdin.read(); m=re.search(r"<title>\s*(.*?)\s*\|", t, re.I|re.S); print(html.unescape(m.group(1)).strip() if m else "")')
VENDOR=${TITLE%% *}
NAME=${TITLE#* }
COLOR=$(printf '%s' "$HTML" | grep -oE '#[0-9A-Fa-f]{6}' | head -n1 | tr 'a-f' 'A-F')
density=$(grep1 'Density:\s*</[^>]+>\s*<[^>]+>\s*([0-9.]+)')
diameter=$(grep1 'Diameter:\s*</[^>]+>\s*<[^>]+>\s*([0-9.]+)')
weight=$(grep1 'Nominal Weight:\s*</[^>]+>\s*<[^>]+>\s*([0-9.]+)')
spool_weight=$(grep1 'Empty Spool Weight:\s*</[^>]+>\s*<[^>]+>\s*([0-9.]+)')
nozzle=$(printf '%s' "$HTML" | python3 -c 'import sys, re; t=sys.stdin.read(); m=re.search(r"Nozzle[^0-9]*([0-9]+)\s*-\s*([0-9]+)", t, re.I); print(m.group(1) if m else "")')
bed=$(printf '%s' "$HTML" | python3 -c 'import sys, re; t=sys.stdin.read(); m=re.search(r"Bed[^0-9]*([0-9]+)\s*-\s*([0-9]+)", t, re.I); print(m.group(1) if m else "")')
material=$(grep1 'Material:\s*</[^>]+>\s*<[^>]+>\s*([A-Za-z0-9+/ -]+)')
material=${material:-${TITLE#* }}

FILAMENT_JSON=$(python3 - "$VENDOR" "$NAME" "$material" "$COLOR" "$density" "$diameter" "$weight" "$spool_weight" "$nozzle" "$bed" <<'PY'
import json, sys
vendor, name, material, color, density, diameter, weight, spool_weight, nozzle, bed = sys.argv[1:]
def f(x): return float(x) if x else None
def i(x): return int(x) if x else None
payload = {
    "name": name, "vendor": vendor, "material": material,
    "color_hex": color.lstrip("#"), "density": f(density),
    "diameter": f(diameter), "weight": f(weight),
    "spool_weight": f(spool_weight),
    "settings_extruder_temp": i(nozzle), "settings_bed_temp": i(bed),
}
payload = {k: v for k, v in payload.items() if v is not None}
print(json.dumps(payload))
PY
)

FILAMENT_RESP=$(curl -s -X POST "$SPOOLMAN/api/v1/filament" -H "Content-Type: application/json" -d "$FILAMENT_JSON")
FILAMENT_ID=$(printf '%s' "$FILAMENT_RESP" | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')

SPOOL_JSON=$(python3 - "$FILAMENT_ID" "$weight" <<'PY'
import json, sys
fid, w = sys.argv[1], sys.argv[2]
print(json.dumps({"filament_id": int(fid), "remaining_weight": float(w) if w else None}))
PY
)
SPOOL_RESP=$(curl -s -X POST "$SPOOLMAN/api/v1/spool" -H "Content-Type: application/json" -d "$SPOOL_JSON")
SPOOL_ID=$(printf '%s' "$SPOOL_RESP" | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')

echo "Done: filament_id=$FILAMENT_ID  spool_id=$SPOOL_ID"
echo "Open: $SPOOLMAN/web/spool/$SPOOL_ID"
