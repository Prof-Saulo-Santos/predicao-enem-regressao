output "tfstate_bucket_name" {
  description = "Bucket S3 provisionado para armazenar o Terraform State remoto"
  value       = aws_s3_bucket.tfstate.bucket
}

output "backend_hcl_example" {
  description = "Configuração sugerida para infra/backend.hcl (com lock nativo via S3)"
  value       = <<-EOT
    bucket       = "${aws_s3_bucket.tfstate.bucket}"
    key          = "predicao-enem-regressao/infra/terraform.tfstate"
    region       = "${var.aws_region}"
    encrypt      = true
    use_lockfile = true
  EOT
}
