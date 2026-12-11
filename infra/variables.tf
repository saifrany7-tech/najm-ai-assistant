variable "region" {
  description = "AWS region. For a real Saudi company, pick a region inside the Kingdom/GCC for data residency."
  type        = string
  default     = "us-east-1"
}

variable "alert_email" {
  description = "Email that receives the budget alerts (set it in terraform.tfvars, which is not uploaded to GitHub)"
  type        = string
}

variable "monthly_budget_usd" {
  description = "Monthly cost limit for the email alerts"
  type        = string
  default     = "10"
}

variable "instance_type" {
  description = "Server size. m7i-flex.large = 2 vCPU, 8 GB RAM, enough for a 3B model on CPU."
  type        = string
  default     = "m7i-flex.large"
}

variable "llm_model" {
  description = "Ollama model for answers. Smaller than the 7B used locally, because the server has no GPU."
  type        = string
  default     = "qwen2.5:3b"
}

variable "allowed_cidr" {
  description = "Who can open the web app. 0.0.0.0/0 = anyone; use your own IP followed by /32 to keep it private."
  type        = string
  default     = "0.0.0.0/0"
}

variable "repo_url" {
  description = "Public GitHub repository the server downloads the code from"
  type        = string
  default     = "https://github.com/saifrany7-tech/najm-ai-assistant.git"
}
