import json
import os
import re

import boto3

RSC_BUCKET = os.environ["RSC_BUCKET"]
VECTOR_BUCKET = os.environ["VECTOR_BUCKET"]

CHUNK_SIZE = 2000  # characters
EMBED_MODEL = "amazon.titan-embed-text-v2:0"
INDEX_KEY = "index.json"
TARGET_EXTENSIONS = (".md", ".txt")

bedrock_runtime = boto3.client("bedrock-runtime")


def list_documents(s3) -> list[str]:
    keys = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=RSC_BUCKET):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith(TARGET_EXTENSIONS):
                keys.append(key)
    return keys


def download_text(s3, key: str) -> str:
    response = s3.get_object(Bucket=RSC_BUCKET, Key=key)
    return response["Body"].read().decode("utf-8")


def split_chunks(text: str) -> list[str]:
    """段落 → 文の順で再帰的に分割し、CHUNK_SIZE 文字以内に収める。"""
    paragraphs = re.split(r"\n{2,}", text.strip())

    units: list[str] = []
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(para) <= CHUNK_SIZE:
            units.append(para)
        else:
            sentences = re.split(r"(?<=[。．.!?！？])\s*|\n", para)
            units.extend(s.strip() for s in sentences if s.strip())

    chunks: list[str] = []
    current: list[str] = []
    current_count = 0

    for unit in units:
        count = len(unit)
        if current and current_count + count > CHUNK_SIZE:
            chunks.append("\n\n".join(current))
            current = []
            current_count = 0
        current.append(unit)
        current_count += count

    if current:
        chunks.append("\n\n".join(current))

    return chunks


def parse_key(key: str) -> tuple[str, str]:
    """S3キーからプロジェクト名とファイル名(拡張子なし)を抽出する。

    期待するフォーマット: <project>/docs/<filename>.<ext>
    """
    parts = key.split("/")
    project = parts[0] if parts else "unknown"
    filename = parts[-1].rsplit(".", 1)[0] if parts else "unknown"
    return project, filename


def embed_texts(texts: list[str]) -> list[list[float]]:
    embeddings: list[list[float]] = []
    for i, text in enumerate(texts):
        response = bedrock_runtime.invoke_model(
            modelId=EMBED_MODEL,
            body=json.dumps({"inputText": text, "dimensions": 1024, "normalize": True}),
        )
        embeddings.append(json.loads(response["body"].read())["embedding"])
        if (i + 1) % 10 == 0:
            print(f"  embedded {i + 1} / {len(texts)} chunks")
    return embeddings


def main() -> None:
    print("starting ingestion pipeline")

    s3 = boto3.client("s3")

    keys = list_documents(s3)
    print(f"found {len(keys)} documents")

    records: list[dict] = []
    for key in keys:
        print(f"processing: {key}")
        text = download_text(s3, key)
        chunks = split_chunks(text)
        project, filename = parse_key(key)

        for i, chunk in enumerate(chunks):
            records.append(
                {
                    "id": f"{project}-{filename}-{i}",
                    "content": chunk,
                    "metadata": {
                        "project": project,
                        "source": key,
                        "chunk_index": i,
                    },
                }
            )

    print(f"total chunks: {len(records)}")

    print("generating embeddings...")
    embeddings = embed_texts([r["content"] for r in records])

    index = [
        {
            "id": r["id"],
            "content": r["content"],
            "embedding": emb,
            "metadata": r["metadata"],
        }
        for r, emb in zip(records, embeddings)
    ]

    print(f"saving index.json to s3://{VECTOR_BUCKET}/{INDEX_KEY}")
    s3.put_object(
        Bucket=VECTOR_BUCKET,
        Key=INDEX_KEY,
        Body=json.dumps(index, ensure_ascii=False).encode("utf-8"),
        ContentType="application/json",
    )

    print("done")


if __name__ == "__main__":
    main()
