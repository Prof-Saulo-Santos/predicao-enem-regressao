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
