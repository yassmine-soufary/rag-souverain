"""HTTP request size protection for the RAG API."""

from starlette.responses import JSONResponse

from rag.config import (
    MAX_QUERY_BODY_BYTES,
    MAX_INDEX_BODY_BYTES,
)


class RequestBodyLimitMiddleware:
    """Enforce request body limits before application processing."""

    def __init__(self, app):

        self.app = app

    @staticmethod
    def get_limit(scope):

        method = scope.get("method", "")

        path = scope.get("path", "").rstrip("/")

        if method == "POST" and path == "/rag/query":

            return MAX_QUERY_BODY_BYTES

        if (
            method == "PUT"
            and path.startswith("/internal/documents/")
        ):

            return MAX_INDEX_BODY_BYTES

        return MAX_QUERY_BODY_BYTES

    @staticmethod
    async def reject(
        scope,
        receive,
        send,
        status_code,
        code,
        message,
    ):

        response = JSONResponse(
            status_code=status_code,
            content={
                "detail": {
                    "code": code,
                    "message": message,
                }
            },
        )

        await response(scope, receive, send)

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":

            await self.app(scope, receive, send)

            return

        limit = self.get_limit(scope)

        content_lengths = [
            value
            for name, value in scope.get("headers", [])
            if name.lower() == b"content-length"
        ]

        if content_lengths:

            try:

                if len(content_lengths) != 1:

                    raise ValueError("Duplicate Content-Length")

                raw_length = content_lengths[0]

                if not raw_length.isdigit():

                    raise ValueError("Invalid Content-Length")

                declared_length = int(raw_length)

            except ValueError:

                await self.reject(
                    scope,
                    receive,
                    send,
                    400,
                    "INVALID_CONTENT_LENGTH",
                    "Invalid request content length.",
                )

                return

            if declared_length > limit:

                await self.reject(
                    scope,
                    receive,
                    send,
                    413,
                    "REQUEST_TOO_LARGE",
                    "The request exceeds the configured size limit.",
                )

                return

        body = bytearray()

        while True:

            message = await receive()

            if message["type"] == "http.disconnect":

                return

            if message["type"] != "http.request":

                continue

            chunk = message.get("body", b"")

            if len(body) + len(chunk) > limit:

                await self.reject(
                    scope,
                    receive,
                    send,
                    413,
                    "REQUEST_TOO_LARGE",
                    "The request exceeds the configured size limit.",
                )

                return

            body.extend(chunk)

            if not message.get("more_body", False):

                break

        if content_lengths and len(body) != declared_length:

            await self.reject(
                scope,
                receive,
                send,
                400,
                "INVALID_CONTENT_LENGTH",
                "Invalid request content length.",
            )

            return

        buffered_body = bytes(body)

        del body

        delivered = False

        async def replay_receive():

            nonlocal delivered

            if not delivered:

                delivered = True

                return {
                    "type": "http.request",
                    "body": buffered_body,
                    "more_body": False,
                }

            return await receive()

        await self.app(
            scope,
            replay_receive,
            send,
        )


import logging

logger = logging.getLogger(__name__)


class UnexpectedErrorMiddleware:
    """Return sanitized responses for unexpected HTTP errors."""

    def __init__(self, app):

        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":

            await self.app(scope, receive, send)

            return

        response_started = False

        async def tracked_send(message):

            nonlocal response_started

            if message["type"] == "http.response.start":

                response_started = True

            await send(message)

        try:

            await self.app(
                scope,
                receive,
                tracked_send,
            )

        except Exception:

            logger.error(
                "Unexpected HTTP application failure"
            )

            if response_started:

                raise

            response = JSONResponse(
                status_code=500,
                content={
                    "detail": {
                        "code": "INTERNAL_ERROR",
                        "message": "An internal RAG operation failed.",
                    }
                },
            )

            await response(
                scope,
                receive,
                send,
            )
