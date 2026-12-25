variable "name" {
  description = "Name used for every resource"
  type        = string
  default     = "llm-service"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,19}$", var.name))
    error_message = "Use 2 to 20 lowercase letters, digits and hyphens, starting with a letter."
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "certificate_arn" {
  description = "ACM certificate for the service's domain, in the same region"
  type        = string
}

variable "alarm_email" {
  description = "Address that receives alarms. AWS sends a confirmation link first."
  type        = string
}

variable "image_tag" {
  description = "Image to run. Tags can't be overwritten, so use a new one for each release."
  type        = string
  default     = "v1"
}

variable "desired_count" {
  description = "Running containers. Keep 0 until the image and both secrets exist."
  type        = number
  default     = 0
  validation {
    condition     = var.desired_count >= 0 && var.desired_count <= 10
    error_message = "Use 0 to 10."
  }
}

variable "hourly_output_token_alarm" {
  description = "Send an alarm above this many output tokens in an hour"
  type        = number
  default     = 500000
}
