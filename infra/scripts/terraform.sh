#!/usr/bin/env bash
# Foundation state is read before publication or service changes. No local fallback.
set -euo pipefail
cd "$(dirname "$0")/../terraform"
: "${STAGE:?}" "${PREFIX:?}" "${AWS_REGION:?}" "${AWS_ACCOUNT_ID:?}" "${ACTION:?}"
[[ "$STAGE" == staging || "$STAGE" == production ]]
[[ "$PREFIX" =~ ^[a-z][a-z0-9-]{1,32}$ && "$PREFIX" == *-"$STAGE" ]]
[[ "$AWS_ACCOUNT_ID" =~ ^[0-9]{12}$ ]]
[[ "$(aws sts get-caller-identity --query Account --output text)" == "$AWS_ACCOUNT_ID" ]]

export TF_IN_AUTOMATION=1 TF_INPUT=0
export TF_VAR_region="$AWS_REGION" TF_VAR_account_id="$AWS_ACCOUNT_ID"
export TF_VAR_prefix="$PREFIX" TF_VAR_stage="$STAGE"
bucket="${TF_STATE_BUCKET:-alomi-tfstate-$AWS_ACCOUNT_ID-$AWS_REGION}"
aws s3api head-bucket --bucket "$bucket" --expected-bucket-owner "$AWS_ACCOUNT_ID" >/dev/null

initialize() {
  terraform -chdir="$1" init -input=false -lockfile=readonly -reconfigure \
    -backend-config="bucket=$bucket" -backend-config="region=$AWS_REGION" \
    -backend-config="key=$PREFIX/$1/terraform.tfstate"
}
plan_or_apply() {
  local root="$1"
  terraform -chdir="$root" validate
  plan=$(mktemp -d)
  trap 'rm -f "$plan/release.tfplan"; rmdir "$plan"' EXIT
  terraform -chdir="$root" plan -lock-timeout=5m -out="$plan/release.tfplan"
  if [[ "$ACTION" == "$root-apply" ]]; then
    terraform -chdir="$root" apply -lock-timeout=5m "$plan/release.tfplan"
  fi
}
initialize foundation
case "$ACTION" in
  foundation-plan|foundation-apply) plan_or_apply foundation; exit 0 ;;
esac
TF_VAR_foundation=$(terraform -chdir=foundation output -json foundation)
export TF_VAR_foundation
jq -e --arg p "$PREFIX" --arg s "$STAGE" --arg a "$AWS_ACCOUNT_ID" --arg r "$AWS_REGION" \
  '.prefix==$p and .stage==$s and .account_id==$a and .region==$r and (.repositories | length)==5' \
  <<< "$TF_VAR_foundation" >/dev/null
case "$ACTION" in
  publish)
    aws ecr describe-repositories --repository-names \
      "$PREFIX-application_api" "$PREFIX-agent_runtime" "$PREFIX-rag" "$PREFIX-asr" "$PREFIX-tts" \
      --query 'repositories[].repositoryName' --output text
    ;;
  services-plan|services-apply)
    export TF_VAR_image_tag="${TAG:?}" TF_VAR_app_secret_arn="${APP_SECRET_ARN:?}" TF_VAR_model_secret_arn="${MODEL_SECRET_ARN:?}"
    initialize services
    plan_or_apply services
    ;;
  bootstrap-index|verify|verify-session)
    initialize services
    API_URL=$(terraform -chdir=services output -raw api_url)
    export API_URL
    bash ../scripts/verify-release.sh
    ;;
  *) echo "Unknown action" >&2; exit 2 ;;
esac
