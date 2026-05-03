variable "aws_region" {
  description = "AWSリージョン"
  type        = string
  default     = "ap-northeast-1"
}

variable "github_connection_arn" {
  description = "GitHub接続用 CodeStar Connections ARN"
  type        = string
}

variable "github_repo_url" {
  description = "GitHubリポジトリURL (例: https://github.com/org/repo)"
  type        = string
}
