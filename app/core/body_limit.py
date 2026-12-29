from fastapi.responses import JSONResponse

# room for a 5 MB photo and the form data around it. Library sync has its own, lower limit
MAX_REQUEST_BYTES = 6 * 1024 * 1024


class BodySizeLimit:
    """Refuses a request whose body is over the limit, before any route reads it."""

    def __init__(self, app, max_bytes: int = MAX_REQUEST_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            return await self._refuse(scope, receive, send)

        # the header can be missing, so the bytes are counted as they arrive too
        body = bytearray()
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            more = message.get("more_body", False)
            if len(body) > self.max_bytes:
                return await self._refuse(scope, receive, send)

        sent = False

        async def replay():
            # hands the body already read to the app
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)

    async def _refuse(self, scope, receive, send):
        response = JSONResponse(
            {"error": {"code": "payload_too_large", "message": "payload_too_large"}}, status_code=413
        )
        await response(scope, receive, send)
