"""Desktop OAuth credentials with loopback + PKCE and safe token storage."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .errors import AuthorizationError, CredentialsMissingError


YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_READONLY_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"


@dataclass(frozen=True)
class CredentialPaths:
    client_secrets: Path
    token_file: Path

    @classmethod
    def from_env(cls, project_root: str | Path | None = None) -> "CredentialPaths":
        root = Path(project_root or Path(__file__).resolve().parents[1])
        client = Path(os.environ.get("SPECTRA_YOUTUBE_CLIENT_SECRETS", root / "data" / "credentials" / "youtube_client.json"))
        token = Path(os.environ.get("SPECTRA_YOUTUBE_TOKEN_FILE", root / "data" / "tokens" / "youtube.json"))
        return cls(client.expanduser().resolve(), token.expanduser().resolve())


def credentials_files_available(paths: CredentialPaths | None = None) -> bool:
    selected = paths or CredentialPaths.from_env()
    if not selected.token_file.is_file():
        return False
    try:
        data = json.loads(selected.token_file.read_text(encoding="utf-8"))
        return isinstance(data, dict) and bool(data.get("refresh_token") or data.get("access_token"))
    except (OSError, ValueError, json.JSONDecodeError):
        return False


def _save_token(credentials, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(credentials.to_json(), encoding="utf-8")
    os.replace(temporary, path)


def authorize_youtube(
    paths: CredentialPaths | None = None,
    *,
    include_readonly: bool = False,
    open_browser: bool = True,
):
    selected = paths or CredentialPaths.from_env()
    if not selected.client_secrets.is_file():
        raise CredentialsMissingError(
            f"YouTube client secrets are missing: {selected.client_secrets}",
            user_action="SPECTRA_YOUTUBE_CLIENT_SECRETSまたはdata/credentials/youtube_client.jsonを設定してください。",
        )
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as error:
        raise AuthorizationError(
            "google-auth-oauthlib is not installed",
            user_action="requirements.txtのGoogle OAuth依存をインストールしてください。",
        ) from error
    scopes = [YOUTUBE_UPLOAD_SCOPE]
    if include_readonly:
        scopes.append(YOUTUBE_READONLY_SCOPE)
    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(selected.client_secrets), scopes=scopes, autogenerate_code_verifier=True
        )
        credentials = flow.run_local_server(
            host="127.0.0.1", port=0, open_browser=open_browser, authorization_prompt_message="{url}"
        )
        _save_token(credentials, selected.token_file)
        return credentials
    except Exception as error:
        raise AuthorizationError("YouTube OAuth authorization failed", user_action="ブラウザ認証を再実行してください。") from error


def load_youtube_credentials(
    paths: CredentialPaths | None = None,
    *,
    include_readonly: bool = False,
    authorize_if_missing: bool = False,
):
    selected = paths or CredentialPaths.from_env()
    scopes = [YOUTUBE_UPLOAD_SCOPE]
    if include_readonly:
        scopes.append(YOUTUBE_READONLY_SCOPE)
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as error:
        raise AuthorizationError(
            "Google authentication dependencies are not installed",
            user_action="requirements.txtのGoogle依存をインストールしてください。",
        ) from error
    credentials = None
    if selected.token_file.is_file():
        try:
            credentials = Credentials.from_authorized_user_file(str(selected.token_file), scopes=scopes)
        except (OSError, ValueError) as error:
            raise AuthorizationError("YouTube token file is invalid") from error
    if credentials and credentials.valid:
        return credentials
    if credentials and credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
            _save_token(credentials, selected.token_file)
            return credentials
        except Exception as error:
            raise AuthorizationError("YouTube token refresh failed", user_action="authを再実行してください。") from error
    if authorize_if_missing:
        return authorize_youtube(selected, include_readonly=include_readonly)
    raise CredentialsMissingError(
        "YouTube credentials are not available",
        user_action="python upload.py auth を実行してください。",
    )


def refresh_if_needed(credentials, request=None):
    """Small dependency-free seam used by tests and by credential adapters."""
    if getattr(credentials, "expired", False) and getattr(credentials, "refresh_token", None):
        credentials.refresh(request)
    return credentials
