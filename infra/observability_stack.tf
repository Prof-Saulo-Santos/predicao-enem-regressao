# ==============================================================================
# 8. OBSERVABILIDADE CLOUD ON-DEMAND — Prometheus (VPC privada) + Grafana (HTTPS)
#    ECRs são persistentes (prevent_destroy); VPC/ECS/Cloud Map ligam com create_ecs.
# ==============================================================================
resource "aws_ecr_repository" "prometheus" {
  name                 = var.prometheus_ecr_repository_name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_ecr_lifecycle_policy" "prometheus_finops" {
  repository = aws_ecr_repository.prometheus.name
  policy     = local.ecr_finops_lifecycle_policy
}

resource "aws_ecr_repository" "prometheus_sd" {
  name                 = var.prometheus_sd_ecr_repository_name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_ecr_lifecycle_policy" "prometheus_sd_finops" {
  repository = aws_ecr_repository.prometheus_sd.name
  policy     = local.ecr_finops_lifecycle_policy
}

resource "aws_ecr_repository" "grafana" {
  name                 = var.grafana_ecr_repository_name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_ecr_lifecycle_policy" "grafana_finops" {
  repository = aws_ecr_repository.grafana.name
  policy     = local.ecr_finops_lifecycle_policy
}

data "aws_subnet" "ecs_custom" {
  count = (local.ecs_monitoring_active && length(var.ecs_subnet_ids) > 0 && var.ecs_vpc_id == "") ? 1 : 0
  id    = var.ecs_subnet_ids[0]
}

locals {
  resolved_ecs_vpc_id = (
    var.ecs_vpc_id != ""
    ? var.ecs_vpc_id
    : (length(var.ecs_subnet_ids) > 0 ? try(data.aws_subnet.ecs_custom[0].vpc_id, "") : "")
  )
}

data "aws_vpc" "ecs_selected" {
  count = local.ecs_monitoring_active ? 1 : 0

  id      = local.resolved_ecs_vpc_id != "" ? local.resolved_ecs_vpc_id : null
  default = local.resolved_ecs_vpc_id == "" ? true : null
}

data "aws_subnets" "ecs_default" {
  count = (local.ecs_monitoring_active && length(var.ecs_subnet_ids) == 0) ? 1 : 0

  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.ecs_selected[0].id]
  }

  filter {
    name   = "state"
    values = ["available"]
  }
}

