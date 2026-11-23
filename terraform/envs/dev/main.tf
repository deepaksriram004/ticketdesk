terraform {
  required_version = ">= 1.10"
  required_providers {
    aws     = { source = "hashicorp/aws", version = "~> 5.0" }
    random  = { source = "hashicorp/random", version = "~> 3.6" }
    archive = { source = "hashicorp/archive", version = "~> 2.4" }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project   = "TicketDesk"
      Env       = "dev"
      ManagedBy = "Terraform"
    }
  }
}

locals {
  name = "ticketdesk"
}

module "network" {
  source = "../../modules/network"
  name   = local.name
}

module "security" {
  source             = "../../modules/security"
  name               = local.name
  vpc_id             = module.network.vpc_id
  allowed_http_cidrs = var.allowed_http_cidrs
}

module "rds" {
  source             = "../../modules/rds"
  name               = local.name
  private_subnet_ids = module.network.private_subnet_ids
  rds_sg_id          = module.security.rds_sg_id
}

module "s3" {
  source = "../../modules/s3"
  name   = local.name
}

module "secrets" {
  source = "../../modules/secrets"
  name   = local.name
}

module "ecr" {
  source = "../../modules/ecr"
  name   = local.name
}

module "lambda" {
  source     = "../../modules/lambda"
  name       = local.name
  source_dir = "${path.root}/../../../lambda/file_processor"
  bucket_arn = module.s3.bucket_arn
  bucket_id  = module.s3.bucket_id
  # SNS email notification on every processed attachment
  sns_topic_arn = module.monitoring.sns_topic_arn
}

module "monitoring" {
  source               = "../../modules/monitoring"
  name                 = local.name
  alert_email          = var.alert_email
  instance_id          = module.ec2.instance_id
  db_identifier        = module.rds.identifier
  lambda_function_name = "${local.name}-file-processor"
  app_log_group        = module.ec2.log_group_name
}

module "cicd" {
  source             = "../../modules/cicd"
  name               = local.name
  github_repo        = var.github_repo
  ecr_repository_arn = module.ecr.repository_arn
  instance_arn       = module.ec2.instance_arn
}

module "ec2" {
  source             = "../../modules/ec2"
  name               = local.name
  instance_type      = var.instance_type
  subnet_id          = module.network.public_subnet_ids[0]
  app_sg_id          = module.security.app_sg_id
  ecr_repository_url = module.ecr.repository_url
  ecr_repository_arn = module.ecr.repository_arn
  db_secret_arn      = module.rds.master_secret_arn
  app_secret_arn     = module.secrets.app_secret_arn
  db_host            = module.rds.endpoint
  db_port            = module.rds.port
  db_name            = module.rds.db_name
  bucket_name        = module.s3.bucket_name
  bucket_arn         = module.s3.bucket_arn
  container_port     = var.container_port
}

module "cdn" {
  source        = "../../modules/cdn"
  name          = local.name
  origin_domain = module.ec2.public_dns
}

module "beanstalk" {
  source             = "../../modules/beanstalk"
  name               = local.name
  vpc_id             = module.network.vpc_id
  subnet_ids         = module.network.public_subnet_ids
  app_sg_id          = module.security.app_sg_id
  image              = "${module.ecr.repository_url}:latest"
  ecr_repository_arn = module.ecr.repository_arn
  db_secret_arn      = module.rds.master_secret_arn
  app_secret_arn     = module.secrets.app_secret_arn
  db_host            = module.rds.endpoint
  db_port            = module.rds.port
  db_name            = module.rds.db_name
  bucket_name        = module.s3.bucket_name
  bucket_arn         = module.s3.bucket_arn
}
