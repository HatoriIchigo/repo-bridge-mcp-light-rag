resource "aws_s3_bucket" "rsc" {
  bucket = "rpbrdg-mcp-rag-light-rsc"
}

resource "aws_s3_bucket_public_access_block" "rsc" {
  bucket = aws_s3_bucket.rsc.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket" "main" {
  bucket = "rpbrdg-mcp-rag-light"
}

resource "aws_s3_bucket_public_access_block" "main" {
  bucket = aws_s3_bucket.main.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
