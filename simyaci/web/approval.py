import uuid

class ApprovalManager:
    def __init__(self):
        self._requests: dict[str, dict] = {}

    def create_request(self, command: str, reason: str) -> str:
        req_id = uuid.uuid4().hex[:8]
        self._requests[req_id] = {
            "request_id": req_id,
            "command": command,
            "reason": reason,
            "status": "pending",
        }
        return req_id

    def resolve(self, request_id: str, approved: bool) -> bool:
        req = self._requests.get(request_id)
        if not req:
            return False
        req["status"] = "approved" if approved else "rejected"
        return True

    def get_status(self, request_id: str) -> str | None:
        req = self._requests.get(request_id)
        return req["status"] if req else None

    def list_pending(self) -> list[dict]:
        return [r for r in self._requests.values() if r["status"] == "pending"]
