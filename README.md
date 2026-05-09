# repo-bridge-mcp-rag-light

リモートにRAGを構築し、MCPクライアント（Claude Code等）から利用するシステム。

## アーキテクチャ

```
【学習側】
ユーザー → S3 (ドキュメント) → CodeBuild → S3 (index.json)
                                  ↓
                            Amazon Bedrock (Titan Embed Text v2)

【利用側】
MCPクライアント → API Gateway → Lambda → S3 (index.json)
                                       ↓
                            Amazon Bedrock (Titan Embed / Claude)
```

## ディレクトリ構成

```
.
├── docs/
│   └── design.md          # 設計書
├── learning/
│   ├── infra/
│   │   └── template.yaml  # 学習側インフラ (CloudFormation)
│   ├── scripts/
│   │   └── ingest.py      # ドキュメント取り込み・Embedding生成スクリプト
│   ├── buildspec.yml      # CodeBuild buildspec
│   └── requirements.txt   # Python依存ライブラリ
└── using/
    ├── infra/
    │   └── template.yaml  # RAG利用側インフラ (CloudFormation)
    └── mcp_config.json    # MCP設定ファイル例
```

## 学習パイプライン

### 前提

- AWSアカウントが必要
- Amazon Bedrock で Titan Embed Text v2 および Claude モデルへのアクセスが有効であること

### 1. S3バケットの作成

```bash
aws s3 mb s3://rpbrdg-mcp-rag-light-rsc --region ap-northeast-1
aws s3 mb s3://rpbrdg-mcp-rag-light --region ap-northeast-1
```

### 2. インフラ構築

```bash
cd learning/infra
aws cloudformation deploy \
  --template-file template.yaml \
  --stack-name rpbrdg-mcp-rag-light-learning \
  --capabilities CAPABILITY_IAM \
  --region ap-northeast-1
```

### 3. ドキュメントをS3へアップロード

```
s3://rpbrdg-mcp-rag-light-rsc/<project>/docs/
```

対象ファイル形式: `.md` / `.txt`

### 4. CodeBuildを手動起動

AWSコンソールまたはCLIでCodeBuildプロジェクトを実行する。

```bash
aws codebuild start-build --project-name rpbrdg-mcp-rag-light-ingest
```

実行後、`s3://rpbrdg-mcp-rag-light/index.json` にベクトルDBが生成される。

## RAG利用側インフラの構築

```bash
cd using/infra
aws cloudformation deploy \
  --template-file template.yaml \
  --stack-name rpbrdg-mcp-rag-light-using \
  --capabilities CAPABILITY_IAM \
  --region ap-northeast-1
```

デプロイ後、APIエンドポイントとAPIキーを取得:

```bash
aws cloudformation describe-stacks \
  --stack-name rpbrdg-mcp-rag-light-using \
  --query 'Stacks[0].Outputs' \
  --region ap-northeast-1
```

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
    {
      "content": "参照したチャンク",
      "score": 0.92,
      "project": "myproject",
      "source": "myproject/docs/foo.md"
    }
  ]
}
```

APIキーはCloudFormationのOutputsから取得し、リクエストヘッダー `x-api-key` に付与する。

## 技術スタック

| レイヤー | 技術 |
| --- | --- |
| インフラ (IaC) | AWS CloudFormation |
| 学習パイプライン | AWS CodeBuild、Python 3.12 |
| RAG API | AWS Lambda、API Gateway (REST) |
| Embedding / LLM | Amazon Bedrock (Titan Embed Text v2、Claude) |
| ストレージ | Amazon S3 |
| 認証 | API Gateway APIキー |

## 制約

- `index.json` はLambdaが毎回フルロードするため、チャンク数の目安上限は **1万件** 程度
- 学習は全量再生成・上書き方式のため、1プロジェクトのみ更新した場合も全プロジェクトを再処理する
- Amazon Bedrockで利用可能なモデルに依存（リージョンによって利用可能なモデルが異なる）
