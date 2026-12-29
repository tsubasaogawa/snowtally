output "url" {
  value = "https://${aws_cloudfront_distribution.this.domain_name}/"
}

output "function_name" {
  value = aws_lambda_function.this.function_name
}

output "pricing_plan_status" {
  value = aws_pricingplanmanager_subscription.cloudfront.status
}
