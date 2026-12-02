terraform {
  required_version = ">= 1.6.0"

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
      ManagedBy   = "Terraform"
      Owner       = "Saulo-Santos"
      Environment = "production-finops"
    }
  }
}
