# PayLink Deployment Options Comparison (One-Page Analysis)

**Evaluated Options:** (1) Local Docker Compose + GitHub Self-Hosted Runner *(implemented in Phase 2)* vs. (2) Cloud Virtual Machine (AWS EC2 / DigitalOcean Droplet) vs. (3) Managed Container Service (Google Cloud Run + Cloud SQL / AWS ECS Fargate + RDS).

---

## 1. Side-by-Side Comparison Matrix

| Dimension | Option 1: Local Docker Compose + Self-Hosted Runner *(Current)* | Option 2: Cloud VM (e.g., AWS EC2 `t3.medium` / DigitalOcean 4 GB) | Option 3: Managed Containers (Cloud Run / ECS Fargate + Managed Postgres & Redis) |
| :--- | :--- | :--- | :--- |
| **Monthly Cost (Est.)** | **$0 / month** (runs on team laptop / university lab machine; zero cloud billing). | **$35–$65 / month** (`$30` VM + `$5–$15` EBS backups/static IP + optional `$15` managed DB). | **$90–$220 / month** (serverless/Fargate compute `$25–$60` + Managed Postgres Multi-AZ `$50–$120` + Managed Redis `$15–$40`). |
| **Horizontal Scaling** | **Single-node only** (`docker compose up --scale worker=3` shares one laptop CPU/RAM; max ~150–300 TPS). | **Vertical scaling** (resize VM with brief downtime) or manual Nginx + multi-VM setup. | **Automatic horizontal autoscaling** (`0 -> 100+` stateless API replicas & workers in seconds; read replicas for Postgres). |
| **High Availability & SLA** | **Low (~95%)** — dependent on laptop power, Wi-Fi, and single local disk volume. | **Moderate (~99.5%)** — single availability zone; manual snapshot restore if VM fails. | **High (99.95%–99.99%)** — multi-AZ automatic failover, zero-downtime blue/green revisions, automated point-in-time DB recovery. |
| **Deployment & Rollback Speed** | **Fast (`<60s`)** via `docker tag paylink-app:prev` rollback in `.github/workflows/ci-cd.yml` Job 8. | **Fast (`<60s`)** via SSH/Docker Compose image tag rollback or Ansible. | **Instant (`<15s`)** traffic split rollback to prior immutable container revision. |
| **Security & Regulatory Risk (CBE / FRA)** | **High for real money** — laptop lacks hardware HSM/KMS, DDoS protection, physical access controls, and automated off-site encrypted backups. | **Medium** — team owns OS security patching, firewall/UFW hardening, TLS certificate renewal, and Postgres backup rotation. | **Lowest (Recommended for Production)** — managed VPC isolation, Cloud KMS/Secret Manager, WAF/DDoS protection, TLS 1.3 termination, SOC2/PCI-DSS certified infrastructure. |
| **Operational Effort** | **Minimal** (`cp .env.example .env && docker compose up --build` — 2 commands). | **Medium** (Linux sysadmin, Nginx/Caddy reverse proxy, cron backups, monitoring agent). | **Low post-setup** (IaC via Terraform/CloudFormation; zero OS or DB engine patching). |

---

## 2. Recommendation & Evolution Path

1. **Academic & Staging Phase (Now):** **Option 1 (Local Docker Compose + GitHub Actions CI/CD)** is optimal—zero cost, 100% reproducible across every teammate and TA laptop in two commands, and validates the identical multi-container topology (`app`, `worker`, `db`, `redis`, `mock-billers`) and `<60s` rollback discipline used in cloud environments.
2. **Early Pilot / Beta Launch:** **Option 2 (Cloud VM)** offers a predictable ~$45/month stepping stone reusing the exact same `docker-compose.yml` behind Caddy/Nginx TLS 1.3, provided PostgreSQL backups are pushed nightly to encrypted object storage (S3/GCS).
3. **Production Regulated FinTech Launch (Egypt CBE / FRA Compliance):** **Option 3 (Managed Containers + Managed Multi-AZ PostgreSQL + Managed Redis + Cloud Secret Manager)** is mandatory for holding real customer EGP balances—eliminating single-node risk, automating PCI/audit backups, and scaling effortlessly on Egypt's end-of-month utility bill spikes.
