# ProofFolio — AWS Free Tier Deployment Runbook (Free CloudFront HTTPS Domain)

This setup runs ProofFolio 100% inside AWS using [docker-compose.free-tier.yml](./docker-compose.free-tier.yml), [Caddyfile](./Caddyfile), **Amazon CloudFront** (`*.cloudfront.net` free HTTPS domain, Always Free up to 1 TB/month), **Amazon S3** (IAM Role), and **AWS SSM Parameter Store** (`Standard` tier = `$0`).

It avoids the expensive idle resources from enterprise setups:
- **No custom domain / Route 53 fee ($0)** → **Amazon CloudFront** provides `https://<id>.cloudfront.net` with free TLS
- **No ALB (~$18/mo)** → **CloudFront → Caddy** (`:80`, unbuffered SSE streaming + clean path routing)
- **No NAT Gateway (~$32/mo)** → EC2 lives in a default public subnet with Security Group restricted to CloudFront
- **No ElastiCache (~$13/mo)** → `redis:7-alpine` runs in Docker (`--maxmemory 64mb`)
- **No Secrets Manager ($0.40/secret/mo)** → **SSM Parameter Store (`Standard`)** is `$0`

---

## 1. Choose Your AWS Free Tier Mode

| Account Type | EC2 Instance | PostgreSQL (`pgvector`) | Compose Command |
|---|---|---|---|
| **12-Month Free Tier** *(pre-July 2025 accounts)* | `t2.micro` or `t3.micro` (`1 GB` RAM + `2 GB` swap, `linux/amd64`) | **Amazon RDS PostgreSQL 16** (`db.t3.micro` / `db.t4g.micro`, Single-AZ, `20 GB`, **Public Access = No**) | Default (no `--profile local-db`) |
| **Credit-Based Free Plan** *($100–$200 credits, post-July 2025 accounts)* | `t4g.small` (`2 GB` RAM, `linux/arm64`) | In-EC2 `pgvector/pgvector:pg16` Docker container | `--profile local-db` |

---

## 2. AWS Prerequisites

### A. S3 Bucket + ECR Repositories
1. Create a private S3 bucket (e.g., `prooffolio-docs-prod`) with **Block all public access** enabled.
2. Create two private Amazon ECR repositories:
   - `prooffolio-backend`
   - `prooffolio-frontend`

### B. EC2 IAM Instance Profile
Create an IAM Role (`prooffolio-ec2-role`) for EC2 with:
- AWS managed policy: **`AmazonSSMManagedInstanceCore`** (SSM Session Manager + CI deploys without SSH port 22)
- AWS managed policy: **`AmazonEC2ContainerRegistryReadOnly`** (pull images from ECR)
- Inline policy for S3 + SSM Parameter Store:
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject", "s3:ListBucket"],
      "Resource": [
        "arn:aws:s3:::prooffolio-docs-prod",
        "arn:aws:s3:::prooffolio-docs-prod/*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": ["ssm:GetParametersByPath", "ssm:GetParameter"],
      "Resource": [
        "arn:aws:ssm:ap-south-1:*:parameter/prooffolio/prod",
        "arn:aws:ssm:ap-south-1:*:parameter/prooffolio/prod/*"
      ]
    }
  ]
}
```

### C. Launch EC2 & Configure Security Groups
1. Launch Ubuntu 24.04 LTS (`t2.micro`/`t3.micro` with `30 GB gp3`, or `t4g.small` with `20 GB gp3`) in a public subnet with **Auto-assign public IP = Enable** and IAM Profile **`prooffolio-ec2-role`**.
2. Note the EC2 **Public IPv4 DNS** (`ec2-xx-xx-xx-xx.<region>.compute.amazonaws.com`).
3. **EC2 Security Group (`prooffolio-ec2-sg`):**
   - Inbound TCP `80`: restrict source to the AWS managed prefix list **`com.amazonaws.global.cloudfront.origin-facing`** (prevents direct internet traffic bypassing CloudFront).
   - Keep `22` closed (use AWS SSM Session Manager instead) and never expose `5432`, `6379`, `8000`, or `3000`.
4. **RDS Security Group (12-Month Free Tier only):**
   - Inbound TCP `5432` from source **`prooffolio-ec2-sg` ONLY**.
   - Set **Publicly accessible = No** (avoids a second Public IPv4 charge).

---

## 3. Create the Free CloudFront Distribution (`*.cloudfront.net`)

In the AWS Console → **CloudFront → Create distribution**:
1. **Origin domain:** paste your EC2 Public IPv4 DNS (`ec2-xx-xx-xx-xx.<region>.compute.amazonaws.com`).
2. **Protocol:** `HTTP only` (port `80`).
3. **Additional settings → Response timeout:** `60` seconds (allows SSE chat & LLM calls to stream cleanly).
4. **Default cache behavior:**
   - **Viewer protocol policy:** `Redirect HTTP to HTTPS`
   - **Allowed HTTP methods:** `GET, HEAD, OPTIONS, PUT, POST, PATCH, DELETE`
   - **Cache policy:** `CachingDisabled`
   - **Origin request policy:** `AllViewerExceptHostHeader`
5. Create the distribution and copy its **Distribution domain name** (e.g., `d1234abcdef.cloudfront.net`).
6. Wait until status is **Enabled** (~3–5 minutes).

---

## 4. Store Config & Secrets in SSM Parameter Store (`$0`)

Run locally with AWS CLI (replace `<CF_DOMAIN>` with your `d1234abcdef.cloudfront.net` domain):

```bash
REGION="ap-south-1"
CF_DOMAIN="<CF_DOMAIN>"

