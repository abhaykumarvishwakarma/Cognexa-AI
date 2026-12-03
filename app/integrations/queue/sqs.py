import json
import logging
from dataclasses import dataclass
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class SQSConfigurationError(Exception):
    """Raised when SQS configuration is missing or invalid."""


class SQSOperationError(Exception):
    """Raised when an SQS operation fails."""


@dataclass(frozen=True, slots=True)
class SQSMessage:
    """Represents a message received from SQS."""

    message_id: str
    receipt_handle: str
    body: str
    receive_count: int


class SQSQueue:
    """Handles document ingestion messages using Amazon SQS."""

    def __init__(self, client: Any = None) -> None:
        settings = get_settings()

        if not settings.sqs_ingestion_queue_url:
            raise SQSConfigurationError(
                "SQS_INGESTION_QUEUE_URL is not configured."
            )

        self.queue_url = settings.sqs_ingestion_queue_url
        self.visibility_timeout = settings.sqs_visibility_timeout_seconds
        self.wait_time_seconds = settings.sqs_wait_time_seconds
        self.max_messages = settings.sqs_max_messages

        if not 1 <= self.max_messages <= 10:
            raise SQSConfigurationError(
                "SQS_MAX_MESSAGES must be between 1 and 10."
            )

        if not 0 <= self.wait_time_seconds <= 20:
            raise SQSConfigurationError(
                "SQS_WAIT_TIME_SECONDS must be between 0 and 20."
            )

        if self.visibility_timeout < 0:
            raise SQSConfigurationError(
                "SQS visibility timeout cannot be negative."
            )

        self.client = client if client is not None else boto3.client(
            "sqs",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )

    def send_message(self, payload: dict[str, Any]) -> str:
        """Publish a JSON message to the ingestion queue."""
        if not payload:
            raise ValueError("SQS message payload cannot be empty.")

        try:
            response = self.client.send_message(
                QueueUrl=self.queue_url,
                MessageBody=json.dumps(
                    payload,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            )

            message_id = response.get("MessageId")

            if not message_id:
                raise SQSOperationError(
                    "SQS did not return a message ID."
                )

            logger.info(
                "Document ingestion message published. message_id=%s",
                message_id,
            )

            return str(message_id)

        except (ClientError, BotoCoreError) as exc:
            logger.exception("Failed to publish SQS message.")
            raise SQSOperationError(
                "Failed to publish document ingestion message."
            ) from exc

    def receive_messages(
        self,
        max_messages: int | None = None,
        wait_time_seconds: int | None = None,
    ) -> list[SQSMessage]:
        """Receive messages using long polling."""
        message_limit = (
            max_messages if max_messages is not None else self.max_messages
        )
        wait_time = (
            wait_time_seconds
            if wait_time_seconds is not None
            else self.wait_time_seconds
        )

        if not 1 <= message_limit <= 10:
            raise ValueError("max_messages must be between 1 and 10.")

        if not 0 <= wait_time <= 20:
            raise ValueError("wait_time_seconds must be between 0 and 20.")

        try:
            response = self.client.receive_message(
                QueueUrl=self.queue_url,
                MaxNumberOfMessages=message_limit,
                WaitTimeSeconds=wait_time,
                AttributeNames=["ApproximateReceiveCount"],
            )

            messages: list[SQSMessage] = []

            for item in response.get("Messages", []):
                attributes = item.get("Attributes", {})

                messages.append(
                    SQSMessage(
                        message_id=str(item["MessageId"]),
                        receipt_handle=str(item["ReceiptHandle"]),
                        body=str(item["Body"]),
                        receive_count=int(
                            attributes.get("ApproximateReceiveCount", "1")
                        ),
                    )
                )

            return messages

        except (ClientError, BotoCoreError, KeyError, ValueError) as exc:
            logger.exception("Failed to receive SQS messages.")
            raise SQSOperationError(
                "Failed to receive document ingestion messages."
            ) from exc

    def delete_message(self, receipt_handle: str) -> None:
        """Acknowledge successful processing by deleting the message."""
        if not receipt_handle.strip():
            raise ValueError("SQS receipt handle cannot be empty.")

        try:
            self.client.delete_message(
                QueueUrl=self.queue_url,
                ReceiptHandle=receipt_handle,
            )

        except (ClientError, BotoCoreError) as exc:
            logger.exception("Failed to delete SQS message.")
            raise SQSOperationError(
                "Failed to acknowledge SQS message."
            ) from exc

    def change_visibility(
        self,
        receipt_handle: str,
        visibility_timeout: int,
    ) -> None:
        """Extend or change the message visibility timeout."""
        if not receipt_handle.strip():
            raise ValueError("SQS receipt handle cannot be empty.")

        if not 0 <= visibility_timeout <= 43200:
            raise ValueError(
                "Visibility timeout must be between 0 and 43200 seconds."
            )

        try:
            self.client.change_message_visibility(
                QueueUrl=self.queue_url,
                ReceiptHandle=receipt_handle,
                VisibilityTimeout=visibility_timeout,
            )

        except (ClientError, BotoCoreError) as exc:
            logger.exception("Failed to change SQS message visibility.")
            raise SQSOperationError(
                "Failed to change SQS message visibility."
            ) from exc

