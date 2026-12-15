terraform {
  required_providers {
    aws = { source = "hashicorp/aws" }
  }
}
variable "name" { type = string }
variable "stage" { type = string }
variable "image_uri" { type = string }
variable "role_arn" { type = string }
variable "memory" { type = number }
variable "timeout" { type = number }
variable "disk" { type = number }
variable "environment" { type = map(string) }
variable "command" {
  type    = string
  default = null
}

resource "aws_lambda_function" "service" {
  function_name = var.name
  role          = var.role_arn
  package_type  = "Image"
  image_uri     = var.image_uri
  architectures = ["x86_64"]
  publish       = true
  memory_size   = var.memory
  timeout       = var.timeout
  ephemeral_storage { size = var.disk }
  environment {
    variables = merge(var.environment, { DEPLOYMENT_MODE = "aws" })
  }
  dynamic "image_config" {
    for_each = var.command == null ? [] : [var.command]
    content { command = [image_config.value] }
  }
  lifecycle {
    precondition {
      condition     = can(regex("@sha256:[a-f0-9]{64}$", var.image_uri))
      error_message = "Only immutable ECR digests are allowed."
    }
  }
}

resource "aws_lambda_alias" "live" {
  name             = var.stage
  function_name    = aws_lambda_function.service.function_name
  function_version = aws_lambda_function.service.version
}
output "qualified_name" { value = "${aws_lambda_function.service.function_name}:${aws_lambda_alias.live.name}" }
output "invoke_arn" { value = aws_lambda_alias.live.invoke_arn }
output "name" { value = aws_lambda_function.service.function_name }
output "alias" { value = aws_lambda_alias.live.name }
