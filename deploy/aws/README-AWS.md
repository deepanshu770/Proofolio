# ProofFolio — AWS Production Deployment Guide

This guide describes migrating ProofFolio from local Docker Compose (`postgres`, `redis`, `minio`) to AWS managed services (`RDS PostgreSQL + pgvector`, `ElastiCache Redis`, `Amazon S3`, and `ECS Fargate` / `EC2 + ALB`).

## 1. AWS Managed Infrastructure

1. **Amazon RDS for PostgreSQL 16 (`pgvector`)**
   - Provision PostgreSQL 16+ in private subnets.
   - Run initial migrations from a bastion or one-off ECS task:
     ```bash
     alembic upgrade head
     ```
   - `0001_initial_schema` automatically enables `vector` and `pgcrypto` extensions and builds HNSW (`vector_cosine_ops`) + GIN (`search_tsv`) indexes.

2. **Amazon ElastiCache for Redis 7**
   - Provision a Redis 7 cluster in the same VPC.
   - Set `REDIS_URL=rediss://<endpoint>:6379/0` (or `redis://` inside private VPC).

3. **Amazon S3 + IAM Role (Zero Static Keys)**
   - Create a private S3 bucket (e.g., `prooffolio-docs-prod`) with Block Public Access enabled and CORS configured if needed.
   - Attach an IAM Task Role / EC2 Instance Profile granting:
     - `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, `s3:ListBucket` on `arn:aws:s3:::prooffolio-docs-prod/*`.
   - Set:
     ```env
     S3_ENDPOINT_URL=
     S3_PUBLIC_ENDPOINT_URL=
     S3_BUCKET_NAME=prooffolio-docs-prod
     AWS_REGION=ap-south-1
     ```
   - Leave `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` unset so `boto3` resolves credentials automatically from the IAM role.

## 2. Compute & ALB Streaming Configuration

- **Images:** Build multi-stage production images from `backend/Dockerfile` and `frontend/Dockerfile` (`output: "standalone"`), or run `docker compose -f deploy/aws/docker-compose.prod.yml up -d --build` on EC2.
- **ALB Routing:**
  - `/api/auth/*`, `/api/backend/*`, `/dashboard`, `/u/*`, `/` → `frontend:3000`
  - `/api/public/*`, `/api/internal/*`, `/health` → `backend:8000`
- **SSE Streaming & Timeouts:**
  - ProofFolio's backend emits `X-Accel-Buffering: no` and `Cache-Control: no-cache` on `/api/public/u/{slug}/chat` and `/api/candidate/sandbox/chat`.
  - If placing Nginx/CloudFront in front of ALB, set `proxy_buffering off;` and `proxy_read_timeout 120s;`.
  - Set ALB Target Group health check path to `/health` (returns HTTP `200` when RDS `pgvector`, ElastiCache Redis, and S3 bucket access all succeed).

## 3. Production Secrets Checklist

Store the following in AWS Secrets Manager / SSM Parameter Store:
- `DATABASE_URL`
- `REDIS_URL`
- `GEMINI_API_KEY`
- `INTERNAL_API_SECRET`
- `BACKEND_JWT_SECRET`
- `GITHUB_TOKEN_ENCRYPTION_KEY` (Fernet key)
- `AUTH_SECRET`, `AUTH_GITHUB_ID`, `AUTH_GITHUB_SECRET`, `AUTH_TRUST_HOST=true`
- Update the GitHub OAuth App **Authorization callback URL** to `https://your-domain.com/api/auth/callback/github`.
