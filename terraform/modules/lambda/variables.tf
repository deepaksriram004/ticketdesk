variable "name" {
  type = string
}

variable "source_dir" {
  type = string
}

variable "bucket_arn" {
  type = string
}

variable "bucket_id" {
  type = string
}

variable "prefix" {
  description = "Only objects under this key prefix trigger the Lambda"
  type        = string
  default     = "attachments/"
}

variable "sns_topic_arn" {
  description = "SNS topic for attachment notifications (empty = disabled)"
  type        = string
  default     = ""
}

variable "max_file_mb" {
  type    = number
  default = 10
}

variable "allowed_content_types" {
  type    = list(string)
  default = ["image/png", "image/jpeg", "application/pdf", "text/plain"]
}
