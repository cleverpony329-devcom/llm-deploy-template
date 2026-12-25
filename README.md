# llm-deploy-template

A starting point for running a Python LLM service on AWS: a container, the infrastructure as Terraform code, and alarms for failures, slow responses and unusual token use.

```text
Internet ── HTTPS ──> Load balancer ──> Container on ECS Fargate ──> Claude API
                                              │
                                   logs and token metrics ──> CloudWatch ──> email alarms
```

| Folder | Contents |
|---|---|
| `app/` | Example FastAPI service with one token-protected endpoint |
| `infra/` | Terraform for the network, load balancer, service, secrets and alarms |
| `.github/workflows/` | Tests the app, builds and starts the image, and checks the Terraform |

## Run it locally

Requires Python 3.12 or later.

```bash
git clone https://github.com/cleverpony329-devcom/llm-deploy-template.git
cd llm-deploy-template
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest

ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
export APP_TOKEN=$(openssl rand -hex 32)
uvicorn app.main:create_app --factory
curl localhost:8000/v1/ask -H "Authorization: Bearer $APP_TOKEN" \
  -H 'Content-Type: application/json' -d '{"question": "Why is the sky blue?"}'
```

## Deploy to AWS

**This creates resources that cost money,** mainly the load balancer and the running container. Model calls are billed separately.

You need Terraform 1.9 or later, Docker, the AWS CLI signed in to your account, a domain, and an ACM certificate for it.

**1. Create the infrastructure.** No containers start yet, because there is no image to run.

```bash
cd infra
cat > terraform.tfvars <<EOF
certificate_arn = "arn:aws:acm:..."
alarm_email     = "you@example.com"
EOF
terraform init && terraform apply
```

**2. Fill in the two secrets** in the AWS console, under Secrets Manager. `terraform output secret_arns` lists them. Store plain text, not key/value pairs. `APP_TOKEN` needs at least 20 characters.

**3. Push the image:**

```bash
REPO=$(terraform output -raw image_repository)
aws ecr get-login-password | docker login --username AWS --password-stdin "${REPO%%/*}"
docker build --platform linux/amd64 -t "$REPO:v1" .. && docker push "$REPO:v1"
```

**4. Start it:** add `desired_count = 1` to `terraform.tfvars` and run `terraform apply` again.

**5. Finish up:** point your domain at `terraform output load_balancer_dns`, and confirm the alarm email from AWS.

To release a new version, push a new tag, set `image_tag`, and apply. If the new containers don't become healthy, ECS goes back to the previous version.

To remove everything, delete the images in the repository first, then run `terraform destroy`.

## Alarms

| Alarm | Trigger |
|---|---|
| Down | No healthy container for 3 minutes |
| Failures | More than 5 failed model requests in 5 minutes |
| Latency | Slowest 5% of requests take over 60 seconds |
| Tokens | More than 500,000 output tokens in an hour (adjustable) |

The app creates its metrics by printing one structured log line per request, so there is no metrics agent to run. Questions and answers are never logged.

## Design decisions

- **Secrets stay out of Terraform state.** Terraform creates empty secrets, and you fill them in.
- **No NAT gateway.** Containers have public addresses for outbound traffic, which avoids an hourly charge. Only the load balancer can connect to them.
- **Least access:** the container runs as a non-root user with a read-only file system and no AWS permissions.
- **The health check doesn't call the model,** so a model outage doesn't cause restarts.

## Limitations

- **Not yet deployed to a real AWS account.** CI runs the container, validates the Terraform and tests its plan against a mock provider. That doesn't prove AWS will accept every setting.
- One shared token and no rate limit. For per-client keys and budgets, see [llm-gateway](https://github.com/cleverpony329-devcom/llm-gateway).
- State is local. Set up a remote backend before working as a team.
- No automatic scaling; change `desired_count` instead.

## License

MIT
