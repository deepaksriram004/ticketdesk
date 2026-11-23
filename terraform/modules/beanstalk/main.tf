# Elastic Beanstalk (stretch goal): a second, independent environment running the
# SAME Docker image from ECR, connected to the SAME RDS database and S3 bucket.
# - Single instance (t3.micro), no load balancer -> free-tier friendly
# - Reuses the app security group, so RDS already allows it on 5432
# - No passwords in EB environment properties: the app reads Secrets Manager
#   itself (DB_SECRET_ARN / APP_SECRET_ARN) with the EB instance role

variable "name" { type = string }
variable "vpc_id" { type = string }
variable "subnet_ids" { type = list(string) }
variable "app_sg_id" { type = string }
variable "image" { type = string }
variable "ecr_repository_arn" { type = string }
variable "db_secret_arn" { type = string }
variable "app_secret_arn" { type = string }
variable "db_host" { type = string }
variable "db_port" { type = number }
variable "db_name" { type = string }
variable "bucket_name" { type = string }
variable "bucket_arn" { type = string }

data "aws_region" "current" {}

data "aws_elastic_beanstalk_solution_stack" "docker" {
  most_recent = true
  name_regex  = "^64bit Amazon Linux 2023 (.*) running Docker$"
}

# ---------- IAM: EB service role ----------
data "aws_iam_policy_document" "service_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["elasticbeanstalk.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "service" {
  name               = "${var.name}-eb-service-role"
  assume_role_policy = data.aws_iam_policy_document.service_assume.json
}

resource "aws_iam_role_policy_attachment" "service_health" {
  role       = aws_iam_role.service.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSElasticBeanstalkEnhancedHealth"
}

resource "aws_iam_role_policy_attachment" "service_updates" {
  role       = aws_iam_role.service.name
  policy_arn = "arn:aws:iam::aws:policy/AWSElasticBeanstalkManagedUpdatesCustomerRolePolicy"
}

# ---------- IAM: EB instance role ----------
data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instance" {
  name               = "${var.name}-eb-instance-role"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
}

resource "aws_iam_role_policy_attachment" "web_tier" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AWSElasticBeanstalkWebTier"
}

data "aws_iam_policy_document" "instance" {
  statement {
    sid       = "EcrAuth"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    sid       = "EcrPullOwnRepo"
    actions   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
    resources = [var.ecr_repository_arn]
  }
  statement {
    sid       = "ReadOwnSecrets"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [var.db_secret_arn, var.app_secret_arn]
  }
  statement {
    sid       = "AttachmentsReadWrite"
    actions   = ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"]
    resources = ["${var.bucket_arn}/attachments/*"]
  }
}

resource "aws_iam_role_policy" "instance" {
  name   = "least-privilege"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.instance.json
}

resource "aws_iam_instance_profile" "instance" {
  name = "${var.name}-eb-instance-profile"
  role = aws_iam_role.instance.name
}

# ---------- Application bundle: Dockerrun.aws.json pointing at the ECR image ----------
resource "random_id" "bundle" {
  byte_length = 4
}

