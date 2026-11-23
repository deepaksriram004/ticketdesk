# HTTPS in front of the app with Amazon CloudFront.
# Viewers connect over HTTPS using CloudFront's AWS-managed TLS certificate
# (*.cloudfront.net), so no custom domain is needed. HTTP requests are
# redirected to HTTPS. Caching is disabled because every page is dynamic
# and per-user (session cookie).

variable "name" {
  type = string
}

variable "origin_domain" {
  description = "Public DNS name of the EC2 app server"
  type        = string
}

locals {
  origin_id = "${var.name}-ec2"
  # AWS-managed policies (fixed IDs published by AWS)
  caching_disabled           = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad" # Managed-CachingDisabled
  all_viewer_except_host_hdr = "b689b0a8-53d0-40ab-baf2-68738e2966ac" # Managed-AllViewerExceptHostHeader
  security_headers_policy    = "67f7725c-6f97-4210-82d7-5512b31e9d03" # Managed-SecurityHeadersPolicy (HSTS etc.)
}

resource "aws_cloudfront_distribution" "app" {
  enabled         = true
  comment         = "${var.name} HTTPS entry point"
  is_ipv6_enabled = true
  price_class     = "PriceClass_All"
  http_version    = "http2"

  origin {
    origin_id   = local.origin_id
    domain_name = var.origin_domain

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "http-only" # CloudFront -> EC2 on port 80 (AWS network)
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    target_origin_id       = local.origin_id
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true

    cache_policy_id            = local.caching_disabled
    origin_request_policy_id   = local.all_viewer_except_host_hdr
    response_headers_policy_id = local.security_headers_policy
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true # AWS-managed TLS certificate for *.cloudfront.net
  }

  tags = { Name = "${var.name}-cdn" }
}

output "https_url" {
  value = "https://${aws_cloudfront_distribution.app.domain_name}"
}

output "distribution_id" {
  value = aws_cloudfront_distribution.app.id
}
