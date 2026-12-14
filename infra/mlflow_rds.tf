# ==============================================================================
# 7. GOVERNANÇA E BACKUP DO MLFLOW — Retenção S3 para pg_dump e RDS opt-in FinOps
# ==============================================================================
resource "aws_s3_bucket_lifecycle_configuration" "mlflow_backups_retention" {
  bucket     = aws_s3_bucket.mlops_storage.id
  depends_on = [aws_s3_bucket_versioning.mlops_storage]

  rule {
    id     = "mlflow-pg-backups-retention"
    status = "Enabled"

    filter {
      prefix = "mlflow-backups/"
    }

    expiration {
      days = var.mlflow_backup_retention_days
    }

    noncurrent_version_expiration {
      noncurrent_days = var.mlflow_backup_noncurrent_retention_days
    }
  }
}

data "aws_vpc" "mlflow_default" {
  count   = (var.enable_mlflow_cloud_rds && var.mlflow_rds_vpc_id == "") ? 1 : 0
  default = true
}

data "aws_subnets" "mlflow_default" {
  count = (var.enable_mlflow_cloud_rds && length(var.mlflow_rds_subnet_ids) == 0) ? 1 : 0

  filter {
    name   = "vpc-id"
    values = [local.mlflow_rds_vpc_id]
  }
}

locals {
  mlflow_rds_vpc_id = (
    var.mlflow_rds_vpc_id != ""
    ? var.mlflow_rds_vpc_id
    : try(data.aws_vpc.mlflow_default[0].id, "")
  )
  mlflow_rds_subnets = (
    length(var.mlflow_rds_subnet_ids) > 0
    ? var.mlflow_rds_subnet_ids
    : try(data.aws_subnets.mlflow_default[0].ids, [])
  )
}

resource "aws_db_subnet_group" "mlflow" {
  count = var.enable_mlflow_cloud_rds ? 1 : 0

  name       = "${var.project_name}-mlflow-subnet-group"
  subnet_ids = local.mlflow_rds_subnets
}

resource "aws_security_group" "mlflow_rds" {
  count = var.enable_mlflow_cloud_rds ? 1 : 0

  name        = "${var.project_name}-mlflow-rds-sg"
  description = "Acesso restrito TCP/5432 ao PostgreSQL gerenciado do MLflow"
  vpc_id      = local.mlflow_rds_vpc_id

  dynamic "ingress" {
    for_each = length(var.mlflow_rds_allowed_cidr_blocks) > 0 ? [1] : []
    content {
      description = "CIDRs autorizados para acesso administrativo ou bastion"
      from_port   = 5432
      to_port     = 5432
      protocol    = "tcp"
      cidr_blocks = var.mlflow_rds_allowed_cidr_blocks
    }
  }

  dynamic "ingress" {
    for_each = length(var.mlflow_rds_allowed_security_group_ids) > 0 ? [1] : []
    content {
      description     = "Security Groups autorizados (ex.: servidor MLflow em VPC)"
      from_port       = 5432
      to_port         = 5432
      protocol        = "tcp"
      security_groups = var.mlflow_rds_allowed_security_group_ids
    }
  }
}

resource "aws_db_instance" "mlflow" {
  count = var.enable_mlflow_cloud_rds ? 1 : 0

  identifier                      = "${var.project_name}-mlflow-pg"
  engine                          = "postgres"
  engine_version                  = var.mlflow_rds_engine_version
  instance_class                  = var.mlflow_rds_instance_class
  allocated_storage               = var.mlflow_rds_allocated_storage
  max_allocated_storage           = var.mlflow_rds_max_allocated_storage
  storage_type                    = "gp3"
  storage_encrypted               = true
  db_name                         = var.mlflow_rds_db_name
  username                        = var.mlflow_rds_username
  manage_master_user_password     = true
  db_subnet_group_name            = aws_db_subnet_group.mlflow[0].name
  vpc_security_group_ids          = [aws_security_group.mlflow_rds[0].id]
  publicly_accessible             = false
  multi_az                        = var.mlflow_rds_multi_az
  backup_retention_period         = var.mlflow_rds_backup_retention_days
  backup_window                   = "03:00-04:00"
  maintenance_window              = "sun:04:30-sun:05:30"
  copy_tags_to_snapshot           = true
  deletion_protection             = var.mlflow_rds_deletion_protection
  skip_final_snapshot             = var.mlflow_rds_skip_final_snapshot
  final_snapshot_identifier       = var.mlflow_rds_skip_final_snapshot ? null : "${var.project_name}-mlflow-final"
  enabled_cloudwatch_logs_exports = ["postgresql", "upgrade"]
}
