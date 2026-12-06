"""Public exports for hirest_integrations."""

from .contracts import (
    CursorExpiredError,
    IncrementalSyncBatch,
    IntegrationAuthError,
    IntegrationError,
    IntegrationProvider,
    NormalizedMessage,
    OAuthTokens,
    ProviderName,
    ProviderRateLimitError,
)
from .crypto import TokenCipher, generate_pkce_pair
from .google_adapter import GOOGLE_GMAIL_SCOPES, GoogleGmailAdapter
from .microsoft_adapter import MICROSOFT_OUTLOOK_SCOPES, MicrosoftOutlookAdapter
from .sanitizer import (
    extract_safe_links,
    is_recruitment_relevant,
    is_safe_external_url,
    sanitize_email_html,
)

__all__ = [
    "GOOGLE_GMAIL_SCOPES",
    "MICROSOFT_OUTLOOK_SCOPES",
    "CursorExpiredError",
    "GoogleGmailAdapter",
    "IncrementalSyncBatch",
    "IntegrationAuthError",
    "IntegrationError",
    "IntegrationProvider",
    "MicrosoftOutlookAdapter",
    "NormalizedMessage",
    "OAuthTokens",
    "ProviderName",
    "ProviderRateLimitError",
    "TokenCipher",
    "extract_safe_links",
    "generate_pkce_pair",
    "is_recruitment_relevant",
    "is_safe_external_url",
    "sanitize_email_html",
]

