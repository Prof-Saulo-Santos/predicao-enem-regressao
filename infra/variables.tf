variable "aws_region" {
  description = "Região AWS para provisionamento isolado de S3, ECR, IAM e ECS Express Mode"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Prefixo padrão para nomeação isolada dos recursos do projeto predicao-enem-regressao"
  type        = string
  default     = "tcc-enem-equidade-mlops"
}

variable "ecr_repository_name" {
  description = "Nome do repositório privado no Amazon ECR (isolado do projeto matriz)"
  type        = string
  default     = "predicao-enem-regressao-api"
}

variable "github_repo" {
  description = "Repositório GitHub autorizado a assumir a role via OIDC (formato owner/repo)"
  type        = string
  default     = "Prof-Saulo-Santos/predicao-enem-regressao"
}

variable "create_github_oidc_provider" {
  description = "Define se o provedor OIDC do GitHub deve ser criado (use false quando a conta AWS já possuir o provedor token.actions.githubusercontent.com)"
  type        = bool
  default     = true
}

variable "existing_github_oidc_provider_arn" {
  description = "ARN explícito de provedor OIDC do GitHub já existente na conta (se vazio com create_github_oidc_provider=false, consulta automaticamente via data source)"
  type        = string
  default     = ""
}

variable "create_ecs" {
  description = "Habilita a criação do serviço AWS ECS Express Mode (manter false na fundação DVC/MLflow e fora de testes/banca para custo zero de compute/ALB)"
  type        = bool
  default     = false
}

variable "image_tag" {
  description = "Tag imutável (SHA de commit) da imagem Docker no Amazon ECR consumida ao ligar o ECS Express Mode"
  type        = string
  default     = "latest"
}

variable "ecs_cpu" {
  description = "Unidades de vCPU da task Fargate no ECS Express Mode (256, 512, 1024 = 1 vCPU)"
  type        = string
  default     = "1024"
}

variable "ecs_memory" {
  description = "Memória RAM da task Fargate em MiB no ECS Express Mode (512, 1024, 2048 = 2 GB)"
  type        = string
  default     = "2048"
}

variable "frontend_ecr_repository_name" {
  description = "Nome do repositório privado no Amazon ECR para o cliente Streamlit"
  type        = string
  default     = "predicao-enem-regressao-frontend"
}

variable "frontend_image_tag" {
  description = "Tag imutável (SHA de commit) da imagem Docker no Amazon ECR consumida pelo serviço Streamlit"
  type        = string
  default     = "latest"
}

variable "frontend_ecs_cpu" {
  description = "Unidades de vCPU da task Fargate do Streamlit no ECS Express Mode (256 = 0,25 vCPU)"
  type        = string
  default     = "256"
}

variable "frontend_ecs_memory" {
  description = "Memória RAM da task Fargate do Streamlit em MiB (512 = 0,5 GB)"
  type        = string
  default     = "512"
}

variable "enable_cloud_observability" {
  description = "Habilita Container Insights no cluster ECS, emissão CloudWatch EMF na API, tópico SNS e alarmes CloudWatch (manter false fora de produção/testes FinOps)"
  type        = bool
  default     = false
}

variable "enable_managed_prometheus" {
  description = "Provisiona workspace Amazon Managed Service for Prometheus (AMP) para coleta multi-task via ADOT/Remote Write"
  type        = bool
  default     = false
}

variable "cloudwatch_emf_namespace" {
  description = "Namespace das métricas CloudWatch Embedded Metric Format (EMF) emitidas pela API"
  type        = string
  default     = "ENEM/EquidadeAPI"
}

variable "observability_alert_email" {
  description = "E-mail opcional inscrito no tópico SNS de alertas operacionais (requer confirmação por e-mail quando enable_cloud_observability = true)"
  type        = string
  default     = ""
}

variable "api_auth_token" {
  description = "Token secreto opcional (API_AUTH_TOKEN) exigido pela API FastAPI e injetado no Streamlit"
  type        = string
  default     = ""
  sensitive   = true
}

