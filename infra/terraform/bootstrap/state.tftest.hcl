mock_provider "aws" {}
run "isolated_state" {
  command = plan
  variables {
    account_id = "123456789012"
  }
  assert {
    condition     = aws_s3_bucket_versioning.state.versioning_configuration[0].status == "Enabled" && aws_s3_bucket_public_access_block.state.block_public_policy
    error_message = "The state bucket must be versioned and private."
  }
}
