# Najm Assistant on AWS
# ---------------------
# One small server (EC2) runs everything: Ollama (the AI models), ChromaDB and the Streamlit app.
# The company documents live in a private S3 bucket. The server reads them with an IAM role,
# so there are no passwords or access keys anywhere.
#
#   terraform init      download the AWS plugin
#   terraform plan      show what will be created (changes nothing)
#   terraform apply     create it
#   terraform destroy   delete everything (stops all costs)

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project   = "najm-assistant"
      ManagedBy = "terraform"
    }
  }
}

data "aws_caller_identity" "me" {}

# ---------------- 1. COST SAFETY (created first) ----------------
# Emails you when this month's cost passes 50% and 100% of the limit.
# include_credit = false: count usage even while free credits pay for it,
# so you are warned before the credits run out.
resource "aws_budgets_budget" "monthly" {
  name         = "najm-monthly-budget"
  budget_type  = "COST"
  limit_amount = var.monthly_budget_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit = false
    include_refund = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}

# ---------------- 2. DOCUMENTS IN S3 ----------------
resource "aws_s3_bucket" "documents" {
  bucket        = "najm-documents-${data.aws_caller_identity.me.account_id}"
  force_destroy = true # lets "terraform destroy" delete it even with files inside
}

resource "aws_s3_bucket_public_access_block" "documents" {
  bucket                  = aws_s3_bucket.documents.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Upload every file in ../documents, keeping the folder (= access level) in the key.
resource "aws_s3_object" "docs" {
  for_each = fileset("${path.module}/../documents", "**/*.md")

  bucket       = aws_s3_bucket.documents.id
  key          = each.value
  source       = "${path.module}/../documents/${each.value}"
  etag         = filemd5("${path.module}/../documents/${each.value}")
  content_type = "text/markdown"
}

# ---------------- 3. PERMISSIONS (IAM role for the server) ----------------
resource "aws_iam_role" "server" {
  name = "najm-server-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Least privilege: the server can only READ this one bucket.
resource "aws_iam_role_policy" "read_documents" {
  name = "read-najm-documents"
  role = aws_iam_role.server.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = aws_s3_bucket.documents.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.documents.arn}/*"
      }
    ]
  })
}

# Session Manager: open a terminal on the server from the AWS console, with no SSH key or open port 22.
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.server.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "server" {
  name = "najm-server-profile"
  role = aws_iam_role.server.name
}

# ---------------- 4. NETWORK (firewall) ----------------
data "aws_vpc" "default" {
  default = true
}

resource "aws_security_group" "app" {
  name        = "najm-app"
  description = "Najm Assistant: only the web app port is open"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "Streamlit web app"
    from_port   = 8501
    to_port     = 8501
    protocol    = "tcp"
    cidr_blocks = [var.allowed_cidr]
  }

  egress {
    description = "Downloads (models, packages) and AWS APIs"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---------------- 5. THE SERVER (EC2) ----------------
# Latest Ubuntu 24.04, looked up from AWS's public parameter (no hard-coded image ID).
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}

resource "aws_instance" "app" {
  ami                    = data.aws_ssm_parameter.ubuntu.value
  instance_type          = var.instance_type
  iam_instance_profile   = aws_iam_instance_profile.server.name
  vpc_security_group_ids = [aws_security_group.app.id]

  root_block_device {
    volume_size = 30 # GB: Ubuntu + models (~3.5 GB) + Python packages
    volume_type = "gp3"
    encrypted   = true
  }

  metadata_options {
    http_tokens = "required" # IMDSv2 only (security best practice)
  }

  user_data = templatefile("${path.module}/setup.sh", {
    bucket    = aws_s3_bucket.documents.id
    repo_url  = var.repo_url
    llm_model = var.llm_model
  })
  user_data_replace_on_change = true

  tags = { Name = "najm-assistant" }

  depends_on = [aws_s3_object.docs, aws_budgets_budget.monthly]
}

# ---------------- 6. AUTO-STOP WHEN IDLE (saves credits) ----------------
# If CPU stays under 3% for 2 hours (nobody is using it), AWS stops the server by itself.
# Start it again from the EC2 console (or with the command in the outputs) before a demo.
resource "aws_cloudwatch_metric_alarm" "idle_stop" {
  alarm_name          = "najm-idle-auto-stop"
  alarm_description   = "Stop the Najm server after 2 idle hours"
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  dimensions          = { InstanceId = aws_instance.app.id }
  statistic           = "Average"
  period              = 3600
  evaluation_periods  = 2
  threshold           = 3
  comparison_operator = "LessThanThreshold"
  alarm_actions       = ["arn:aws:automate:${var.region}:ec2:stop"]
}
