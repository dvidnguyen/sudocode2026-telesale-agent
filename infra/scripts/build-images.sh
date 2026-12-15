#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
components=(application_api agent_runtime asr tts rag web)
if (( $# )); then components=("$@"); fi
for service in "${components[@]}"; do
  case "$service" in
    application_api|asr|tts|rag) target=lambda ;;
    agent_runtime) target=base ;;
    web) target=local ;;
    *) echo "Unknown service $service" >&2; exit 2 ;;
  esac
  platform=linux/amd64
  if [[ "$service" == agent_runtime ]]; then platform=linux/arm64; fi
  docker build --platform "${PLATFORM:-$platform}" --provenance=false --target "$target" \
    -f "infra/$service/Dockerfile" -t "alomi-$service:${TAG:-local}" .
done
