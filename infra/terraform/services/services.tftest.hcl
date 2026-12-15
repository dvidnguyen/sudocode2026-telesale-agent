mock_provider "aws" {
  mock_data "aws_ecr_image" {
    defaults = { image_digest = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" }
  }
}
variables {
  stage            = "staging"
  prefix           = "alomi-staging"
  account_id       = "123456789012"
  app_secret_arn   = "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:demo-app"
  model_secret_arn = "arn:aws:secretsmanager:ap-southeast-1:123456789012:secret:demo-model"
  image_tag        = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  foundation = {
    prefix        = "alomi-staging"
    stage         = "staging"
    account_id    = "123456789012"
    region        = "ap-southeast-1"
    bucket        = "alomi-staging-test"
    api_id        = "api123"
    api_url       = "https://api123.execute-api.ap-southeast-1.amazonaws.com"
    execution_arn = "arn:aws:execute-api:ap-southeast-1:123456789012:api123"
    runtime_role  = "arn:aws:iam::123456789012:role/alomi-staging-agent-runtime"
    lambda_roles  = { for f in ["application_api", "asr", "tts", "rag", "indexer"] : f => "arn:aws:iam::123456789012:role/alomi-staging-${f}" }
    repositories  = { for f in ["application_api", "agent_runtime", "asr", "tts", "rag"] : f => "123456789012.dkr.ecr.ap-southeast-1.amazonaws.com/alomi-staging-${f}" }
  }
}
run "deploy_images" {
  command = plan
  assert {
    condition     = length(module.worker) == 4 && local.workloads.indexer.image == local.workloads.rag.image && local.workloads.rag.command != local.workloads.indexer.command
    error_message = "RAG and Indexer must share an image with distinct handlers."
  }
  assert {
    condition     = alltrue([for image in local.image : strcontains(image, "@sha256:")]) && module.api.alias == "staging"
    error_message = "Deploy immutable images and use the staging alias."
  }
  assert {
    condition     = aws_bedrockagentcore_agent_runtime.agent.protocol_configuration[0].server_protocol == "HTTP" && aws_apigatewayv2_route.proxy.route_key == "ANY /{proxy+}"
    error_message = "The HTTP control path must remain available."
  }
}
run "reject_mutable_tag" {
  command = plan
  variables { image_tag = "latest" }
  expect_failures = [var.image_tag]
}
run "reject_different_environment" {
  command = plan
  variables {
    stage  = "production"
    prefix = "alomi-production"
  }
  expect_failures = [var.foundation]
}
