"""Typed errors shared by allSkill core services."""


class AllSkillError(Exception):
    """Base error for expected allSkill runtime failures."""


class ValidationError(AllSkillError, ValueError):
    """Raised when a project, request, or asset is invalid."""


class ProviderError(AllSkillError):
    """A provider rejected or failed an operation."""


class ProviderConfigurationError(ProviderError):
    """A provider is missing local configuration or credentials."""


class ProviderNotSupportedError(ProviderError):
    """A provider does not expose the requested operation."""


class BudgetError(AllSkillError):
    """A paid operation does not fit the configured project budget."""
