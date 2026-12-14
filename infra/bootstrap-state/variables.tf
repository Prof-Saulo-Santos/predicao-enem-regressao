variable "aws_region" {
  description = "Região AWS onde o bucket remoto de Terraform State será criado"
  type        = string
  default     = "us-east-1"
}

variable "state_bucket_prefix" {
  description = "Prefixo do bucket S3 dedicado exclusivamente ao armazenamento de Terraform State"
  type        = string
  default     = "tcc-enem-equidade-tfstate"
}
