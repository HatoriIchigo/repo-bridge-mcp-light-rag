output "lambda_role_arn" {
  description = "Lambda IAMロールARN（SAMテンプレートのパラメータに渡す）"
  value       = aws_iam_role.lambda.arn
}
