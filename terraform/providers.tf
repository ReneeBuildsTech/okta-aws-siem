terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {
    bucket         = "okta-siem-terraform-state-YOUR_ACCOUNT_ID"
   # NOTE: "stage2" in this path is a copy-paste artifact from initial scaffolding;
   # left as-is to avoid migrating live Terraform state. Cosmetic only.
   key = "okta-siem/stage2/terraform.tfstate"
    key            = "okta-siem/stage2/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "terraform-state-lock"
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project   = "okta-siem"
      Stage     = "2"
      ManagedBy = "terraform"
    }
  }
}
