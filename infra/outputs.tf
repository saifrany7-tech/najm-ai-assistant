output "app_url" {
  description = "Open this in a browser about 10 minutes after apply (the server downloads the models first)"
  value       = "http://${aws_instance.app.public_ip}:8501"
}

output "instance_id" {
  value = aws_instance.app.id
}

output "documents_bucket" {
  value = aws_s3_bucket.documents.id
}

output "start_command" {
  description = "Start the server again after it auto-stops (its address changes after a restart)"
  value       = "aws ec2 start-instances --instance-ids ${aws_instance.app.id} --region ${var.region}"
}

output "stop_command" {
  value = "aws ec2 stop-instances --instance-ids ${aws_instance.app.id} --region ${var.region}"
}
