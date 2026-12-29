output "url" {
  value = "https://${aws_cloudfront_distribution.this.domain_name}/"
}

output "fetcher_function_name" {
  value = aws_lambda_function.this["fetcher"].function_name
}

output "pricing_plan_status" {
  value = aws_pricingplanmanager_subscription.cloudfront.status
}
