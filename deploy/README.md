# NOVENTRA HR: restricted demonstration deployment
This is a synthetic-data demo with a role switcher, not a production multi-tenant HR system. Do not enter real personal data. The public endpoint must be protected by the shared demo gate, HTTPS, and a restricted audience. Live external AI calls require your own API credentials and an explicit synthetic-data opt-in. Deployment incurs AWS and possibly AI costs.

## 1. GitHub (private repository)
Create an empty private repository in your GitHub account. In the project root, review `git status` and initialize if needed:

```bash
git init
git add .
git status --short
git commit -m "NOVENTRA HR integrated ERP and AI demo"
git branch -M main
# Replace URL with your own empty private repository; skip remote add if origin exists.
git remote add origin https://github.com/YOUR_ACCOUNT/YOUR_REPOSITORY.git
git push -u origin main
```
Do not commit .env, database files or any real personal data. CI automatically runs on push: unit tests, Django migrations on PostgreSQL/pgvector, HTTP vector retrieval smoke, Playwright browser flows. Review actual GitHub Actions results; the included configuration is not a claim that CI has run.

## 2. Local Django + PostgreSQL
Requires Docker Engine with Compose v2 (Docker Desktop on Mac if supported). No Homebrew needed. Stop the existing `serve.py` first.

```bash
docker compose up --build -d
docker compose logs --tail=100 web
curl -fsS http://127.0.0.1:8080/health
```
Local SQLite and PostgreSQL are separate datasets. Compose initializes synthetic demo data. PostgreSQL uses a persistent volume; no database port is published. Do not use `docker compose down -v` unless you intend to delete demo data. Do not import real records.

## 3. AWS EC2, with HTTPS and shared reviewer credentials
Prerequisites: AWS account, EC2 Linux VM with Docker Engine/Compose v2 installed, registered domain/subdomain pointing via DNS A record to the instance's public IP (prefer stable Elastic IP), inbound TCP 80/443 and SSH 22 only from your IP. Choose a VM size appropriate for the containers. AWS charges may apply. Do not expose 8080 or 5432. Clone your private repo on the VM using your approved GitHub credentials; do not put tokens into the URL or shell history.

On the instance, in the cloned project directory:

```bash
python3 deploy/setup_env.py demo.YOUR_DOMAIN.com
# Edit .env only if enabling OpenAI, see below.
docker compose -f compose.yaml -f compose.aws.yaml up -d --build
docker compose -f compose.yaml -f compose.aws.yaml logs --tail=100 web caddy
```
Replace domain in the command above with your actual DNS name. Caddy obtains a TLS certificate automatically if DNS and firewall allow it. Visit `https://YOUR_ACTUAL_DOMAIN` and authenticate as `reviewer` with the generated `DEMO_ACCESS_PASSWORD` in `.env`. Do not share real data or secrets. The login is an access gate only; once inside all demo roles can be switched.

Validation:
```bash
curl -fsS https://YOUR_ACTUAL_DOMAIN/health
curl -I https://YOUR_ACTUAL_DOMAIN/
```
Health should return OK; the unauthenticated home should return 401. Confirm actual browser contract/signature workflows, AI and migration on the deployed instance before sharing. Back up PostgreSQL to private storage; do not delete volumes. Actual AWS provisioning, DNS, deployment, and CI are not performed by this package.

## 4. Live AI test
In a local shell, enter your own API key without displaying it: `read -rs 'OPENAI_API_KEY?OpenAI API key: '; echo; export OPENAI_API_KEY` (zsh). Set `OPENAI_MODEL` to a Chat Completions model available to your account that supports JSON output; set `OPENAI_EMBEDDING_MODEL` to an available embedding model if desired. Run `python verify_ai.py`. Success is indicated by `Chat completion: llm`; embedding dimensions are printed when configured. Then start the server from that same shell. On Docker, set these variables in the private `.env` and recreate web. The AI center requires opting in and confirming synthetic data. External API and embedding billing apply. No key is included in this package.

## 5. RAG corpus
Built-in content is three short law summaries with links, not the entire labor law. `NOVENTRA_LAW_CORPUS` may point to a locally curated JSON list of reviewed official excerpts. Each object must have `id` (LAW- prefix), `title`, `text` (max 8000 chars), `source` (official law.go.kr URL), `version` (effective date or verified reference date), optional `keywords`. Sources must be reviewed before ingestion; the code validates shape/URL prefix, not legal correctness. For a container, mount this file read-only and set `NOVENTRA_LAW_CORPUS` to its container path. Local mode uses hashed token vectors; PostgreSQL stores/searches these using pgvector. Optional OpenAI embeddings are only used with explicit synthetic consent for a public-law-only corpus up to 32 passages. Internal docs are never sent for embedding. No legal advice or compliance guarantee.
