# 設計書

## 概要

リモートにRAGを構築し、MCPクライアントから利用するシステム。  
ドキュメントの学習パイプラインと、RAGクエリAPIの2つのサブシステムで構成される。

---

## S3バケット

| バケット名 | 用途 |
| --- | --- |
| `rpbrdg-mcp-rag-light-rsc` | RAG学習元ドキュメントを格納 |
| `rpbrdg-mcp-rag-light` | ベクトルDB（学習済みデータ）およびその他必要なデータを格納 |

---

## アーキテクチャ全体図

```
【学習側】
ユーザー (ドキュメントをS3へアップロード)
  │
  ▼
s3://rpbrdg-mcp-rag-light-rsc/
  └── <project>/
        └── docs/

ユーザー (CodeBuildを手動起動)
  │
  ▼
CodeBuild
  │  - rpbrdg-mcp-rag-light-rsc からドキュメント取得
  │  - チャンク分割
  │  - Embedding生成 (OpenAI text-embedding-3-small)
  │  - ベクトルデータをJSONとしてS3へ保存
  ▼
s3://rpbrdg-mcp-rag-light/
  └── index.json   # 全プロジェクト統合のベクトルDB（単一ファイル）

---

【利用側】
MCPクライアント (Claude Code 等)
  │  HTTPS + APIキー  { "query": "..." }
  ▼
API Gateway (REST API, APIキー認証)
  │
  ▼
Lambda  (SAMでデプロイ)
  │  - rpbrdg-mcp-rag-light/index.json をロード
  │  - クエリのEmbedding生成
  │  - コサイン類似度でベクトル検索
  │  - コンテキスト付きレスポンス返却
  ▼
s3://rpbrdg-mcp-rag-light/index.json
```

---

## 学習パイプライン

### 使用サービス

| サービス | 役割 |
| --- | --- |
| `rpbrdg-mcp-rag-light-rsc` (S3) | 学習元ドキュメントの格納 |
| `rpbrdg-mcp-rag-light` (S3) | ベクトルDB（index.json）の保存 |
| CodeBuild | ドキュメント処理・Embedding生成・ベクトルデータS3格納（手動起動） |
| OpenAI Embeddings API | Embedding生成 |

### 使用ライブラリ（Python 3.12）

| ライブラリ | 用途 |
| --- | --- |
| `boto3` | S3アクセス・Parameter Store参照 |
| `openai` | Embedding生成（text-embedding-3-small） |
| `tiktoken` | トークン数計算 |

### 学習元ドキュメントのS3構成

対象ファイル形式は `.md` および `.txt` とする。

```
s3://rpbrdg-mcp-rag-light-rsc/
  └── <project>/
        └── docs/
              ├── foo.md
              └── bar.txt
```

### チャンク分割

- チャンクサイズ: **1000トークン**
- 分割単位: 段落 → 文 の順で再帰的に分割（`tiktoken` でカウント）

### Embeddingモデル

| モデル | 次元数 | 用途 |
| --- | --- | --- |
| `text-embedding-3-small` | 1536 | 学習時・クエリ時のEmbedding生成 |

### パイプラインの流れ

1. **ドキュメント配置**: ユーザーが `<project>/docs/` 配下に `.md` / `.txt` ファイルをアップロード
2. **手動起動**: ユーザーがAWSコンソールまたはCLIでCodeBuildを起動
3. **Build**: CodeBuildが以下を実行
   - Parameter StoreからOpenAI APIキーを取得
   - `rpbrdg-mcp-rag-light-rsc` を再帰的にリストアップし、全ドキュメントを取得
   - テキストをチャンク分割（1000トークン）
   - チャンクを100件ずつバッチ処理してEmbeddingを生成
   - チャンクテキスト・Embedding・メタデータをJSON形式で `rpbrdg-mcp-rag-light/index.json` へ上書き保存

### ベクトルDB（index.json）のデータ形式

```json
[
  {
    "id": "myproject-foo-0",
    "content": "チャンクのテキスト",
    "embedding": [0.012, -0.034, 0.078],
    "metadata": {
      "project": "myproject",
      "source": "myproject/docs/foo.md",
      "chunk_index": 0
    }
  }
]
```

保存先: `s3://rpbrdg-mcp-rag-light/index.json`

### 制約

- index.json はLambdaが毎回フルロードするため、チャンク数の目安上限は1万件程度
- 学習は全量再生成・上書き方式のため、1プロジェクトのみ更新したい場合も全プロジェクトを再処理する

### CodeBuild buildspec

```yaml
version: 0.2
phases:
  install:
    runtime-versions:
      python: 3.12
    commands:
      - pip install -r requirements.txt
  build:
    commands:
      - python scripts/ingest.py
```

---

## RAG利用API

### 使用サービス

| サービス | 役割 |
| --- | --- |
| API Gateway | エンドポイント公開・APIキー認証・スロットリング |
| Lambda | S3からベクトルロード・クエリ処理・類似度検索・レスポンス生成 |
| `rpbrdg-mcp-rag-light` (S3) | ベクトルデータ（index.json）の読み取り |
| OpenAI Embeddings API | クエリのEmbedding生成（text-embedding-3-small） |
| OpenAI Chat API | LLM推論 |

### デプロイ

Lambda・API GatewayはSAMでデプロイする。

### APIエンドポイント

| メソッド | パス | 説明 |
| --- | --- | --- |
| POST | `/query` | RAGクエリを実行し、回答を返す |

### リクエスト / レスポンス

**リクエスト**
```json
{
  "query": "質問文字列"
}
```

**レスポンス**
```json
{
  "answer": "回答文字列",
  "sources": [
    {
      "content": "参照したチャンク",
      "score": 0.92
    }
  ]
}
```

### Lambda 処理フロー

1. リクエストボディから `query` を取得
2. S3から `rpbrdg-mcp-rag-light/index.json` をロード（メモリ上に展開）
3. クエリのEmbeddingを生成（text-embedding-3-small）
4. 全チャンクとのコサイン類似度を計算し、上位3件を取得
5. 取得チャンクをコンテキストとしてLLM（OpenAI Chat API）へプロンプト送信
6. 回答とソースをJSON形式で返却

### APIキー認証

- API Gatewayの**Usage Plan + APIキー**を使用
- 本プロジェクトは検証目的のため、APIキーは1つを使いまわす
- APIキーはSystems Manager Parameter Storeに格納し、呼び出し元が参照して使用する
- 呼び出し元はリクエストヘッダー `x-api-key` にキーを付与

---

## セキュリティ

| 項目 | 方針 |
| --- | --- |
| APIキー | API GatewayのUsage Planで管理。1つのキーを使いまわす（検証目的）。Parameter Storeに格納 |
| IAMロール（CodeBuild） | `rpbrdg-mcp-rag-light-rsc` 読み取り・`rpbrdg-mcp-rag-light` 書き込み・Parameter Store読み取り |
| IAMロール（Lambda） | `rpbrdg-mcp-rag-light` 読み取り・Parameter Store読み取り |
| S3バケット | パブリックアクセスブロック有効。Lambda・CodeBuildからのみアクセス可 |
| 秘密情報 | OpenAI APIキーはParameter Storeに格納 |
