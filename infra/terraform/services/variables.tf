variable "foundation" {
  description = "JSON output from the matching foundation state."
  type = object({
    prefix        = string
    stage         = string
    account_id    = string
    region        = string
    bucket        = string
    api_id        = string
    api_url       = string
    execution_arn = string
    runtime_role  = string
    lambda_roles  = map(string)
    repositories  = map(string)
  })
  validation {
    condition = (var.foundation.prefix == var.prefix && var.foundation.stage == var.stage &&
    var.foundation.account_id == var.account_id && var.foundation.region == var.region)
    error_message = "Foundation does not match this account, region or deployment environment."
  }
}
variable "image_tag" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f]{40}$", var.image_tag))
    error_message = "Expected a full Git SHA shared by the five images."
  }
}
variable "app_secret_arn" {
  type = string
  validation {
    condition     = startswith(var.app_secret_arn, "arn:aws:secretsmanager:${var.region}:${var.account_id}:secret:")
    error_message = "Provide the ARN of the application secret in this account and region."
  }
}
variable "model_secret_arn" {
  type = string
  validation {
    condition = (var.model_secret_arn != var.app_secret_arn &&
    startswith(var.model_secret_arn, "arn:aws:secretsmanager:${var.region}:${var.account_id}:secret:"))
    error_message = "Use a separate ARN for model credentials."
  }
}
