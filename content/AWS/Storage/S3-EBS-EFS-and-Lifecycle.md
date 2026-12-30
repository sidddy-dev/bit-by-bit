---
title: "AWS storage: S3, EBS, EFS and lifecycle"
date: 2026-12-29
tags: aws, storage, s3, ebs, interview
---

A script deletes a folder of customer files from a bucket. Can you get them back? A storage bill doubles although the amount of data barely changed. Where is it going? Both answers depend on knowing how each AWS storage service behaves.

The short answer: **S3** stores whole objects reached over an API, **EBS** is a disk attached to an instance and **EFS** is a shared file system. Versioning protects against mistakes, and lifecycle rules move or remove data as it ages.

## Why it matters

Storage choices affect durability, speed and cost for years. Interviewers ask you to choose between these services and to protect data from people as well as hardware.

This builds on [compute](../Compute/EC2-Auto-Scaling-Spot-and-Graviton.md) and [filesystems](../../Linux/Filesystems-Inodes-and-the-Page-Cache.md).

## The pieces involved

| | S3 | EBS | EFS |
|---|---|---|---|
| Kind | Object | Block | File (NFS) |
| Access | HTTPS API from anywhere allowed | Attached to an instance | Mounted by many clients |
| Scope | Region (most classes) | One availability zone | Region, or one zone |
| Change part of a file | Replace the object | Yes | Yes |
| Good for | Backups, assets, data lakes | Databases, boot disks | Shared files |

**Instance store** is a disk on the host itself: fast, and lost when the instance stops or fails.

```mermaid
flowchart TD
    A{"What do you need?"} -->|"A disk for one server"| E["EBS"]
    A -->|"Same files on many servers"| F["EFS"]
    A -->|"Store and fetch whole objects"| S["S3"]
```

## S3

### How it behaves

- Reads after writes and deletes are **strongly consistent**.
- A "folder" is only a shared key prefix.
- Most classes keep data across at least three zones and are designed for eleven nines of **durability**. Durability is not availability, and neither protects against you deleting it.
- Request rates scale per prefix, to at least 3,500 writes and 5,500 reads a second.
- Use **multipart upload** for large objects.

### Storage classes

| Class | For | Catch |
|---|---|---|
| Standard | Frequent access | Highest storage price |
| Intelligent-Tiering | Unknown access pattern | Small monitoring charge |
| Standard-IA | Rare access, needed at once | Retrieval fee, 30 day minimum |
| One Zone-IA | Data you can rebuild | One zone only |
| Glacier Instant Retrieval | Quarterly access | 90 day minimum |
| Glacier Flexible Retrieval | Archives, minutes to hours | Restore before reading, 90 days |
| Glacier Deep Archive | Long retention | Hours to restore, 180 days |

There is also Express One Zone for very low latency. Small objects can cost more in a colder class, because of per-object charges and minimum sizes. Prices and limits change, so check them.

### Protecting data

- **Versioning:** a delete only adds a delete marker.
- **Object Lock:** prevents deletion for a period.
- **Replication:** copies to another bucket or region. It is not retroactive by default, and it is not a backup by itself.
- **Block Public Access** and least privilege policies.

### Lifecycle rules

Move objects to colder classes, expire them, remove **old versions** and abort **incomplete multipart uploads**. The last two are common causes of hidden cost.

## EBS and EFS

EBS volumes live in one zone. To move one, take a **snapshot**, which is incremental and can be copied between regions, then create a volume from it. `gp3` is the general choice and lets you set IOPS and throughput separately from size; `io2` is for demanding databases.

EFS grows automatically and many machines can mount it at once. It costs more per gigabyte, and workloads with many tiny operations feel network latency.

## Hands-on lab

Goal: delete an object, get it back and stop a second writer overwriting the first.

