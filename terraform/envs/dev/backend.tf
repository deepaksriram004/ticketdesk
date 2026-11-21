# Remote state in S3 with native locking (Terraform >= 1.10).
# Replace 805654382297 with the value printed by terraform/bootstrap.
terraform {
  backend "s3" {
    bucket       = "ticketdesk-tfstate-805654382297"
    key          = "envs/dev/terraform.tfstate"
    region       = "ap-southeast-2"
    encrypt      = true
    use_lockfile = true
  }
}
