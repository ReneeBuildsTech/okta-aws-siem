variable "aws_region" {
  description = "AWS region for all resources."
  type        = string
  default     = "us-east-1"
}

variable "okta_secret_arn" {
  description = "Full ARN of the Secrets Manager secret storing the Okta API token."
  type        = string
}

variable "okta_domain" {
  description = "Your Okta developer domain (e.g. dev-12345678.okta.com)."
  type        = string
}

variable "alert_email" {
  description = "Email address for SNS security alert subscriptions."
  type        = string
}

variable "ami_id" {
  description = "RHEL 10 AMI ID in us-east-1. Owner: 309956199498"
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type."
  type        = string
  default     = "t3.micro"
}

variable "key_name" {
  description = "Name of the EC2 Key Pair for SSH access."
  type        = string
}

variable "allowed_ssh_cidr" {
  description = "CIDR block allowed to SSH into the poller instance. Use your IP/32."
  type        = string

  validation {
    condition     = can(cidrhost(var.allowed_ssh_cidr, 0)) && can(regex("/32$", var.allowed_ssh_cidr))
    error_message = "allowed_ssh_cidr must be a single IPv4 address in /32 form, for example 203.0.113.10/32."
  }
}

variable "vpc_id" {
  description = "VPC ID. Leave blank to use the account default VPC."
  type        = string
  default     = ""
}

variable "subnet_id" {
  description = "Subnet ID. Leave blank to auto-select first default subnet."
  type        = string
  default     = ""
}

variable "poller_silence_threshold_minutes" {
  description = "Minutes of log silence before the heartbeat alarm fires."
  type        = number
  default     = 15
}
