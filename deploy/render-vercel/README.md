# ProofFolio — Zero-Credit-Card Free Tier Deployment Guide

This setup keeps ProofFolio live for **1+ year at $0/month with zero credit cards**, preserving your existing URL **`https://proofolio.duckdns.org`** and GitHub OAuth callback **`https://proofolio.duckdns.org/api/auth/callback/github`**.

## Architecture

| Layer | Provider (Free Tier) | Card Required? | Role |
| :--- | :--- | :--- | :--- |
| **Frontend & Auth** | **Vercel Hobby** (`frontend/`) | No | Next.js 16 SSR, Auth.js v5, `/api/backend/*` proxy, custom domain `proofolio.duckdns.org` |
| **Backend API** | **Render Free** (`backend/`, [render.yaml](../../render.yaml)) | No | FastAPI + Uvicorn, auto-runs `alembic upgrade head` on boot, SSE chat & JD Fit |
| **PostgreSQL + pgvector** | **Neon Free** | No | 1 GB storage, `pgvector` + `pgcrypto` + GIN FTS (scales to zero after 5 min idle) |
| **Redis Cache / Rate Limit** | **Upstash Free** | No | 250 MB, 500k commands/month (`rediss://` TLS) |
| **PDF Object Storage** | **Backblaze B2 Free** | No | 10 GB private S3-compatible bucket |
| **Keep-Alive Pinger** | **UptimeRobot** or **cron-job.org** | No | Pings `GET /ping` every 5–10 min so Render stays awake without waking Neon |

---

## Step 1: Create the Card-Free Data Services

### 1A. Neon PostgreSQL (`pgvector`)
1. Sign up at [neon.tech](https://neon.tech) (GitHub login, no credit card) and create a project (e.g. `prooffolio`, PostgreSQL 16).
2. Copy the **Connection String** (either pooled or direct). ProofFolio automatically normalizes Neon's `postgresql://...?sslmode=require&channel_binding=require` URL for `asyncpg`.
3. Note: Do **not** run manual SQL—`alembic upgrade head` automatically enables `vector` and `pgcrypto` on first boot.

### 1B. Upstash Redis
1. Sign up at [upstash.com](https://upstash.com) (no credit card) → **Create Database** (choose a region close to Render, e.g. Singapore or US-East).
2. Copy the `REDIS_URL` (`rediss://default:<password>@<host>:6379`).

### 1C. Backblaze B2 (10 GB Free S3-Compatible Storage)
1. Sign up at [backblaze.com](https://www.backblaze.com/cloud-storage) (no credit card required for the 10 GB free tier).
2. Create a **Private** bucket named `prooffolio-docs` (or unique name like `prooffolio-docs-<suffix>`).
3. Copy the bucket's **S3 Endpoint** (e.g. `https://s3.us-west-004.backblazeb2.com`)—the region is the middle segment (`us-west-004`).
4. Go to **Application Keys → Add a New Application Key** scoped to that bucket with Read/Write permissions, and save `keyID` (`AWS_ACCESS_KEY_ID`) and `applicationKey` (`AWS_SECRET_ACCESS_KEY`).

---

## Step 2: Generate Shared Secrets

Run locally to generate fresh production secrets:

```bash
# Generate 3 separate 64-char hex secrets (INTERNAL_API_SECRET, BACKEND_JWT_SECRET, AUTH_SECRET):
openssl rand -hex 32
openssl rand -hex 32
openssl rand -hex 32

# Generate Fernet key for GITHUB_TOKEN_ENCRYPTION_KEY:
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

---

## Step 3: Deploy Backend on Render Free

1. Push this repository (including [render.yaml](../../render.yaml)) to GitHub.
2. In [Render Dashboard](https://dashboard.render.com) (no credit card) → **New → Blueprint** → connect your GitHub repo.
   - Render reads `render.yaml`, builds `./backend/Dockerfile` (`plan: free`), runs `alembic upgrade head && uvicorn ...`, and uses `healthCheckPath: /ping`.
   - **Important:** Keep **only 1 free web service** in this Render workspace so 24/7 uptime (~744 hrs/mo) stays within Render's **750 free hours/month**.
3. Fill in the prompted `sync: false` environment variables from [`.env.render.example`](./.env.render.example).
4. Once live, copy your backend URL (e.g., `https://prooffolio-api.onrender.com`) and verify:
   ```bash
   curl -fsS https://prooffolio-api.onrender.com/ping
   curl -fsS https://prooffolio-api.onrender.com/health
   ```
   `/health` should return `{"status":"ok","postgres_pgvector":true,"redis":true,"s3_bucket":true}`.

---

## Step 4: Deploy Frontend on Vercel Hobby & Point DuckDNS

1. In [Vercel Dashboard](https://vercel.com) (no credit card) → **Add New → Project** → import your GitHub repo.
2. Set **Root Directory** to `frontend`.
3. Add all environment variables from [`.env.vercel.example`](./.env.vercel.example) (make sure `INTERNAL_API_SECRET` matches Render, and set `NEXT_PUBLIC_API_URL` + `BACKEND_INTERNAL_URL` to your `https://<render-app>.onrender.com` URL).
4. Deploy the project.
5. In Vercel → **Project → Settings → Domains**, add **`proofolio.duckdns.org`** and note the **A record IPv4** shown by Vercel (typically `76.76.21.21` or the IP displayed in your project's Domains tab).
6. Update DuckDNS to point `proofolio.duckdns.org` to Vercel's IP:
   ```bash
   curl -fsS "https://www.duckdns.org/update?domains=proofolio&token=<YOUR_DUCKDNS_TOKEN>&ip=<VERCEL_A_RECORD_IP>"
   dig +short proofolio.duckdns.org
   ```
7. Wait for Vercel to issue the SSL certificate for `https://proofolio.duckdns.org`.
8. Confirm your GitHub OAuth App **Authorization callback URL** is still `https://proofolio.duckdns.org/api/auth/callback/github`.

---

## Step 5: Set Up the `/ping` Keep-Alive Job

Create a free monitor on **either** service (no credit card):
- **UptimeRobot** ([uptimerobot.com](https://uptimerobot.com)): Add an **HTTP(s)** monitor pointing to `https://prooffolio-api.onrender.com/ping` every **5 minutes**.
- **cron-job.org** ([cron-job.org](https://cron-job.org)): Create a cron job requesting `GET https://prooffolio-api.onrender.com/ping` every **10 minutes**.

> Why `/ping` instead of `/health`? `/ping` returns `{"status":"ok"}` without querying PostgreSQL, Redis, or Backblaze B2—so Render stays awake 24/7 while Neon scales to zero between real visitors to stay within its 100 CU-hours/month limit.

---

## Step 6: Clean Up Old AWS Resources

Once `https://proofolio.duckdns.org` works end-to-end (sign in with GitHub, upload a resume PDF, test public portfolio chat), run `terraform destroy` inside `deploy/aws/terraform/` or delete the EC2, RDS, S3, and ECR resources in the AWS Console.
