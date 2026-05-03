resource "aws_codebuild_project" "ingest" {
  name          = "rpbrdg-mcp-rag-light-ingest"
  description   = "RAG学習パイプライン: ドキュメント処理・Embedding生成・index.json保存"
  service_role  = aws_iam_role.codebuild.arn
  build_timeout = 60

  source {
    type            = "GITHUB"
    location        = var.github_repo_url
    git_clone_depth = 1
    buildspec       = "learning/buildspec.yml"
  }

  environment {
    compute_type                = "BUILD_GENERAL1_SMALL"
    image                       = "aws/codebuild/standard:7.0"
    type                        = "LINUX_CONTAINER"
    image_pull_credentials_type = "CODEBUILD"

    environment_variable {
      name  = "RSC_BUCKET"
      value = aws_s3_bucket.rsc.bucket
    }

    environment_variable {
      name  = "VECTOR_BUCKET"
      value = aws_s3_bucket.main.bucket
    }

    environment_variable {
      name  = "SSM_OPENAI_KEY"
      value = "/rpbrdg-mcp-rag-light/openai-api-key"
    }
  }

  artifacts {
    type = "NO_ARTIFACTS"
  }

  logs_config {
    cloudwatch_logs {
      group_name  = "/aws/codebuild/rpbrdg-mcp-rag-light-ingest"
      stream_name = ""
    }
  }
}