resource "aws_security_group" "ecs_workload" {
  count = local.ecs_monitoring_active ? 1 : 0

  name        = "${var.project_name}-ecs-workload-sg"
  description = "Trafego intra-VPC para API (8000), Frontend (8501) e Grafana (3000) no ECS"
  vpc_id      = data.aws_vpc.ecs_selected[0].id

  ingress {
    description = "ALB Express Mode e Prometheus interno na porta da API"
    from_port   = 8000
    to_port     = 8000
    protocol    = "tcp"
    cidr_blocks = [data.aws_vpc.ecs_selected[0].cidr_block]
  }

  ingress {
    description = "ALB Express Mode na porta do Frontend Streamlit"
    from_port   = 8501
    to_port     = 8501
    protocol    = "tcp"
    cidr_blocks = [data.aws_vpc.ecs_selected[0].cidr_block]
  }

  ingress {
    description = "ALB Express Mode na porta do Grafana"
    from_port   = 3000
    to_port     = 3000
    protocol    = "tcp"
    cidr_blocks = [data.aws_vpc.ecs_selected[0].cidr_block]
  }

  egress {
    description = "Saida para ECR, Hugging Face Space, CloudWatch e Prometheus interno"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "prometheus" {
  count = local.ecs_monitoring_active ? 1 : 0

  name        = "${var.project_name}-prometheus-sg"
  description = "Acesso interno restrito TCP/9090 ao Prometheus pelo Grafana na VPC"
  vpc_id      = data.aws_vpc.ecs_selected[0].id

  ingress {
    description     = "Consulta PromQL restrita ao Security Group dos workloads ECS (Grafana)"
    from_port       = 9090
    to_port         = 9090
    protocol        = "tcp"
    security_groups = distinct(compact(concat([aws_security_group.ecs_workload[0].id], var.ecs_security_group_ids)))
  }

  egress {
    description = "Saida para ECR, API ECS Service Discovery, scraping :8000 na VPC e AMP"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_service_discovery_private_dns_namespace" "observability" {
  count = local.ecs_monitoring_active ? 1 : 0

  name        = "${var.project_name}.local"
  description = "DNS privado Cloud Map para resolucao interna Prometheus -> Grafana"
  vpc         = data.aws_vpc.ecs_selected[0].id
}

resource "aws_service_discovery_service" "prometheus" {
  count = local.ecs_monitoring_active ? 1 : 0

  name = "prometheus"

  dns_config {
    namespace_id = aws_service_discovery_private_dns_namespace.observability[0].id

    dns_records {
      ttl  = 10
      type = "A"
    }

    routing_policy = "MULTIVALUE"
  }
}

resource "aws_iam_role" "prometheus_task" {
  count = local.ecs_monitoring_active ? 1 : 0

  name               = "${var.project_name}-prometheus-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

data "aws_iam_policy_document" "prometheus_task_permissions" {
  count = local.ecs_monitoring_active ? 1 : 0

  statement {
    sid    = "ECSTaskDiscoveryForCluster"
    effect = "Allow"
    actions = [
      "ecs:ListTasks",
      "ecs:DescribeTasks"
    ]
    resources = ["*"]

    condition {
      test     = "ArnEquals"
      variable = "ecs:cluster"
      values   = [aws_ecs_cluster.api[0].arn]
    }
  }

  dynamic "statement" {
    for_each = var.enable_managed_prometheus ? [1] : []
    content {
      sid       = "AMPRemoteWrite"
      effect    = "Allow"
      actions   = ["aps:RemoteWrite"]
      resources = [aws_prometheus_workspace.observability[0].arn]
    }
  }
}

resource "aws_iam_role_policy" "prometheus_task" {
  count = local.ecs_monitoring_active ? 1 : 0

  name   = "${var.project_name}-prometheus-sd-policy"
  role   = aws_iam_role.prometheus_task[0].id
  policy = data.aws_iam_policy_document.prometheus_task_permissions[0].json
}

resource "aws_cloudwatch_log_group" "prometheus" {
  count = local.ecs_monitoring_active ? 1 : 0

  name              = "/ecs/${var.project_name}-prometheus"
  retention_in_days = var.observability_log_retention_days
}

resource "aws_ecs_task_definition" "prometheus" {
  count = local.ecs_monitoring_active ? 1 : 0

  family                   = "${var.project_name}-prometheus"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.prometheus_ecs_cpu
  memory                   = var.prometheus_ecs_memory
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.prometheus_task[0].arn

  volume {
    name = "sd_shared"
  }

  container_definitions = jsonencode([
    {
      name      = "prometheus-sd-init"
      image     = "${aws_ecr_repository.prometheus_sd.repository_url}:${var.prometheus_sd_image_tag}"
      essential = false
      command   = ["--mode", "init"]
      environment = [
        { name = "AWS_REGION", value = var.aws_region },
        { name = "ECS_CLUSTER_NAME", value = aws_ecs_cluster.api[0].name },
        { name = "API_ECS_SERVICE_NAME", value = "${var.project_name}-api" },
        { name = "API_CONTAINER_PORT", value = "8000" },
        { name = "METRICS_SCRAPE_TOKEN", value = var.metrics_scrape_token },
        { name = "AMP_REMOTE_WRITE_URL", value = var.enable_managed_prometheus ? "${aws_prometheus_workspace.observability[0].prometheus_endpoint}api/v1/remote_write" : "" },
        { name = "SD_DIR", value = "/sd" }
      ]
      mountPoints = [
        { sourceVolume = "sd_shared", containerPath = "/sd", readOnly = false }
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = aws_cloudwatch_log_group.prometheus[0].name
          awslogs-region        = var.aws_region
          awslogs-stream-prefix = "sd-init"
        }
      }
    },
    {
      name      = "prometheus-sd"
      image     = "${aws_ecr_repository.prometheus_sd.repository_url}:${var.prometheus_sd_image_tag}"
      essential = true
      command   = ["--mode", "watch"]
      dependsOn = [
        { containerName = "prometheus-sd-init", condition = "SUCCESS" }
      ]
      environment = [
        { name = "AWS_REGION", value = var.aws_region },
        { name = "ECS_CLUSTER_NAME", value = aws_ecs_cluster.api[0].name },
        { name = "API_ECS_SERVICE_NAME", value = "${var.project_name}-api" },
        { name = "API_CONTAINER_PORT", value = "8000" },
        { name = "METRICS_SCRAPE_TOKEN", value = var.metrics_scrape_token },
        { name = "AMP_REMOTE_WRITE_URL", value = var.enable_managed_prometheus ? "${aws_prometheus_workspace.observability[0].prometheus_endpoint}api/v1/remote_write" : "" },
        { name = "SD_DIR", value = "/sd" }
      ]
      mountPoints = [
        { sourceVolume = "sd_shared", containerPath = "/sd", readOnly = false }
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = aws_cloudwatch_log_group.prometheus[0].name
          awslogs-region        = var.aws_region
          awslogs-stream-prefix = "sd-watch"
        }
      }
    },
    {
      name      = "prometheus"
      image     = "${aws_ecr_repository.prometheus.repository_url}:${var.prometheus_image_tag}"
      essential = true
      dependsOn = [
        { containerName = "prometheus-sd-init", condition = "SUCCESS" }
      ]
      portMappings = [
        { containerPort = 9090, hostPort = 9090, protocol = "tcp" }
      ]
      mountPoints = [
        { sourceVolume = "sd_shared", containerPath = "/sd", readOnly = true }
      ]
      healthCheck = {
        command     = ["CMD-SHELL", "wget -q --spider http://127.0.0.1:9090/-/healthy || exit 1"]
        interval    = 15
        timeout     = 5
        retries     = 3
        startPeriod = 25
      }
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = aws_cloudwatch_log_group.prometheus[0].name
          awslogs-region        = var.aws_region
          awslogs-stream-prefix = "prometheus"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "prometheus" {
  count      = local.ecs_monitoring_active ? 1 : 0
  depends_on = [aws_iam_role_policy.prometheus_task]

  name            = "${var.project_name}-prometheus"
  cluster         = aws_ecs_cluster.api[0].id
  task_definition = aws_ecs_task_definition.prometheus[0].arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = local.ecs_effective_subnets
    security_groups  = [aws_security_group.prometheus[0].id]
    assign_public_ip = length(var.ecs_subnet_ids) == 0
  }

  service_registries {
    registry_arn = aws_service_discovery_service.prometheus[0].arn
  }

  lifecycle {
    ignore_changes = [task_definition]
  }
}

resource "aws_ecs_express_gateway_service" "grafana" {
  count      = local.ecs_monitoring_active ? 1 : 0
  depends_on = [aws_ecs_service.prometheus]

  service_name            = "${var.project_name}-grafana"
  cluster                 = aws_ecs_cluster.api[0].name
  execution_role_arn      = aws_iam_role.ecs_execution.arn
  infrastructure_role_arn = aws_iam_role.ecs_infrastructure.arn
  cpu                     = var.grafana_ecs_cpu
  memory                  = var.grafana_ecs_memory
  health_check_path       = "/api/health"
  wait_for_steady_state   = false

  network_configuration = local.ecs_network_config

  primary_container {
    image          = "${aws_ecr_repository.grafana.repository_url}:${var.grafana_image_tag}"
    container_port = 3000

    environment {
      name  = "PROMETHEUS_URL"
      value = "http://prometheus.${var.project_name}.local:9090"
    }

    environment {
      name  = "GF_SECURITY_ADMIN_USER"
      value = var.grafana_admin_user
    }

    environment {
      name  = "GF_SECURITY_ADMIN_PASSWORD"
      value = var.grafana_admin_password
    }

    environment {
      name  = "GF_USERS_ALLOW_SIGN_UP"
      value = "false"
    }

    environment {
      name  = "GF_AUTH_ANONYMOUS_ENABLED"
      value = "false"
    }
  }

  scaling_target {
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 70
    min_task_count            = 1
    max_task_count            = 1
  }

  lifecycle {
    ignore_changes = [primary_container[0].image]

    precondition {
      condition     = length(trimspace(var.grafana_admin_password)) >= 10 && lower(trimspace(var.grafana_admin_password)) != "admin"
      error_message = "Defina grafana_admin_password (>= 10 caracteres e diferente de 'admin') quando create_ecs = true e enable_cloud_prometheus_grafana = true."
    }
  }
}
