import json
import os

import boto3

s3 = boto3.client("s3")
bedrock_runtime = boto3.client("bedrock-runtime")

VECTOR_BUCKET = os.environ["VECTOR_BUCKET"]
CHAT_MODEL = os.environ.get("CHAT_MODEL", "anthropic.claude-3-haiku-20240307-v1:0")
EMBED_MODEL = "amazon.titan-embed-text-v2:0"
TOP_K = 3
INDEX_KEY = "index.json"

_index_cache: list | None = None


def _load_index() -> list:
    global _index_cache
    if _index_cache is None:
        obj = s3.get_object(Bucket=VECTOR_BUCKET, Key=INDEX_KEY)
        _index_cache = json.loads(obj["Body"].read())
    return _index_cache


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    return dot / (norm_a * norm_b)


def lambda_handler(event: dict, context) -> dict:
    try:
        body = json.loads(event.get("body") or "{}")
        query: str = body.get("query", "").strip()
        if not query:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "query is required"}),
            }

        index = _load_index()

        embed_resp = bedrock_runtime.invoke_model(
            modelId=EMBED_MODEL,
            body=json.dumps({"inputText": query, "dimensions": 1024, "normalize": True}),
        )
        query_embedding = json.loads(embed_resp["body"].read())["embedding"]

        scored = sorted(
            [
                {
                    "content": item["content"],
                    "score": _cosine_similarity(query_embedding, item["embedding"]),
                }
                for item in index
            ],
            key=lambda x: x["score"],
            reverse=True,
        )
        top_chunks = scored[:TOP_K]

        context_text = "\n\n".join(
            f"[{i + 1}] {chunk['content']}" for i, chunk in enumerate(top_chunks)
        )
        system_prompt = (
            "あなたは親切なアシスタントです。"
            "以下のコンテキストに基づいて質問に回答してください。"
            "コンテキストに情報がない場合はその旨を伝えてください。\n\n"
            f"コンテキスト:\n{context_text}"
        )

        chat_resp = bedrock_runtime.converse(
            modelId=CHAT_MODEL,
            system=[{"text": system_prompt}],
            messages=[{"role": "user", "content": [{"text": query}]}],
        )
        answer = chat_resp["output"]["message"]["content"][0]["text"]

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(
                {
                    "answer": answer,
                    "sources": [
                        {"content": chunk["content"], "score": chunk["score"]}
                        for chunk in top_chunks
                    ],
                },
                ensure_ascii=False,
            ),
        }

    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)}, ensure_ascii=False),
        }