You need Python 3 and access to install packages. Everything runs in memory with [moto](https://docs.getmoto.org); no AWS account is used.

```bash
LAB=$(mktemp -d)
cd "$LAB"
python3 -m venv venv
./venv/bin/pip install -q moto boto3
cat > s3lab.py <<'EOF'
import os
os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1")

import boto3
from botocore.exceptions import ClientError
from moto import mock_aws

with mock_aws():
    s3 = boto3.client("s3")
    s3.create_bucket(Bucket="lab")
    s3.put_bucket_versioning(Bucket="lab", VersioningConfiguration={"Status": "Enabled"})

    def read(**extra):
        try:
            return s3.get_object(Bucket="lab", Key="report", **extra)["Body"].read().decode()
        except ClientError as error:
            return error.response["Error"]["Code"]

    first = s3.put_object(Bucket="lab", Key="report", Body=b"version one")["VersionId"]
    s3.put_object(Bucket="lab", Key="report", Body=b"version two")
    print("current:      ", read())

    marker = s3.delete_object(Bucket="lab", Key="report")["VersionId"]
    print("after delete: ", read())
    listing = s3.list_object_versions(Bucket="lab")
    print("still stored: ", len(listing["Versions"]), "versions,", len(listing["DeleteMarkers"]), "delete marker")
    print("oldest:       ", read(VersionId=first))

    s3.delete_object(Bucket="lab", Key="report", VersionId=marker)
    print("marker removed:", read())

    for writer in ("A", "B"):
        try:
            s3.put_object(Bucket="lab", Key="lock", Body=writer.encode(), IfNoneMatch="*")
            print("writer", writer, "created the object")
        except ClientError as error:
            print("writer", writer, "refused:", error.response["Error"]["Code"])
EOF
./venv/bin/python s3lab.py
```

Expected: the object reads `version two`, then `NoSuchKey` after the delete, although both versions remain. Removing the delete marker brings it back. Writer B is refused with `PreconditionFailed`.

### Break it

- Turn off the versioning line and repeat the delete.
- Delete a specific version ID and try to recover it.
- Remove `IfNoneMatch` and see which writer's content survives.

### Clean up

```bash
cd /
rm -rf "$LAB"
```

## Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| `AccessDenied` | Identity, bucket policy, key policy or block setting | Each layer |
| `503 Slow Down` | Request rate rising fast on a prefix | Back off, spread keys |
| Bill grows without new data | Old versions, unfinished uploads | Storage Lens, lifecycle |
| Cannot attach a volume | Different zone | Volume and instance zones |
| Slow disk | Volume or instance limit reached | IOPS and throughput metrics |

## Production notes

- Turn on versioning for important buckets, with a rule to expire old versions.
- Keep backups in another account, so one stolen credential cannot delete both.
- Test restores and time them.
- Encrypt, and control who can use the key.

## Interview questions

### Basic

1. Object, block or file storage?
2. What does versioning do?

### Intermediate

3. Durability or availability?
4. How do you move an EBS volume to another zone?

### Senior and staff

5. Design backup that survives a compromised account.
6. How would you cut a large S3 bill?

### Scenario

7. Someone deleted a prefix in a versioned bucket. Recover it.

## Answer outlines

### 1. Kinds

Objects over an API, raw blocks for a file system, and shared files over a protocol.

### 2. Versioning

Keeps earlier versions; deletes add markers.

### 3. Difference

Whether data is lost against whether you can reach it now.

### 4. Volume

Snapshot, then create a volume in the other zone.

### 5. Backup

Separate account, immutable retention with Object Lock, separate keys, limited rights and restore tests.

### 6. Bill

Break down by class, version and request; expire old versions and partial uploads; tier by access data; watch small objects and transfer.

### 7. Recover

Stop the script, list delete markers for the prefix, remove them in a controlled batch and verify. Versions removed by ID are gone unless backed up elsewhere.

## Quick recall

- Object, block, file.
- EBS is zonal.
- Versioning turns deletes into markers.
- Durability is not backup.
- Expire old versions.

Review these after 1, 3, 7, 21 and 60 days:

1. What consistency does S3 give?
2. Which classes have minimum durations?
3. How do you restore a deleted object?
4. When is EFS right?
5. Two hidden S3 costs?

## Wrapping up and further reading

For any data ask who can destroy it, how you would get it back and what it costs to keep.

Further reading:

- [AWS: S3 storage classes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html)
- [AWS: S3 versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html)
- [AWS: EBS volume types](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-volume-types.html)
- [AWS: how Amazon EFS works](https://docs.aws.amazon.com/efs/latest/ug/how-it-works.html)