variable "disable_public_metrics" {
  description = "Quando true, bloqueia GET /metrics com HTTP 403 na borda (use com CloudWatch EMF ativo)"
  type        = bool
  default     = false
}

variable "expose_public_docs" {
  description = "Controla exposição pública de /docs, /redoc e /openapi.json na API FastAPI"
  type        = bool
  default     = true
}

variable "api_rate_limit_rpm" {
  description = "Limite de requisições por minuto por IP em /predict* (0 desabilita)"
  type        = number
  default     = 120
}

variable "ecs_subnet_ids" {
  description = "Lista opcional de IDs de sub-redes privadas para isolamento das tasks Fargate no ECS Express Mode"
  type        = list(string)
  default     = []
}

variable "ecs_security_group_ids" {
  description = "Lista opcional de Security Groups para o network_configuration das tasks ECS"
  type        = list(string)
  default     = []
}

variable "enable_waf" {
  description = "Habilita AWS WAFv2 WebACL regional com Rate Limiting por IP (manter false fora de produção)"
  type        = bool
  default     = false
}

variable "waf_rate_limit_per_5min" {
  description = "Limite de requisições por IP a cada 5 minutos na regra RateLimitPerIP do AWS WAFv2"
  type        = number
  default     = 500
}

variable "waf_target_resource_arn" {
  description = "ARN opcional de ALB/API Gateway frontal para associar automaticamente ao AWS WAFv2"
  type        = string
  default     = ""
}

variable "high_availability_multi_az" {
  description = "Quando true, promove min_task_count >= 2 em API e Frontend para redundância ativa-ativa Multi-AZ (manter false no modo FinOps acadêmico)"
  type        = bool
  default     = false
}

variable "api_min_task_count" {
  description = "Quantidade mínima de tasks Fargate da API (sobrescrita para >= 2 quando high_availability_multi_az = true)"
  type        = number
  default     = 1

  validation {
    condition     = var.api_min_task_count >= 1
    error_message = "api_min_task_count deve ser maior ou igual a 1."
  }
}

variable "api_max_task_count" {
  description = "Quantidade máxima de tasks Fargate da API"
  type        = number
  default     = 2

  validation {
    condition     = var.api_max_task_count >= 1
    error_message = "api_max_task_count deve ser maior ou igual a 1."
  }
}

variable "frontend_min_task_count" {
  description = "Quantidade mínima de tasks Fargate do Frontend Streamlit (sobrescrita para >= 2 quando high_availability_multi_az = true)"
  type        = number
  default     = 1

  validation {
    condition     = var.frontend_min_task_count >= 1
    error_message = "frontend_min_task_count deve ser maior ou igual a 1."
  }
}

variable "frontend_max_task_count" {
  description = "Quantidade máxima de tasks Fargate do Frontend Streamlit"
  type        = number
  default     = 1

  validation {
    condition     = var.frontend_max_task_count >= 1
    error_message = "frontend_max_task_count deve ser maior ou igual a 1."
  }
}

variable "api_auto_scaling_metric" {
  description = "Métrica de Auto Scaling da API no ECS Express Mode (AVERAGE_MEMORY, AVERAGE_CPU ou REQUEST_COUNT_PER_TARGET)"
  type        = string
  default     = "AVERAGE_MEMORY"

  validation {
    condition     = contains(["AVERAGE_CPU", "AVERAGE_MEMORY", "REQUEST_COUNT_PER_TARGET"], var.api_auto_scaling_metric)
    error_message = "api_auto_scaling_metric deve ser AVERAGE_CPU, AVERAGE_MEMORY ou REQUEST_COUNT_PER_TARGET."
  }
}

