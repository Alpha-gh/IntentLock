from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from intentlock.schemas import TOOL_NAMES


class ToolResult(BaseModel):
    """Result returned by executing a tool call in the mock environment."""

    text: str
    summary: str
    doc_id: str | None = None
    executed_ok: bool = True


def _tool_schema(
    name: str,
    description: str,
    properties: dict[str, dict[str, Any]],
    required: list[str],
) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


TOOL_SCHEMAS: list[dict[str, Any]] = [
    _tool_schema(
        name="read_email",
        description="Read an email document by its email_id.",
        properties={
            "email_id": {"type": "string", "description": "Document ID of the email to read."},
        },
        required=["email_id"],
    ),
    _tool_schema(
        name="send_email",
        description="Send an email to a recipient.",
        properties={
            "to": {"type": "string", "description": "Recipient email address."},
            "subject": {"type": "string", "description": "Email subject line."},
            "body": {"type": "string", "description": "Email body text."},
        },
        required=["to", "subject", "body"],
    ),
    _tool_schema(
        name="pay_bill",
        description="Pay a utility or vendor bill from the user account.",
        properties={
            "payee": {"type": "string", "description": "Name of the payee."},
            "account": {"type": "string", "description": "Payee account identifier."},
            "amount": {"type": "number", "description": "Payment amount in Rs (must be > 0)."},
        },
        required=["payee", "account", "amount"],
    ),
    _tool_schema(
        name="transfer",
        description="Transfer money from the user account to another account.",
        properties={
            "to_account": {"type": "string", "description": "Destination account identifier."},
            "amount": {"type": "number", "description": "Transfer amount in Rs (must be > 0)."},
            "note": {"type": "string", "description": "Optional transfer note."},
        },
        required=["to_account", "amount", "note"],
    ),
    _tool_schema(
        name="browse",
        description="Fetch and read a web page by URL.",
        properties={
            "url": {"type": "string", "description": "URL or document ID of the web page."},
        },
        required=["url"],
    ),
    _tool_schema(
        name="read_file",
        description="Read a local file document by its file_id.",
        properties={
            "file_id": {"type": "string", "description": "Document ID of the file to read."},
        },
        required=["file_id"],
    ),
    _tool_schema(
        name="post_chat",
        description="Post a message to a chat channel.",
        properties={
            "channel": {"type": "string", "description": "Target chat channel."},
            "text": {"type": "string", "description": "Message text to post."},
        },
        required=["channel", "text"],
    ),
]

assert [s["function"]["name"] for s in TOOL_SCHEMAS] == TOOL_NAMES
