variable "region" {
  type    = string
  default = "ap-southeast-2" # Sydney
}

variable "instance_type" {
  type    = string
  default = "t3.micro"
}

variable "container_port" {
  description = "Port the FastAPI app listens on inside the container"
  type        = number
  default     = 8000
}

variable "allowed_http_cidrs" {
  description = "Who can reach the app on port 80"
  type        = list(string)
  default     = ["0.0.0.0/0"]
}
