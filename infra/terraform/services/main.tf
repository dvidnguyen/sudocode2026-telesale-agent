data "aws_ecr_image" "release" {
  for_each        = var.foundation.repositories
  repository_name = split("/", each.value)[1]
  image_tag       = var.image_tag
}
locals {
  image = { for k, r in var.foundation.repositories : k => "${r}@${data.aws_ecr_image.release[k].image_digest}" }
  index_env = {
    VECTOR_STORE_PROVIDER  = "qdrant_local"
    INDEX_STORAGE_PROVIDER = "s3"
    INDEX_S3_BUCKET        = var.foundation.bucket
    INDEX_S3_PREFIX        = "${var.stage}/indexes"
  }
  workloads = {
    asr     = { image = "asr", memory = 4096, timeout = 120, disk = 512, command = null }
    tts     = { image = "tts", memory = 3072, timeout = 120, disk = 4096, command = null }
    rag     = { image = "rag", memory = 8192, timeout = 180, disk = 8192, command = "infra.rag.handler.handler" }
    indexer = { image = "rag", memory = 8192, timeout = 900, disk = 8192, command = "infra.rag.indexer.handler" }
  }
  auth = { AUTH_REQUIRED = "true", APP_SECRET_ARN = var.app_secret_arn }
}

module "worker" {
  for_each    = local.workloads
  source      = "../modules/lambda"
  name        = "${var.prefix}-${each.key}"
  stage       = var.stage
  role_arn    = var.foundation.lambda_roles[each.key]
  image_uri   = local.image[each.value.image]
  memory      = each.value.memory
  timeout     = each.value.timeout
  disk        = each.value.disk
  command     = each.value.command
  environment = each.value.image == "rag" ? local.index_env : {}
}

resource "aws_iam_role_policy" "runtime_secrets" {
  name = "ReadRuntimeSecrets"
  role = basename(var.foundation.runtime_role)
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow", Action = "secretsmanager:GetSecretValue"
      Resource = [var.app_secret_arn, var.model_secret_arn]
    }]
  })
}
resource "aws_bedrockagentcore_agent_runtime" "agent" {
  agent_runtime_name = replace("${var.prefix}_runtime", "-", "_")
  role_arn           = var.foundation.runtime_role
  agent_runtime_artifact {
    container_configuration {
      container_uri = local.image.agent_runtime
    }
  }
  network_configuration { network_mode = "PUBLIC" }
  protocol_configuration { server_protocol = "HTTP" }
  environment_variables = merge(local.auth, {
    DEPLOYMENT_MODE            = "aws"
    MODEL_SECRET_ARN           = var.model_secret_arn
    HARNESS_POSTGRES_POOL_SIZE = "3"
    HARNESS_PROVIDER           = "deepseek"
    HARNESS_RAG_VIA            = "mcp"
    ASR_TRANSPORT              = "lambda"
    ASR_LAMBDA_FUNCTION        = module.worker["asr"].qualified_name
    TTS_TRANSPORT              = "lambda"
    TTS_LAMBDA_FUNCTION        = module.worker["tts"].qualified_name
    RAG_TRANSPORT              = "lambda"
    RAG_LAMBDA_FUNCTION        = module.worker["rag"].qualified_name
    INDEXER_LAMBDA_FUNCTION    = module.worker["indexer"].qualified_name
    DOCUMENT_STORAGE_PROVIDER  = "s3"
    DOCUMENT_S3_BUCKET         = var.foundation.bucket
    DOCUMENT_S3_PREFIX         = "${var.stage}/documents"
    VOICE_RECORD               = "false"
    RECORDING_STORAGE_PROVIDER = "s3"
    RECORDING_S3_BUCKET        = var.foundation.bucket
    RECORDING_S3_PREFIX        = "${var.stage}/recordings"
  })
  depends_on = [aws_iam_role_policy.runtime_secrets]
}

resource "aws_iam_role_policy" "api" {
  name = "InvokeAgentAndReadAppSecret"
  role = basename(var.foundation.lambda_roles.application_api)
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = var.app_secret_arn },
      {
        Effect   = "Allow"
        Action   = ["bedrock-agentcore:InvokeAgentRuntime", "bedrock-agentcore:InvokeAgentRuntimeWithWebSocketStream"]
        Resource = [aws_bedrockagentcore_agent_runtime.agent.agent_runtime_arn, "${aws_bedrockagentcore_agent_runtime.agent.agent_runtime_arn}/runtime-endpoint/DEFAULT"]
      }
    ]
  })
}

module "api" {
  source    = "../modules/lambda"
  name      = "${var.prefix}-application_api"
  stage     = var.stage
  role_arn  = var.foundation.lambda_roles.application_api
  image_uri = local.image.application_api
  memory    = 1024
  timeout   = 30
  disk      = 512
  environment = merge(local.auth, {
    HARNESS_POSTGRES_POOL_SIZE = "2"
    AGENT_RUNTIME_ARN          = aws_bedrockagentcore_agent_runtime.agent.agent_runtime_arn
    AGENT_RUNTIME_QUALIFIER    = "DEFAULT"
  })
  depends_on = [aws_iam_role_policy.api]
}
resource "aws_lambda_permission" "gateway" {
  statement_id  = "HttpApi"
  action        = "lambda:InvokeFunction"
  function_name = module.api.name
  qualifier     = module.api.alias
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${var.foundation.execution_arn}/*/*"
}
resource "aws_apigatewayv2_integration" "api" {
  api_id                 = var.foundation.api_id
  integration_type       = "AWS_PROXY"
  integration_method     = "POST"
  integration_uri        = module.api.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000
}
resource "aws_apigatewayv2_route" "proxy" {
  api_id     = var.foundation.api_id
  route_key  = "ANY /{proxy+}"
  target     = "integrations/${aws_apigatewayv2_integration.api.id}"
  depends_on = [aws_lambda_permission.gateway]
}
output "api_url" { value = var.foundation.api_url }
output "runtime_arn" { value = aws_bedrockagentcore_agent_runtime.agent.agent_runtime_arn }
output "image_digests" { value = { for name, obj in data.aws_ecr_image.release : name => obj.image_digest } }
