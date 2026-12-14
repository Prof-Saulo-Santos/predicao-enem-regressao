output "aws_region" {
  description = "Região AWS utilizada"
  value       = var.aws_region
}

output "s3_bucket_name" {
  description = "Bucket S3 isolado criado para armazenar dados DVC e artefatos MLflow"
  value       = aws_s3_bucket.mlops_storage.bucket
}

output "dvc_remote_url" {
  description = "URL S3 configurada como remoto padrão do DVC"
  value       = "s3://${aws_s3_bucket.mlops_storage.bucket}/dvc-store"
}

output "mlflow_artifact_root" {
  description = "URI S3 preparada para --default-artifact-root na Etapa 4 (MLflow remoto)"
  value       = "s3://${aws_s3_bucket.mlops_storage.bucket}/mlflow-artifacts"
}

output "ecr_repository_url" {
  description = "URL do repositório Amazon ECR isolado para imagens Docker da API"
  value       = aws_ecr_repository.api.repository_url
}

output "github_actions_role_arn" {
  description = "ARN da IAM Role OIDC para configurar como Secret AWS_ROLE_TO_ASSUME no GitHub"
  value       = aws_iam_role.github_actions.arn
}

output "ecs_cluster_name" {
  description = "Nome do cluster Amazon ECS (disponível quando create_ecs = true)"
  value       = try(aws_ecs_cluster.api[0].name, null)
}

output "ecs_service_arn" {
  description = "ARN do serviço AWS ECS Express Mode (disponível quando create_ecs = true)"
  value       = try(aws_ecs_express_gateway_service.api[0].service_arn, null)
}

output "ecs_service_url" {
  description = "Endpoint HTTPS público do AWS ECS Express Mode (disponível quando create_ecs = true)"
  value = try(
    startswith(aws_ecs_express_gateway_service.api[0].ingress_paths[0].endpoint, "https://")
    ? aws_ecs_express_gateway_service.api[0].ingress_paths[0].endpoint
    : "https://${aws_ecs_express_gateway_service.api[0].ingress_paths[0].endpoint}",
    null
  )
}

output "frontend_ecr_repository_url" {
  description = "URL do repositório Amazon ECR isolado para imagens Docker do cliente Streamlit"
  value       = aws_ecr_repository.frontend.repository_url
}

output "frontend_service_arn" {
  description = "ARN do serviço AWS ECS Express Mode do cliente Streamlit (disponível quando create_ecs = true)"
  value       = try(aws_ecs_express_gateway_service.frontend[0].service_arn, null)
}

output "frontend_service_url" {
  description = "Endpoint HTTPS público do cliente Streamlit no AWS ECS Express Mode (disponível quando create_ecs = true)"
  value = try(
    startswith(aws_ecs_express_gateway_service.frontend[0].ingress_paths[0].endpoint, "https://")
    ? aws_ecs_express_gateway_service.frontend[0].ingress_paths[0].endpoint
    : "https://${aws_ecs_express_gateway_service.frontend[0].ingress_paths[0].endpoint}",
    null
  )
}

output "observability_sns_topic_arn" {
  description = "ARN do tópico SNS de alertas CloudWatch (disponível quando enable_cloud_observability = true)"
  value       = try(aws_sns_topic.observability_alerts[0].arn, null)
}

output "amp_workspace_endpoint" {
  description = "Endpoint do workspace Amazon Managed Service for Prometheus (disponível quando enable_managed_prometheus = true)"
  value       = try(aws_prometheus_workspace.observability[0].prometheus_endpoint, null)
}

output "waf_web_acl_arn" {
  description = "ARN do AWS WAFv2 WebACL regional (disponível quando enable_waf = true)"
  value       = try(aws_wafv2_web_acl.api_edge[0].arn, null)
}

output "ecs_scaling_profile" {
  description = "Perfil efetivo de escala Multi-AZ aplicado aos serviços ECS Express Mode"
  value = {
    high_availability_multi_az = var.high_availability_multi_az
    api_min_tasks              = local.api_min_tasks
    api_max_tasks              = local.api_max_tasks
    frontend_min_tasks         = local.frontend_min_tasks
    frontend_max_tasks         = local.frontend_max_tasks
  }
}

output "mlflow_backup_s3_prefix" {
  description = "Prefixo S3 versionado com lifecycle configurado para dumps pg_dump do MLflow"
  value       = "s3://${aws_s3_bucket.mlops_storage.bucket}/mlflow-backups"
}

output "mlflow_rds_endpoint" {
  description = "Endpoint do Amazon RDS PostgreSQL do MLflow (disponível quando enable_mlflow_cloud_rds = true)"
  value       = try(aws_db_instance.mlflow[0].endpoint, null)
}

output "mlflow_rds_master_secret_arn" {
  description = "ARN do segredo no AWS Secrets Manager gerenciado pelo RDS do MLflow (quando enable_mlflow_cloud_rds = true)"
  value       = try(aws_db_instance.mlflow[0].master_user_secret[0].secret_arn, null)
}

output "prometheus_ecr_repository_url" {
  description = "URL do repositório ECR para a imagem Prometheus"
  value       = aws_ecr_repository.prometheus.repository_url
}

output "prometheus_sd_ecr_repository_url" {
  description = "URL do repositório ECR para o sidecar ECS Service Discovery do Prometheus"
  value       = aws_ecr_repository.prometheus_sd.repository_url
}

output "grafana_ecr_repository_url" {
  description = "URL do repositório ECR para a imagem Grafana OSS com os 13 painéis"
  value       = aws_ecr_repository.grafana.repository_url
}

output "prometheus_internal_url" {
  description = "Endpoint DNS privado Cloud Map do Prometheus dentro da VPC (quando create_ecs e enable_cloud_prometheus_grafana = true)"
  value       = local.ecs_monitoring_active ? "http://prometheus.${var.project_name}.local:9090" : null
}

output "prometheus_ecs_service_name" {
  description = "Nome do serviço ECS Fargate privado do Prometheus (quando ativo)"
  value       = try(aws_ecs_service.prometheus[0].name, null)
}

output "grafana_service_arn" {
  description = "ARN do serviço AWS ECS Express Mode do Grafana (quando ativo)"
  value       = try(aws_ecs_express_gateway_service.grafana[0].service_arn, null)
}

output "grafana_service_url" {
  description = "Endpoint HTTPS público do Grafana no AWS ECS Express Mode (quando ativo)"
  value = try(
    startswith(aws_ecs_express_gateway_service.grafana[0].ingress_paths[0].endpoint, "https://")
    ? aws_ecs_express_gateway_service.grafana[0].ingress_paths[0].endpoint
    : "https://${aws_ecs_express_gateway_service.grafana[0].ingress_paths[0].endpoint}",
    null
  )
}
