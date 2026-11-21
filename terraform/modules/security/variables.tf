variable "name" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "db_port" {
  type    = number
  default = 5432
}

variable "allowed_http_cidrs" {
  description = "CIDRs allowed to reach the app on port 80. Narrow to your office/home IP for best marks."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}
