# repo-bridge-mcp-rag-light

リモートにRAGを構築し、MCPクライアント（Claude Code等）から利用するシステム。

## アーキテクチャ

```
【学習側】
ユーザー → S3 (ドキュメント) → CodeBuild → S3 (index.json)

【利用側】
MCPクライアント → API Gateway → Lambda → S3 (index.json)
                                       ↓
                                  OpenAI Embeddings / Chat API
```

## ディレクトリ構成

```
.
├── docs/
│   └── design.md          # 設計書
├── learning/
│   ├── infra/             # 学習側インフラ (Terraform)
│   ├── scripts/
│   │   └── ingest.py      # ドキュメント取り込み・Embedding生成スクリプト
│   ├── buildspec.yml      # CodeBuild buildspec
│   └── requirements.txt   # Python依存ライブラリ
└── using/
    └── infra/             # RAG利用側インフラ
```

## 学習パイプライン

### 前提

- AWSアカウントおよびOpenAI APIキーが必要
- OpenAI APIキーはAWS Systems Manager Parameter Storeに格納済みであること

### 1. インフラ構築

```bash
cd learning/infra
terraform init
terraform apply \
  -var="github_connection_arn=<CodeStar Connections ARN>" \
  -var="github_repo_url=<GitHubリポジトリURL>"
```

デフォルトリージョン: `ap-northeast-1`

### 2. ドキュメントをS3へアップロード

```
s3://rpbrdg-mcp-rag-light-rsc/<project>/docs/
```

対象ファイル形式: `.md` / `.txt`

### 3. CodeBuildを手動起動

AWSコンソールまたはCLIでCodeBuildプロジェクトを実行する。

```bash
aws codebuild start-build --project-name <project-name>
```

実行後、`s3://rpbrdg-mcp-rag-light/index.json` にベクトルDBが生成される。

## RAG利用API

### エンドポイント

```
POST /query
x-api-key: <api-key>
Content-Type: application/json

{ "query": "質問文字列" }
```

### レスポンス

```json
{
  "answer": "回答文字列",
  "sources": [
    { "content": "参照したチャンク", "score": 0.92 }
  ]
}
```

APIキーはSystems Manager Parameter Storeから取得し、リクエストヘッダー `x-api-key` に付与する。

## 技術スタック

| レイヤー | 技術 |
| --- | --- |
| インフラ (IaC) | Terraform >= 1.5、AWS Provider ~> 5.0 |
| 学習パイプライン | AWS CodeBuild、Python 3.12 |
| RAG API | AWS Lambda、API Gateway (REST)、AWS SAM |
| Embedding / LLM | OpenAI `text-embedding-3-small`、OpenAI Chat API |
| ストレージ | Amazon S3 |
| シークレット管理 | AWS Systems Manager Parameter Store |

## 制約

- `index.json` はLambdaが毎回フルロードするため、チャンク数の目安上限は **1万件** 程度
- 学習は全量再生成・上書き方式のため、1プロジェクトのみ更新した場合も全プロジェクトを再処理する
