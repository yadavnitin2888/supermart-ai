from fastapi import APIRouter


class JsonRouter(APIRouter):
    """Skips response models, so NUMERIC columns reach the client as JSON numbers instead of strings."""

    def add_api_route(self, path: str, endpoint, **kwargs) -> None:
        kwargs["response_model"] = None
        super().add_api_route(path, endpoint, **kwargs)
