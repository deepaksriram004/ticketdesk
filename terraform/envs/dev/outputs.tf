output "app_url" {
  value = "http://${module.ec2.public_dns}"
}

output "ec2_instance_id" {
  value = module.ec2.instance_id
}

output "ecr_repository_url" {
  value = module.ecr.repository_url
}

output "attachments_bucket" {
  value = module.s3.bucket_name
}

output "rds_endpoint" {
  value = module.rds.endpoint
}

output "db_secret_arn" {
  value = module.rds.master_secret_arn
}

output "app_secret_name" {
  description = "Read the admin password with: aws secretsmanager get-secret-value --secret-id <this> --query SecretString --output text"
  value       = module.secrets.app_secret_name
}

output "github_deploy_role_arn" {
  description = "Put this in GitHub: Settings > Secrets and variables > Actions > Variables > AWS_ROLE_ARN"
  value       = module.cicd.deploy_role_arn
}

output "dashboard_url" {
  value = "https://${var.region}.console.aws.amazon.com/cloudwatch/home?region=${var.region}#dashboards/dashboard/${module.monitoring.dashboard_name}"
}

output "lambda_function" {
  value = module.lambda.function_name
}

output "app_log_group" {
  value = module.ec2.log_group_name
}

output "lambda_log_group" {
  value = module.lambda.log_group_name
}

output "https_url" {
  value = module.cdn.https_url
}

output "eb_url" {
  value = module.beanstalk.eb_url
}
