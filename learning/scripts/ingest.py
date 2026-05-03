import json
import os
import re

import boto3
import tiktoken
from openai import OpenAI

RSC_BUCKET = os.environ["RSC_BUCKET"]
VECTOR_BUCKET = os.environ["VECTOR_BUCKET"]
SSM_OPENAI_KEY = os.environ["SSM_OPENAI_KEY"]

CHUNK_SIZE = 1000
BATCH_SIZE = 100
EMBED_MODEL = "text-embedding-3-small"
INDEX_KEY = "index.json"
TARGET_EXTENSIONS = (".md", ".txt")


def get_openai_api_key() -> str:
    ssm = boto3.client("ssm")
    response = ssm.get_parameter(Name=SSM_OPENAI_KEY, WithDecryption=True)
    return response["Parameter"]["Value"]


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


def split_chunks(text: str, enc: tiktoken.Encoding) -> list[str]:
    """段落 → 文の順で再帰的に分割し、CHUNK_SIZE トークン以内に収める。"""
    paragraphs = re.split(r"\n{2,}", text.strip())

    # 段落がCHUNK_SIZEを超える場合は文単位に分解してフラット化
    units: list[str] = []
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(enc.encode(para)) <= CHUNK_SIZE:
            units.append(para)
        else:
            sentences = re.split(r"(?<=[。．.!?！？])\s*|\n", para)
            units.extend(s.strip() for s in sentences if s.strip())

    chunks: list[str] = []
    current: list[str] = []
    current_count = 0

    for unit in units:
        count = len(enc.encode(unit))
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


def embed_batches(client: OpenAI, texts: list[str]) -> list[list[float]]:
    embeddings: list[list[float]] = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        response = client.embeddings.create(model=EMBED_MODEL, input=batch)
        embeddings.extend(item.embedding for item in response.data)
        print(f"  embedded {i + len(batch)} / {len(texts)} chunks")
    return embeddings


def main() -> None:
    print("starting ingestion pipeline")

    api_key = get_openai_api_key()
    openai_client = OpenAI(api_key=api_key)
    s3 = boto3.client("s3")
    enc = tiktoken.encoding_for_model(EMBED_MODEL)

    keys = list_documents(s3)
    print(f"found {len(keys)} documents")

    records: list[dict] = []
    for key in keys:
        print(f"processing: {key}")
        text = download_text(s3, key)
        chunks = split_chunks(text, enc)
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
    embeddings = embed_batches(openai_client, [r["content"] for r in records])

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
