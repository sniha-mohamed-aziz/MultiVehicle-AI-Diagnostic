#!/usr/bin/env bash
# Optimise a licensed vehicle GLB for the web (Draco geometry + WebP textures + dedup/prune).
# join/flatten/instance are disabled on purpose: they merge nodes and would erase the names used by component_map.
# Usage: scripts/optimize_glb.sh input.glb frontend/public/models/<name>.glb
# Then register it in datasets/model_assets.json (see _readme there). Draco decoders are already in frontend/public/draco.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: $0 input.glb output.glb"; exit 1; }
npx --yes @gltf-transform/cli optimize "$1" "$2" --compress draco --texture-compress webp --texture-size 1024 --join false --flatten false --instance false
ls -lh "$2"