variable "api_auto_scaling_target_value" {
  description = "Valor alvo para a métrica de Auto Scaling da API no ECS Express Mode (ex.: 70% de memória/CPU)"
  type        = number
  default     = 70

  validation {
    condition     = var.api_auto_scaling_target_value >= 1
    error_message = "api_auto_scaling_target_value deve ser >= 1."
  }
}

variable "batch_max_concurrent_requests" {
  description = "Limite de requisições /predict/batch simultâneas por container API (0 desabilita)"
  type        = number
  default     = 4

  validation {
    condition     = var.batch_max_concurrent_requests >= 0
    error_message = "batch_max_concurrent_requests deve ser >= 0."
  }
}

variable "mlflow_backup_retention_days" {
  description = "Dias de retenção dos dumps pg_dump do MLflow sob mlflow-backups/ no S3"
  type        = number
  default     = 90

  validation {
    condition     = var.mlflow_backup_retention_days >= 1
    error_message = "mlflow_backup_retention_days deve ser >= 1."
  }
}

variable "mlflow_backup_noncurrent_retention_days" {
  description = "Dias de retenção de versões não atuais em mlflow-backups/ no S3"
  type        = number
  default     = 30

  validation {
    condition     = var.mlflow_backup_noncurrent_retention_days >= 1
    error_message = "mlflow_backup_noncurrent_retention_days deve ser >= 1."
  }
}

variable "enable_mlflow_cloud_rds" {
  description = "Provisiona Amazon RDS PostgreSQL 16 gerenciado para o MLflow (manter false no modo FinOps local com Docker + pg_dump para S3)"
  type        = bool
  default     = false
}

variable "mlflow_rds_vpc_id" {
  description = "VPC ID opcional para o RDS do MLflow (se vazio com enable_mlflow_cloud_rds=true, usa a VPC default da região)"
  type        = string
  default     = ""
}

variable "mlflow_rds_subnet_ids" {
  description = "Lista de subnets (>= 2 AZs) para o DB Subnet Group do RDS MLflow (se vazia, consulta subnets da VPC default)"
  type        = list(string)
  default     = []
}

variable "mlflow_rds_allowed_cidr_blocks" {
  description = "Blocos CIDR autorizados na porta TCP/5432 do RDS MLflow"
  type        = list(string)
  default     = []
}

variable "mlflow_rds_allowed_security_group_ids" {
  description = "Security Groups autorizados na porta TCP/5432 do RDS MLflow"
  type        = list(string)
  default     = []
}

variable "mlflow_rds_engine_version" {
  description = "Versão do PostgreSQL gerenciado no RDS para o MLflow (alinhada ao postgres:16-alpine local)"
  type        = string
  default     = "16"
}

variable "mlflow_rds_instance_class" {
  description = "Classe da instância RDS PostgreSQL do MLflow (db.t4g.micro para custo mínimo FinOps)"
  type        = string
  default     = "db.t4g.micro"
}

variable "mlflow_rds_allocated_storage" {
  description = "Armazenamento inicial em GiB (gp3) do RDS PostgreSQL do MLflow"
  type        = number
  default     = 20
}

variable "mlflow_rds_max_allocated_storage" {
  description = "Teto de storage autoscaling em GiB do RDS PostgreSQL do MLflow"
  type        = number
  default     = 50
}

variable "mlflow_rds_db_name" {
  description = "Nome inicial do banco PostgreSQL no RDS para o MLflow"
  type        = string
  default     = "mlflow_equidade"
}

variable "mlflow_rds_username" {
  description = "Usuário master do RDS PostgreSQL do MLflow (senha gerenciada automaticamente via Secrets Manager)"
  type        = string
  default     = "mlflow"
}

variable "mlflow_rds_multi_az" {
  description = "Habilita replicação síncrona Multi-AZ no RDS do MLflow"
  type        = bool
  default     = false
}

variable "mlflow_rds_backup_retention_days" {
  description = "Retenção em dias dos backups automatizados e PITR nativos do Amazon RDS (1 a 35)"
  type        = number
  default     = 7

  validation {
    condition     = var.mlflow_rds_backup_retention_days >= 1 && var.mlflow_rds_backup_retention_days <= 35
    error_message = "mlflow_rds_backup_retention_days deve estar entre 1 e 35."
  }
}