resource "aws_s3_bucket" "bundles" {
  bucket        = "${var.name}-eb-bundles-${random_id.bundle.hex}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "bundles" {
  bucket                  = aws_s3_bucket.bundles.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "archive_file" "bundle" {
  type        = "zip"
  output_path = "${path.root}/build/eb-bundle.zip"
  source {
    filename = "Dockerrun.aws.json"
    content = jsonencode({
      AWSEBDockerrunVersion = "1"
      Image                 = { Name = var.image, Update = "true" }
      Ports                 = [{ ContainerPort = 8000 }]
    })
  }
}

resource "aws_s3_object" "bundle" {
  bucket = aws_s3_bucket.bundles.id
  key    = "bundle-${data.archive_file.bundle.output_md5}.zip"
  source = data.archive_file.bundle.output_path
  etag   = data.archive_file.bundle.output_md5
}

resource "aws_elastic_beanstalk_application" "app" {
  name        = "${var.name}-eb"
  description = "TicketDesk on Elastic Beanstalk (Docker)"
}

resource "aws_elastic_beanstalk_application_version" "v" {
  name        = "v-${data.archive_file.bundle.output_md5}"
  application = aws_elastic_beanstalk_application.app.name
  bucket      = aws_s3_bucket.bundles.id
  key         = aws_s3_object.bundle.key
}

# ---------- Environment ----------
locals {
  settings = [
    { ns = "aws:elasticbeanstalk:environment", name = "EnvironmentType", value = "SingleInstance" },
    { ns = "aws:elasticbeanstalk:environment", name = "ServiceRole", value = aws_iam_role.service.name },
    { ns = "aws:autoscaling:launchconfiguration", name = "InstanceType", value = "t3.micro" },
    { ns = "aws:autoscaling:launchconfiguration", name = "IamInstanceProfile", value = aws_iam_instance_profile.instance.name },
    { ns = "aws:autoscaling:launchconfiguration", name = "SecurityGroups", value = var.app_sg_id },
    { ns = "aws:autoscaling:launchconfiguration", name = "DisableIMDSv1", value = "false" },
    { ns = "aws:ec2:vpc", name = "VPCId", value = var.vpc_id },
    { ns = "aws:ec2:vpc", name = "Subnets", value = join(",", var.subnet_ids) },
    { ns = "aws:ec2:vpc", name = "AssociatePublicIpAddress", value = "true" },
    { ns = "aws:elasticbeanstalk:healthreporting:system", name = "SystemType", value = "enhanced" },
    { ns = "aws:elasticbeanstalk:application", name = "Application Healthcheck URL", value = "/health" },
    { ns = "aws:elasticbeanstalk:cloudwatch:logs", name = "StreamLogs", value = "true" },
    { ns = "aws:elasticbeanstalk:cloudwatch:logs", name = "RetentionInDays", value = "7" },
    { ns = "aws:elasticbeanstalk:cloudwatch:logs", name = "DeleteOnTerminate", value = "true" },
    { ns = "aws:elasticbeanstalk:application:environment", name = "APP_ENV", value = "production" },
    { ns = "aws:elasticbeanstalk:application:environment", name = "AWS_REGION", value = data.aws_region.current.name },
    { ns = "aws:elasticbeanstalk:application:environment", name = "STORAGE_BACKEND", value = "s3" },
    { ns = "aws:elasticbeanstalk:application:environment", name = "S3_BUCKET", value = var.bucket_name },
    { ns = "aws:elasticbeanstalk:application:environment", name = "DB_SECRET_ARN", value = var.db_secret_arn },
    { ns = "aws:elasticbeanstalk:application:environment", name = "APP_SECRET_ARN", value = var.app_secret_arn },
    { ns = "aws:elasticbeanstalk:application:environment", name = "DB_HOST", value = var.db_host },
    { ns = "aws:elasticbeanstalk:application:environment", name = "DB_PORT", value = tostring(var.db_port) },
    { ns = "aws:elasticbeanstalk:application:environment", name = "DB_NAME", value = var.db_name },
  ]
}

resource "aws_elastic_beanstalk_environment" "env" {
  name                = "${var.name}-eb-env"
  application         = aws_elastic_beanstalk_application.app.name
  solution_stack_name = data.aws_elastic_beanstalk_solution_stack.docker.name
  version_label       = aws_elastic_beanstalk_application_version.v.name

  dynamic "setting" {
    for_each = local.settings
    content {
      namespace = setting.value.ns
      name      = setting.value.name
      value     = setting.value.value
    }
  }
}

output "eb_url" {
  value = "http://${aws_elastic_beanstalk_environment.env.cname}"
}

output "eb_environment" {
  value = aws_elastic_beanstalk_environment.env.name
}
