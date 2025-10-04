# Design Document

## Overview

The GitHub PR Sync system is a serverless Python application that runs on AWS Lambda to synchronize Pull Requests between two GitHub repositories on different GitHub servers. The system operates statelessly, using GitHub CLI for authentication and API interactions, and executes every 5 minutes to maintain synchronization.

## Architecture

### High-Level Architecture

```mermaid
graph TB
    A[AWS CloudWatch Events] --> B[AWS Lambda Function]
    B --> C[GitHub CLI Authentication]
    C --> D[Source GitHub Server]
    C --> E[Target GitHub Server]
    B --> F[CloudWatch Logs]
    
    subgraph "Lambda Function"
        G[PR Discovery]
        H[PR Creation]
        I[Merge Status Check]
        J[PR Merge]
    end
    
    B --> G
    G --> H
    H --> I
    I --> J
```

### Execution Flow

1. **Scheduled Trigger**: CloudWatch Events triggers Lambda every 5 minutes
2. **Authentication**: Authenticate with both GitHub servers using gh CLI
3. **PR Discovery**: Fetch new PRs from source repository
4. **PR Synchronization**: Create corresponding PRs in target repository
5. **Merge Status Check**: Check for merged PRs in source repository
6. **Merge Synchronization**: Merge corresponding PRs in target repository
7. **Logging**: Log results and errors to CloudWatch

## Components and Interfaces

### Core Components

#### 1. GitHubClient
```python
class GitHubClient:
    def __init__(self, server_url: str, token: str)
    def authenticate(self) -> bool
    def get_pull_requests(self, repo_url: str, state: str = "open") -> List[PullRequest]
    def create_pull_request(self, repo_url: str, pr_data: PullRequestData) -> PullRequest
    def merge_pull_request(self, repo_url: str, pr_number: int) -> bool
    def get_pull_request_by_branch(self, repo_url: str, branch: str) -> Optional[PullRequest]
```

#### 2. PRSynchronizer
```python
class PRSynchronizer:
    def __init__(self, source_client: GitHubClient, target_client: GitHubClient)
    def sync_new_prs(self, source_repo: str, target_repo: str) -> SyncResult
    def sync_merged_prs(self, source_repo: str, target_repo: str) -> SyncResult
    def is_pr_already_synced(self, source_pr: PullRequest, target_repo: str) -> bool
```

#### 3. ConfigurationManager
```python
class ConfigurationManager:
    def __init__(self)
    def get_source_repo_url(self) -> str
    def get_target_repo_url(self) -> str
    def get_source_token(self) -> str
    def get_target_token(self) -> str
    def validate_configuration(self) -> bool
```

#### 4. Lambda Handler
```python
def lambda_handler(event, context) -> dict:
    # Main entry point for AWS Lambda
    # Orchestrates the entire synchronization process
```

### Data Models

#### PullRequest
```python
@dataclass
class PullRequest:
    number: int
    title: str
    body: str
    head_branch: str
    base_branch: str
    state: str  # open, closed, merged
    html_url: str
    created_at: str
    merged_at: Optional[str]
```

#### PullRequestData
```python
@dataclass
class PullRequestData:
    title: str
    body: str
    head_branch: str
    base_branch: str
```

#### SyncResult
```python
@dataclass
class SyncResult:
    processed_count: int
    success_count: int
    error_count: int
    errors: List[str]
```

## Architecture Decisions

### 1. GitHub CLI vs Direct API Calls
**Decision**: Use GitHub CLI (gh command) for all GitHub interactions
**Rationale**: 
- Simplifies authentication handling for multiple GitHub servers
- Reduces complexity of HTTP client management
- Built-in error handling and retry mechanisms
- Easier token management for different GitHub instances

### 2. Stateless Design
**Decision**: No persistent storage, rely on GitHub API state
**Rationale**:
- AWS Lambda requirement for serverless execution
- Idempotency achieved through GitHub API queries
- Reduces infrastructure complexity
- Eliminates state synchronization issues

### 3. Branch Naming Strategy
**Decision**: Use source branch names with optional prefix for target repository
**Rationale**:
- Maintains traceability between source and target PRs
- Prevents branch name conflicts
- Simplifies PR matching logic

### 4. Error Handling Strategy
**Decision**: Continue processing on individual PR failures, log errors
**Rationale**:
- Maximizes successful synchronizations per execution
- Prevents single PR issues from blocking entire batch
- Provides visibility into failures through logging

## Error Handling

### Authentication Errors
- Log authentication failure details
- Terminate execution if authentication fails for either server
- Return appropriate error status to Lambda

### API Rate Limiting
- Log rate limit errors
- Skip current execution cycle
- Rely on next scheduled execution

### PR Creation Failures
- Log specific PR creation errors
- Continue processing remaining PRs
- Include failed PR details in execution summary

### Merge Failures
- Log merge failure reasons
- Continue processing other merge candidates
- Track failed merges for monitoring

## Testing Strategy

### Unit Testing
- Test GitHubClient methods with mocked gh CLI responses
- Test PRSynchronizer logic with mock data
- Test ConfigurationManager validation logic
- Test data model serialization/deserialization

### Integration Testing
- Test end-to-end flow with test repositories
- Verify authentication with both GitHub servers
- Test PR creation and merge synchronization
- Validate error handling scenarios

### Lambda Testing
- Test Lambda handler with various event payloads
- Verify CloudWatch logging integration
- Test timeout handling and resource limits
- Validate environment variable configuration

## Deployment Considerations

### Environment Variables
- `SOURCE_REPO_URL`: Source repository URL
- `TARGET_REPO_URL`: Target repository URL
- `SOURCE_GITHUB_TOKEN`: Authentication token for source server
- `TARGET_GITHUB_TOKEN`: Authentication token for target server
- `LOG_LEVEL`: Logging verbosity level

### Lambda Configuration
- Runtime: Python 3.9+
- Memory: 256MB (adjustable based on repository size)
- Timeout: 4 minutes (within 5-minute execution window)
- Trigger: CloudWatch Events (rate: 5 minutes)

### Dependencies
- GitHub CLI (gh) - included in Lambda layer or container
- Python standard library
- boto3 (for CloudWatch logging)

### Security Considerations
- Store GitHub tokens in AWS Secrets Manager or environment variables
- Use least-privilege IAM roles for Lambda execution
- Enable CloudWatch logging for audit trail
- Validate repository URLs to prevent injection attacks