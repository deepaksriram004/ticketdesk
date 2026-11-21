output "bucket_name" {
  value = aws_s3_bucket.attachments.bucket
}

output "bucket_arn" {
  value = aws_s3_bucket.attachments.arn
}

output "bucket_id" {
  value = aws_s3_bucket.attachments.id
}
