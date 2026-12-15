mock_provider "aws" {}
variables {
  stage      = "staging"
  prefix     = "alomi-staging"
  account_id = "123456789012"
}
run "before_images" {
  command = plan
  assert {
    condition     = length(aws_ecr_repository.images) == 5 && alltrue([for repo in aws_ecr_repository.images : repo.image_tag_mutability == "IMMUTABLE"])
    error_message = "Create five immutable repositories before publishing images."
  }
  assert {
    condition     = length(aws_iam_role.lambda) == 5 && aws_s3_bucket_public_access_block.storage.block_public_acls
    error_message = "Workloads require distinct roles and private storage."
  }
}
run "reject_wrong_prefix" {
  command = plan
  variables { prefix = "alomi-production" }
  expect_failures = [var.prefix]
}
