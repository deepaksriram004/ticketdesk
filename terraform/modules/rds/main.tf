# PostgreSQL on RDS in private subnets, not publicly accessible.
# manage_master_user_password = true -> AWS generates the password and stores
# it in Secrets Manager. The password never appears in code or tfvars.

resource "aws_db_subnet_group" "this" {
  name       = "${var.name}-db-subnets"
  subnet_ids = var.private_subnet_ids
  tags       = { Name = "${var.name}-db-subnets" }
}

resource "aws_db_instance" "this" {
  identifier     = "${var.name}-db"
  engine         = "postgres"
  engine_version = var.engine_version
  instance_class = var.instance_class

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_name                     = var.db_name
  username                    = var.db_username
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [var.rds_sg_id]
  publicly_accessible    = false # PASS/FAIL requirement #3
  multi_az               = false # cost: single AZ for POC

  backup_retention_period = 1 # backup strategy (stretch goal) – daily automated snapshot
  backup_window           = "18:00-19:00"
  maintenance_window      = "sun:19:30-sun:20:30"

  skip_final_snapshot = true  # so `terraform destroy` completes cleanly
  deletion_protection = false # POC only; true in production
  apply_immediately   = true

  enabled_cloudwatch_logs_exports = ["postgresql"]

  tags = { Name = "${var.name}-db" }
}
