output "rsc_bucket_name" {
  description = "学習元ドキュメント格納バケット名"
  value       = aws_s3_bucket.rsc.bucket
}

output "vector_bucket_name" {
  description = "ベクトルDB格納バケット名"
  value       = aws_s3_bucket.main.bucket
}

output "codebuild_project_name" {
  description = "CodeBuildプロジェクト名"
  value       = aws_codebuild_project.ingest.name
}
