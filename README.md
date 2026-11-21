# Project TicketDesk – AWS Deployment (Python / FastAPI)

IT support ticket tracker deployed on AWS with Terraform, Docker and GitHub Actions.

## Architecture
User → EC2 (Docker, public subnet) → RDS PostgreSQL (private subnets)
                                   → S3 attachments bucket → (ObjectCreated) → Lambda file processor
Secrets Manager holds DB credentials · CloudWatch holds app + Lambda logs · ECR holds the app image.

## Repo layout
| Path | Owner | What |
|---|---|---|
| `terraform/bootstrap/` | Member 1 | Remote-state S3 bucket (one-time) |
| `terraform/modules/network/` | Member 1 | VPC, 2 public + 2 private subnets, IGW, route tables |
| `terraform/modules/security/` | Member 1 | App SG (HTTP only, no SSH), RDS SG (from app SG only) |
| `terraform/modules/rds/` | Member 1 | PostgreSQL, private, encrypted, managed secret |
| `terraform/modules/s3/` | Member 1 | Private, encrypted, TLS-only attachments bucket |
| `terraform/modules/ecr/` | Member 1 | Image registry with scan-on-push |
| `terraform/modules/lambda/` | Member 1 | S3-triggered file processor + least-privilege role |
| `terraform/modules/ec2/` | Member 1 | EC2 host, IAM instance role, user-data, systemd |
| `lambda/file_processor/` | Member 1 | Lambda code + unit tests |
| `app/` | Member 1 | Provided FastAPI app + Dockerfile |
| `.github/workflows/` | Member 2 | CI/CD pipeline |
| `tests/` | Member 3 | API tests, test cases, security validation |
| `docs/` | Member 3 | POC document |

## Deploy (first time)
Prereqs: AWS CLI configured, Terraform >= 1.10, Docker.

```bash
# 1. Remote state bucket (once)
cd terraform/bootstrap && terraform init && terraform apply
# put the printed account id into terraform/envs/dev/backend.tf

# 2. Infrastructure
cd ../envs/dev
cp terraform.tfvars.example terraform.tfvars
terraform init && terraform plan -out tf.plan && terraform apply tf.plan

# 3. Build & push image (CI does this automatically later)
REPO=$(terraform output -raw ecr_repository_url)
aws ecr get-login-password | docker login --username AWS --password-stdin ${REPO%%/*}
docker build -t $REPO:latest ../../../app && docker push $REPO:latest

# 4. Start the app on EC2 (via SSM, no SSH)
aws ssm send-command --instance-ids $(terraform output -raw ec2_instance_id) \
  --document-name AWS-RunShellScript --parameters 'commands=["systemctl restart ticketdesk"]'

# 5. Open the app
terraform output app_url
```

## Operate
- Shell on the host: `aws ssm start-session --target <instance-id>`
- Restart app: `sudo systemctl restart ticketdesk`
- App logs: CloudWatch log group `/ticketdesk/app`
- Lambda logs: `/aws/lambda/ticketdesk-file-processor`

## Tear down
```bash
cd terraform/envs/dev && terraform destroy
cd ../../bootstrap && terraform destroy
```
