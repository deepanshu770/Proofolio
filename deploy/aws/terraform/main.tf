data "aws_caller_identity" "current" {}

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

data "aws_ec2_managed_prefix_list" "cloudfront" {
  name = "com.amazonaws.global.cloudfront.origin-facing"
}

data "aws_cloudfront_cache_policy" "caching_disabled" {
  name = "Managed-CachingDisabled"
}

data "aws_cloudfront_origin_request_policy" "all_viewer_except_host" {
  name = "Managed-AllViewerExceptHostHeader"
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-${var.ec2_arch == "arm64" ? "arm64" : "amd64"}-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# --- Auto-generated cryptographic secrets & unique names ---

resource "random_id" "bucket_suffix" {
  byte_length = 4
}

resource "random_password" "db_password" {
  length  = 24
  special = false
}

resource "random_password" "internal_api_secret" {
  length  = 40
  special = false
}

resource "random_password" "backend_jwt_secret" {
  length  = 40
  special = false
}

resource "random_password" "auth_secret" {
  length  = 44
  special = false
}

resource "random_bytes" "fernet_key" {
  length = 32
}

locals {
  bucket_name       = "${var.project_name}-docs-${random_id.bucket_suffix.hex}"
  fernet_key        = replace(replace(random_bytes.fernet_key.base64, "+", "-"), "/", "_")
  db_host           = var.enable_rds ? aws_db_instance.postgres[0].address : "postgres"
  db_ssl_query      = var.enable_rds ? "?ssl=require" : ""
  database_url      = "postgresql+asyncpg://${var.db_username}:${random_password.db_password.result}@${local.db_host}:5432/${var.db_name}${local.db_ssl_query}"
  has_custom_domain = trimspace(var.custom_domain) != ""
  app_domain        = local.has_custom_domain ? trimspace(var.custom_domain) : ":80"
  cloudfront_domain = var.enable_cloudfront ? aws_cloudfront_distribution.cdn[0].domain_name : (local.has_custom_domain ? trimspace(var.custom_domain) : aws_instance.app.public_ip)
  public_proto      = (var.enable_cloudfront || local.has_custom_domain) ? "https" : "http"
  public_url        = "${local.public_proto}://${local.cloudfront_domain}"
  ssm_prefix        = "/${var.project_name}/prod"
}

# --- Private S3 Bucket for PDFs & Nightly DB Backups ---

resource "aws_s3_bucket" "docs" {
  bucket = local.bucket_name
}

resource "aws_s3_bucket_public_access_block" "docs" {
  bucket = aws_s3_bucket.docs.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "docs" {
  bucket = aws_s3_bucket.docs.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "docs" {
  bucket = aws_s3_bucket.docs.id

  rule {
    id     = "expire-old-db-backups"
    status = "Enabled"

    filter {
      prefix = "backups/db/"
    }

    expiration {
      days = 14
    }
  }
}

# --- ECR Repositories (keep last 3 images to stay within Free Tier) ---

resource "aws_ecr_repository" "backend" {
  name                 = "${var.project_name}-backend"
  image_tag_mutability = "MUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = false
  }
}

resource "aws_ecr_repository" "frontend" {
  name                 = "${var.project_name}-frontend"
  image_tag_mutability = "MUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = false
  }
}

resource "aws_ecr_lifecycle_policy" "repos" {
  for_each   = toset([aws_ecr_repository.backend.name, aws_ecr_repository.frontend.name])
  repository = each.value

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep only last 3 images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 3
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

# --- EC2 IAM Role & Instance Profile (Zero Static AWS Keys) ---

resource "aws_iam_role" "ec2" {
  name = "${var.project_name}-ec2-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "ec2.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy_attachment" "ecr_readonly" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}

resource "aws_iam_role_policy" "app_access" {
  name = "${var.project_name}-s3-ssm-access"
  role = aws_iam_role.ec2.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:GetObject",
          "s3:DeleteObject",
          "s3:ListBucket",
        ]
        Resource = [
          aws_s3_bucket.docs.arn,
          "${aws_s3_bucket.docs.arn}/*",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParametersByPath",
          "ssm:GetParameter",
        ]
        Resource = [
          "arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter${local.ssm_prefix}",
          "arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:parameter${local.ssm_prefix}/*",
        ]
      }
    ]
  })
}

