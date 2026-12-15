locals {
  containers = toset(["application_api", "agent_runtime", "asr", "tts", "rag"])
  functions  = toset(["application_api", "asr", "tts", "rag", "indexer"])
  lambda_arn = "arn:aws:lambda:${var.region}:${var.account_id}:function:${var.prefix}-"
}

resource "aws_ecr_repository" "images" {
  for_each             = local.containers
  name                 = "${var.prefix}-${each.key}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false
  lifecycle { prevent_destroy = true }
}

resource "aws_ecr_repository_policy" "lambda" {
  for_each   = setsubtract(local.containers, ["agent_runtime"])
  repository = aws_ecr_repository.images[each.key].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "LambdaReadImage", Effect = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
      Condition = { ArnLike = { "aws:SourceArn" = "${local.lambda_arn}*" } }
    }]
  })
}

resource "aws_s3_bucket" "storage" {
  bucket_prefix = "${var.prefix}-"
  force_destroy = false
  lifecycle { prevent_destroy = true }
}
resource "aws_s3_bucket_public_access_block" "storage" {
  bucket                  = aws_s3_bucket.storage.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_server_side_encryption_configuration" "storage" {
  bucket = aws_s3_bucket.storage.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_apigatewayv2_api" "api" {
  name          = "${var.prefix}-http"
  protocol_type = "HTTP"
}
resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.api.id
  name        = "$default"
  auto_deploy = true
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each          = local.functions
  name              = "/aws/lambda/${var.prefix}-${each.key}"
  retention_in_days = 14
}
resource "aws_iam_role" "lambda" {
  for_each = local.functions
  name     = "${var.prefix}-${each.key}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow", Action = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}
resource "aws_iam_role_policy" "logs" {
  for_each = local.functions
  name     = "WriteOwnLogStream"
  role     = aws_iam_role.lambda[each.key].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.lambda[each.key].arn}:*"
    }]
  })
}
resource "aws_iam_role_policy" "index" {
  for_each = toset(["rag", "indexer"])
  name     = "IndexAccess"
  role     = aws_iam_role.lambda[each.key].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "s3:ListBucket", Resource = aws_s3_bucket.storage.arn },
      {
        Effect   = "Allow"
        Action   = each.key == "indexer" ? ["s3:GetObject", "s3:PutObject"] : ["s3:GetObject"]
        Resource = "${aws_s3_bucket.storage.arn}/${var.stage}/indexes/*"
      }
    ]
  })
}
resource "aws_iam_role" "runtime" {
  name = "${var.prefix}-agent-runtime"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow", Action = "sts:AssumeRole"
      Principal = { Service = "bedrock-agentcore.amazonaws.com" }
      Condition = {
        StringEquals = { "aws:SourceAccount" = var.account_id }
        ArnLike      = { "aws:SourceArn" = "arn:aws:bedrock-agentcore:${var.region}:${var.account_id}:runtime/*" }
      }
    }]
  })
}
resource "aws_iam_role_policy" "runtime" {
  role = aws_iam_role.runtime.name
  name = "RuntimeAccess"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken", "logs:DescribeLogGroups"], Resource = "*" },
      {
        Effect   = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
        Resource = aws_ecr_repository.images["agent_runtime"].arn
      },
      {
        Effect   = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:DescribeLogStreams", "logs:PutLogEvents"]
        Resource = "arn:aws:logs:${var.region}:${var.account_id}:log-group:/aws/bedrock-agentcore/runtimes/*"
      },
      {
        Effect   = "Allow", Action = "lambda:InvokeFunction"
        Resource = [for f in ["asr", "tts", "rag", "indexer"] : "${local.lambda_arn}${f}:${var.stage}"]
      },
      { Effect = "Allow", Action = "s3:ListBucket", Resource = aws_s3_bucket.storage.arn },
      {
        Effect   = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = [for dir in ["documents", "recordings"] : "${aws_s3_bucket.storage.arn}/${var.stage}/${dir}/*"]
      }
    ]
  })
}

# Typed handoff to services, no credentials or secret values.
output "foundation" {
  value = {
    prefix        = var.prefix
    stage         = var.stage
    account_id    = var.account_id
    region        = var.region
    bucket        = aws_s3_bucket.storage.id
    api_id        = aws_apigatewayv2_api.api.id
    api_url       = aws_apigatewayv2_api.api.api_endpoint
    execution_arn = aws_apigatewayv2_api.api.execution_arn
    runtime_role  = aws_iam_role.runtime.arn
    lambda_roles  = { for name, role in aws_iam_role.lambda : name => role.arn }
    repositories  = { for name, repo in aws_ecr_repository.images : name => repo.repository_url }
  }
}
