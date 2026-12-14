data "aws_caller_identity" "current" {}

data "aws_iam_openid_connect_provider" "github_existing" {
  count = (!var.create_github_oidc_provider && var.existing_github_oidc_provider_arn == "") ? 1 : 0
  url   = "https://token.actions.githubusercontent.com"
}

locals {
  account_id                    = data.aws_caller_identity.current.account_id
  bucket_name                   = "${var.project_name}-${local.account_id}"
  ecs_cluster_arn               = "arn:aws:ecs:${var.aws_region}:${local.account_id}:cluster/${var.project_name}-cluster"
  ecs_api_service_arn           = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service/${var.project_name}-cluster/${var.project_name}-api"
  ecs_frontend_service_arn      = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service/${var.project_name}-cluster/${var.project_name}-frontend"
  ecs_grafana_service_arn       = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service/${var.project_name}-cluster/${var.project_name}-grafana"
  ecs_prometheus_service_arn    = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service/${var.project_name}-cluster/${var.project_name}-prometheus"
  ecs_prometheus_task_role_arn  = "arn:aws:iam::${local.account_id}:role/${var.project_name}-prometheus-task"
  ecs_api_deployment_arn        = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service-deployment/${var.project_name}-cluster/${var.project_name}-api/*"
  ecs_frontend_deployment_arn   = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service-deployment/${var.project_name}-cluster/${var.project_name}-frontend/*"
  ecs_grafana_deployment_arn    = "arn:aws:ecs:${var.aws_region}:${local.account_id}:service-deployment/${var.project_name}-cluster/${var.project_name}-grafana/*"
  ecs_monitoring_active         = var.create_ecs && var.enable_cloud_prometheus_grafana
  ecs_effective_subnets         = length(var.ecs_subnet_ids) > 0 ? var.ecs_subnet_ids : (local.ecs_monitoring_active ? try(data.aws_subnets.ecs_default[0].ids, []) : [])
  ecs_effective_security_groups = length(var.ecs_security_group_ids) > 0 ? var.ecs_security_group_ids : (local.ecs_monitoring_active ? [aws_security_group.ecs_workload[0].id] : [])
  ecs_network_config = length(local.ecs_effective_subnets) > 0 ? [
    {
      subnets         = toset(local.ecs_effective_subnets)
      security_groups = toset(local.ecs_effective_security_groups)
    }
  ] : null
  ecr_finops_lifecycle_policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Manter as 15 imagens imutaveis mais recentes para rollback e controle FinOps"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 15
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
  api_min_tasks      = var.high_availability_multi_az ? max(2, var.api_min_task_count) : var.api_min_task_count
  api_max_tasks      = var.high_availability_multi_az ? max(4, var.api_max_task_count, local.api_min_tasks) : max(var.api_min_task_count, var.api_max_task_count)
  frontend_min_tasks = var.high_availability_multi_az ? max(2, var.frontend_min_task_count) : var.frontend_min_task_count
  frontend_max_tasks = var.high_availability_multi_az ? max(2, var.frontend_max_task_count, local.frontend_min_tasks) : max(var.frontend_min_task_count, var.frontend_max_task_count)
  github_oidc_arn = (
    var.create_github_oidc_provider
    ? aws_iam_openid_connect_provider.github[0].arn
    : (
      var.existing_github_oidc_provider_arn != ""
      ? var.existing_github_oidc_provider_arn
      : data.aws_iam_openid_connect_provider.github_existing[0].arn
    )
  )
}

# ==============================================================================
# 1. AMAZON S3 — Armazenamento unificado isolado para DVC (dvc-store/) e MLflow (mlflow-artifacts/)
# ==============================================================================
resource "aws_s3_bucket" "mlops_storage" {
  bucket        = local.bucket_name
  force_destroy = false # Protege dados DVC e artefatos MLflow contra exclusão acidental

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "mlops_storage" {
  bucket = aws_s3_bucket.mlops_storage.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "mlops_storage" {
  bucket = aws_s3_bucket.mlops_storage.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "mlops_storage" {
  bucket = aws_s3_bucket.mlops_storage.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ==============================================================================
# 2. AMAZON ECR — Registro privado de imagens Docker com limpeza automática FinOps
# ==============================================================================
resource "aws_ecr_repository" "api" {
  name                 = var.ecr_repository_name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false # Protege imagens Docker no ECR contra exclusão acidental

  image_scanning_configuration {
    scan_on_push = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_ecr_lifecycle_policy" "api_finops" {
  repository = aws_ecr_repository.api.name
  policy     = local.ecr_finops_lifecycle_policy
}

resource "aws_ecr_repository" "frontend" {
  name                 = var.frontend_ecr_repository_name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false # Protege imagens Docker do Frontend contra exclusão acidental

  image_scanning_configuration {
    scan_on_push = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_ecr_lifecycle_policy" "frontend_finops" {
  repository = aws_ecr_repository.frontend.name
  policy     = local.ecr_finops_lifecycle_policy
}

# ==============================================================================
# 3. IAM & OIDC — Autenticação temporária sem chaves estáticas para GitHub Actions
# ==============================================================================
resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_provider ? 1 : 0

  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1", "1c58a3a8518e8759bf075b76b750d4f2df264fcd"]
}

data "aws_iam_policy_document" "github_actions_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [local.github_oidc_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repo}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "github_actions" {
  name               = "${var.project_name}-github-actions"
  assume_role_policy = data.aws_iam_policy_document.github_actions_assume.json
}

data "aws_iam_policy_document" "github_actions_permissions" {
  statement {
    sid       = "ECRAuthToken"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid    = "ECRPushPullRepository"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:CompleteLayerUpload",
      "ecr:DescribeRepositories",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:ListImages",
      "ecr:PutImage",
      "ecr:UploadLayerPart"
    ]
    resources = [
      aws_ecr_repository.api.arn,
      aws_ecr_repository.frontend.arn,
      aws_ecr_repository.prometheus.arn,
      aws_ecr_repository.prometheus_sd.arn,
      aws_ecr_repository.grafana.arn
    ]
  }

  statement {
    sid       = "ECSClusterRead"
    effect    = "Allow"
    actions   = ["ecs:DescribeClusters"]
    resources = [local.ecs_cluster_arn]
  }

  statement {
    sid    = "ECSServiceDeployControl"
    effect = "Allow"
    actions = [
      "ecs:DescribeExpressGatewayService",
      "ecs:DescribeServices",
      "ecs:UpdateExpressGatewayService"
    ]
    resources = [
      local.ecs_api_service_arn,
      local.ecs_frontend_service_arn,
      local.ecs_grafana_service_arn
    ]
  }

  statement {
    sid    = "ECSStandardMonitoringServiceControl"
    effect = "Allow"
    actions = [
      "ecs:DescribeServices",
      "ecs:UpdateService"
    ]
    resources = [local.ecs_prometheus_service_arn]
  }

  statement {
    sid    = "ECSTaskDefinitionControl"
    effect = "Allow"
    actions = [
      "ecs:DescribeTaskDefinition",
      "ecs:RegisterTaskDefinition"
    ]
    resources = ["*"] # API ECS exige * para RegisterTaskDefinition e DescribeTaskDefinition
  }

  statement {
    sid     = "ECSDeploymentRead"
    effect  = "Allow"
    actions = ["ecs:DescribeServiceDeployments"]
    resources = [
      local.ecs_api_deployment_arn,
      local.ecs_frontend_deployment_arn,
      local.ecs_grafana_deployment_arn,
      local.ecs_api_service_arn,
      local.ecs_frontend_service_arn,
      local.ecs_grafana_service_arn
    ]
  }

  statement {
    sid       = "ECSDeploymentList"
    effect    = "Allow"
    actions   = ["ecs:ListServiceDeployments"]
    resources = ["*"] # Ação List sem tipo de recurso específico na referência IAM ECS
  }

  statement {
    sid     = "ECSPassRoles"
    effect  = "Allow"
    actions = ["iam:PassRole"]
    resources = [
      aws_iam_role.ecs_execution.arn,
      aws_iam_role.ecs_infrastructure.arn,
      local.ecs_prometheus_task_role_arn
    ]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values = [
        "ecs.amazonaws.com",
        "ecs-tasks.amazonaws.com"
      ]
    }
  }
}

resource "aws_iam_role_policy" "github_actions" {
  name   = "${var.project_name}-cicd-policy"
  role   = aws_iam_role.github_actions.id
  policy = data.aws_iam_policy_document.github_actions_permissions.json
}

# ==============================================================================
# 4. AMAZON ECS EXPRESS MODE — Plano Online de Serving (ligado sob demanda FinOps)
# ==============================================================================
data "aws_iam_policy_document" "ecs_tasks_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ecs_execution" {
  name               = "${var.project_name}-ecs-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

resource "aws_iam_role_policy_attachment" "ecs_execution" {
  role       = aws_iam_role.ecs_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

data "aws_iam_policy_document" "ecs_infrastructure_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ecs_infrastructure" {
  name               = "${var.project_name}-ecs-infrastructure"
  assume_role_policy = data.aws_iam_policy_document.ecs_infrastructure_assume.json
}

resource "aws_iam_role_policy_attachment" "ecs_infrastructure" {
  role       = aws_iam_role.ecs_infrastructure.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices"
}

resource "aws_ecs_cluster" "api" {
  count = var.create_ecs ? 1 : 0

  name = "${var.project_name}-cluster"

  setting {
    name  = "containerInsights"
    value = var.enable_cloud_observability ? "enabled" : "disabled"
  }
}

resource "aws_ecs_express_gateway_service" "api" {
  count = var.create_ecs ? 1 : 0

  service_name            = "${var.project_name}-api"
  cluster                 = aws_ecs_cluster.api[0].name
  execution_role_arn      = aws_iam_role.ecs_execution.arn
  infrastructure_role_arn = aws_iam_role.ecs_infrastructure.arn
  cpu                     = var.ecs_cpu
  memory                  = var.ecs_memory
  health_check_path       = "/health"
  wait_for_steady_state   = false # Evita erro ListServiceDeployments (>3 meses) do waiter AWS v6.74.0

  network_configuration = local.ecs_network_config

  primary_container {
    image          = "${aws_ecr_repository.api.repository_url}:${var.image_tag}"
    container_port = 8000

    environment {
      name  = "MODEL_PATH"
      value = "/app/models/enem.pkl"
    }

    environment {
      name  = "MODEL_CARD_PATH"
      value = "/app/models/enem_model_card.json"
    }

    environment {
      name  = "ENABLE_CLOUDWATCH_EMF"
      value = var.enable_cloud_observability ? "true" : "false"
    }

    environment {
      name  = "CLOUDWATCH_EMF_NAMESPACE"
      value = var.cloudwatch_emf_namespace
    }

    environment {
      name  = "CLOUDWATCH_EMF_SERVICE"
      value = "enem-equidade-api"
    }

    environment {
      name  = "CLOUDWATCH_EMF_ENVIRONMENT"
      value = "aws-ecs-express"
    }

    environment {
      name  = "API_AUTH_TOKEN"
      value = var.api_auth_token
    }

    environment {
      name  = "DISABLE_PUBLIC_METRICS"
      value = var.disable_public_metrics ? "true" : "false"
    }

    environment {
      name  = "METRICS_SCRAPE_TOKEN"
      value = var.metrics_scrape_token
    }

    environment {
      name  = "EXPOSE_PUBLIC_DOCS"
      value = var.expose_public_docs ? "true" : "false"
    }

    environment {
      name  = "RATE_LIMIT_RPM"
      value = tostring(var.api_rate_limit_rpm)
    }

    environment {
      name  = "BATCH_MAX_CONCURRENT_REQUESTS"
      value = tostring(var.batch_max_concurrent_requests)
    }

    environment {
      name  = "BATCH_CHUNK_SIZE"
      value = "2000"
    }
  }

  scaling_target {
    auto_scaling_metric       = var.api_auto_scaling_metric
    auto_scaling_target_value = var.api_auto_scaling_target_value
    min_task_count            = local.api_min_tasks
    max_task_count            = local.api_max_tasks
  }

  # Evita drift quando o CI/CD atualiza a tag SHA imutável no serviço ativo
  lifecycle {
    ignore_changes = [primary_container[0].image]
  }
}

resource "aws_ecs_express_gateway_service" "frontend" {
  count      = var.create_ecs ? 1 : 0
  depends_on = [aws_ecs_express_gateway_service.api]

  service_name            = "${var.project_name}-frontend"
  cluster                 = aws_ecs_cluster.api[0].name
  execution_role_arn      = aws_iam_role.ecs_execution.arn
  infrastructure_role_arn = aws_iam_role.ecs_infrastructure.arn
  cpu                     = var.frontend_ecs_cpu
  memory                  = var.frontend_ecs_memory
  health_check_path       = "/_stcore/health"
  wait_for_steady_state   = false

  network_configuration = local.ecs_network_config

  primary_container {
    image          = "${aws_ecr_repository.frontend.repository_url}:${var.frontend_image_tag}"
    container_port = 8501

    environment {
      name = "API_URL"
      value = try(
        startswith(aws_ecs_express_gateway_service.api[0].ingress_paths[0].endpoint, "https://")
        ? aws_ecs_express_gateway_service.api[0].ingress_paths[0].endpoint
        : "https://${aws_ecs_express_gateway_service.api[0].ingress_paths[0].endpoint}",
        ""
      )
    }

    environment {
      name  = "API_AUTH_TOKEN"
      value = var.api_auth_token
    }
  }

  scaling_target {
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 70
    min_task_count            = local.frontend_min_tasks
    max_task_count            = local.frontend_max_tasks
  }

  # Evita drift quando o CI/CD atualiza a tag SHA imutável no serviço ativo
  lifecycle {
    ignore_changes = [primary_container[0].image]
  }
}

# ==============================================================================
# 5. OBSERVABILIDADE CLOUD MULTI-TASK & ALERTAS (FinOps opt-in)
# ==============================================================================
resource "aws_sns_topic" "observability_alerts" {
  count = var.enable_cloud_observability ? 1 : 0

  name = "${var.project_name}-alerts"
}

resource "aws_sns_topic_subscription" "observability_email" {
  count = (var.enable_cloud_observability && var.observability_alert_email != "") ? 1 : 0

  topic_arn = aws_sns_topic.observability_alerts[0].arn
  protocol  = "email"
  endpoint  = var.observability_alert_email
}

resource "aws_cloudwatch_metric_alarm" "api_high_cpu" {
  count = (var.enable_cloud_observability && var.create_ecs) ? 1 : 0

  alarm_name          = "${var.project_name}-api-high-cpu"
  alarm_description   = "Alerta de saturação de CPU (> 80%) no serviço ECS da API ENEM C5"
  namespace           = "AWS/ECS"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 60
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"

  dimensions = {
    ClusterName = aws_ecs_cluster.api[0].name
    ServiceName = aws_ecs_express_gateway_service.api[0].service_name
  }

  alarm_actions = [aws_sns_topic.observability_alerts[0].arn]
}

resource "aws_cloudwatch_metric_alarm" "api_high_memory" {
  count = (var.enable_cloud_observability && var.create_ecs) ? 1 : 0

  alarm_name          = "${var.project_name}-api-high-memory"
  alarm_description   = "Alerta de pressão de memória (> 80%) para prevenir OOMKilled em lotes"
  namespace           = "AWS/ECS"
  metric_name         = "MemoryUtilization"
  statistic           = "Average"
  period              = 60
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"

  dimensions = {
    ClusterName = aws_ecs_cluster.api[0].name
    ServiceName = aws_ecs_express_gateway_service.api[0].service_name
  }

  alarm_actions = [aws_sns_topic.observability_alerts[0].arn]
}

resource "aws_cloudwatch_metric_alarm" "api_5xx_errors" {
  count = (var.enable_cloud_observability && var.create_ecs) ? 1 : 0

  alarm_name          = "${var.project_name}-api-5xx-errors"
  alarm_description   = "Alerta de erros HTTP 5xx emitidos via CloudWatch EMF pela API ENEM C5"
  namespace           = var.cloudwatch_emf_namespace
  metric_name         = "Http5xxErrors"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 3
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"

  dimensions = {
    Service     = "enem-equidade-api"
    Environment = "aws-ecs-express"
  }

  alarm_actions = [aws_sns_topic.observability_alerts[0].arn]
}

resource "aws_prometheus_workspace" "observability" {
  count = var.enable_managed_prometheus ? 1 : 0

  alias = "${var.project_name}-amp"
}

# ==============================================================================
# 6. PROTEÇÃO DE BORDA AWS WAFv2 (FinOps / Produção opt-in)
# ==============================================================================
resource "aws_wafv2_web_acl" "api_edge" {
  count = var.enable_waf ? 1 : 0

  name        = "${var.project_name}-edge-waf"
  description = "Proteção regional com Rate Limiting por IP para a API ENEM Equidade C5"
  scope       = "REGIONAL"

  default_action {
    allow {}
  }

  rule {
    name     = "RateLimitPerIP"
    priority = 1

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit              = var.waf_rate_limit_per_5min
        aggregate_key_type = "IP"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.project_name}-rate-limit-ip"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "${var.project_name}-edge-waf"
    sampled_requests_enabled   = true
  }
}

resource "aws_wafv2_web_acl_association" "api_edge" {
  count = (var.enable_waf && var.waf_target_resource_arn != "") ? 1 : 0

  resource_arn = var.waf_target_resource_arn
  web_acl_arn  = aws_wafv2_web_acl.api_edge[0].arn
}
