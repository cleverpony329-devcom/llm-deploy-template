output "load_balancer_dns" {
  description = "Point your domain's CNAME or alias record here"
  value       = aws_lb.main.dns_name
}

output "image_repository" {
  value = aws_ecr_repository.service.repository_url
}

output "secret_arns" {
  description = "Secrets to fill in before starting the service"
  value       = { for name, secret in aws_secretsmanager_secret.service : name => secret.arn }
}
