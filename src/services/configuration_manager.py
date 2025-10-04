"""
Configuration management for GitHub PR Sync system.

This module handles reading and validating configuration from environment variables
for repository URLs and authentication tokens.
"""

import os
from typing import Optional
from urllib.parse import urlparse


class ConfigurationManager:
    """Manages configuration for GitHub PR synchronization system."""

    def __init__(self):
        """Initialize the configuration manager."""
        pass

    def get_source_repo_url(self) -> str:
        """
        Get the source repository URL from environment variables.

        Returns:
            str: The source repository URL

        Raises:
            ValueError: If SOURCE_REPO_URL environment variable is not set
        """
        url = os.getenv('SOURCE_REPO_URL')
        if not url:
            raise ValueError("SOURCE_REPO_URL environment variable is required")
        return url

    def get_target_repo_url(self) -> str:
        """
        Get the target repository URL from environment variables.

        Returns:
            str: The target repository URL

        Raises:
            ValueError: If TARGET_REPO_URL environment variable is not set
        """
        url = os.getenv('TARGET_REPO_URL')
        if not url:
            raise ValueError("TARGET_REPO_URL environment variable is required")
        return url

    def get_source_token(self) -> str:
        """
        Get the source GitHub token from environment variables.

        Returns:
            str: The source GitHub authentication token

        Raises:
            ValueError: If SOURCE_GITHUB_TOKEN environment variable is not set
        """
        token = os.getenv('SOURCE_GITHUB_TOKEN')
        if not token:
            raise ValueError("SOURCE_GITHUB_TOKEN environment variable is required")
        return token

    def get_target_token(self) -> str:
        """
        Get the target GitHub token from environment variables.

        Returns:
            str: The target GitHub authentication token

        Raises:
            ValueError: If TARGET_GITHUB_TOKEN environment variable is not set
        """
        token = os.getenv('TARGET_GITHUB_TOKEN')
        if not token:
            raise ValueError("TARGET_GITHUB_TOKEN environment variable is required")
        return token

    def validate_configuration(self) -> bool:
        """
        Validate that all required configuration is present and valid.

        Returns:
            bool: True if all configuration is valid

        Raises:
            ValueError: If any required configuration is missing or invalid
        """
        try:
            # Validate all required environment variables are present
            source_repo_url = self.get_source_repo_url()
            target_repo_url = self.get_target_repo_url()
            source_token = self.get_source_token()
            target_token = self.get_target_token()

            # Validate repository URLs
            self._validate_repository_url(source_repo_url, "SOURCE_REPO_URL")
            self._validate_repository_url(target_repo_url, "TARGET_REPO_URL")

            # Validate tokens are present (basic validation)
            self._validate_token(source_token, "SOURCE_GITHUB_TOKEN")
            self._validate_token(target_token, "TARGET_GITHUB_TOKEN")

            return True

        except ValueError:
            # Re-raise validation errors
            raise

    def _validate_repository_url(self, url: str, env_var_name: str) -> None:
        """
        Validate that a repository URL is properly formatted.

        Args:
            url: The URL to validate
            env_var_name: The environment variable name for error messages

        Raises:
            ValueError: If the URL is invalid
        """
        if not url or not url.strip():
            raise ValueError(f"{env_var_name} cannot be empty")

        try:
            parsed = urlparse(url)

            # Check that we have a scheme and netloc
            if not parsed.scheme or not parsed.netloc:
                raise ValueError(f"{env_var_name} must be a valid URL with scheme and host")

            # Validate scheme is http or https
            if parsed.scheme not in ['http', 'https']:
                raise ValueError(f"{env_var_name} must use http or https scheme")

            # Check for GitHub-like URL structure (organization/repository)
            path_parts = [part for part in parsed.path.strip('/').split('/') if part]
            if len(path_parts) < 2:
                raise ValueError(f"{env_var_name} must include organization and repository name in format: https://github.com/org/repo")

            # Extract and validate organization and repository names
            org_name = path_parts[0]
            repo_name = path_parts[1]

            if not org_name or not repo_name:
                raise ValueError(f"{env_var_name} organization and repository names cannot be empty")

            # Basic validation for valid characters (GitHub allows alphanumeric, hyphens, underscores, dots)
            import re
            valid_name_pattern = re.compile(r'^[a-zA-Z0-9._-]+$')

            if not valid_name_pattern.match(org_name):
                raise ValueError(f"{env_var_name} organization name contains invalid characters")

            if not valid_name_pattern.match(repo_name):
                raise ValueError(f"{env_var_name} repository name contains invalid characters")

        except ValueError:
            # Re-raise ValueError as-is
            raise
        except Exception as e:
            raise ValueError(f"Invalid URL format for {env_var_name}: {str(e)}")

    def _validate_token(self, token: str, env_var_name: str) -> None:
        """
        Validate that a GitHub token is present and non-empty.

        Args:
            token: The token to validate
            env_var_name: The environment variable name for error messages

        Raises:
            ValueError: If the token is invalid
        """
        if not token or not token.strip():
            raise ValueError(f"{env_var_name} cannot be empty")

        # Basic token format validation - GitHub tokens are typically 40+ characters
        if len(token.strip()) < 10:
            raise ValueError(f"{env_var_name} appears to be too short to be a valid GitHub token")

    def extract_repo_info(self, repo_url: str) -> tuple[str, str]:
        """
        Extract organization and repository name from a repository URL.

        Args:
            repo_url: The repository URL to parse

        Returns:
            tuple: (organization, repository) names

        Raises:
            ValueError: If the URL cannot be parsed or is invalid
        """
        try:
            parsed = urlparse(repo_url)
            path_parts = [part for part in parsed.path.strip('/').split('/') if part]

            if len(path_parts) < 2:
                raise ValueError("URL must include organization and repository name")

            return path_parts[0], path_parts[1]

        except Exception as e:
            raise ValueError(f"Cannot extract repository info from URL: {str(e)}")

    def get_github_server_url(self, repo_url: str) -> str:
        """
        Extract the GitHub server base URL from a repository URL.

        Args:
            repo_url: The repository URL to parse

        Returns:
            str: The base GitHub server URL (e.g., https://github.com)

        Raises:
            ValueError: If the URL cannot be parsed
        """
        try:
            parsed = urlparse(repo_url)
            return f"{parsed.scheme}://{parsed.netloc}"

        except Exception as e:
            raise ValueError(f"Cannot extract server URL from repository URL: {str(e)}")