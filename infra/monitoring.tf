resource "aws_sns_topic" "alarms" {
  name = "${var.name}-alarms"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

locals {
  # Metrics that the app writes; see emit_metrics in app/main.py.
  app_alarms = {
    failures = {
      metric = "Failures", statistic = "Sum", threshold = 5, period = 300
      about  = "More than 5 failed model requests in 5 minutes"
    }
    latency = {
      metric = "Latency", statistic = "p95", threshold = 60000, period = 300
      about  = "The slowest 5% of model requests take over 60 seconds"
    }
    tokens = {
      metric = "OutputTokens", statistic = "Sum", threshold = var.hourly_output_token_alarm, period = 3600
      about  = "Unusually high token use, which means unusually high cost"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "app" {
  for_each            = local.app_alarms
  alarm_name          = "${var.name}-${each.key}"
  alarm_description   = each.value.about
  namespace           = "LLMService"
  metric_name         = each.value.metric
  dimensions          = { Service = var.name }
  statistic           = each.value.statistic == "Sum" ? "Sum" : null
  extended_statistic  = each.value.statistic == "Sum" ? null : each.value.statistic
  period              = each.value.period
  evaluation_periods  = 1
  threshold           = each.value.threshold
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]
}

resource "aws_cloudwatch_metric_alarm" "no_healthy_containers" {
  count             = var.desired_count > 0 ? 1 : 0
  alarm_name        = "${var.name}-down"
  alarm_description = "No healthy containers"
  namespace         = "AWS/ApplicationELB"
  metric_name       = "HealthyHostCount"
  dimensions = {
    LoadBalancer = aws_lb.main.arn_suffix
    TargetGroup  = aws_lb_target_group.service.arn_suffix
  }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 3
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]
}
