variable "name" {
  type = string
}

variable "alert_email" {
  description = "Email address for alarm and attachment notifications (confirm the subscription email)"
  type        = string
  default     = ""
}

variable "instance_id" {
  type = string
}

variable "db_identifier" {
  type = string
}

variable "lambda_function_name" {
  type = string
}

variable "app_log_group" {
  type = string
}
