import json

import boto3

from app.core.config import settings


def main() -> None:
    client = boto3.client(
        "sqs",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
    )

    common_attributes = {
        "MessageRetentionPeriod": "1209600",
        "ReceiveMessageWaitTimeSeconds": "20",
        "SqsManagedSseEnabled": "true",
    }

    tags = {
        "Project": "CognexaAI",
        "Purpose": "DocumentIngestion",
        "Environment": settings.ENVIRONMENT,
    }

    # Create the Dead Letter Queue first.
    dlq_response = client.create_queue(
        QueueName="cognexa-document-ingestion-dlq",
        Attributes=common_attributes,
        tags=tags,
    )

    dlq_url = dlq_response["QueueUrl"]

    dlq_attributes = client.get_queue_attributes(
        QueueUrl=dlq_url,
        AttributeNames=["QueueArn"],
    )

    dlq_arn = dlq_attributes["Attributes"]["QueueArn"]

    # Configure the main queue to use the DLQ.
    redrive_policy = {
        "deadLetterTargetArn": dlq_arn,
        "maxReceiveCount": "5",
    }

    main_attributes = {
        **common_attributes,
        "VisibilityTimeout": str(settings.sqs_visibility_timeout_seconds),
        "RedrivePolicy": json.dumps(redrive_policy),
    }

    main_response = client.create_queue(
        QueueName="cognexa-document-ingestion",
        Attributes=main_attributes,
        tags=tags,
    )

    main_url = main_response["QueueUrl"]

    print("\nCognexa AI SQS queues configured successfully.")
    print(f"AWS region: {settings.aws_region}")
    print(f"Main queue URL: {main_url}")
    print(f"DLQ URL: {dlq_url}")
    print(f"DLQ ARN: {dlq_arn}")

if __name__ == "__main__":
    main()