put_param() {
  aws ssm put-parameter --region "$REGION" --name "/prooffolio/prod/$1" --value "$2" --type "$3" --overwrite
}

# CloudFront HTTPS URLs (leave APP_DOMAIN unset so Caddy listens on :80 for CloudFront)
put_param "CLOUDFRONT_DOMAIN"           "$CF_DOMAIN" "String"
put_param "PUBLIC_PROTO"                "https" "String"
put_param "FRONTEND_URL"                "https://$CF_DOMAIN" "String"
put_param "AUTH_URL"                    "https://$CF_DOMAIN" "String"
put_param "NEXT_PUBLIC_API_URL"         "https://$CF_DOMAIN" "String"
put_param "S3_BUCKET_NAME"              "prooffolio-docs-prod" "String"
put_param "AWS_REGION"                  "$REGION" "String"
put_param "GEMINI_MAIN_MODEL"           "gemini-3.8-flash" "String"
put_param "GEMINI_FAST_MODEL"           "gemini-3.5-flash-lite" "String"
put_param "GEMINI_EMBEDDING_MODEL"      "gemini-embedding-2" "String"
put_param "LANGFUSE_ENABLED"            "false" "String"

# Secrets (SecureString)
# Generate keys with:
#   openssl rand -hex 32
#   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
put_param "DATABASE_URL"                "postgresql+asyncpg://prooffolio:<PASS>@<RDS_ENDPOINT_OR_postgres>:5432/prooffolio" "SecureString"
put_param "GEMINI_API_KEY"              "<YOUR_GEMINI_KEY>" "SecureString"
put_param "INTERNAL_API_SECRET"         "<32+_CHAR_SECRET>" "SecureString"
put_param "BACKEND_JWT_SECRET"          "<32+_CHAR_SECRET>" "SecureString"
put_param "GITHUB_TOKEN_ENCRYPTION_KEY" "<FERNET_KEY>" "SecureString"
put_param "AUTH_SECRET"                 "<AUTH_SECRET>" "SecureString"
put_param "AUTH_GITHUB_ID"              "<GITHUB_OAUTH_CLIENT_ID>" "SecureString"
put_param "AUTH_GITHUB_SECRET"          "<GITHUB_OAUTH_CLIENT_SECRET>" "SecureString"
```

> **Local-DB mode (`t4g.small` Credit Plan):** Also set `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` in SSM, and use host `postgres` in `DATABASE_URL` (`postgresql+asyncpg://prooffolio:<PASS>@postgres:5432/prooffolio`).

Update your GitHub OAuth App **Authorization callback URL** to:
`https://<CF_DOMAIN>/api/auth/callback/github`

---

## 5. Bootstrap EC2 & Deploy

Connect to EC2 via **AWS SSM Session Manager**:

```bash
git clone <YOUR_REPO_URL> /tmp/prooffolio-src
sudo bash /tmp/prooffolio-src/deploy/aws/scripts/bootstrap-ec2.sh
sudo mv /tmp/prooffolio-src /opt/prooffolio
sudo chown -R "$USER:$USER" /opt/prooffolio
cd /opt/prooffolio

# Pull env from SSM into /opt/prooffolio/.env.prod (chmod 600)
AWS_REGION=ap-south-1 bash deploy/aws/scripts/fetch-ssm-env.sh
```

> Do **not** build the Next.js image on a 1 GB Free Tier EC2 box. Use [deploy-aws-free-tier.yml](../../.github/workflows/deploy-aws-free-tier.yml) to build in GitHub Actions and push to ECR.

Set these **GitHub Repository Variables & Secrets**:
- **Secrets:** `AWS_DEPLOY_ROLE_ARN` (IAM OIDC role with ECR push + `ssm:SendCommand` permission)
- **Variables:** `AWS_REGION`, `ECR_BACKEND_REPO`, `ECR_FRONTEND_REPO`, `EC2_INSTANCE_ID`, `NEXT_PUBLIC_API_URL` (`https://<CF_DOMAIN>`)

Trigger **Actions → Deploy ProofFolio (AWS Free Tier) → Run workflow** (`use_local_db: false` for RDS, `true` for Credit Plan local Postgres).

For manual ECR pulls on EC2:
```bash
aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com
export BACKEND_IMAGE=<ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/prooffolio-backend:latest
export FRONTEND_IMAGE=<ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/prooffolio-frontend:latest
export ENV_FILE=/opt/prooffolio/.env.prod

# 12-Month Free Tier (RDS):
docker compose -f deploy/aws/docker-compose.free-tier.yml --env-file /opt/prooffolio/.env.prod up -d
docker compose -f deploy/aws/docker-compose.free-tier.yml --env-file /opt/prooffolio/.env.prod exec -T backend alembic upgrade head

# Credit Plan (local-db container):
# docker compose -f deploy/aws/docker-compose.free-tier.yml --env-file /opt/prooffolio/.env.prod --profile local-db up -d
# docker compose -f deploy/aws/docker-compose.free-tier.yml --env-file /opt/prooffolio/.env.prod --profile local-db exec -T backend alembic upgrade head
```

---

## 6. Backups & Billing Guardrails
- **Nightly S3 DB Backups (Cron):**
  ```bash
  sudo crontab -e
  # Add:
  30 2 * * * /opt/prooffolio/deploy/aws/scripts/backup-db-to-s3.sh >> /var/log/prooffolio-backup.log 2>&1
  ```
- **AWS Budgets:** Create a **$1.00 Monthly Cost Budget** alert in AWS Billing & Cost Management before going live.