resource "aws_iam_instance_profile" "ec2" {
  name = "${var.project_name}-ec2-profile"
  role = aws_iam_role.ec2.name
}

# --- Security Groups ---

resource "aws_security_group" "ec2" {
  name        = "${var.project_name}-ec2-sg"
  description = "Allow HTTP only from CloudFront origin-facing IPs"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "ec2_http_cloudfront" {
  count             = var.enable_cloudfront ? 1 : 0
  security_group_id = aws_security_group.ec2.id
  description       = "HTTP from CloudFront only"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  prefix_list_id    = data.aws_ec2_managed_prefix_list.cloudfront.id
}

resource "aws_vpc_security_group_ingress_rule" "ec2_http_public" {
  count             = var.enable_cloudfront ? 0 : 1
  security_group_id = aws_security_group.ec2.id
  description       = "HTTP directly to Caddy when CloudFront is disabled"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_ingress_rule" "ec2_https_public" {
  count             = var.enable_cloudfront ? 0 : 1
  security_group_id = aws_security_group.ec2.id
  description       = "HTTPS directly to Caddy when CloudFront is disabled"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_ingress_rule" "ec2_ssh_optional" {
  count             = var.ssh_cidr_block != null ? 1 : 0
  security_group_id = aws_security_group.ec2.id
  description       = "Optional restricted SSH"
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
  cidr_ipv4         = var.ssh_cidr_block
}

resource "aws_vpc_security_group_egress_rule" "ec2_all_out" {
  security_group_id = aws_security_group.ec2.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# --- Optional Private RDS PostgreSQL 16 (12-Month Free Tier) ---

resource "aws_security_group" "rds" {
  count       = var.enable_rds ? 1 : 0
  name        = "${var.project_name}-rds-sg"
  description = "Allow PostgreSQL 5432 from EC2 only"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "rds_from_ec2" {
  count                        = var.enable_rds ? 1 : 0
  security_group_id            = aws_security_group.rds[0].id
  description                  = "PostgreSQL from EC2 SG"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = aws_security_group.ec2.id
}

resource "aws_db_subnet_group" "rds" {
  count      = var.enable_rds ? 1 : 0
  name       = "${var.project_name}-rds-subnets"
  subnet_ids = data.aws_subnets.default.ids
}

resource "aws_db_instance" "postgres" {
  count                   = var.enable_rds ? 1 : 0
  identifier              = "${var.project_name}-pg16"
  engine                  = "postgres"
  engine_version          = "16"
  instance_class          = var.rds_instance_class
  allocated_storage       = 20
  storage_type            = "gp3"
  db_name                 = var.db_name
  username                = var.db_username
  password                = random_password.db_password.result
  db_subnet_group_name    = aws_db_subnet_group.rds[0].name
  vpc_security_group_ids  = [aws_security_group.rds[0].id]
  publicly_accessible     = false
  skip_final_snapshot     = true
  backup_retention_period = 1
}

# --- EC2 Free Tier Host ---

resource "aws_instance" "app" {
  ami                         = data.aws_ami.ubuntu.id
  instance_type               = var.instance_type
  subnet_id                   = data.aws_subnets.default.ids[0]
  vpc_security_group_ids      = [aws_security_group.ec2.id]
  iam_instance_profile        = aws_iam_instance_profile.ec2.name
  associate_public_ip_address = true

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.ebs_volume_size_gb
    delete_on_termination = true
  }

  user_data = <<-EOF
    #!/usr/bin/env bash
    set -euo pipefail
    if ! swapon --show | grep -q "/swapfile"; then
      fallocate -l 2G /swapfile
      chmod 600 /swapfile
      mkswap /swapfile
      swapon /swapfile
      echo '/swapfile none swap sw 0 0' >> /etc/fstab
      echo 'vm.swappiness=20' > /etc/sysctl.d/99-prooffolio-swap.conf
      sysctl -p /etc/sysctl.d/99-prooffolio-swap.conf || true
    fi

    apt-get update -y
    apt-get install -y ca-certificates curl gnupg git python3 unzip
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
      $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
    apt-get update -y
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
    systemctl enable --now docker
    usermod -aG docker ubuntu || true

    ARCH="$(uname -m)"
    curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-$${ARCH}.zip" -o /tmp/awscliv2.zip
    unzip -q /tmp/awscliv2.zip -d /tmp
    /tmp/aws/install --update
    rm -rf /tmp/aws /tmp/awscliv2.zip

    mkdir -p /opt/prooffolio
    chown -R ubuntu:ubuntu /opt/prooffolio
  EOF

  tags = {
    Name = "${var.project_name}-app"
  }
}

# --- Free CloudFront HTTPS Domain (Always Free up to 1 TB/mo) ---

resource "aws_cloudfront_distribution" "cdn" {
  count           = var.enable_cloudfront ? 1 : 0
  enabled         = true
  comment         = "${var.project_name} free HTTPS entry point"
  price_class     = "PriceClass_All"
  is_ipv6_enabled = true

  origin {
    domain_name = aws_instance.app.public_dns
    origin_id   = "ec2-caddy"

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60
    }
  }

  default_cache_behavior {
    target_origin_id         = "ec2-caddy"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods           = ["GET", "HEAD"]
    compress                 = true
    cache_policy_id          = data.aws_cloudfront_cache_policy.caching_disabled.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_viewer_except_host.id
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }
}

# --- AWS SSM Parameter Store (Standard Tier = $0) ---

locals {
  ssm_string_params = {
    APP_DOMAIN             = local.app_domain
    CLOUDFRONT_DOMAIN      = local.cloudfront_domain
    PUBLIC_PROTO           = local.public_proto
    FRONTEND_URL           = local.public_url
    AUTH_URL               = local.public_url
    NEXT_PUBLIC_API_URL    = local.public_url
    S3_BUCKET_NAME         = aws_s3_bucket.docs.bucket
    AWS_REGION             = var.aws_region
    GEMINI_MAIN_MODEL      = "gemini-3.5-flash-lite"
    GEMINI_FAST_MODEL      = "gemini-3.1-flash-lite"
    GEMINI_EMBEDDING_MODEL = "gemini-embedding-2"
    LANGFUSE_ENABLED       = var.langfuse_enabled ? "true" : "false"
    LANGFUSE_BASE_URL      = var.langfuse_base_url
    LANGFUSE_HOST          = var.langfuse_base_url
    POSTGRES_USER          = var.db_username
    POSTGRES_DB            = var.db_name
  }

  ssm_secret_params = {
    POSTGRES_PASSWORD           = random_password.db_password.result
    DATABASE_URL                = local.database_url
    INTERNAL_API_SECRET         = random_password.internal_api_secret.result
    BACKEND_JWT_SECRET          = random_password.backend_jwt_secret.result
    GITHUB_TOKEN_ENCRYPTION_KEY = local.fernet_key
    AUTH_SECRET                 = random_password.auth_secret.result
    GEMINI_API_KEY              = var.gemini_api_key
    AUTH_GITHUB_ID              = var.auth_github_id
    AUTH_GITHUB_SECRET          = var.auth_github_secret
  }
}

resource "aws_ssm_parameter" "string_config" {
  for_each = local.ssm_string_params
  name     = "${local.ssm_prefix}/${each.key}"
  type     = "String"
  value    = each.value
}

resource "aws_ssm_parameter" "secret_config" {
  for_each = local.ssm_secret_params
  name     = "${local.ssm_prefix}/${each.key}"
  type     = "SecureString"
  value    = each.value
}

resource "aws_ssm_parameter" "langfuse_public_key" {
  count = var.langfuse_enabled ? 1 : 0
  name  = "${local.ssm_prefix}/LANGFUSE_PUBLIC_KEY"
  type  = "SecureString"
  value = var.langfuse_public_key
}

resource "aws_ssm_parameter" "langfuse_secret_key" {
  count = var.langfuse_enabled ? 1 : 0
  name  = "${local.ssm_prefix}/LANGFUSE_SECRET_KEY"
  type  = "SecureString"
  value = var.langfuse_secret_key
}

# --- Optional $1 AWS Monthly Budget Alert ---

resource "aws_budgets_budget" "free_tier_guardrail" {
  count        = var.budget_alert_email != "" ? 1 : 0
  name         = "${var.project_name}-free-tier-1usd-alert"
  budget_type  = "COST"
  limit_amount = "1.0"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_alert_email]
  }
}
