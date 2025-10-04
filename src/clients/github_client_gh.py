"""
GitHub CLI wrapper client for interacting with GitHub repositories.
"""
import json
import subprocess
import logging
from typing import List, Optional
from urllib.parse import urlparse

from ..models.data_models import PullRequest, PullRequestData


class GitHubClientError(Exception):
    """Custom exception for GitHub client errors."""
    pass


class GitHubClient:
    """
    GitHub CLI wrapper for repository operations.

    Handles authentication and basic operations using the gh CLI tool.
    """

    def __init__(self, server_url: str, token: str):
        """
        Initialize GitHub client.

        Args:
            server_url: GitHub server URL (e.g., https://github.com or https://github.enterprise.com)
            token: GitHub authentication token
        """
        self.server_url = server_url.rstrip('/')
        self.token = token
        self.logger = logging.getLogger(__name__)

        # Extract hostname for gh CLI authentication
        parsed_url = urlparse(server_url)
        self.hostname = parsed_url.netloc

    def authenticate(self) -> bool:
        """
        Authenticate with GitHub using gh CLI.

        Returns:
            bool: True if authentication successful, False otherwise

        Raises:
            GitHubClientError: If authentication fails
        """
        try:
            # Set up authentication with gh CLI
            auth_cmd = [
                'gh', 'auth', 'login',
                '--hostname', self.hostname,
                '--with-token'
            ]

            self.logger.info(f"Authenticating with GitHub server: {self.hostname}")

            # Run authentication command with token as input
            result = subprocess.run(
                auth_cmd,
                input=self.token,
                text=True,
                capture_output=True,
                timeout=30
            )

            if result.returncode != 0:
                error_msg = f"Authentication failed: {result.stderr}"
                self.logger.error(error_msg)
                raise GitHubClientError(error_msg)

            # Verify authentication by checking auth status
            status_cmd = ['gh', 'auth', 'status', '--hostname', self.hostname]
            status_result = subprocess.run(
                status_cmd,
                capture_output=True,
                text=True,
                timeout=10
            )

            if status_result.returncode != 0:
                error_msg = f"Authentication verification failed: {status_result.stderr}"
                self.logger.error(error_msg)
                raise GitHubClientError(error_msg)

            self.logger.info(f"Successfully authenticated with {self.hostname}")
            return True

        except subprocess.TimeoutExpired:
            error_msg = f"Authentication timeout for {self.hostname}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)
        except Exception as e:
            error_msg = f"Authentication error for {self.hostname}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _run_gh_command(self, cmd: List[str], timeout: int = 60) -> str:
        """
        Execute a gh CLI command with error handling.

        Args:
            cmd: Command arguments list
            timeout: Command timeout in seconds

        Returns:
            str: Command output

        Raises:
            GitHubClientError: If command fails
        """
        try:
            # Add hostname to command if not already present
            if '--hostname' not in cmd:
                cmd.extend(['--hostname', self.hostname])

            self.logger.debug(f"Executing command: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )

            if result.returncode != 0:
                error_msg = f"Command failed: {' '.join(cmd)}\nError: {result.stderr}"
                self.logger.error(error_msg)
                raise GitHubClientError(error_msg)

            return result.stdout.strip()

        except subprocess.TimeoutExpired:
            error_msg = f"Command timeout: {' '.join(cmd)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)
        except Exception as e:
            error_msg = f"Command execution error: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _extract_repo_path(self, repo_url: str) -> str:
        """
        Extract repository path from URL.

        Args:
            repo_url: Repository URL

        Returns:
            str: Repository path in format 'owner/repo'
        """
        # Handle both HTTPS and SSH URLs
        if repo_url.startswith('git@'):
            # SSH format: git@github.com:owner/repo.git
            path = repo_url.split(':')[1]
        else:
            # HTTPS format: https://github.com/owner/repo.git
            parsed = urlparse(repo_url)
            path = parsed.path.lstrip('/')

        # Remove .git suffix if present
        if path.endswith('.git'):
            path = path[:-4]

        return path

    def get_pull_requests(self, repo_url: str, state: str = "open") -> List[PullRequest]:
        """
        Fetch pull requests from repository.

        Args:
            repo_url: Repository URL
            state: PR state filter (open, closed, merged, all)

        Returns:
            List[PullRequest]: List of pull request objects

        Raises:
            GitHubClientError: If fetching PRs fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            cmd = [
                'gh', 'pr', 'list',
                '--repo', repo_path,
                '--state', state,
                '--json', 'number,title,body,headRefName,baseRefName,state,url,createdAt,mergedAt',
                '--limit', '100'  # Reasonable limit for batch processing
            ]

            self.logger.info(f"Fetching {state} PRs from {repo_path}")
            output = self._run_gh_command(cmd)

            if not output:
                self.logger.info(f"No {state} PRs found in {repo_path}")
                return []

            pr_data = json.loads(output)
            pull_requests = []

            for pr_json in pr_data:
                pr = PullRequest(
                    number=pr_json['number'],
                    title=pr_json['title'],
                    body=pr_json.get('body', ''),
                    head_branch=pr_json['headRefName'],
                    base_branch=pr_json['baseRefName'],
                    state=pr_json['state'],
                    html_url=pr_json['url'],
                    created_at=pr_json['createdAt'],
                    merged_at=pr_json.get('mergedAt')
                )
                pull_requests.append(pr)

            self.logger.info(f"Retrieved {len(pull_requests)} {state} PRs from {repo_path}")
            return pull_requests

        except json.JSONDecodeError as e:
            error_msg = f"Failed to parse PR data from {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)
        except Exception as e:
            error_msg = f"Failed to fetch PRs from {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def get_pull_request_by_branch(self, repo_url: str, branch: str) -> Optional[PullRequest]:
        """
        Get a pull request by its head branch name.

        Args:
            repo_url: Repository URL
            branch: Head branch name to search for

        Returns:
            Optional[PullRequest]: Pull request if found, None otherwise

        Raises:
            GitHubClientError: If search fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            cmd = [
                'gh', 'pr', 'list',
                '--repo', repo_path,
                '--head', branch,
                '--state', 'all',
                '--json', 'number,title,body,headRefName,baseRefName,state,url,createdAt,mergedAt',
                '--limit', '1'
            ]

            self.logger.debug(f"Searching for PR with head branch '{branch}' in {repo_path}")
            output = self._run_gh_command(cmd)

            if not output:
                self.logger.debug(f"No PR found with head branch '{branch}' in {repo_path}")
                return None

            pr_data = json.loads(output)

            if not pr_data:
                return None

            pr_json = pr_data[0]
            pr = PullRequest(
                number=pr_json['number'],
                title=pr_json['title'],
                body=pr_json.get('body', ''),
                head_branch=pr_json['headRefName'],
                base_branch=pr_json['baseRefName'],
                state=pr_json['state'],
                html_url=pr_json['url'],
                created_at=pr_json['createdAt'],
                merged_at=pr_json.get('mergedAt')
            )

            self.logger.debug(f"Found PR #{pr.number} with head branch '{branch}' in {repo_path}")
            return pr

        except json.JSONDecodeError as e:
            error_msg = f"Failed to parse PR data for branch '{branch}' from {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)
        except Exception as e:
            error_msg = f"Failed to search for PR by branch '{branch}' in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def create_pull_request(self, repo_url: str, pr_data: PullRequestData) -> PullRequest:
        """
        Create a pull request via gh CLI.

        Args:
            repo_url: Repository URL
            pr_data: Pull request data

        Returns:
            PullRequest: Created pull request object

        Raises:
            GitHubClientError: If PR creation fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            # First, check if the head branch exists
            self._ensure_branch_exists(repo_path, pr_data.head_branch)

            cmd = [
                'gh', 'pr', 'create',
                '--repo', repo_path,
                '--title', pr_data.title,
                '--body', pr_data.body,
                '--head', pr_data.head_branch,
                '--base', pr_data.base_branch
            ]

            self.logger.info(f"Creating PR '{pr_data.title}' in {repo_path}")
            self.logger.debug(f"PR details: {pr_data.head_branch} -> {pr_data.base_branch}")

            output = self._run_gh_command(cmd)

            # Extract PR URL from output
            pr_url = output.strip()

            # Get the created PR details
            pr_number = self._extract_pr_number_from_url(pr_url)

            # Fetch the created PR to return complete object
            created_pr = self._get_pull_request_by_number(repo_path, pr_number)

            self.logger.info(f"Successfully created PR #{pr_number} in {repo_path}")
            return created_pr

        except Exception as e:
            error_msg = f"Failed to create PR '{pr_data.title}' in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _ensure_branch_exists(self, repo_path: str, branch_name: str) -> None:
        """
        Ensure a branch exists in the repository, create if it doesn't.

        Args:
            repo_path: Repository path (owner/repo)
            branch_name: Branch name to check/create

        Raises:
            GitHubClientError: If branch operations fail
        """
        try:
            # Check if branch exists
            check_cmd = [
                'gh', 'api',
                f'/repos/{repo_path}/branches/{branch_name}'
            ]

            try:
                self._run_gh_command(check_cmd)
                self.logger.debug(f"Branch '{branch_name}' exists in {repo_path}")
                return
            except GitHubClientError:
                # Branch doesn't exist, create it
                self.logger.info(f"Branch '{branch_name}' doesn't exist, creating it in {repo_path}")

                # Get default branch to create new branch from
                default_branch = self._get_default_branch(repo_path)

                # Create branch using API
                create_cmd = [
                    'gh', 'api',
                    f'/repos/{repo_path}/git/refs',
                    '--method', 'POST',
                    '--field', f'ref=refs/heads/{branch_name}',
                    '--field', f'sha={self._get_branch_sha(repo_path, default_branch)}'
                ]

                self._run_gh_command(create_cmd)
                self.logger.info(f"Created branch '{branch_name}' in {repo_path}")

        except Exception as e:
            error_msg = f"Failed to ensure branch '{branch_name}' exists in {repo_path}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _get_default_branch(self, repo_path: str) -> str:
        """
        Get the default branch of a repository.

        Args:
            repo_path: Repository path (owner/repo)

        Returns:
            str: Default branch name
        """
        cmd = [
            'gh', 'api',
            f'/repos/{repo_path}',
            '--jq', '.default_branch'
        ]

        return self._run_gh_command(cmd)

    def _get_branch_sha(self, repo_path: str, branch_name: str) -> str:
        """
        Get the SHA of a branch's latest commit.

        Args:
            repo_path: Repository path (owner/repo)
            branch_name: Branch name

        Returns:
            str: SHA of the latest commit
        """
        cmd = [
            'gh', 'api',
            f'/repos/{repo_path}/branches/{branch_name}',
            '--jq', '.commit.sha'
        ]

        return self._run_gh_command(cmd)

    def _extract_pr_number_from_url(self, pr_url: str) -> int:
        """
        Extract PR number from GitHub PR URL.

        Args:
            pr_url: GitHub PR URL

        Returns:
            int: PR number
        """
        # URL format: https://github.com/owner/repo/pull/123
        parts = pr_url.rstrip('/').split('/')
        return int(parts[-1])

    def _get_pull_request_by_number(self, repo_path: str, pr_number: int) -> PullRequest:
        """
        Get a pull request by its number.

        Args:
            repo_path: Repository path (owner/repo)
            pr_number: PR number

        Returns:
            PullRequest: Pull request object
        """
        cmd = [
            'gh', 'pr', 'view',
            str(pr_number),
            '--repo', repo_path,
            '--json', 'number,title,body,headRefName,baseRefName,state,url,createdAt,mergedAt'
        ]

        output = self._run_gh_command(cmd)
        pr_json = json.loads(output)

        return PullRequest(
            number=pr_json['number'],
            title=pr_json['title'],
            body=pr_json.get('body', ''),
            head_branch=pr_json['headRefName'],
            base_branch=pr_json['baseRefName'],
            state=pr_json['state'],
            html_url=pr_json['url'],
            created_at=pr_json['createdAt'],
            merged_at=pr_json.get('mergedAt')
        )

    def merge_pull_request(self, repo_url: str, pr_number: int, merge_method: str = "merge") -> bool:
        """
        Merge a pull request via gh CLI.

        Args:
            repo_url: Repository URL
            pr_number: PR number to merge
            merge_method: Merge method (merge, squash, rebase)

        Returns:
            bool: True if merge successful, False otherwise

        Raises:
            GitHubClientError: If merge fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            # Check if PR is mergeable first
            if not self._is_pr_mergeable(repo_path, pr_number):
                error_msg = f"PR #{pr_number} in {repo_path} is not mergeable"
                self.logger.warning(error_msg)
                return False

            # Map merge method to gh CLI flag
            merge_flag_map = {
                "merge": "--merge",
                "squash": "--squash",
                "rebase": "--rebase"
            }

            merge_flag = merge_flag_map.get(merge_method, "--merge")

            cmd = [
                'gh', 'pr', 'merge',
                str(pr_number),
                '--repo', repo_path,
                merge_flag,
                '--delete-branch'  # Clean up head branch after merge
            ]

            self.logger.info(f"Merging PR #{pr_number} in {repo_path} using {merge_method} method")

            self._run_gh_command(cmd)

            # Verify merge was successful
            merged_pr = self._get_pull_request_by_number(repo_path, pr_number)
            if merged_pr.state == "merged":
                self.logger.info(f"Successfully merged PR #{pr_number} in {repo_path}")
                return True
            else:
                self.logger.warning(f"PR #{pr_number} merge completed but state is '{merged_pr.state}'")
                return False

        except Exception as e:
            error_msg = f"Failed to merge PR #{pr_number} in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _is_pr_mergeable(self, repo_path: str, pr_number: int) -> bool:
        """
        Check if a pull request is mergeable.

        Args:
            repo_path: Repository path (owner/repo)
            pr_number: PR number

        Returns:
            bool: True if PR is mergeable, False otherwise
        """
        try:
            cmd = [
                'gh', 'api',
                f'/repos/{repo_path}/pulls/{pr_number}',
                '--jq', '.mergeable_state'
            ]

            mergeable_state = self._run_gh_command(cmd)

            # GitHub mergeable states: clean, unstable, dirty, unknown, blocked, behind
            # Only 'clean' and 'unstable' are typically mergeable
            mergeable_states = ['clean', 'unstable']
            is_mergeable = mergeable_state in mergeable_states

            self.logger.debug(f"PR #{pr_number} mergeable state: {mergeable_state}, mergeable: {is_mergeable}")
            return is_mergeable

        except Exception as e:
            self.logger.warning(f"Could not check mergeable state for PR #{pr_number}: {str(e)}")
            # If we can't check, assume it's not mergeable to be safe
            return False

    def get_merged_pull_requests(self, repo_url: str, limit: int = 50) -> List[PullRequest]:
        """
        Get recently merged pull requests from repository.

        Args:
            repo_url: Repository URL
            limit: Maximum number of PRs to retrieve

        Returns:
            List[PullRequest]: List of merged pull request objects

        Raises:
            GitHubClientError: If fetching merged PRs fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            cmd = [
                'gh', 'pr', 'list',
                '--repo', repo_path,
                '--state', 'merged',
                '--json', 'number,title,body,headRefName,baseRefName,state,url,createdAt,mergedAt',
                '--limit', str(limit)
            ]

            self.logger.info(f"Fetching merged PRs from {repo_path}")
            output = self._run_gh_command(cmd)

            if not output:
                self.logger.info(f"No merged PRs found in {repo_path}")
                return []

            pr_data = json.loads(output)
            pull_requests = []

            for pr_json in pr_data:
                pr = PullRequest(
                    number=pr_json['number'],
                    title=pr_json['title'],
                    body=pr_json.get('body', ''),
                    head_branch=pr_json['headRefName'],
                    base_branch=pr_json['baseRefName'],
                    state=pr_json['state'],
                    html_url=pr_json['url'],
                    created_at=pr_json['createdAt'],
                    merged_at=pr_json.get('mergedAt')
                )
                pull_requests.append(pr)

            self.logger.info(f"Retrieved {len(pull_requests)} merged PRs from {repo_path}")
            return pull_requests

        except json.JSONDecodeError as e:
            error_msg = f"Failed to parse merged PR data from {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)
        except Exception as e:
            error_msg = f"Failed to fetch merged PRs from {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)