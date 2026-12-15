# AEGIS HUMAN — Baseline AWS London (eu-west-2) Infrastructure
# PROPOSED TEMPLATE ONLY — DO NOT APPLY WITHOUT SECURITY REVIEW, APPROVAL, AND BUDGET SIGN-OFF.

terraform {
  required_version = ">= 1.7.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project     = "aegis-human"
      Environment = var.environment
      ManagedBy   = "terraform"
      DataRegion  = "uk-london"
    }
  }
}

variable "aws_region" {
  type    = string
  default = "eu-west-2"
}

variable "environment" {
  type    = string
  default = "staging"
}

resource "aws_kms_key" "evidence" {
  description             = "AEGIS HUMAN envelope encryption key for evidence and database"
  deletion_window_in_days = 30
  enable_key_rotation     = true
}

resource "aws_s3_bucket" "evidence" {
  bucket = "aegis-human-${var.environment}-evidence-${var.aws_region}"
}

resource "aws_s3_bucket_public_access_block" "evidence" {
  bucket                  = aws_s3_bucket.evidence.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  rule {
    apply_server_side_encryption_by_default {
      kms_master_key_id = aws_kms_key.evidence.arn
      sse_algorithm     = "aws:kms"
    }
  }
}

resource "aws_s3_bucket_versioning" "evidence" {
  bucket = aws_s3_bucket.evidence.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_sqs_queue" "emergency_dlq" {
  name                      = "aegis-${var.environment}-emergency-dlq"
  kms_master_key_id         = aws_kms_key.evidence.arn
  message_retention_seconds = 1209600 # 14 days
}

resource "aws_sqs_queue" "emergency_events" {
  name                       = "aegis-${var.environment}-emergency-events"
  kms_master_key_id          = aws_kms_key.evidence.arn
  visibility_timeout_seconds = 60
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.emergency_dlq.arn
    maxReceiveCount     = 5
  })
}

output "evidence_bucket_name" {
  value = aws_s3_bucket.evidence.bucket
}

output "emergency_queue_url" {
  value = aws_sqs_queue.emergency_events.url
}
