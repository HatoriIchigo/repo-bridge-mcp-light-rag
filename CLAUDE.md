# repo-bridge-mcp-rag-light

## 概要

リモートにRAGを構築し、MCPから利用するツール。

## ディレクトリ構成

| パス | 説明 |
| -- | -- |
| docs/design.md | 設計書 |
| learning/infra/template.yaml | 学習用のインフラを構築するCloudFormationテンプレート |
| learning/scripts/ingest.py | ドキュメント取り込み・Embedding生成スクリプト |
| learning/buildspec.yml | CodeBuild buildspec |
| using/infra/template.yaml | RAG利用側のインフラを構築するCloudFormationテンプレート（Lambda・API Gateway） |
| using/mcp_config.json | MCP設定ファイル例 |

## 応答原則

- 回答は日本語とする