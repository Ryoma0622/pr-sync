"""
Core data models for GitHub PR Sync system.
"""
from dataclasses import dataclass
from typing import Optional, List


@dataclass
class PullRequest:
    """Represents a GitHub Pull Request with essential metadata."""
    number: int
    title: str
    body: str
    head_branch: str
    base_branch: str
    state: str  # open, closed, merged
    html_url: str
    created_at: str
    merged_at: Optional[str] = None


@dataclass
class PullRequestData:
    """Data structure for creating new Pull Requests."""
    title: str
    body: str
    head_branch: str
    base_branch: str


@dataclass
class SyncResult:
    """Result of a synchronization operation."""
    processed_count: int
    success_count: int
    error_count: int
    errors: List[str]