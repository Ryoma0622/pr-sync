"""
GitHub API client for interacting with GitHub repositories.
"""
import json
import logging
import requests
from typing import List, Optional, Dict, Any
from urllib.parse import urlparse
from datetime import datetime

from ..models.data_models import PullRequest, PullRequestData


class GitHubClientError(Exception):
    """Custom exception for GitHub client errors."""
    pass


class GitHubClient:
    """
    GitHub API client for repository operations.

    Handles authentication and basic operations using the GitHub REST API.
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

        # Set up API base URL
        if 'github.com' in server_url:
            self.api_base_url = 'https://api.github.com'
        else:
            # GitHub Enterprise Server
            parsed_url = urlparse(server_url)
            self.api_base_url = f"{parsed_url.scheme}://{parsed_url.netloc}/api/v3"

        # Set up session with authentication
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'token {self.token}',
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'GitHub-PR-Sync/1.0'
        })

    def authenticate(self) -> bool:
        """
        Authenticate with GitHub using API token.

        Returns:
            bool: True if authentication successful, False otherwise

        Raises:
            GitHubClientError: If authentication fails
        """
        try:
            self.logger.info(f"Authenticating with GitHub server: {self.api_base_url}")

            # Test authentication by getting user info
            response = self.session.get(f"{self.api_base_url}/user")

            if response.status_code == 200:
                user_data = response.json()
                self.logger.info(f"Successfully authenticated as user: {user_data.get('login', 'unknown')}")
                return True
            elif response.status_code == 401:
                error_msg = "Authentication failed: Invalid token"
                self.logger.error(error_msg)
                raise GitHubClientError(error_msg)
            else:
                error_msg = f"Authentication failed: HTTP {response.status_code} - {response.text}"
                self.logger.error(error_msg)
                raise GitHubClientError(error_msg)

        except requests.exceptions.RequestException as e:
            error_msg = f"Authentication error: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _make_api_request(self, method: str, endpoint: str, data: Optional[Dict[Any, Any]] = None,
                         params: Optional[Dict[str, Any]] = None) -> Dict[Any, Any]:
        """
        Make an API request with error handling.

        Args:
            method: HTTP method (GET, POST, PUT, PATCH, DELETE)
            endpoint: API endpoint (without base URL)
            data: Request body data
            params: Query parameters

        Returns:
            Dict: Response JSON data

        Raises:
            GitHubClientError: If request fails
        """
        try:
            url = f"{self.api_base_url}/{endpoint.lstrip('/')}"

            self.logger.debug(f"Making {method} request to: {url}")

            response = self.session.request(
                method=method,
                url=url,
                json=data,
                params=params,
                timeout=60
            )

            if response.status_code in [200, 201, 204]:
                if response.content:
                    return response.json()
                else:
                    return {}
            else:
                error_msg = f"API request failed: {method} {url} - HTTP {response.status_code}"
                if response.content:
                    try:
                        error_data = response.json()
                        error_msg += f" - {error_data.get('message', response.text)}"
                    except json.JSONDecodeError:
                        error_msg += f" - {response.text}"

                self.logger.error(error_msg)
                raise GitHubClientError(error_msg)

        except requests.exceptions.RequestException as e:
            error_msg = f"API request error: {method} {endpoint} - {str(e)}"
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
            state: PR state filter (open, closed, all)

        Returns:
            List[PullRequest]: List of pull request objects

        Raises:
            GitHubClientError: If fetching PRs fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            params = {
                'state': state,
                'per_page': 100,
                'sort': 'updated',
                'direction': 'desc'
            }

            self.logger.info(f"Fetching {state} PRs from {repo_path}")

            response_data = self._make_api_request(
                'GET',
                f'/repos/{repo_path}/pulls',
                params=params
            )

            if not response_data:
                self.logger.info(f"No {state} PRs found in {repo_path}")
                return []

            pull_requests = []

            for pr_json in response_data:
                pr = PullRequest(
                    number=pr_json['number'],
                    title=pr_json['title'],
                    body=pr_json.get('body', ''),
                    head_branch=pr_json['head']['ref'],
                    base_branch=pr_json['base']['ref'],
                    state=pr_json['state'],
                    html_url=pr_json['html_url'],
                    created_at=pr_json['created_at'],
                    merged_at=pr_json.get('merged_at')
                )
                pull_requests.append(pr)

            self.logger.info(f"Retrieved {len(pull_requests)} {state} PRs from {repo_path}")
            return pull_requests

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

            params = {
                'head': f"{repo_path.split('/')[0]}:{branch}",
                'state': 'all',
                'per_page': 1
            }

            self.logger.debug(f"Searching for PR with head branch '{branch}' in {repo_path}")

            response_data = self._make_api_request(
                'GET',
                f'/repos/{repo_path}/pulls',
                params=params
            )

            if not response_data:
                self.logger.debug(f"No PR found with head branch '{branch}' in {repo_path}")
                return None

            pr_json = response_data[0]
            pr = PullRequest(
                number=pr_json['number'],
                title=pr_json['title'],
                body=pr_json.get('body', ''),
                head_branch=pr_json['head']['ref'],
                base_branch=pr_json['base']['ref'],
                state=pr_json['state'],
                html_url=pr_json['html_url'],
                created_at=pr_json['created_at'],
                merged_at=pr_json.get('merged_at')
            )

            self.logger.debug(f"Found PR #{pr.number} with head branch '{branch}' in {repo_path}")
            return pr

        except Exception as e:
            error_msg = f"Failed to search for PR by branch '{branch}' in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def create_pull_request(self, repo_url: str, pr_data: PullRequestData) -> PullRequest:
        """
        Create a pull request via GitHub API.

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

            # First, ensure the head branch exists
            self._ensure_branch_exists(repo_path, pr_data.head_branch)

            # Create PR payload
            payload = {
                'title': pr_data.title,
                'body': pr_data.body,
                'head': pr_data.head_branch,
                'base': pr_data.base_branch
            }

            self.logger.info(f"Creating PR '{pr_data.title}' in {repo_path}")
            self.logger.debug(f"PR details: {pr_data.head_branch} -> {pr_data.base_branch}")

            response_data = self._make_api_request(
                'POST',
                f'/repos/{repo_path}/pulls',
                data=payload
            )

            # Convert response to PullRequest object
            created_pr = PullRequest(
                number=response_data['number'],
                title=response_data['title'],
                body=response_data.get('body', ''),
                head_branch=response_data['head']['ref'],
                base_branch=response_data['base']['ref'],
                state=response_data['state'],
                html_url=response_data['html_url'],
                created_at=response_data['created_at'],
                merged_at=response_data.get('merged_at')
            )

            self.logger.info(f"Successfully created PR #{created_pr.number} in {repo_path}")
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
            try:
                self._make_api_request('GET', f'/repos/{repo_path}/branches/{branch_name}')
                self.logger.debug(f"Branch '{branch_name}' exists in {repo_path}")
                return
            except GitHubClientError as e:
                if "404" not in str(e):
                    raise

                # Branch doesn't exist, create it
                self.logger.info(f"Branch '{branch_name}' doesn't exist, creating it in {repo_path}")

                # Get default branch to create new branch from
                default_branch_data = self._get_default_branch(repo_path)
                default_branch = default_branch_data['name']
                default_sha = default_branch_data['commit']['sha']

                # Create branch using API
                payload = {
                    'ref': f'refs/heads/{branch_name}',
                    'sha': default_sha
                }

                self._make_api_request(
                    'POST',
                    f'/repos/{repo_path}/git/refs',
                    data=payload
                )

                self.logger.info(f"Created branch '{branch_name}' in {repo_path}")

        except Exception as e:
            error_msg = f"Failed to ensure branch '{branch_name}' exists in {repo_path}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _get_default_branch(self, repo_path: str) -> Dict[Any, Any]:
        """
        Get the default branch of a repository.

        Args:
            repo_path: Repository path (owner/repo)

        Returns:
            Dict: Default branch data including name and commit SHA
        """
        repo_data = self._make_api_request('GET', f'/repos/{repo_path}')
        default_branch_name = repo_data['default_branch']

        # Get branch details including commit SHA
        branch_data = self._make_api_request('GET', f'/repos/{repo_path}/branches/{default_branch_name}')
        return branch_data

    def merge_pull_request(self, repo_url: str, pr_number: int, merge_method: str = "merge") -> bool:
        """
        Merge a pull request via GitHub API.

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
            pr_data = self._get_pull_request_by_number(repo_path, pr_number)
            if not self._is_pr_mergeable(pr_data):
                error_msg = f"PR #{pr_number} in {repo_path} is not mergeable"
                self.logger.warning(error_msg)
                return False

            # Prepare merge payload
            payload = {
                'merge_method': merge_method
            }

            self.logger.info(f"Merging PR #{pr_number} in {repo_path} using {merge_method} method")

            response_data = self._make_api_request(
                'PUT',
                f'/repos/{repo_path}/pulls/{pr_number}/merge',
                data=payload
            )

            # Check if merge was successful
            if response_data.get('merged'):
                self.logger.info(f"Successfully merged PR #{pr_number} in {repo_path}")

                # Delete head branch if it's safe to do so
                try:
                    head_branch = pr_data['head']['ref']
                    if head_branch != pr_data['base']['ref']:  # Don't delete base branch
                        self._delete_branch(repo_path, head_branch)
                except Exception as e:
                    self.logger.warning(f"Could not delete head branch after merge: {str(e)}")

                return True
            else:
                self.logger.warning(f"PR #{pr_number} merge completed but response indicates failure")
                return False

        except Exception as e:
            error_msg = f"Failed to merge PR #{pr_number} in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _is_pr_mergeable(self, pr_data: Dict[Any, Any]) -> bool:
        """
        Check if a pull request is mergeable.

        Args:
            pr_data: PR data from API

        Returns:
            bool: True if PR is mergeable, False otherwise
        """
        try:
            mergeable = pr_data.get('mergeable')
            mergeable_state = pr_data.get('mergeable_state', 'unknown')

            # GitHub mergeable states: clean, unstable, dirty, unknown, blocked, behind
            # Only 'clean' and 'unstable' are typically mergeable
            mergeable_states = ['clean', 'unstable']
            is_mergeable = mergeable is True and mergeable_state in mergeable_states

            self.logger.debug(f"PR #{pr_data['number']} mergeable: {mergeable}, state: {mergeable_state}")
            return is_mergeable

        except Exception as e:
            self.logger.warning(f"Could not check mergeable state for PR #{pr_data.get('number', 'unknown')}: {str(e)}")
            return False

    def _get_pull_request_by_number(self, repo_path: str, pr_number: int) -> Dict[Any, Any]:
        """
        Get a pull request by its number.

        Args:
            repo_path: Repository path (owner/repo)
            pr_number: PR number

        Returns:
            Dict: Pull request data
        """
        return self._make_api_request('GET', f'/repos/{repo_path}/pulls/{pr_number}')

    def _delete_branch(self, repo_path: str, branch_name: str) -> None:
        """
        Delete a branch from the repository.

        Args:
            repo_path: Repository path (owner/repo)
            branch_name: Branch name to delete
        """
        try:
            self._make_api_request('DELETE', f'/repos/{repo_path}/git/refs/heads/{branch_name}')
            self.logger.debug(f"Deleted branch '{branch_name}' from {repo_path}")
        except Exception as e:
            self.logger.warning(f"Could not delete branch '{branch_name}' from {repo_path}: {str(e)}")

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

            params = {
                'state': 'closed',
                'per_page': min(limit, 100),
                'sort': 'updated',
                'direction': 'desc'
            }

            self.logger.info(f"Fetching merged PRs from {repo_path}")

            response_data = self._make_api_request(
                'GET',
                f'/repos/{repo_path}/pulls',
                params=params
            )

            if not response_data:
                self.logger.info(f"No merged PRs found in {repo_path}")
                return []

            # Filter for actually merged PRs (not just closed)
            pull_requests = []

            for pr_json in response_data:
                if pr_json.get('merged_at'):  # Only include actually merged PRs
                    pr = PullRequest(
                        number=pr_json['number'],
                        title=pr_json['title'],
                        body=pr_json.get('body', ''),
                        head_branch=pr_json['head']['ref'],
                        base_branch=pr_json['base']['ref'],
                        state='merged',  # Set to merged since we filtered for merged_at
                        html_url=pr_json['html_url'],
                        created_at=pr_json['created_at'],
                        merged_at=pr_json['merged_at']
                    )
                    pull_requests.append(pr)

                    if len(pull_requests) >= limit:
                        break

            self.logger.info(f"Retrieved {len(pull_requests)} merged PRs from {repo_path}")
            return pull_requests

        except Exception as e:
            error_msg = f"Failed to fetch merged PRs from {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def get_branch_commits(self, repo_url: str, branch_name: str, base_branch: str = None) -> List[Dict[Any, Any]]:
        """
        Get commits from a branch, optionally compared to a base branch.

        Args:
            repo_url: Repository URL
            branch_name: Branch name to get commits from
            base_branch: Base branch to compare against (optional)

        Returns:
            List[Dict]: List of commit objects

        Raises:
            GitHubClientError: If fetching commits fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            params = {
                'sha': branch_name,
                'per_page': 100
            }

            # If base branch is provided, get commits that are in branch but not in base
            if base_branch:
                self.logger.info(f"Getting commits from {branch_name} not in {base_branch} in {repo_path}")
                # Use compare API to get commits between branches
                response_data = self._make_api_request(
                    'GET',
                    f'/repos/{repo_path}/compare/{base_branch}...{branch_name}'
                )
                return response_data.get('commits', [])
            else:
                self.logger.info(f"Getting all commits from {branch_name} in {repo_path}")
                response_data = self._make_api_request(
                    'GET',
                    f'/repos/{repo_path}/commits',
                    params=params
                )
                return response_data

        except Exception as e:
            error_msg = f"Failed to get commits from branch {branch_name} in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def get_branch_tree(self, repo_url: str, branch_name: str) -> Dict[Any, Any]:
        """
        Get the complete file tree for a branch.

        Args:
            repo_url: Repository URL
            branch_name: Branch name

        Returns:
            Dict: Tree object with all files and their content

        Raises:
            GitHubClientError: If fetching tree fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            # Get branch reference to get the commit SHA
            branch_data = self._make_api_request('GET', f'/repos/{repo_path}/branches/{branch_name}')
            commit_sha = branch_data['commit']['sha']

            # Get the tree recursively
            params = {'recursive': 1}
            tree_data = self._make_api_request(
                'GET',
                f'/repos/{repo_path}/git/trees/{commit_sha}',
                params=params
            )

            self.logger.debug(f"Retrieved tree for branch {branch_name} in {repo_path}")
            return tree_data

        except Exception as e:
            error_msg = f"Failed to get tree for branch {branch_name} in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def get_file_content(self, repo_url: str, file_path: str, branch_name: str) -> Dict[Any, Any]:
        """
        Get content of a specific file from a branch.

        Args:
            repo_url: Repository URL
            file_path: Path to the file
            branch_name: Branch name

        Returns:
            Dict: File content data including content and SHA

        Raises:
            GitHubClientError: If fetching file content fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            params = {'ref': branch_name}
            file_data = self._make_api_request(
                'GET',
                f'/repos/{repo_path}/contents/{file_path}',
                params=params
            )

            self.logger.debug(f"Retrieved content for {file_path} from {branch_name} in {repo_path}")
            return file_data

        except Exception as e:
            error_msg = f"Failed to get content for {file_path} from {branch_name} in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def create_or_update_file(self, repo_url: str, file_path: str, content: str,
                             message: str, branch_name: str, sha: str = None) -> Dict[Any, Any]:
        """
        Create or update a file in the repository.

        Args:
            repo_url: Repository URL
            file_path: Path to the file
            content: Base64 encoded file content
            message: Commit message
            branch_name: Branch name
            sha: Current file SHA (required for updates)

        Returns:
            Dict: Response data from file creation/update

        Raises:
            GitHubClientError: If file operation fails
        """
        try:
            repo_path = self._extract_repo_path(repo_url)

            payload = {
                'message': message,
                'content': content,
                'branch': branch_name
            }

            if sha:
                payload['sha'] = sha

            response_data = self._make_api_request(
                'PUT',
                f'/repos/{repo_path}/contents/{file_path}',
                data=payload
            )

            self.logger.debug(f"{'Updated' if sha else 'Created'} file {file_path} in {branch_name}")
            return response_data

        except Exception as e:
            error_msg = f"Failed to {'update' if sha else 'create'} file {file_path} in {repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def sync_branch_content(self, source_repo_url: str, target_repo_url: str,
                           branch_name: str, base_branch: str = 'main') -> bool:
        """
        Synchronize branch content from source repository to target repository.

        This method copies all commits and file changes from the source branch
        to create an identical branch in the target repository.

        Args:
            source_repo_url: Source repository URL
            target_repo_url: Target repository URL
            branch_name: Branch name to synchronize
            base_branch: Base branch to create the new branch from

        Returns:
            bool: True if synchronization successful, False otherwise

        Raises:
            GitHubClientError: If branch synchronization fails
        """
        try:
            source_repo_path = self._extract_repo_path(source_repo_url)
            target_repo_path = self._extract_repo_path(target_repo_url)

            self.logger.info(f"Synchronizing branch {branch_name} from {source_repo_path} to {target_repo_path}")

            # Step 1: Get commits from source branch that are not in base branch
            commits = self.get_branch_commits(source_repo_url, branch_name, base_branch)

            if not commits:
                self.logger.info(f"No new commits to sync for branch {branch_name} (branch may be up to date with base)")
                # Still need to ensure target branch exists even if no new commits
                self.logger.info(f"Ensuring target branch {branch_name} exists in {target_repo_path}")
                self._ensure_target_branch_exists(target_repo_path, branch_name, base_branch)
                return True

            self.logger.info(f"Found {len(commits)} commits to sync from {branch_name}")

            # Step 2: Ensure target branch exists (create from base branch if needed)
            self.logger.info(f"Ensuring target branch {branch_name} exists in {target_repo_path}")
            self._ensure_target_branch_exists(target_repo_path, branch_name, base_branch)

            # Step 3: Get the tree from source branch
            source_tree = self.get_branch_tree(source_repo_url, branch_name)

            # Step 4: Recreate the tree in target repository
            self._sync_tree_to_target(source_repo_url, target_repo_url, source_tree, branch_name)

            self.logger.info(f"Successfully synchronized branch {branch_name}")
            return True

        except Exception as e:
            error_msg = f"Failed to sync branch {branch_name} from {source_repo_url} to {target_repo_url}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _ensure_target_branch_exists(self, target_repo_path: str, branch_name: str, base_branch: str) -> None:
        """
        Ensure target branch exists, create from base branch if it doesn't.

        This method will:
        1. Check if the target branch already exists
        2. If not, create it from the specified base branch
        3. If base branch doesn't exist, fallback to default branch (main/master)

        Args:
            target_repo_path: Target repository path
            branch_name: Branch name to ensure exists
            base_branch: Base branch to create from
        """
        try:
            # Check if branch already exists
            try:
                branch_data = self._make_api_request('GET', f'/repos/{target_repo_path}/branches/{branch_name}')
                self.logger.debug(f"Branch {branch_name} already exists in {target_repo_path}")
                return
            except GitHubClientError as e:
                if "404" not in str(e):
                    raise

            # Branch doesn't exist, create it from base branch
            self.logger.info(f"Branch {branch_name} does not exist in {target_repo_path}, creating it...")

            # Try to get base branch SHA, with fallback to default branch
            base_sha = self._get_base_branch_sha(target_repo_path, base_branch)

            # Create new branch
            payload = {
                'ref': f'refs/heads/{branch_name}',
                'sha': base_sha
            }

            self._make_api_request('POST', f'/repos/{target_repo_path}/git/refs', data=payload)
            self.logger.info(f"Successfully created branch {branch_name} in {target_repo_path}")

        except Exception as e:
            error_msg = f"Failed to ensure branch {branch_name} exists in {target_repo_path}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _get_base_branch_sha(self, repo_path: str, preferred_base_branch: str) -> str:
        """
        Get SHA of base branch to create new branch from, with fallback logic.

        Args:
            repo_path: Repository path
            preferred_base_branch: Preferred base branch name

        Returns:
            str: SHA of the base branch to use

        Raises:
            GitHubClientError: If no suitable base branch is found
        """
        try:
            # First, try the preferred base branch
            try:
                base_branch_data = self._make_api_request('GET', f'/repos/{repo_path}/branches/{preferred_base_branch}')
                self.logger.info(f"Using {preferred_base_branch} as base branch in {repo_path}")
                return base_branch_data['commit']['sha']
            except GitHubClientError as e:
                if "404" not in str(e):
                    raise
                self.logger.warning(f"Preferred base branch {preferred_base_branch} not found in {repo_path}")

            # Fallback: Get repository default branch
            repo_data = self._make_api_request('GET', f'/repos/{repo_path}')
            default_branch_name = repo_data['default_branch']

            self.logger.info(f"Using default branch {default_branch_name} as base branch in {repo_path}")

            # Get default branch data
            default_branch_data = self._make_api_request('GET', f'/repos/{repo_path}/branches/{default_branch_name}')
            return default_branch_data['commit']['sha']

        except Exception as e:
            error_msg = f"Failed to get base branch SHA for {repo_path}: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def _sync_tree_to_target(self, source_repo_url: str, target_repo_url: str,
                            source_tree: Dict[Any, Any], branch_name: str) -> None:
        """
        Synchronize file tree from source to target repository.

        Args:
            source_repo_url: Source repository URL
            target_repo_url: Target repository URL
            source_tree: Source tree data
            branch_name: Target branch name
        """
        try:
            target_repo_path = self._extract_repo_path(target_repo_url)

            # Process each file in the tree
            for tree_item in source_tree.get('tree', []):
                if tree_item['type'] == 'blob':  # It's a file
                    file_path = tree_item['path']

                    try:
                        # Get file content from source
                        source_file_data = self.get_file_content(source_repo_url, file_path, branch_name)

                        # Check if file exists in target
                        try:
                            target_file_data = self.get_file_content(target_repo_url, file_path, branch_name)
                            existing_sha = target_file_data['sha']
                        except GitHubClientError:
                            existing_sha = None

                        # Only update if content is different
                        if not existing_sha or existing_sha != source_file_data['sha']:
                            self.create_or_update_file(
                                target_repo_url,
                                file_path,
                                source_file_data['content'],
                                f"Sync {file_path} from source repository",
                                branch_name,
                                existing_sha
                            )
                            self.logger.debug(f"Synced file {file_path}")
                        else:
                            self.logger.debug(f"File {file_path} already up to date")

                    except Exception as e:
                        self.logger.warning(f"Failed to sync file {file_path}: {str(e)}")
                        # Continue with other files
                        continue

            self.logger.info(f"Completed tree synchronization for branch {branch_name}")

        except Exception as e:
            error_msg = f"Failed to sync tree to target repository: {str(e)}"
            self.logger.error(error_msg)
            raise GitHubClientError(error_msg)

    def verify_branch_exists(self, repo_url: str, branch_name: str) -> bool:
        """
        Verify that a branch exists in the repository.

        Args:
            repo_url: Repository URL
            branch_name: Branch name to verify

        Returns:
            bool: True if branch exists, False otherwise
        """
        try:
            repo_path = self._extract_repo_path(repo_url)
            self._make_api_request('GET', f'/repos/{repo_path}/branches/{branch_name}')
            self.logger.debug(f"Verified branch {branch_name} exists in {repo_path}")
            return True
        except GitHubClientError as e:
            if "404" in str(e):
                self.logger.debug(f"Branch {branch_name} does not exist in {repo_path}")
                return False
            else:
                # Other errors should be raised
                raise e