output "app_url" {
  description = "Live URL for ProofFolio (CloudFront HTTPS when enable_cloudfront=true, or EC2 HTTP URL)"
  value       = local.public_url
}

output "cloudfront_url" {
  description = "CloudFront HTTPS URL when enable_cloudfront = true"
  value       = var.enable_cloudfront ? "https://${aws_cloudfront_distribution.cdn[0].domain_name}" : "disabled (enable_cloudfront = false)"
}

output "github_oauth_callback_url" {
  description = "Set this as Authorization callback URL in your GitHub OAuth App"
  value       = "${local.public_url}/api/auth/callback/github"
}

output "ec2_instance_id" {
  description = "EC2 instance ID (for SSM Session Manager and GitHub Actions EC2_INSTANCE_ID)"
  value       = aws_instance.app.id
}

output "ec2_public_dns" {
  value = aws_instance.app.public_dns
}

output "s3_bucket_name" {
  value = aws_s3_bucket.docs.bucket
}

output "ecr_backend_repository_url" {
  value = aws_ecr_repository.backend.repository_url
}

output "ecr_frontend_repository_url" {
  value = aws_ecr_repository.frontend.repository_url
}

output "rds_endpoint" {
  description = "RDS endpoint if enable_rds = true, otherwise local Docker Postgres"
  value       = var.enable_rds ? aws_db_instance.postgres[0].endpoint : "postgres:5432 (local-db container)"
}
