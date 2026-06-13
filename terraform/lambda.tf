# ============================================================
# lambda.tf
# Firehose transformation Lambda — unwraps CloudWatch Logs
# envelope and outputs clean Okta JSON records to S3.
# ============================================================

# ── IAM — Lambda execution role ───────────────────────────────────────────────

resource "aws_iam_role" "firehose_transform_lambda" {
  name = "okta-siem-firehose-transform-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "firehose_transform_lambda" {
  name = "okta-siem-firehose-transform-policy"
  role = aws_iam_role.firehose_transform_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "CloudWatchLogsWrite"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:*"
      }
    ]
  })
}

# ── Lambda function ───────────────────────────────────────────────────────────

resource "aws_lambda_function" "firehose_transform" {
  function_name    = "okta-siem-firehose-transform"
  role             = aws_iam_role.firehose_transform_lambda.arn
  filename         = "${path.module}/lambda/lambda_function.zip"
  source_code_hash = filebase64sha256("${path.module}/lambda/lambda_function.zip")
  handler          = "lambda_function.lambda_handler"
  runtime          = "python3.12"
  timeout          = 60
  memory_size      = 128

  description = "Unwraps CloudWatch Logs envelope from Firehose records and outputs clean Okta JSON."
}

# CloudWatch Log Group for Lambda — explicit so retention is controlled
resource "aws_cloudwatch_log_group" "firehose_transform_lambda" {
  name              = "/aws/lambda/okta-siem-firehose-transform"
  retention_in_days = 14
}

# ── Lambda permission — allow Firehose to invoke ──────────────────────────────

resource "aws_lambda_permission" "firehose_invoke" {
  statement_id  = "AllowFirehoseInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.firehose_transform.function_name
  principal     = "firehose.amazonaws.com"
  source_arn    = aws_kinesis_firehose_delivery_stream.okta_siem.arn
}

# ── Firehose role Lambda invoke permission ────────────────────────────────────
# Added separately from main.tf firehose policy to avoid circular dependency.

resource "aws_iam_role_policy" "firehose_lambda_invoke" {
  name = "okta-siem-firehose-lambda-invoke"
  role = aws_iam_role.firehose.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "S3Write"
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:GetBucketLocation", "s3:ListBucket"]
        Resource = [
          aws_s3_bucket.org_siem_logs.arn,
          "${aws_s3_bucket.org_siem_logs.arn}/*"
        ]
      },
      {
        Sid      = "LambdaInvoke"
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = "${aws_lambda_function.firehose_transform.arn}:*"
      }
    ]
  })
}