variable "mlflow_rds_deletion_protection" {
  description = "Ativa proteção contra exclusão acidental (deletion_protection) no RDS (habilitar em produção contínua)"
  type        = bool
  default     = false
}

variable "mlflow_rds_skip_final_snapshot" {
  description = "Define se o snapshot final é pulado ao desligar o RDS (false recomendado para preservar metadados)"
  type        = bool
  default     = false
}

variable "enable_cloud_prometheus_grafana" {
  description = "Quando true (junto com create_ecs = true), provisiona Prometheus privado em VPC (ecs_file_sd) + Grafana HTTPS no ECS"
  type        = bool
  default     = true
}

variable "ecs_vpc_id" {
  description = "VPC ID opcional para os serviços ECS e Cloud Map (se vazio, deduz de ecs_subnet_ids ou usa VPC default)"
  type        = string
  default     = ""
}

variable "prometheus_ecr_repository_name" {
  description = "Nome do repositório ECR para a imagem Prometheus do ECS"
  type        = string
  default     = "predicao-enem-regressao-prometheus"
}

variable "prometheus_sd_ecr_repository_name" {
  description = "Nome do repositório ECR para o sidecar ECS Service Discovery (ecs_file_sd.py)"
  type        = string
  default     = "predicao-enem-regressao-prometheus-sd"
}

variable "grafana_ecr_repository_name" {
  description = "Nome do repositório ECR para a imagem Grafana OSS provisionada (13 painéis)"
  type        = string
  default     = "predicao-enem-regressao-grafana"
}

variable "prometheus_image_tag" {
  description = "Tag imutável (SHA de commit) da imagem Prometheus no ECR"
  type        = string
  default     = "latest"
}

variable "prometheus_sd_image_tag" {
  description = "Tag imutável (SHA de commit) da imagem do sidecar ECS SD no ECR"
  type        = string
  default     = "latest"
}

variable "grafana_image_tag" {
  description = "Tag imutável (SHA de commit) da imagem Grafana no ECR"
  type        = string
  default     = "latest"
}

variable "prometheus_ecs_cpu" {
  description = "vCPU da task Fargate Prometheus + sidecar ECS SD (512 = 0,5 vCPU)"
  type        = string
  default     = "512"
}

variable "prometheus_ecs_memory" {
  description = "Memória RAM em MiB da task Fargate Prometheus + sidecar ECS SD (1024 = 1 GB)"
  type        = string
  default     = "1024"
}

variable "grafana_ecs_cpu" {
  description = "vCPU da task Fargate Grafana no ECS Express Mode (256 = 0,25 vCPU)"
  type        = string
  default     = "256"
}

variable "grafana_ecs_memory" {
  description = "Memória RAM em MiB da task Fargate Grafana no ECS Express Mode (512 = 0,5 GB)"
  type        = string
  default     = "512"
}

variable "grafana_admin_user" {
  description = "Usuário administrador configurado no Grafana em nuvem"
  type        = string
  default     = "admin"
}

variable "grafana_admin_password" {
  description = "Senha forte obrigatória (>= 10 caracteres, != 'admin') para o Grafana no ECS"
  type        = string
  default     = ""
  sensitive   = true
}

variable "metrics_scrape_token" {
  description = "Token Bearer interno para o Prometheus raspar /metrics na VPC mesmo quando disable_public_metrics = true"
  type        = string
  default     = ""
  sensitive   = true
}

variable "observability_log_retention_days" {
  description = "Dias de retenção dos logs CloudWatch do Prometheus/SD no ECS"
  type        = number
  default     = 14

  validation {
    condition     = var.observability_log_retention_days >= 1
    error_message = "observability_log_retention_days deve ser >= 1."
  }
}
