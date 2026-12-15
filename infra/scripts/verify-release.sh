#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ "$API_URL" =~ ^https://[a-z0-9]+\.execute-api\.[a-z0-9-]+\.amazonaws\.com$ ]]
invoke() {
  result=$(mktemp)
  trap 'rm -f "$result"' EXIT
  aws lambda invoke --function-name "$PREFIX-$1" --qualifier "$STAGE" --payload "$2" \
    --cli-binary-format raw-in-base64-out --cli-read-timeout 920 "$result" \
    | jq -e '.StatusCode == 200 and .FunctionError == null' >/dev/null
  jq -e "$3" "$result" >/dev/null
}
case "$ACTION" in
  bootstrap-index)
    invoke indexer '{"operation":"bootstrap"}' '(.initialized == false) or (.points > 0)'
    ;;
  verify)
    curl --fail --silent --show-error "$API_URL/health" | jq -e '.ok == true'
    [[ $(curl -s -o /dev/null -w '%{http_code}' "$API_URL/calls") == 401 ]]
    invoke rag '{"operation":"query","query":"đổi trả sản phẩm","top_k":1}' '(.rows | length) > 0'
    ;;
  verify-session)
    [[ "$STAGE" == staging ]]
    python infra/scripts/verify_aws.py
    ;;
  *) exit 2 ;;
esac
