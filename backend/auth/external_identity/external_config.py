"""External authentication configuration candidate."""

from dataclasses import dataclass
from pathlib import Path


class ExternalConfigError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ExternalAuthConfig:
    enabled: bool = False
    credential_file: Path | None = None


def build_external_config(
    *,
    enabled=False,
    credential_file=None,
):

    if type(enabled) is not bool:
        raise ExternalConfigError(
            "Invalid activation flag"
        )

    if enabled is False:
        return ExternalAuthConfig()

    if type(credential_file) is not str:
        raise ExternalConfigError(
            "Credential configuration required"
        )

    if not credential_file.strip():
        raise ExternalConfigError(
            "Credential configuration required"
        )

    path = Path(credential_file)

    if not path.is_absolute():
        raise ExternalConfigError(
            "Absolute credential path required"
        )

    if ".." in path.parts:
        raise ExternalConfigError(
            "Invalid credential path"
        )

    return ExternalAuthConfig(
        enabled=True,
        credential_file=path,
    )
