
# Message Feedback API

## Overview

The feedback API allows authenticated users to submit, update, and retrieve feedback for assistant messages in their conversations.

Each assistant message can have one feedback record.

## Authentication

Both endpoints require a valid JWT access token.

Include the token in the request header:

```http
Authorization: Bearer <access_token>
```

## Endpoints

### 1. Submit or Update Feedback

**POST**

```text
/api/v1/conversations/{conversation_id}/messages/{message_id}/feedback
```

Submits new feedback or updates existing feedback for an assistant message.

#### Request body

```json
{
  "rating": "positive",
  "comment": "Very helpful answer."
}
```

| Field | Type | Required | Validation |
|---|---|---|---|
| rating | string | Yes | `positive` or `negative` |
| comment | string or null | No | Maximum 1000 characters |

#### Successful response

HTTP `201 Created`

```json
{
  "id": "feedback-uuid",
  "message_id": "message-uuid",
  "rating": "positive",
  "comment": "Very helpful answer.",
  "created_at": "2026-12-15T10:00:00Z",
  "updated_at": "2026-12-15T10:00:00Z"
}
```

The same endpoint updates an existing feedback record rather than creating a duplicate.

### 2. Retrieve Feedback

**GET**

```text
/api/v1/conversations/{conversation_id}/messages/{message_id}/feedback
```

Retrieves feedback associated with an assistant message.

#### Successful response

HTTP `200 OK`

Returns the feedback response object described above.

## Validation and Error Responses

| HTTP status | Condition |
|---|---|
| 401 Unauthorized | Missing or invalid authentication |
| 404 Not Found | Conversation or message not found or not owned by the user; feedback does not exist |
| 422 Unprocessable Entity | Invalid rating, invalid request body, or feedback requested for a user message |

## Business Rules

1. Only authenticated users can access feedback endpoints.
2. Users can only submit or retrieve feedback for messages in their own conversations.
3. Feedback is accepted only for assistant messages.
4. Ratings are restricted to `positive` and `negative`.
5. Comments are optional and limited to 1000 characters.
6. Each assistant message can have only one feedback record.
7. Submitting feedback again updates the existing record.
8. Feedback is deleted automatically when its associated message is deleted.

## Database Design

Table: `message_feedback`

| Column | Type | Description |
|---|---|---|
| id | UUID | Primary key |
| message_id | UUID | Foreign key to `messages.id`, unique |
| rating | VARCHAR(10) | Positive or negative |
| comment | TEXT | Optional user comment |
| created_at | TIMESTAMP | Record creation time |
| updated_at | TIMESTAMP | Last update time |

The `message_id` foreign key uses `ON DELETE CASCADE`.

A database check constraint restricts ratings to `positive` and `negative`.

## Example cURL Request

```bash
curl -X POST \
  "http://localhost:8000/api/v1/conversations/{conversation_id}/messages/{message_id}/feedback" \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "rating": "positive",
    "comment": "Very helpful answer."
  }'
```
