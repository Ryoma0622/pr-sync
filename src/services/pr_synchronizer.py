"""
PR Synchronization service for GitHub PR Sync system.

This module handles the core logic for synchronizing pull requests between
source and target GitHub repositories.
"""
import logging
from typing import List, Optional

from ..clients.github_client import GitHubClient, GitHubClientError
from ..models.data_models import PullRequest, PullRequestData, SyncResult


class PRSynchronizer:
    """
    Handles synchronization of pull requests between source and target repositories.

    This class implements the core synchronization logic including:
    - Identifying new PRs in source repository
    - Creating corresponding PRs in target repository
    - Synchronizing merge status between repositories
    """

    def __init__(self, source_client: GitHubClient, target_client: GitHubClient):
        """
        Initialize PR synchronizer with GitHub clients.

        Args:
            source_client: GitHub client for source repository
            target_client: GitHub client for target repository
        """
        self.source_client = source_client
        self.target_client = target_client
        self.logger = logging.getLogger(__name__)

    def sync_new_prs(self, source_repo: str, target_repo: str) -> SyncResult:
        """
        Synchronize new PRs from source to target repository.

        Identifies PRs in the source repository that don't exist in the target
        repository and creates corresponding PRs in the target.

        Args:
            source_repo: Source repository URL
            target_repo: Target repository URL

        Returns:
            SyncResult: Results of the synchronization operation
        """
        self.logger.info(f"Starting new PR synchronization from {source_repo} to {target_repo}")

        errors = []
        processed_count = 0
        success_count = 0

        try:
            # Get open PRs from source repository
            source_prs = self.source_client.get_pull_requests(source_repo, state="open")
            self.logger.info(f"Found {len(source_prs)} open PRs in source repository")

            for source_pr in source_prs:
                processed_count += 1

                try:
                    # Check if PR already exists in target repository
                    if self.is_pr_already_synced(source_pr, target_repo):
                        self.logger.debug(f"PR #{source_pr.number} already synced, skipping")
                        success_count += 1  # Count as success since it's already synced
                        continue

                    # Step 1: Synchronize branch content from source to target
                    self.logger.info(f"Starting branch synchronization for PR #{source_pr.number}")
                    self.logger.info(f"Source branch: {source_pr.head_branch}, Base branch: {source_pr.base_branch}")

                    try:
                        branch_sync_success = self.source_client.sync_branch_content(
                            source_repo,
                            target_repo,
                            source_pr.head_branch,
                            source_pr.base_branch
                        )

                        if not branch_sync_success:
                            error_msg = f"Branch sync returned False for {source_pr.head_branch}"
                            self.logger.error(error_msg)
                            errors.append(error_msg)
                            continue

                        self.logger.info(f"Successfully synchronized branch {source_pr.head_branch}")

                    except Exception as e:
                        error_msg = f"Exception during branch sync for {source_pr.head_branch}: {str(e)}"
                        self.logger.error(error_msg)
                        errors.append(error_msg)
                        continue

                    # Step 2: Create corresponding PR in target repository
                    pr_data = PullRequestData(
                        title=source_pr.title,
                        body=source_pr.body,
                        head_branch=source_pr.head_branch,
                        base_branch=source_pr.base_branch
                    )

                    created_pr = self.target_client.create_pull_request(target_repo, pr_data)
                    self.logger.info(f"Successfully created PR #{created_pr.number} with synced content in target repository")
                    success_count += 1

                except Exception as e:
                    error_msg = f"Failed to sync PR #{source_pr.number}: {str(e)}"
                    self.logger.error(error_msg)
                    errors.append(error_msg)

        except Exception as e:
            error_msg = f"Failed to fetch source PRs: {str(e)}"
            self.logger.error(error_msg)
            errors.append(error_msg)

        error_count = len(errors)

        self.logger.info(f"New PR sync completed: {success_count}/{processed_count} successful")

        return SyncResult(
            processed_count=processed_count,
            success_count=success_count,
            error_count=error_count,
            errors=errors
        )

    def sync_merged_prs(self, source_repo: str, target_repo: str) -> SyncResult:
        """
        Synchronize merge status from source to target repository.

        Identifies merged PRs in the source repository and merges the
        corresponding PRs in the target repository.

        Args:
            source_repo: Source repository URL
            target_repo: Target repository URL

        Returns:
            SyncResult: Results of the synchronization operation
        """
        self.logger.info(f"Starting merge status synchronization from {source_repo} to {target_repo}")

        errors = []
        processed_count = 0
        success_count = 0

        try:
            # Get recently merged PRs from source repository
            merged_source_prs = self.source_client.get_merged_pull_requests(source_repo, limit=50)
            self.logger.info(f"Found {len(merged_source_prs)} merged PRs in source repository")

            for source_pr in merged_source_prs:
                processed_count += 1

                try:
                    # Find corresponding PR in target repository
                    target_pr = self.target_client.get_pull_request_by_branch(
                        target_repo,
                        source_pr.head_branch
                    )

                    if not target_pr:
                        self.logger.debug(f"No corresponding PR found for branch '{source_pr.head_branch}' in target repository")
                        success_count += 1  # Count as success since there's nothing to merge
                        continue

                    # Check if target PR is already merged
                    if target_pr.state == 'merged' or target_pr.merged_at:
                        self.logger.debug(f"Target PR #{target_pr.number} already merged, skipping")
                        success_count += 1
                        continue

                    # Check if target PR is still open and can be merged
                    if target_pr.state != 'open':
                        self.logger.warning(f"Target PR #{target_pr.number} is not open (state: {target_pr.state}), skipping")
                        success_count += 1
                        continue

                    # Merge the target PR
                    merge_success = self.target_client.merge_pull_request(
                        target_repo,
                        target_pr.number
                    )

                    if merge_success:
                        self.logger.info(f"Successfully merged target PR #{target_pr.number}")
                        success_count += 1
                    else:
                        error_msg = f"Failed to merge target PR #{target_pr.number}: merge operation returned False"
                        self.logger.error(error_msg)
                        errors.append(error_msg)

                except Exception as e:
                    error_msg = f"Failed to sync merge status for PR #{source_pr.number}: {str(e)}"
                    self.logger.error(error_msg)
                    errors.append(error_msg)

        except Exception as e:
            error_msg = f"Failed to fetch merged source PRs: {str(e)}"
            self.logger.error(error_msg)
            errors.append(error_msg)

        error_count = len(errors)

        self.logger.info(f"Merge status sync completed: {success_count}/{processed_count} successful")

        return SyncResult(
            processed_count=processed_count,
            success_count=success_count,
            error_count=error_count,
            errors=errors
        )

    def is_pr_already_synced(self, source_pr: PullRequest, target_repo: str) -> bool:
        """
        Check if a source PR has already been synced to the target repository.

        Uses branch name matching to determine if a corresponding PR exists
        in the target repository.

        Args:
            source_pr: Source pull request to check
            target_repo: Target repository URL

        Returns:
            bool: True if PR is already synced, False otherwise
        """
        try:
            # Look for a PR with the same head branch in target repository
            target_pr = self.target_client.get_pull_request_by_branch(
                target_repo,
                source_pr.head_branch
            )

            if target_pr:
                self.logger.debug(f"Found existing PR #{target_pr.number} for branch '{source_pr.head_branch}' in target repository")
                return True
            else:
                self.logger.debug(f"No existing PR found for branch '{source_pr.head_branch}' in target repository")
                return False

        except Exception as e:
            self.logger.warning(f"Error checking if PR is already synced: {str(e)}")
            # In case of error, assume it's not synced to avoid skipping
            return False