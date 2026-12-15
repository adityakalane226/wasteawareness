"""
AWS Resource Cleanup Script
---------------------------
Safely tears down deployed AWS resources after your hackathon/assessment
to guarantee $0.00 ongoing charges.
"""

import os
import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

load_dotenv()

REGION = os.getenv("AWS_REGION", "us-east-2")
PHOTO_BUCKET = os.getenv("S3_BUCKET_NAME", "waste-to-awareness-aditya-2026")
UI_BUCKET = f"waste-to-awareness-ui-{os.getenv('AWS_ACCOUNT_SUFFIX', 'aditya-2026')}"
ROLE_NAME = "waste-awareness-lambda-role"
FUNCTION_NAME = "waste-awareness-api"
API_NAME = "waste-awareness-http-api"
SNS_TOPIC_NAME = "waste-awareness-alerts"


def empty_and_delete_bucket(s3_client, bucket_name: str, delete_bucket: bool = True):
    try:
        s3_client.head_bucket(Bucket=bucket_name)
    except ClientError:
        print(f"[SKIP] Bucket '{bucket_name}' not found.")
        return

    paginator = s3_client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket_name):
        objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
        if objects:
            s3_client.delete_objects(Bucket=bucket_name, Delete={"Objects": objects})
    if delete_bucket:
        s3_client.delete_bucket(Bucket=bucket_name)
        print(f"[DELETED] S3 Bucket: {bucket_name}")
    else:
        print(f"[EMPTIED] S3 Bucket: {bucket_name}")


def main():
    lam = boto3.client("lambda", region_name=REGION)
    apigw = boto3.client("apigatewayv2", region_name=REGION)
    iam = boto3.client("iam", region_name=REGION)
    sns = boto3.client("sns", region_name=REGION)
    s3 = boto3.client("s3", region_name=REGION)

    # 1. Delete API Gateway HTTP APIs matching API_NAME
    for api in apigw.get_apis().get("Items", []):
        if api.get("Name") == API_NAME:
            apigw.delete_api(ApiId=api["ApiId"])
            print(f"[DELETED] API Gateway: {api['ApiId']}")

    # 2. Delete Lambda Function
    try:
        lam.delete_function(FunctionName=FUNCTION_NAME)
        print(f"[DELETED] Lambda Function: {FUNCTION_NAME}")
    except ClientError:
        print(f"[SKIP] Lambda Function '{FUNCTION_NAME}' not found.")

    # 3. Delete IAM Role & Policies
    try:
        for pol in iam.list_attached_role_policies(RoleName=ROLE_NAME).get("AttachedPolicies", []):
            iam.detach_role_policy(RoleName=ROLE_NAME, PolicyArn=pol["PolicyArn"])
        for name in iam.list_role_policies(RoleName=ROLE_NAME).get("PolicyNames", []):
            iam.delete_role_policy(RoleName=ROLE_NAME, PolicyName=name)
        iam.delete_role(RoleName=ROLE_NAME)
        print(f"[DELETED] IAM Role: {ROLE_NAME}")
    except ClientError:
        print(f"[SKIP] IAM Role '{ROLE_NAME}' not found.")

    # 4. Delete SNS Topic
    for topic in sns.list_topics().get("Topics", []):
        if topic["TopicArn"].endswith(f":{SNS_TOPIC_NAME}"):
            sns.delete_topic(TopicArn=topic["TopicArn"])
            print(f"[DELETED] SNS Topic: {topic['TopicArn']}")

    # 5. Delete UI S3 Bucket and empty photo bucket
    empty_and_delete_bucket(s3, UI_BUCKET, delete_bucket=True)
    empty_and_delete_bucket(s3, PHOTO_BUCKET, delete_bucket=False)
    print("\nCleanup complete! Ongoing AWS compute/hosting cost: $0.00")


if __name__ == "__main__":
    main()
