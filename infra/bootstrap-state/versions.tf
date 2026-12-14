terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.41.0, < 7.0.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "TCC-MBA-ENEM-Equidade-TP_ENSINO"
      ManagedBy   = "Terraform-Bootstrap"
      Owner       = "Saulo-Santos"
      Environment = "governance-state"
    }
  }
}
