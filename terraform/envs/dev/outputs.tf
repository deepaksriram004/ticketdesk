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

output "lambda_function" {
  value = module.lambda.function_name
}

output "app_log_group" {
  value = module.ec2.log_group_name
}

output "lambda_log_group" {
  value = module.lambda.log_group_name
}
