# Plans against a mock provider: no AWS account needed, nothing is created.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a", "us-east-1b"] }
  }
}

variables {
  certificate_arn = "arn:aws:acm:us-east-1:123456789012:certificate/00000000-0000-0000-0000-000000000000"
  alarm_email     = "alerts@example.com"
}

run "safe_defaults" {
  command = plan

  assert {
    condition     = aws_ecs_service.service.desired_count == 0
    error_message = "The first apply must not start containers: the image doesn't exist yet."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.from_load_balancer.cidr_ipv4 == null
    error_message = "Containers must not accept traffic from an address range."
  }
  assert {
    condition     = aws_lb_listener.redirect.default_action[0].type == "redirect"
    error_message = "Plain HTTP must only redirect."
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.no_healthy_containers) == 0
    error_message = "The 'down' alarm must stay off while nothing is meant to run."
  }
}

run "running_service" {
  command = plan
  variables { desired_count = 2 }

  assert {
    condition     = aws_ecs_service.service.desired_count == 2
    error_message = "desired_count was ignored."
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.no_healthy_containers) == 1
    error_message = "A running service needs the 'down' alarm."
  }
}

run "rejects_bad_name" {
  command = plan
  variables { name = "Not Valid" }
  expect_failures = [var.name]
}
