terraform {
  backend "s3" {
    key          = "okta-siem/stage1/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
