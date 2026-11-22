# Monitoring: SNS email topic, CloudWatch alarms, log metric filter, dashboard.

data "aws_region" "current" {}

# ---------- Notifications ----------
resource "aws_sns_topic" "alerts" {
  name = "${var.name}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  count     = var.alert_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email # AWS sends a confirmation email - click the link once
}

# ---------- App error metric from logs ----------
resource "aws_cloudwatch_log_metric_filter" "app_errors" {
  name           = "${var.name}-app-errors"
  log_group_name = var.app_log_group
  pattern        = "{ $.level = \"ERROR\" }"
  metric_transformation {
    name          = "AppErrors"
    namespace     = "TicketDesk"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_log_metric_filter" "failed_logins" {
  name           = "${var.name}-failed-logins"
  log_group_name = var.app_log_group
  pattern        = "{ $.msg = \"login_failed\" }"
  metric_transformation {
    name          = "FailedLogins"
    namespace     = "TicketDesk"
    value         = "1"
    default_value = "0"
  }
}

# ---------- Alarms ----------
locals {
  actions = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "ec2_cpu" {
  alarm_name          = "${var.name}-ec2-cpu-high"
  alarm_description   = "EC2 CPU above 80% for 10 minutes"
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  dimensions          = { InstanceId = var.instance_id }
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  alarm_actions       = local.actions
  ok_actions          = local.actions
}

resource "aws_cloudwatch_metric_alarm" "ec2_status" {
  alarm_name          = "${var.name}-ec2-status-check-failed"
  alarm_description   = "EC2 instance or system status check failed"
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed"
  dimensions          = { InstanceId = var.instance_id }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  alarm_actions       = local.actions
}

resource "aws_cloudwatch_metric_alarm" "rds_cpu" {
  alarm_name          = "${var.name}-rds-cpu-high"
  alarm_description   = "RDS CPU above 80% for 10 minutes"
  namespace           = "AWS/RDS"
  metric_name         = "CPUUtilization"
  dimensions          = { DBInstanceIdentifier = var.db_identifier }
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  alarm_actions       = local.actions
}

resource "aws_cloudwatch_metric_alarm" "rds_storage" {
  alarm_name          = "${var.name}-rds-storage-low"
  alarm_description   = "RDS free storage below 2 GB"
  namespace           = "AWS/RDS"
  metric_name         = "FreeStorageSpace"
  dimensions          = { DBInstanceIdentifier = var.db_identifier }
  statistic           = "Minimum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 2147483648
  comparison_operator = "LessThanThreshold"
  alarm_actions       = local.actions
}

resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  alarm_name          = "${var.name}-lambda-errors"
  alarm_description   = "File processor Lambda reported errors"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = var.lambda_function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
}

resource "aws_cloudwatch_metric_alarm" "app_errors" {
  alarm_name          = "${var.name}-app-errors"
  alarm_description   = "Application logged ERROR entries"
  namespace           = "TicketDesk"
  metric_name         = "AppErrors"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
}

resource "aws_cloudwatch_metric_alarm" "failed_logins" {
  alarm_name          = "${var.name}-failed-logins"
  alarm_description   = "5 or more failed logins in 5 minutes (possible brute force)"
  namespace           = "TicketDesk"
  metric_name         = "FailedLogins"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
}

# ---------- Dashboard ----------
resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = "${var.name}-dashboard"
  dashboard_body = jsonencode({
    widgets = [
      {
        type       = "text", x = 0, y = 0, width = 24, height = 2,
        properties = { markdown = "# TicketDesk - EC2 · RDS · S3 · Lambda\nAlarms notify SNS topic **${aws_sns_topic.alerts.name}**" }
      },
      {
        type = "metric", x = 0, y = 2, width = 8, height = 6,
        properties = {
          title   = "EC2 CPU %", region = data.aws_region.current.name, view = "timeSeries", stat = "Average", period = 300,
          metrics = [["AWS/EC2", "CPUUtilization", "InstanceId", var.instance_id]]
        }
      },
      {
        type = "metric", x = 8, y = 2, width = 8, height = 6,
        properties = {
          title = "RDS CPU % and connections", region = data.aws_region.current.name, view = "timeSeries", period = 300,
          metrics = [
            ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", var.db_identifier, { stat = "Average" }],
            ["AWS/RDS", "DatabaseConnections", "DBInstanceIdentifier", var.db_identifier, { stat = "Average", yAxis = "right" }]
          ]
        }
      },
      {
        type = "metric", x = 16, y = 2, width = 8, height = 6,
        properties = {
          title   = "RDS free storage (bytes)", region = data.aws_region.current.name, view = "timeSeries", stat = "Minimum", period = 300,
          metrics = [["AWS/RDS", "FreeStorageSpace", "DBInstanceIdentifier", var.db_identifier]]
        }
      },
      {
        type = "metric", x = 0, y = 8, width = 8, height = 6,
        properties = {
          title = "Lambda invocations / errors", region = data.aws_region.current.name, view = "timeSeries", stat = "Sum", period = 300,
          metrics = [
            ["AWS/Lambda", "Invocations", "FunctionName", var.lambda_function_name],
            ["AWS/Lambda", "Errors", "FunctionName", var.lambda_function_name]
          ]
        }
      },
      {
        type = "metric", x = 8, y = 8, width = 8, height = 6,
        properties = {
          title   = "Lambda duration (ms)", region = data.aws_region.current.name, view = "timeSeries", stat = "Average", period = 300,
          metrics = [["AWS/Lambda", "Duration", "FunctionName", var.lambda_function_name]]
        }
      },
      {
        type = "metric", x = 16, y = 8, width = 8, height = 6,
        properties = {
          title   = "App errors / failed logins", region = data.aws_region.current.name, view = "timeSeries", stat = "Sum", period = 300,
          metrics = [["TicketDesk", "AppErrors"], ["TicketDesk", "FailedLogins"]]
        }
      },
      {
        type = "alarm", x = 0, y = 14, width = 24, height = 3,
        properties = {
          title = "Alarm status",
          alarms = [
            aws_cloudwatch_metric_alarm.ec2_cpu.arn, aws_cloudwatch_metric_alarm.ec2_status.arn,
            aws_cloudwatch_metric_alarm.rds_cpu.arn, aws_cloudwatch_metric_alarm.rds_storage.arn,
            aws_cloudwatch_metric_alarm.lambda_errors.arn, aws_cloudwatch_metric_alarm.app_errors.arn,
            aws_cloudwatch_metric_alarm.failed_logins.arn
          ]
        }
      },
      {
        type = "log", x = 0, y = 17, width = 24, height = 6,
        properties = {
          title = "Recent app events", region = data.aws_region.current.name, view = "table",
          query = "SOURCE '${var.app_log_group}' | fields @timestamp, msg, username, ticket_id, status, path | filter msg != 'request' | sort @timestamp desc | limit 20"
        }
      }
    ]
  })
}
