terraform {
  required_version = ">= 1.11, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75.0"
    }
  }
  backend "s3" {
    encrypt      = true
    use_lockfile = true
  }
}
provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]
  default_tags {
    tags = { Project = "Alomi", ManagedBy = "Terraform", Environment = var.stage }
  }
}

variable "region" {
  type    = string
  default = "ap-southeast-1"
}
variable "account_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "Provide the expected AWS account ID."
  }
}
variable "stage" {
  type = string
  validation {
    condition     = contains(["staging", "production"], var.stage)
    error_message = "Use staging or production."
  }
}
variable "prefix" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,32}$", var.prefix)) && endswith(var.prefix, "-${var.stage}")
    error_message = "Use a unique prefix ending in the stage, e.g. alomi-staging."
  }
}
