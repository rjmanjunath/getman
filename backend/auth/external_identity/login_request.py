"""GETMAN source-specific login request candidate."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class LoginRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    source: Literal["LOCAL", "DATA_LOGGER", "AUTO"]

    username: str = Field(
        min_length=1,
        max_length=100,
    )

    password: str = Field(
        min_length=1,
        max_length=180,
        repr=False,
    )

    @model_validator(mode="after")
    def validate_credentials(self):

        if not self.username.strip():
            raise ValueError("Invalid credentials")

        try:
            self.username.encode("utf-8")
            size = len(self.password.encode("utf-8"))

        except UnicodeError:
            raise ValueError(
                "Invalid credentials"
            ) from None

        limit = (
            72 if self.source == "LOCAL" else 180
        )

        if not 1 <= size <= limit:
            raise ValueError("Invalid credentials")

        return self
