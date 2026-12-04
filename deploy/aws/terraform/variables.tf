variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Resource name prefix"
  type        = string
  default     = "prooffolio"
}

variable "instance_type" {
  description = "EC2 instance type (use t2.micro or t3.micro for 12-mo Free Tier; t4g.small for Credit Plan)"
  type        = string
  default     = "t3.micro"
}

variable "ec2_arch" {
  description = "EC2 CPU architecture: x86_64 (t2/t3.micro) or arm64 (t4g.small)"
  type        = string
  default     = "x86_64"

  validation {
    condition     = contains(["x86_64", "arm64"], var.ec2_arch)
    error_message = "ec2_arch must be 'x86_64' or 'arm64'."
  }
}

variable "ebs_volume_size_gb" {
  description = "Root EBS gp3 volume size in GB (30 GB max under 12-mo Free Tier)"
  type        = number
  default     = 30
}

variable "enable_rds" {
  description = "Set true to provision Free Tier RDS PostgreSQL 16 (private); false uses local-db Docker container on EC2"
  type        = bool
  default     = false
}

variable "rds_instance_class" {
  description = "RDS instance class when enable_rds = true"
  type        = string
  default     = "db.t3.micro"
}

variable "db_name" {
  type    = string
  default = "prooffolio"
}

variable "db_username" {
  type    = string
  default = "prooffolio"
}

variable "gemini_api_key" {
  description = "Google Gemini API key"
  type        = string
  sensitive   = true
}

variable "auth_github_id" {
  description = "GitHub OAuth App Client ID"
  type        = string
  sensitive   = true
}

variable "auth_github_secret" {
  description = "GitHub OAuth App Client Secret"
  type        = string
  sensitive   = true
}

variable "enable_cloudfront" {
  description = "Set true to put Amazon CloudFront (*.cloudfront.net HTTPS) in front of EC2 (requires CloudFront-verified AWS account)"
  type        = bool
  default     = false
}

variable "custom_domain" {
  description = "Optional domain/DuckDNS hostname pointing to EC2 IP for automatic Caddy HTTPS (e.g. proofolio.duckdns.org)"
  type        = string
  default     = ""
}

variable "ssh_cidr_block" {
  description = "Optional CIDR allowed on port 22 (leave null to keep SSH closed and use AWS SSM Session Manager)"
  type        = string
  default     = null
}

variable "budget_alert_email" {
  description = "Optional email for a $1/month AWS Budget alarm (leave empty to skip budget creation)"
  type        = string
  default     = ""
}

variable "langfuse_enabled" {
  description = "Set true to enable Langfuse LLM tracing in production"
  type        = bool
  default     = false
}

variable "langfuse_base_url" {
  description = "Langfuse Cloud or self-hosted base URL"
  type        = string
  default     = "https://us.cloud.langfuse.com"
}

variable "langfuse_public_key" {
  description = "Langfuse project public key"
  type        = string
  default     = ""
  sensitive   = true
}

variable "langfuse_secret_key" {
  description = "Langfuse project secret key"
  type        = string
  default     = ""
  sensitive   = true
}
